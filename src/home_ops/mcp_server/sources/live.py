"""Home Assistant and AdGuard Home over HTTP, using GET requests only.

A Home Assistant token can also control devices, so read-only is guaranteed by this
file: `_get` is the only way out, and a test fails if another HTTP verb appears.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from ..config import Settings
from ..models import DnsStats, EntityState, Event, StateChange
from . import SourceError


class LiveSource:
    def __init__(self, settings: Settings) -> None:
        self._ha = httpx.AsyncClient(
            base_url=settings.ha_url,
            headers={"Authorization": f"Bearer {settings.ha_token.get_secret_value()}"},
            timeout=15,
        )
        self._adguard = (
            httpx.AsyncClient(
                base_url=settings.adguard_url,
                auth=(settings.adguard_user, settings.adguard_password.get_secret_value()),
                timeout=15,
            )
            if settings.adguard_url
            else None
        )

    async def _get(
        self, client: httpx.AsyncClient, name: str, path: str, params: dict[str, str] | None = None
    ) -> Any:
        try:
            response = await client.get(path, params=params)
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as err:
            raise SourceError(f"{name} answered with HTTP {err.response.status_code}") from err
        except (httpx.HTTPError, ValueError) as err:
            # The original error can hold addresses, so only its type is passed on.
            raise SourceError(f"{name} could not be read ({type(err).__name__})") from err

    @staticmethod
    def _window(hours: int) -> tuple[str, str]:
        end = datetime.now(UTC)
        return (end - timedelta(hours=hours)).isoformat(), end.isoformat()

    async def states(self) -> list[EntityState]:
        rows = await self._get(self._ha, "Home Assistant", "/api/states")
        return [EntityState.model_validate(row) for row in rows]

    async def history(self, entity_id: str, hours: int) -> list[StateChange]:
        start, end = self._window(hours)
        rows = await self._get(
            self._ha,
            "Home Assistant",
            f"/api/history/period/{start}",
            {
                "filter_entity_id": entity_id,
                "end_time": end,
                "minimal_response": "",
                "no_attributes": "",
            },
        )
        return [
            StateChange(at=row["last_changed"], state=row["state"])
            for row in (rows[0] if rows else [])
        ]

    async def events(self, hours: int) -> list[Event]:
        start, end = self._window(hours)
        rows = await self._get(
            self._ha, "Home Assistant", f"/api/logbook/{start}", {"end_time": end}
        )
        return [
            Event(
                at=row["when"],
                entity_id=row["entity_id"],
                name=row.get("name") or row["entity_id"],
                message=row.get("message") or f"changed to {row.get('state', 'unknown')}",
            )
            for row in rows
            if row.get("entity_id")  # without an entity the policy has nothing to check
        ]

    async def dns_stats(self) -> DnsStats:
        if self._adguard is None:
            raise SourceError("AdGuard Home is not configured")
        raw = await self._get(self._adguard, "AdGuard Home", "/control/stats")
        upstreams = raw.get("top_upstreams_avg_time") or []
        return DnsStats(
            queries=raw["num_dns_queries"],
            blocked=raw["num_blocked_filtering"],
            average_ms=round(raw["avg_processing_time"] * 1000, 1),
            upstream_average_ms=[round(v * 1000, 1) for item in upstreams for v in item.values()],
        )

    async def close(self) -> None:
        await self._ha.aclose()
        if self._adguard is not None:
            await self._adguard.aclose()
