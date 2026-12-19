from __future__ import annotations

from typing import Any

import strelton

DSN = "https://bra_test_" + "b" * 24 + "@localhost/1"


def test_capture_feedback_is_delivered_and_redacted() -> None:
    events: list[dict[str, Any]] = []
    assert strelton.init(dsn=DSN, dry_run=True, handler=events.append, strict=True)
    try:
        event_id = strelton.capture_feedback(
            "checkout failed password=hunter2",
            email="user@example.com",
            name="Ada",
        )
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    assert event_id
    assert events[0]["event_type"] == "feedback"
    assert events[0]["feedback"]["contact_email"] in {"user@example.com", "[Filtered]"}
    assert "hunter2" not in str(events[0])


def test_capture_replay_uses_replay_envelope_item() -> None:
    events: list[dict[str, Any]] = []
    assert strelton.init(dsn=DSN, dry_run=True, handler=events.append, strict=True)
    try:
        event_id = strelton.capture_replay(
            {"type": 2, "data": {"href": "https://example.test"}},
            replay_id="replay-1",
            segment_id=3,
        )
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    assert event_id
    assert events[0]["event_type"] == "replay_event"
    assert events[0]["replay_id"] == "replay-1"
    assert events[0]["segment_id"] == 3
    assert events[0]["data"]["href"] == "https://example.test"


def test_capture_helpers_are_noops_before_init() -> None:
    assert strelton.capture_feedback("noop") is None
    assert strelton.capture_replay({"type": 1}) is None


def test_feedback_and_replay_envelope_item_types() -> None:
    from strelton.observability.transport import _envelope_item_type

    assert _envelope_item_type({"event_type": "feedback"}) == "feedback"
    assert _envelope_item_type({"event_type": "replay_event"}) == "replay_event"
