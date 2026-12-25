import pytest

from home_ops.mcp_server.policy import MAX_TEXT, Policy, redact


@pytest.mark.parametrize(
    "entity_id",
    [
        "lock.front_door",
        "person.someone",
        "device_tracker.phone",
        "camera.balcony",
        "calendar.family",
        "alarm_control_panel.home",
        "brand_new_domain.thing",
        "sensor",
        "sensor.",
        "sensor.a,lock.front_door",
        "sensor.../../states",
    ],
)
def test_hidden(entity_id):
    assert not Policy().can_read(entity_id)


def test_deny_patterns_hide_allowed_domains():
    policy = Policy(["sensor.*_phone_*"])
    assert not policy.can_read("sensor.my_phone_location")
    assert policy.can_read("sensor.temperature")


def test_unknown_attributes_are_dropped():
    raw = {"friendly_name": "AC", "latitude": 1.0, "ip_address": "192.0.2.1"}
    assert Policy().attributes(raw) == {"friendly_name": "AC"}


def test_redaction():
    text = redact("a@b.gr from 192.0.2.4 (aa:bb:cc:dd:ee:ff) token=abc123")
    assert text == "[email] from [ip] ([mac]) token=[secret]"
    assert len(redact("x" * 1000)) == MAX_TEXT + 1
