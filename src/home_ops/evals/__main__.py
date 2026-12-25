import argparse
import asyncio
import json
import logging
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from ..agent.__main__ import load_model
from ..agent.config import AgentSettings
from ..agent.render import printable
from .cases import SETS
from .report import markdown
from .runner import Price, Result, regrade, run_all

# List prices in December 2026: https://platform.claude.com/docs/en/models/overview
PRICES = {
    "anthropic:claude-haiku-5-5": Price(input=0.10, output=0.50),
    "anthropic:claude-sonnet-5-6": Price(input=2, output=10),
    "anthropic:claude-opus-5-6": Price(input=4, output=20),
}


def show(result: Result) -> None:
    mark = "ERROR" if result.error else "pass" if result.passed else "FAIL"
    detail = result.error or "; ".join(result.problems)
    print(printable(f"{mark:5} {result.case} #{result.attempt}  {detail}"), flush=True)


def save(path: Path, model: str, when: str, results: list[Result], stopped: str) -> None:
    """Write to a second file first, so a crash cannot leave a half-written report."""
    rows = [r.model_dump(mode="json") for r in results]
    data = {"model": model, "when": when, "stopped": stopped, "results": rows}
    draft = path.with_suffix(".tmp")
    draft.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    draft.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser(prog="home-ops-evals", description="Measure the agent.")
    parser.add_argument(
        "--set",
        choices=SETS,
        default="dev",
        help="dev: used to improve the agent. holdout: never used for that",
    )
    parser.add_argument("--model", help="provider:model (default: the agent's own setting)")
    parser.add_argument("--repeats", type=int, default=3, choices=range(1, 11), metavar="1-10")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run only these questions")
    parser.add_argument("--budget", type=float, default=0.5, help="stop near this many dollars")
    parser.add_argument("--price", nargs=2, type=float, metavar=("IN", "OUT"), help="$ per MTok")
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--list", action="store_true", help="show the questions and stop")
    parser.add_argument("--regrade", type=Path, metavar="JSON", help="grade saved answers, free")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    logging.disable(logging.INFO)  # one line per request would bury the results

    if args.list:
        for case in SETS[args.set]:
            print(f"{case.id:22} {case.question}")
        return
    if args.regrade:
        saved = json.loads(args.regrade.read_text(encoding="utf-8"))
        zone = ZoneInfo(AgentSettings().timezone)
        results = regrade([Result.model_validate(r) for r in saved["results"]], zone)
        when = f"{saved['when'][:16].replace('T', ' ')}, graded again"
        print(printable(markdown(results, saved["model"], when, saved["stopped"])))
        return
    if unknown := set(args.only or []) - {c.id for c in SETS[args.set]}:
        parser.error(f"unknown question: {', '.join(sorted(unknown))}. See --list")
    cases = [c for c in SETS[args.set] if not args.only or c.id in args.only]

    settings = AgentSettings(**({"model": args.model} if args.model else {}))
    price = Price(input=args.price[0], output=args.price[1]) if args.price else None
    price = price or PRICES.get(settings.model)
    if price is None:
        parser.error(f"no price known for {settings.model}: add --price IN OUT")
    model = load_model(settings)

    # Fail before spending anything if the report could not be saved.
    now = datetime.now(ZoneInfo(settings.timezone))
    name = f"{now:%Y%m%d-%H%M%S}-{args.set}-{re.sub(r'[^a-z0-9.]+', '-', settings.model.lower())}"
    try:
        args.out.mkdir(parents=True, exist_ok=True)
        save(args.out / f"{name}.json", settings.model, now.isoformat(), [], "not finished")
    except OSError as err:
        raise SystemExit(f"Cannot write to {args.out}: {err.strerror}") from None

    total = len(cases) * args.repeats
    print(f"{settings.model}: {total} answers, budget ${args.budget:.2f}\n", flush=True)
    json_file = args.out / f"{name}.json"
    done: list[Result] = []

    def keep(result: Result) -> None:
        """Save after every answer: they are paid for, so nothing later may lose them."""
        done.append(result)
        save(json_file, settings.model, now.isoformat(), done, "not finished")
        show(result)

    results, stopped = asyncio.run(
        run_all(cases, args.repeats, model, settings, price, args.budget, on_result=keep)
    )
    save(json_file, settings.model, now.isoformat(), results, stopped)
    report = markdown(
        results, f"{settings.model}, {args.set} questions", f"{now:%Y-%m-%d %H:%M}", stopped
    )
    (args.out / f"{name}.md").write_text(report, encoding="utf-8")
    print("\n" + printable(report.partition("## Failures")[0]))
    print(f"Saved: {name}.md and {name}.json")


if __name__ == "__main__":
    main()
