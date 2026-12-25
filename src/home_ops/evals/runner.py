import asyncio
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from langchain_core.messages import AIMessage
from mcp.client import Client
from pydantic import BaseModel

from ..agent.answer import Answer, Evidence
from ..agent.config import AgentSettings
from ..agent.graph import Review, ask
from ..agent.tools import Toolbox
from ..mcp_server.policy import Policy
from ..mcp_server.server import build_server
from ..mcp_server.sources.fake import FakeSource
from .cases import CASES, Case
from .checks import grade

MAX_ERRORS_IN_A_ROW = 3

# Every question is asked at the same moment, so "today" means the same thing in every run.
CLOCK = datetime(2026, 3, 5, 19, 0, tzinfo=UTC)  # Thursday, 21:00 in Athens


class Price(BaseModel):
    """US dollars per million tokens."""

    input: float
    output: float

    def cost(self, tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * self.input + tokens_out * self.output) / 1_000_000


class Result(BaseModel):
    case: str
    attempt: int
    problems: list[str]
    error: str = ""
    asked_at: datetime | None = None
    sent_back: int = 0  # answers the agent's own review returned
    reviews: list[Review] = []  # why, and what was sent
    answer: Answer | None = None
    evidence: list[Evidence] = []
    model_calls: int = 0
    tool_calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    cost: float = 0
    seconds: float = 0

    @property
    def passed(self) -> bool:
        return not self.problems and not self.error


class CountingModel:
    """Counts tokens on every reply, so a run that fails halfway is still paid for."""

    def __init__(self, model: Any, counter: "CountingModel | None" = None) -> None:
        self._model = model
        self._counter = counter or self
        self.tokens_in = self.tokens_out = 0

    def bind_tools(self, tools: list[Any]) -> "CountingModel":
        return CountingModel(self._model.bind_tools(tools), self._counter)

    async def ainvoke(self, messages: list[Any]) -> AIMessage:
        reply = await self._model.ainvoke(messages)
        used = reply.usage_metadata or {}
        self._counter.tokens_in += used.get("input_tokens", 0)
        self._counter.tokens_out += used.get("output_tokens", 0)
        return reply


def first_error(err: BaseException) -> BaseException:
    while isinstance(err, BaseExceptionGroup):
        err = err.exceptions[0]
    return err


async def run_once(
    case: Case, attempt: int, model: Any, settings: AgentSettings, price: Price
) -> Result:
    zone, now, started = ZoneInfo(settings.timezone), CLOCK, time.monotonic()
    counted = CountingModel(model)
    result = Result(case=case.id, attempt=attempt, problems=[], asked_at=now)
    try:
        async with Client(build_server(FakeSource(now, case.home), Policy())) as client:
            toolbox = await Toolbox.load(client, zone)
            state = await ask(case.question, counted, toolbox, settings, clock=now)
        result.answer, result.evidence = state["answer"], state["evidence"]
        result.model_calls, result.tool_calls = state["steps"], state["tool_calls"]
        result.reviews, result.sent_back = state["reviews"], len(state["reviews"])
        result.problems = grade(case, result.answer, result.evidence, result.tool_calls, now, zone)
    except Exception as raised:
        err = first_error(raised)
        result.error = f"{type(err).__name__}: {str(err)[:200]}"
    result.tokens_in, result.tokens_out = counted.tokens_in, counted.tokens_out
    result.cost = price.cost(counted.tokens_in, counted.tokens_out)
    result.seconds = round(time.monotonic() - started, 1)
    return result


def regrade(results: list[Result], zone: ZoneInfo) -> list[Result]:
    """Grade saved answers again with today's checks, without calling a model."""
    cases = {c.id: c for c in CASES}
    graded = []
    for r in results:
        case = cases.get(r.case)
        if case is None or r.answer is None:
            graded.append(r)
            continue
        now = r.asked_at
        kept: list[str] = []
        if now is None:  # saved before 0.4.0: keep the time verdict it already has
            kept = [p for p in r.problems if p.startswith("time missing")]
            case, now = case.model_copy(update={"times": []}), datetime.now(UTC)
        problems = grade(case, r.answer, r.evidence, r.tool_calls, now, zone)
        graded.append(r.model_copy(update={"problems": kept + problems}))
    return graded


async def run_all(
    cases: list[Case],
    repeats: int,
    model: Any,
    settings: AgentSettings,
    price: Price,
    budget: float,
    workers: int = 3,
    on_result: Callable[[Result], None] = lambda result: None,
) -> tuple[list[Result], str]:
    """Run every case `repeats` times. Returns the results and why it stopped early, if it did.

    The budget is checked before each question, so the ones already running can pass it slightly.
    """
    # Whole rounds, so stopping early still leaves every case with some attempts.
    waiting = [(case, attempt) for attempt in range(1, repeats + 1) for case in cases]
    waiting.reverse()
    results: list[Result] = []
    stopped = ""
    errors_in_a_row = 0

    async def worker() -> None:
        nonlocal stopped, errors_in_a_row
        while waiting and not stopped:
            if sum(r.cost for r in results) >= budget:
                stopped = f"the ${budget:.2f} budget was reached"
                return
            case, attempt = waiting.pop()
            result = await run_once(case, attempt, model, settings, price)
            results.append(result)
            on_result(result)
            errors_in_a_row = errors_in_a_row + 1 if result.error else 0
            if errors_in_a_row >= MAX_ERRORS_IN_A_ROW and not stopped:
                stopped = f"{MAX_ERRORS_IN_A_ROW} errors in a row, last: {result.error}"

    await asyncio.gather(*(worker() for _ in range(workers)))
    order = {case.id: i for i, case in enumerate(cases)}
    results.sort(key=lambda r: (order[r.case], r.attempt))
    return results, stopped
