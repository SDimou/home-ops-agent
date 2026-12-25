import argparse
import asyncio
import os
import sys
from typing import Any
from zoneinfo import ZoneInfo

from langchain.chat_models import init_chat_model
from mcp.client import Client

from .config import AgentSettings
from .demo import DemoModel
from .graph import State, ask
from .render import printable, render, usage
from .tools import Toolbox


def load_model(settings: AgentSettings) -> Any:
    if settings.model.startswith("anthropic:") and not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Λείπει το ANTHROPIC_API_KEY από το .env.agent. Δοκίμασε πρώτα με --demo.")
    return init_chat_model(
        settings.model, max_tokens=settings.max_output_tokens, max_retries=2, timeout=90
    )


async def run(question: str, model: Any, settings: AgentSettings) -> State:
    def on_tool(name: str, arguments: dict) -> None:
        print(printable(f"  → {name} {arguments}"), file=sys.stderr)

    async with Client(settings.mcp_url) as client:
        toolbox = await Toolbox.load(client, ZoneInfo(settings.timezone))
        return await ask(question, model, toolbox, settings, on_tool)


def first_error(err: BaseException) -> BaseException:
    while isinstance(err, BaseExceptionGroup):
        err = err.exceptions[0]
    return err


def main() -> None:
    parser = argparse.ArgumentParser(prog="home-ops", description="Ask about the home.")
    parser.add_argument("question")
    parser.add_argument("--demo", action="store_true", help="scripted run: no API key, no cost")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")

    settings = AgentSettings()
    model = DemoModel() if args.demo else load_model(settings)
    if args.demo:
        print("ΕΠΙΔΕΙΞΗ: έτοιμο σενάριο, χωρίς μοντέλο.\n", file=sys.stderr)
    try:
        state = asyncio.run(run(args.question, model, settings))
    except Exception as raised:
        err = first_error(raised)
        raise SystemExit(printable(f"Απέτυχε: {type(err).__name__}: {str(err)[:300]}")) from None
    print("\n" + render(args.question, state))
    print("\n" + usage(state), file=sys.stderr)


if __name__ == "__main__":
    main()
