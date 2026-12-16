import re

from strelton._facade import _enrich


def test_enrich_creates_unique_32_character_event_ids():
    ids = {_enrich({"type": "message"})["event_id"] for _ in range(1000)}
    assert len(ids) == 1000
    assert all(re.fullmatch(r"[0-9a-f]{32}", value) for value in ids)


def test_enrich_keeps_a_caller_supplied_event_id():
    assert _enrich({"type": "message", "event_id": "abc123"})["event_id"] == "abc123"
