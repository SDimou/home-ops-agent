"""Demo data for an invented home. Times are stored as "minutes ago", so it never gets old."""

import json
from datetime import UTC, datetime, timedelta
from importlib.resources import files

from ..models import DnsStats, EntityState, Event, StateChange


class FakeSource:
    def __init__(self, now: datetime | None = None, home: str = "home") -> None:
        self._now = now or datetime.now(UTC)
        path = files("home_ops.mcp_server") / "fake" / f"{home}.json"
        self._data = json.loads(path.read_text(encoding="utf-8"))

    def _at(self, minutes_ago: int) -> datetime:
        return self._now - timedelta(minutes=minutes_ago)

    async def states(self) -> list[EntityState]:
        return [
            EntityState(
                entity_id=e["entity_id"],
                state=e["state"],
                last_changed=self._at(e["minutes_ago"]),
                attributes=e.get("attributes", {}),
            )
            for e in self._data["states"]
        ]

    async def history(self, entity_id: str, hours: int) -> list[StateChange]:
        rows = self._data["history"].get(entity_id, [])
        return [StateChange(at=self._at(m), state=s) for m, s in rows if m <= hours * 60]

    async def events(self, hours: int) -> list[Event]:
        return [
            Event(
                at=self._at(e["minutes_ago"]), **{k: e[k] for k in ("entity_id", "name", "message")}
            )
            for e in self._data["events"]
            if e["minutes_ago"] <= hours * 60
        ]

    async def dns_stats(self) -> DnsStats:
        return DnsStats(**self._data["dns_stats"])

    async def close(self) -> None:
        return None
