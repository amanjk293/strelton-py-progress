from __future__ import annotations

import strelton


def _init(handler):
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=handler,
        tracing=True,
        traces_sample_rate=1.0,
    )


def test_log_inside_span_carries_trace_and_span_ids():
    events: list[dict] = []
    _init(events.append)
    try:
        with strelton.start_span(name="checkout", op="function") as span:
            strelton.capture_log("charging card", level="info")
            trace_id, span_id = span.trace_id, span.span_id
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    log = next(event for event in events if event.get("event_type") == "log")
    assert log["trace_id"] == trace_id
    assert log["span_id"] == span_id


def test_log_outside_span_has_no_trace_ids():
    events: list[dict] = []
    _init(events.append)
    try:
        strelton.capture_log("startup", level="info")
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    log = next(event for event in events if event.get("event_type") == "log")
    assert "trace_id" not in log
    assert "span_id" not in log


def test_exception_inside_span_carries_trace_and_span_ids():
    events: list[dict] = []
    _init(events.append)
    try:
        with strelton.start_span(name="checkout", op="function") as span:
            try:
                raise ValueError("boom")
            except ValueError as exc:
                strelton.capture_exception(exc)
            trace_id, span_id = span.trace_id, span.span_id
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    exception = next(event for event in events if event.get("event_type") == "exception")
    assert exception["trace_id"] == trace_id
    assert exception["span_id"] == span_id


def test_message_inside_span_carries_trace_and_span_ids():
    events: list[dict] = []
    _init(events.append)
    try:
        with strelton.start_span(name="checkout", op="function") as span:
            strelton.capture_message("charged", level="info")
            trace_id, span_id = span.trace_id, span.span_id
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    message = next(event for event in events if event.get("event_type") == "message")
    assert message["trace_id"] == trace_id
    assert message["span_id"] == span_id


def test_exception_outside_span_has_no_trace_ids():
    events: list[dict] = []
    _init(events.append)
    try:
        strelton.capture_exception(ValueError("outside"))
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    exception = next(event for event in events if event.get("event_type") == "exception")
    assert "trace_id" not in exception
    assert "span_id" not in exception
