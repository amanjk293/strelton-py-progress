from __future__ import annotations

from strelton.core.dedupe import event_fingerprint, grouping_inputs


def _event(message: str, exc_type: str = "RuntimeError") -> dict:
    return {
        "type": "exception",
        "message": message,
        "exception": {"values": [{"type": exc_type}]},
        "frames": [
            {
                "module": "checkout",
                "function": "pay",
                "in_app": True,
            }
        ],
    }


def test_default_fingerprint_masks_numbers_ids_and_uuids() -> None:
    first = event_fingerprint(_event("failed order 12345 for user 9f8e7d6c5b4a"))
    second = event_fingerprint(_event("failed order 98765 for user 1a2b3c4d5e6f"))
    third = event_fingerprint(
        _event("failed order 12345 for user 11111111-1111-1111-1111-111111111111")
    )
    assert first == second == third


def test_default_fingerprint_keeps_exception_type_and_frames_distinct() -> None:
    base = event_fingerprint(_event("failed order 1"))
    assert base != event_fingerprint(_event("failed order 1", "ValueError"))
    other = _event("failed order 1")
    other["frames"][0]["function"] = "refund"
    assert base != event_fingerprint(other)


def test_explicit_fingerprint_list_is_stable() -> None:
    event = _event("anything")
    event["fingerprint"] = ["checkout", "payment"]
    assert event_fingerprint(event) == event_fingerprint(event)


def test_grouping_inputs_uses_normalized_message() -> None:
    inputs = grouping_inputs(_event("failed order 12345"))
    assert "12345" not in inputs["message"]
    assert "<num>" in inputs["message"]


def test_disabled_dedupe_skips_fingerprint_computation(monkeypatch) -> None:
    import strelton
    import strelton._facade as facade

    calls: list[dict] = []
    monkeypatch.setattr(facade, "event_fingerprint", lambda event: calls.append(event) or "x")
    events: list[dict] = []
    assert strelton.init(
        dsn="https://bra_test_" + "c" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        dedupe_window=0,
    )
    try:
        assert strelton.capture_exception(ValueError("dedupe disabled"))
    finally:
        strelton.close(0.1)
    assert events
    assert calls == []
