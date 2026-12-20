from __future__ import annotations

import asyncio
import threading
from typing import Any

import strelton
from strelton.observability import tracing


def _init(events: list[dict[str, Any]], *, sample_rate: float = 1.0) -> None:
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=sample_rate,
        default_integrations=False,
    )


def test_w3c_headers_round_trip_to_child_transaction() -> None:
    events: list[dict[str, Any]] = []
    _init(events)
    try:
        with strelton.start_transaction("GET /checkout", op="http.server") as root:
            headers = tracing.propagation_headers(root)
            context = tracing.continue_trace(headers)
            assert context is not None
            assert context.trace_id == root.trace_id
            assert context.parent_span_id == root.span_id
            with strelton.start_transaction(
                "downstream",
                op="http.client",
                trace_context=context,
            ) as child:
                assert child.trace_id == root.trace_id
                assert child.parent_span_id == root.span_id
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(5.0)

    by_name = {event["name"]: event for event in events if event.get("event_type") == "span"}
    assert by_name["downstream"]["trace_id"] == by_name["GET /checkout"]["trace_id"]
    assert by_name["downstream"]["parent_span_id"] == by_name["GET /checkout"]["span_id"]


def test_trace_context_propagates_across_async_tasks() -> None:
    events: list[dict[str, Any]] = []
    _init(events)

    async def workload() -> None:
        with strelton.start_transaction("async-root", op="test") as root:

            async def child_task(index: int) -> None:
                with strelton.start_span(f"async-child-{index}", op="test") as child:
                    assert child.trace_id == root.trace_id
                    await asyncio.sleep(0)

            await asyncio.gather(*(child_task(index) for index in range(3)))

    try:
        asyncio.run(workload())
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(5.0)

    spans = [event for event in events if event.get("event_type") == "span"]
    root = next(event for event in spans if event["name"] == "async-root")
    children = [event for event in spans if event["name"].startswith("async-child-")]
    assert len(children) == 3
    for child in children:
        assert child["trace_id"] == root["trace_id"]
        assert child["parent_span_id"] == root["span_id"]


def test_captured_context_can_be_used_from_another_thread() -> None:
    events: list[dict[str, Any]] = []
    _init(events)

    with strelton.start_transaction("thread-root", op="test") as root:
        captured = strelton.capture_trace_context()
        assert captured is not None
        assert captured.trace_id == root.trace_id
        assert captured.parent_span_id == root.span_id
        result: list[tuple[str, str]] = []

        def worker() -> None:
            with strelton.start_transaction(
                "thread-child",
                op="test",
                trace_context=captured,
            ) as child:
                result.append((child.trace_id, child.parent_span_id))

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join(timeout=5.0)
        assert not thread.is_alive()

    assert strelton.flush(5.0) is True
    strelton.close(5.0)

    assert result == [(root.trace_id, root.span_id)]
    child = next(
        event
        for event in events
        if event.get("event_type") == "span" and event["name"] == "thread-child"
    )
    assert child["trace_id"] == root.trace_id
    assert child["parent_span_id"] == root.span_id


class _TraceFlags(int):
    @property
    def sampled(self) -> bool:
        return bool(int(self) & 1)


class _OtelSpanContext:
    def __init__(self, trace_id: int, span_id: int, sampled: bool = True) -> None:
        self.trace_id = trace_id
        self.span_id = span_id
        self.trace_flags = _TraceFlags(1 if sampled else 0)
        self.trace_state = "vendor=value"
        self.is_valid = True


def test_opentelemetry_span_context_conversion() -> None:
    trace_id = 0x4BF92F3577B34DA6A3CE929D0E0E4736
    span_id = 0x00F067AA0BA902B7
    context = strelton.trace_context_from_otel(_OtelSpanContext(trace_id, span_id))
    assert context is not None
    assert context.trace_id == "4bf92f3577b34da6a3ce929d0e0e4736"
    assert context.parent_span_id == "00f067aa0ba902b7"
    assert context.sampled is True
    assert context.tracestate == "vendor=value"

    unsampled = strelton.trace_context_from_otel(_OtelSpanContext(trace_id, span_id, sampled=False))
    assert unsampled is not None
    assert unsampled.sampled is False


def test_invalid_incoming_traceparent_is_ignored() -> None:
    assert tracing.continue_trace({"traceparent": "00-invalid-invalid-01"}) is None
    assert (
        tracing.continue_trace({"traceparent": "ff-" + "1" * 32 + "-" + "2" * 16 + "-01"}) is None
    )
    assert (
        tracing.continue_trace({"traceparent": "00-" + "0" * 32 + "-" + "2" * 16 + "-01"}) is None
    )


def test_zero_sample_rate_drops_spans() -> None:
    events: list[dict[str, Any]] = []
    _init(events, sample_rate=0.0)
    try:
        with strelton.start_transaction("unsampled", op="test") as span:
            assert span.sampled is False
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(5.0)
    assert events == []
