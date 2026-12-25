import re
from pathlib import Path

import httpx
import pytest
import respx
from pydantic import ValidationError

from home_ops.mcp_server.config import Settings
from home_ops.mcp_server.sources import SourceError, live

HA = "http://ha.test"
ADGUARD = "http://adguard.test"


@pytest.fixture
async def source():
    settings = Settings(_env_file=None, mode="live", ha_url=HA, ha_token="t", adguard_url=ADGUARD)
    source = live.LiveSource(settings)
    yield source
    await source.close()


def test_live_mode_needs_a_token():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, mode="live", ha_url=HA)


def test_no_http_verb_other_than_get():
    code = Path(live.__file__).read_text(encoding="utf-8")
    assert not re.search(r"\.(post|put|patch|delete|request|send|stream)\(", code)


@respx.mock
async def test_reads_home_assistant(source):
    at = "2026-01-01T10:00:00+00:00"
    respx.get(f"{HA}/api/states").respond(
        json=[{"entity_id": "light.a", "state": "on", "last_changed": at, "attributes": {}}]
    )
    respx.get(url__startswith=f"{HA}/api/history/period/").respond(
        json=[[{"entity_id": "light.a", "state": "on", "last_changed": at}]]
    )
    respx.get(url__startswith=f"{HA}/api/logbook/").respond(
        json=[
            {"when": at, "name": "A", "entity_id": "light.a", "state": "on"},
            {"when": at, "name": "No entity", "message": "dropped"},
        ]
    )
    assert (await source.states())[0].entity_id == "light.a"
    assert (await source.history("light.a", 1))[0].state == "on"
    assert [e.message for e in await source.events(1)] == ["changed to on"]
    assert respx.calls[0].request.headers["authorization"] == "Bearer t"


@respx.mock
async def test_dns_stats_leave_out_domains(source):
    respx.get(f"{ADGUARD}/control/stats").respond(
        json={
            "num_dns_queries": 10,
            "num_blocked_filtering": 2,
            "avg_processing_time": 0.0142,
            "top_queried_domains": [{"private.example": 9}],
            "top_upstreams_avg_time": [{"9.9.9.9:53": 0.02}],
        }
    )
    stats = await source.dns_stats()
    assert (stats.average_ms, stats.upstream_average_ms) == (14.2, [20.0])
    assert "private" not in stats.model_dump_json()


@respx.mock
async def test_errors_do_not_leak_addresses(source):
    respx.get(f"{HA}/api/states").mock(side_effect=httpx.ConnectError(f"failed: {HA}"))
    with pytest.raises(SourceError) as err:
        await source.states()
    assert "ha.test" not in str(err.value)
