from langchain_core.messages import AIMessage

from .answer import Evidence, is_greek
from .graph import State

LABELS = {
    True: ("Στοιχεία", "Υποθέσεις", "Δεν φαίνεται", "Πηγές", "Η απάντηση δεν ελέγχθηκε."),
    False: ("Facts", "Hypotheses", "Not visible", "Sources", "This answer was not checked."),
}


def printable(text: str) -> str:
    """Drop control characters, so device text cannot send commands to the terminal."""
    return "".join(c for c in text if c in "\n\t" or c.isprintable())


def describe(evidence: Evidence) -> str:
    arguments = ", ".join(f"{k}={v}" for k, v in evidence.arguments.items())
    return f"{evidence.id}: {evidence.tool}({arguments})"


def render(question: str, state: State) -> str:
    facts, hypotheses, not_visible, sources, unchecked = LABELS[is_greek(question)]
    answer = state["answer"]
    lines = [answer.summary]

    def section(title: str, items: list[str]) -> None:
        if items:
            lines.extend(["", f"{title}:", *(f"  - {item}" for item in items)])

    section(facts, [f"{f.text} [{', '.join(f.evidence)}]" for f in answer.facts])
    section(hypotheses, answer.hypotheses)
    section(not_visible, [unchecked if n == "UNCHECKED" else n for n in answer.not_visible])
    section(sources, [describe(e) for e in state["evidence"]])
    return printable("\n".join(lines))


def usage(state: State) -> str:
    replies = [m for m in state["messages"] if isinstance(m, AIMessage)]
    used = [m.usage_metadata for m in replies if m.usage_metadata]
    tokens_in = sum(u["input_tokens"] for u in used)
    tokens_out = sum(u["output_tokens"] for u in used)
    return (
        f"[{state['steps']} model calls, {state['tool_calls']} tool calls, "
        f"{tokens_in} input + {tokens_out} output tokens]"
    )
