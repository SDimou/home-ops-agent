"""What may leave the house. Enforced here, in code, never in a prompt.

Everything a tool returns can reach a cloud model, so domains and attributes are
allow-listed: anything new or unknown stays hidden until someone adds it.
"""

import re
from fnmatch import fnmatchcase
from typing import Any

READABLE_DOMAINS = frozenset(
    {"automation", "binary_sensor", "climate", "cover", "light", "script", "sensor", "switch"}
)
# Left out on purpose: lock, alarm_control_panel, camera, person, device_tracker, calendar, notify.

READABLE_ATTRIBUTES = frozenset(
    {
        "brightness",
        "current_position",
        "current_temperature",
        "device_class",
        "friendly_name",
        "hvac_action",
        "last_triggered",
        "temperature",
        "unit_of_measurement",
    }
)

MAX_TEXT = 300

_REDACTIONS = [
    (re.compile(r"\beyJ[\w-]+\.[\w-]+\.[\w-]+"), "[token]"),
    (re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b"), "[email]"),
    (re.compile(r"\b(?:[0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.I), "[mac]"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "[ip]"),
    (re.compile(r"(?i)\b(password|passwd|token|secret|api_key)(\s*[=:]\s*)\S+"), r"\1\2[secret]"),
]


def redact(text: str) -> str:
    for pattern, replacement in _REDACTIONS:
        text = pattern.sub(replacement, text)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "…"


def clean(value: Any) -> Any:
    return redact(value) if isinstance(value, str) else value


class Policy:
    def __init__(self, deny_patterns: list[str] | None = None) -> None:
        self._deny = [p.lower() for p in deny_patterns or []]

    def can_read(self, entity_id: str) -> bool:
        entity_id = entity_id.lower()
        domain, dot, name = entity_id.partition(".")
        if not dot or not re.fullmatch(r"[a-z0-9_]+", name) or domain not in READABLE_DOMAINS:
            return False
        return not any(fnmatchcase(entity_id, p) for p in self._deny)

    def attributes(self, raw: dict[str, Any]) -> dict[str, Any]:
        return {k: clean(v) for k, v in raw.items() if k in READABLE_ATTRIBUTES}
