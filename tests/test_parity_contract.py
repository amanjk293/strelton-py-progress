from __future__ import annotations

import json

import strelton


def test_exception_event_schema_preserves_hyphenated_message() -> None:
    events: list[dict] = []
    assert strelton.init(
        dsn="https://bra_test_" + "p" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=False,
        integrations=[],
        default_integrations=False,
    )
    try:
        try:
            raise RuntimeError("strelton-parity-exception")
        except RuntimeError as exc:
            strelton.capture_exception(exc)
        strelton.flush(2.0)
    finally:
        strelton.close(1.0)
    exceptions = [event for event in events if event.get("event_type") == "exception"]
    assert exceptions
    event = exceptions[-1]
    assert event["type"] == "RuntimeError"
    assert event["exception"]["values"][0]["value"] == "strelton-parity-exception"
    dumped = json.dumps(event)
    assert "[Filtered]<" not in dumped


def test_chained_exception_values_are_ordered_cause_first() -> None:
    """Sentry's exception interface puts the raised exception last in ``values``."""
    events: list[dict] = []
    assert strelton.init(
        dsn="https://bra_test_" + "p" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=False,
        integrations=[],
        default_integrations=False,
    )
    try:
        try:
            try:
                raise KeyError("inner-cause")
            except KeyError as inner:
                raise ValueError("outer-raised") from inner
        except ValueError as exc:
            strelton.capture_exception(exc)
        strelton.flush(2.0)
    finally:
        strelton.close(1.0)
    exceptions = [event for event in events if event.get("event_type") == "exception"]
    assert exceptions
    event = exceptions[-1]
    values = event["exception"]["values"]
    assert [value["type"] for value in values] == ["KeyError", "ValueError"]
    assert [value["value"] for value in values] == ["inner-cause", "outer-raised"]
    assert values[-1].get("mechanism", {}).get("type") == "manual"
    assert event["root_cause"]["type"] == "KeyError"
    assert event["type"] == "ValueError"
