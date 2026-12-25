from datetime import datetime
from typing import Any

from pydantic import BaseModel


class EntityState(BaseModel):
    entity_id: str
    state: str
    last_changed: datetime
    attributes: dict[str, Any] = {}


class StateChange(BaseModel):
    at: datetime
    state: str
    lasted_minutes: float | None = None  # until the next change; None while it still lasts


class Event(BaseModel):
    at: datetime
    entity_id: str
    name: str
    message: str


class DnsStats(BaseModel):
    """Totals only. Domains and clients are browsing history, so they are never read."""

    queries: int
    blocked: int
    average_ms: float
    upstream_average_ms: list[float]


class EntityList(BaseModel):
    entities: list[EntityState]
    truncated: bool


class History(BaseModel):
    entity_id: str
    hours: int
    changes: list[StateChange]
    truncated: bool


class EventList(BaseModel):
    events: list[Event]
    truncated: bool
