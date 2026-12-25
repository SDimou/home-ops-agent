from collections import Counter
from itertools import groupby
from statistics import median

from .runner import Result


def percent(part: int, whole: int) -> str:
    return f"{part}/{whole} ({100 * part / whole:.0f}%)" if whole else "0/0"


def markdown(results: list[Result], model: str, when: str, stopped: str = "") -> str:
    by_case = {k: list(g) for k, g in groupby(results, key=lambda r: r.case)}
    always = [c for c, rs in by_case.items() if all(r.passed for r in rs)]
    never = [c for c, rs in by_case.items() if not any(r.passed for r in rs)]
    unstable = [c for c in by_case if c not in always and c not in never]
    cost = sum(r.cost for r in results)
    count = len(results) or 1
    known = any(r.asked_at for r in results)  # not recorded before 0.4.0
    sent_back = sum(r.sent_back for r in results) if known else "not recorded"
    lines = [
        f"# Evaluation: {model}",
        "",
        f"{when}, demo home, graded by code (see `src/home_ops/evals/checks.py`).",
        "",
    ]
    if stopped:
        lines += [f"**Incomplete: {stopped}.**", ""]
    lines += [
        "| Measure | Value |",
        "|---|---|",
        f"| Answers that passed | {percent(sum(r.passed for r in results), len(results))} |",
        f"| Questions that always passed | {percent(len(always), len(by_case))} |",
        f"| Questions with mixed results | {', '.join(unstable) or 'none'} |",
        f"| Questions that never passed | {', '.join(never) or 'none'} |",
        f"| Cost | ${cost:.4f} in total, ${cost / count:.4f} per question |",
        f"| Answers sent back by the agent's own review | {sent_back} |",
        f"| Median time | {median([r.seconds for r in results] or [0]):.1f} s |",
        "",
        "| Question | Passed | Tool calls | Cost |",
        "|---|---|---|---|",
    ]
    for case, runs in by_case.items():
        calls = "/".join(str(r.tool_calls) for r in runs)
        passed = f"{sum(r.passed for r in runs)}/{len(runs)}"
        lines.append(f"| {case} | {passed} | {calls} | ${sum(r.cost for r in runs):.4f} |")
    reasons = Counter(v["reason"].split(".")[0][:90] for r in results for v in r.reviews)
    if reasons:
        lines += ["", "## Why answers were sent back", ""]
        lines += [f"- {n} x {reason}" for reason, n in reasons.most_common()]
    failures = [r for r in results if not r.passed]
    if failures:
        lines += ["", "## Failures"]
    for r in failures:
        lines += ["", f"### {r.case}, attempt {r.attempt}", ""]
        lines += [f"- `{p}`" for p in ([r.error] if r.error else r.problems)]
        if r.answer:
            lines += ["", "> " + " ".join(r.answer.summary.split())]
    return "\n".join(lines) + "\n"
