from __future__ import annotations

from typing import Any

import pytest

import strelton

DSN = "http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


@pytest.fixture(autouse=True)
def _clean() -> None:
    strelton.close(0.2)
    yield
    strelton.close(0.2)


def _init(**options: Any) -> list[dict[str, Any]]:
    seen: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=seen.append,
        integrations=[],
        default_integrations=False,
        **options,
    )
    return seen


def _capture_value_error() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        strelton.capture_exception()


def test_the_exception_event_carries_the_active_replay_id() -> None:
    seen = _init(replays_session_sample_rate=1.0)
    replay_id = strelton.start_replay()
    _capture_value_error()
    strelton.stop_replay()
    exception = next(event for event in seen if event.get("event_type") == "exception")
    assert replay_id
    assert exception["replay_id"] == replay_id


def test_no_replay_id_without_a_replay() -> None:
    seen = _init()
    _capture_value_error()
    exception = next(event for event in seen if event.get("event_type") == "exception")
    assert "replay_id" not in exception


def test_on_error_sampling_starts_a_replay_that_the_event_points_at() -> None:
    seen = _init(replays_on_error_sample_rate=1.0)
    _capture_value_error()
    exception = next(event for event in seen if event.get("event_type") == "exception")
    stats = strelton.stats()["replay"]
    assert exception["replay_id"]
    assert stats["replay_id"] == exception["replay_id"]
    assert stats["active"] is True


def test_the_replay_segment_and_the_exception_point_at_each_other() -> None:
    seen = _init(replays_session_sample_rate=1.0)
    strelton.start_replay()
    _capture_value_error()
    strelton.stop_replay()
    exception = next(event for event in seen if event.get("event_type") == "exception")
    segments = [event for event in seen if event.get("event_type") == "replay_event"]
    links = [
        entry["event_id"]
        for segment in segments
        for entry in segment["events"]
        if entry.get("type") == "error"
    ]
    assert links == [exception["event_id"]]
    assert {segment["replay_id"] for segment in segments} == {exception["replay_id"]}


def test_stats_reports_the_replay_counters_including_drops() -> None:
    _init(replays_session_sample_rate=1.0, replay_segment_size=10, replay_max_events=2)
    strelton.start_replay()
    for index in range(6):
        assert strelton.capture_replay_event({"type": "click", "selector": f"#b{index}"})
    stats = strelton.stats()["replay"]
    assert stats["events"] == 2
    assert stats["dropped"] == 5
    assert stats["buffered"] == 2


def test_replay_stats_exist_and_are_idle_when_replay_is_off() -> None:
    _init()
    replay = strelton.stats()["replay"]
    assert replay["active"] is False
    assert replay["sample_rate"] == 0.0
    assert replay["events"] == 0
    strelton.close(0.2)
    assert strelton.stats()["replay"]["active"] is False
