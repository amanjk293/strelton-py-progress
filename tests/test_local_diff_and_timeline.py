from __future__ import annotations

from strelton.ops.local_diff import LocalHistory, diff
from strelton.ops.timeline import EventTimeline


def test_local_diff_tracks_changes_between_calls():
    history = LocalHistory()
    assert history.record("f:1", {"x": 1}) == {}
    changes = history.record("f:1", {"x": 2, "y": 3})
    assert changes["x"]["change"] == "changed"
    assert changes["y"]["change"] == "added"
    assert diff({"x": 1}, {})["x"]["change"] == "removed"


def test_timeline_returns_state_at_timestamp():
    timeline = EventTimeline(limit=2)
    timeline.add({"name": "a"}, 1.0)
    timeline.add({"name": "b"}, 2.0)
    timeline.add({"name": "c"}, 3.0)
    assert [event["name"] for event in timeline.at(3.0)] == ["b", "c"]
    assert [event["name"] for event in timeline.between(1.0, 2.0)] == ["b"]
