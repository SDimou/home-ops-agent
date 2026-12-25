import pytest
from mcp.client import Client

from home_ops.mcp_server.policy import Policy
from home_ops.mcp_server.server import build_server
from home_ops.mcp_server.sources.fake import FakeSource


async def call(tool, **arguments):
    async with Client(build_server(FakeSource(), Policy())) as client:
        return await client.call_tool(tool, arguments)


async def test_only_read_tools_exist():
    async with Client(build_server(FakeSource(), Policy())) as client:
        tools = (await client.list_tools()).tools
    assert {t.name for t in tools} == {
        "list_entities",
        "get_state",
        "get_history",
        "search_events",
        "dns_stats",
    }
    assert all(t.annotations.read_only_hint for t in tools)


async def test_why_did_the_internet_drop():
    history = (await call("get_history", entity_id="binary_sensor.internet")).structured_content
    assert [(c["state"], c["lasted_minutes"]) for c in history["changes"]] == [
        ("off", 7.0),
        ("on", None),
    ]
    events = (await call("search_events", text="speedtest")).structured_content["events"]
    assert events[0]["message"] == "became unavailable: gateway [ip] did not answer"


async def test_lock_and_person_never_appear():
    entities = (await call("list_entities")).structured_content
    events = (await call("search_events")).structured_content
    ids = {e["entity_id"] for e in entities["entities"] + events["events"]}
    assert ids
    assert not any(i.startswith(("lock.", "person.")) for i in ids)


@pytest.mark.parametrize("tool", ["get_state", "get_history"])
async def test_hidden_and_missing_look_the_same(tool):
    hidden = await call(tool, entity_id="lock.front_door")
    missing = await call(tool, entity_id="light.nowhere")
    assert hidden.is_error and missing.is_error
    assert hidden.content[0].text == missing.content[0].text


async def test_limits():
    result = (await call("list_entities", limit=2)).structured_content
    assert len(result["entities"]) == 2 and result["truncated"]
    assert (await call("search_events", hours=9999)).is_error


@pytest.mark.parametrize("home", ["home", "holdout"])
async def test_demo_history_agrees_with_current_state(home):
    source, policy = FakeSource(home=home), Policy()
    for state in await source.states():
        if policy.can_read(state.entity_id):
            last = (await source.history(state.entity_id, 168))[-1]
            assert (last.at, last.state) == (state.last_changed, state.state), state.entity_id
