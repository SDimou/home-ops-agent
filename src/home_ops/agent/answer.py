"""The answer's shape, and the checks that code can make without trusting the model."""

import json
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

# Tools in one group read the same thing, so they do not confirm each other.
SOURCES = {
    "list_entities": "state",
    "get_state": "state",
    "get_history": "history",
    "search_events": "events",
    "dns_stats": "dns",
}


# Models sometimes write the whole answer as tags inside the first field.
_MARKUP = re.compile(
    r"</?(summary|facts?|item|hypotheses|gaps?|not_visible|answer|parameter)\b", re.I
)


def unpack_markup(arguments: dict) -> dict:
    """Recover fields that arrived as tags inside the summary, when they hold valid JSON.

    Nothing is guessed: if a part does not parse, the arguments stay as they are and the
    answer goes back to the model.
    """
    summary = arguments.get("summary")
    if not isinstance(summary, str) or not _MARKUP.search(summary):
        return arguments
    found = {}
    for name in ("facts", "hypotheses", "gaps"):
        tag = re.search(rf'<(?:parameter name="{name}"|{name})>\s*(?=\[)', summary)
        if tag:
            try:
                found[name], _ = json.JSONDecoder().raw_decode(summary, tag.end())
            except ValueError:
                return arguments
    if "facts" not in {**arguments, **found}:
        return arguments
    return {"hypotheses": [], **arguments, **found, "summary": before_markup(summary)}


def before_markup(text: str) -> str:
    return _MARKUP.split(text, maxsplit=1)[0].strip()


class Fact(BaseModel):
    text: str = Field(description="Something the tool results show directly")
    evidence: list[str] = Field(description="Ids of the results that show it, such as E1")


class Gap(BaseModel):
    what: str = Field(description="The missing thing as a short noun phrase, not a sentence")
    why: Literal["hidden", "not_recorded", "not_checked", "outside"] = Field(
        description="hidden: a lock, alarm, camera, person, tracker or calendar. "
        "not_recorded: you looked and it is not there. not_checked: you did not look. "
        "outside: this home system cannot know it, such as the provider's own logs"
    )
    source: Literal["state", "history", "events", "dns", "none"] = Field(
        description="The kind of tool that would show it, or none"
    )


class Draft(BaseModel):
    """Give the final answer. Call this alone, after reading the tool results.

    Fill every field separately. Use an empty list where there is nothing to say.
    """

    summary: str = Field(description="Direct answer in one or two sentences")
    facts: list[Fact] = Field(description="Only what the results show")
    hypotheses: list[str] = Field(description="Possible causes the data does not prove")
    gaps: list[Gap] = Field(
        default=[],
        description="Usually empty. At most 2, and only if knowing it would change the answer",
    )

    @field_validator("gaps", mode="before")
    @classmethod
    def drop_malformed_gaps(cls, value: Any) -> list:
        """A gap is optional, so a bad one is not worth paying for another attempt."""
        gaps = []
        for item in value if isinstance(value, list) else []:
            try:
                gaps.append(Gap.model_validate(item))
            except ValidationError:
                continue
        return gaps

    @field_validator("summary")
    @classmethod
    def summary_is_plain_text(cls, value: str) -> str:
        if _MARKUP.search(value):
            raise ValueError("tags found: put each part in its own field")
        return value


class Evidence(BaseModel):
    id: str
    tool: str
    arguments: dict


class Answer(BaseModel):
    """What the reader gets. Code writes `not_visible`, from the gaps that hold up."""

    summary: str
    facts: list[Fact]
    hypotheses: list[str]
    not_visible: list[str]


MAX_GAPS = 2
GAP_TEXT = {
    "el": {
        "hidden": "κρυφό επίτηδες",
        "not_recorded": "δεν το βρήκα στα δεδομένα",
        "not_checked": "δεν το έλεγξα",
        "outside": "εκτός του συστήματος",
    },
    "en": {
        "hidden": "hidden on purpose",
        "not_recorded": "not found in the data",
        "not_checked": "I did not check",
        "outside": "outside this system",
    },
}


def is_greek(text: str) -> bool:
    return bool(re.search(r"[\u0370-\u03ff\u1f00-\u1fff]", text))


def sources_read(evidence: list[Evidence]) -> set[str]:
    """Kinds of source that were really looked at. A search by name can miss a device, so for
    current states only a list without a text filter counts as having looked."""
    return {
        SOURCES.get(e.tool, e.tool)
        for e in evidence
        if SOURCES.get(e.tool) != "state"
        or (e.tool == "list_entities" and not e.arguments.get("text"))
    }


def true_gaps(gaps: list[Gap], evidence: list[Evidence], greek: bool) -> list[str]:
    """Compare what the model says it did with the calls it made, and keep only what is true."""
    read = sources_read(evidence)
    text = GAP_TEXT["el" if greek else "en"]
    lines = []
    for gap in gaps:
        why = gap.why
        if why != "hidden" and gap.source != "none":
            if why == "not_checked" and gap.source in read:
                continue  # it did look
            if why != "not_checked":
                why = "not_recorded" if gap.source in read else "not_checked"
        lines.append(f"{gap.what.strip().rstrip('.')}: {text[why]}")
    return lines[:MAX_GAPS]


def finish(draft: Draft, evidence: list[Evidence], greek: bool) -> Answer:
    return Answer(
        summary=draft.summary,
        facts=draft.facts,
        hypotheses=draft.hypotheses,
        not_visible=true_gaps(draft.gaps, evidence, greek),
    )


def citation_problems(answer: Draft, evidence: list[Evidence]) -> list[str]:
    known = {e.id for e in evidence}
    problems = []
    for fact in answer.facts:
        if not fact.evidence:
            problems.append(f"No evidence given for: {fact.text}")
        elif unknown := set(fact.evidence) - known:
            problems.append(f"Unknown evidence {sorted(unknown)} for: {fact.text}")
    return problems


def missed_the_event_log(question: str, evidence: list[Evidence]) -> bool:
    """True for a "why" question when events were only searched by name.

    The cause is often logged under another device: the outage of `internet` is explained by an
    event of `speedtest`, which a search for "internet" never shows.
    """
    asks_why = re.search(r"\b(why|γιατ[ίι])\b", question, re.I)
    read_all = any(e.tool == "search_events" and not e.arguments.get("text") for e in evidence)
    return bool(asks_why and evidence) and not read_all


def demote_unsupported(answer: Answer, evidence: list[Evidence]) -> Answer:
    """Last resort when the budget is spent: a fact without real evidence is only a hypothesis."""
    known = {e.id for e in evidence}
    facts, demoted = [], []
    for fact in answer.facts:
        ids = [i for i in fact.evidence if i in known]
        if ids:
            facts.append(Fact(text=fact.text, evidence=ids))
        else:
            demoted.append(fact.text)
    return answer.model_copy(update={"facts": facts, "hypotheses": answer.hypotheses + demoted})
