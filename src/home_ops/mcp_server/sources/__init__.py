from typing import Protocol

from ..models import DnsStats, EntityState, Event, StateChange


class SourceError(Exception):
    """A failure whose message is safe to show to the model."""


class Source(Protocol):
    """Where data comes from. Read methods only: there is nothing here to write with."""

    async def states(self) -> list[EntityState]: ...

    async def history(self, entity_id: str, hours: int) -> list[StateChange]: ...

    async def events(self, hours: int) -> list[Event]: ...

    async def dns_stats(self) -> DnsStats: ...

    async def close(self) -> None: ...
