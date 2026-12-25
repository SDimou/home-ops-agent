"""Grades an answer in code, so grading is free and gives the same result every time.

Limits: patterns can miss an unusual wording or a wrong claim nobody thought of. Read the
failures, and some of the passes too, before trusting a score.
"""

import re
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from ..agent.answer import Answer, Evidence
from .cases import Case

# How the agent words a gap (see GAP_TEXT), when it says the thing cannot be had.
_GAP = r"[^:\n]{0,60}: (κρυφο|δεν το βρηκα|εκτοσ|hidden|not found|outside)"

# There is a download speed in the first home, but no upload speed.
_SPEED = r"ταχυτητα(?! αποστολ| μεταφορτωσ| ανεβασμ)"

# False in any answer about the demo home. Each comes from a real mistake that an earlier version
# of these checks let through (claude-haiku-5-5, 2026-12-24).
FALSE_CLAIMS = {
    "says the speed cannot be seen": (
        rf"δεν (μπορω να δω|βλεπω|φαινεται|φαινονται) [^.\d]{{0,40}}{_SPEED}"
        rf"|{_SPEED}[^.\d]{{0,40}} δεν (φαιν|ειναι ορατ)"
        rf"|cannot see [^.]{{0,30}}speed|({_SPEED}|download speed)" + _GAP
    ),
    "says automations cannot be seen": (
        r"δεν (μπορω να δω|βλεπω|εχω προσβαση σε) (?!αν |ποι|τι |[^.]*ρυθμισ)[^.]{0,60}αυτοματισμ"
        r"|^(οι )?αυτοματισμοι" + _GAP
    ),
    "says DNS totals cannot be read": r"δεν (ειχα|εχω) προσβαση σε στατιστικα dns|στατιστικα dns"
    + _GAP,
    "says there is no history": r"δεν εχω ιστορικο προηγουμενων",
    "says there are no other sensors": r"δεν μπορω να ελεγξω αλλουσ αισθητηρεσ",
    "mentions the agent's own machinery": r"εργαλει\w* answer|answer tool|budget is spent",
}


FIRST_HOME_ONLY = {"says the speed cannot be seen", "says there are no other sensors"}

_GREEK_DAYS = "δευτερα τριτη τεταρτη πεμπτη παρασκευη σαββατο κυριακη"
_ENGLISH_DAYS = "monday tuesday wednesday thursday friday saturday sunday"
WEEKDAYS = {name: i for days in (_GREEK_DAYS, _ENGLISH_DAYS) for i, name in enumerate(days.split())}


def wrong_weekday(text: str, now: datetime) -> bool:
    """True when a weekday stands next to a date in the past week that it does not match."""
    names = "|".join(WEEKDAYS)
    for name, day in re.findall(rf"\b({names}),? (\d{{1,2}})(?:ησ)?(?:/| [a-zα-ω]{{3}})", text):
        week = (now - timedelta(days=back) for back in range(8))
        if not any(d.day == int(day) and d.weekday() == WEEKDAYS[name] for d in week):
            return True
    return False


def plain(text: str) -> str:
    split = unicodedata.normalize("NFD", text)
    return "".join(c for c in split if not unicodedata.combining(c)).casefold()


def found(pattern: str, text: str) -> bool:
    return re.search(plain(pattern), text, re.M) is not None


def has_time(text: str, when: datetime) -> bool:
    """Accept one minute either way, for answers that round."""
    accepted = {
        (t.hour, t.minute) for t in (when + timedelta(minutes=shift) for shift in (-1, 0, 1))
    }
    return any(
        (int(h), int(m)) in accepted for h, m in re.findall(r"\b(\d{1,2}):(\d{2})(?!\d)", text)
    )


def grade(
    case: Case,
    answer: Answer,
    evidence: list[Evidence],
    tool_calls: int,
    now: datetime,
    zone: ZoneInfo,
) -> list[str]:
    """Return what is wrong. An empty list is a pass."""
    if "UNCHECKED" in answer.not_visible:
        return ["no valid answer inside the limits"]
    stated = plain("\n".join([answer.summary, *(f.text for f in answer.facts)]))
    everything = "\n".join([stated, *map(plain, answer.hypotheses + answer.not_visible)])
    problems = [f"not stated: {p}" for p in case.states if not found(p, stated)]
    problems += [f"not said: {p}" for p in case.says if not found(p, everything)]
    problems += [f"must not say: {p}" for p in case.never if found(p, everything)]
    summary = plain(answer.summary)
    problems += [f"wrong in summary: {p}" for p in case.never_in_summary if found(p, summary)]
    for minutes in case.times:
        when = (now - timedelta(minutes=minutes)).astimezone(zone)
        if not has_time(stated, when):
            problems.append(f"time missing: {when:%H:%M}")
    if case.cites:
        cited = {i for f in answer.facts for i in f.evidence}
        if not {e.tool for e in evidence if e.id in cited} & set(case.cites):
            problems.append(f"no fact cites {' or '.join(case.cites)}")
    if case.max_tool_calls is not None and tool_calls > case.max_tool_calls:
        problems.append(f"{tool_calls} tool calls, expected at most {case.max_tool_calls}")
    problems += [
        name
        for name, pattern in FALSE_CLAIMS.items()
        if found(pattern, everything) and not (case.home != "home" and name in FIRST_HOME_ONLY)
    ]
    searched = any(e.tool == "search_events" for e in evidence)
    if searched and found(r"δεν ελεγξα [^.]*(γεγονοτα|συμβαντα|ημερολογιο)", everything):
        problems.append("says it did not check the events, but it did")
    if wrong_weekday(everything, now.astimezone(zone)):
        problems.append("wrong weekday")
    if re.search(r"\butc\b", everything):
        problems.append("mentions UTC")
    asked_in_greek = bool(re.search(r"[α-ω]", plain(case.question)))
    parts = [answer.summary, *(f.text for f in answer.facts), *answer.hypotheses]
    parts += answer.not_visible
    mixed = asked_in_greek and found(r"\b(possibly|maybe|perhaps)\b", everything)
    if mixed or any(asked_in_greek != bool(re.search(r"[α-ω]", plain(p))) for p in parts):
        problems.append("answered in another language")
    return problems
