from __future__ import annotations

import json
from typing import Any

import strelton
from strelton.observability.session_replay import ReplayRecorder

DSN = "https://bra_pub_example@localhost/1"


def test_replay_recorder_masks_sensitive_values_and_segments() -> None:
    segments: list[dict[str, Any]] = []
    recorder = ReplayRecorder(
        segments.append,
        segment_size=2,
        max_events=10,
        mask_all_text=True,
        mask_all_inputs=True,
    )
    replay_id = recorder.start("replay-1", user={"id": "user-1"}, tags={"plan": "pro"})
    assert replay_id == "replay-1"
    assert recorder.record({"type": "dom", "text": "secret text", "password": "hunter2"})
    assert recorder.record({"type": "input", "value": "hello"})
    assert recorder.stop()
    payload = json.dumps(segments)
    assert "secret text" not in payload
    assert "hunter2" not in payload
    assert "hello" not in payload
    assert "replay_start" in payload
    assert "replay_end" in payload
    assert len(segments) >= 1
    assert recorder.stats()["segments"] == len(segments)


def test_facade_replay_lifecycle_emits_masked_segments() -> None:
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        replays_session_sample_rate=1.0,
        replay_segment_size=2,
        replay_mask_all_text=False,
        replay_mask_all_inputs=True,
    )
    try:
        replay_id = strelton.get_replay_id()
        assert replay_id
        assert strelton.capture_replay_event(
            {"type": "dom", "text": "visible text", "password": "hunter2"}
        )
        assert strelton.capture_replay_event({"type": "dom", "text": "second"})
        assert strelton.stop_replay(status="completed")
        assert strelton.get_replay_id() is None
    finally:
        strelton.close(0.1)
    replay_events = [
        event for event in events if event.get("event_type") == "replay_event"
    ]
    assert replay_events
    assert all(event["replay_id"] == replay_id for event in replay_events)
    payload = json.dumps(replay_events)
    assert "hunter2" not in payload
    assert "visible text" not in payload
    assert "replay_end" in payload


def test_error_capture_starts_replay_and_links_the_event() -> None:
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=events.append,
        replays_session_sample_rate=0.0,
        replays_on_error_sample_rate=1.0,
        replay_segment_size=2,
        replay_mask_all_text=False,
    )
    try:
        assert strelton.get_replay_id() is None
        strelton.capture_exception(ValueError("boom"))
        replay_id = strelton.get_replay_id()
        assert replay_id
        assert strelton.stop_replay()
    finally:
        strelton.close(0.1)
    replay_events = [
        event for event in events if event.get("event_type") == "replay_event"
    ]
    assert replay_events
    payload = json.dumps(replay_events)
    assert replay_id in payload
    assert any(
        item.get("type") == "error"
        for event in replay_events
        for item in event.get("events", [])
    ), payload
