"""The bridge has to land real OTel spans, not just build payloads.

These tests drive opentelemetry-sdk with an in-memory exporter, because every
defect found here (lost timestamps, INTERNAL kinds, a fresh trace id, and spans
that never reached the exporter at all) was invisible to payload-only tests.
"""

from __future__ import annotations

import pytest

pytest.importorskip("opentelemetry.sdk.trace")

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from strelton.integrations.otel_bridge import OTelBridge, to_otel_span
from strelton.observability.tracing import configure_tracing, start_span

TRACE_ID = "4a8ab30acb9234316bb459b71602670e"
SPAN_ID = "3d34d7bb14f39a61"


@pytest.fixture()
def tracer_and_exporter():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    yield provider.get_tracer("strelton-bridge"), exporter
    provider.shutdown()


def _span(**overrides):
    span = {
        "type": "span",
        "trace_id": TRACE_ID,
        "span_id": SPAN_ID,
        "parent_span_id": "",
        "name": "GET /orders",
        "op": "http.server",
        "start_time": 1000.0,
        "end_time": 1001.5,
        "duration_ms": 1500.0,
        "status": "error",
        "status_message": "boom",
        "attributes": {"http.method": "GET"},
        "links": [],
    }
    span.update(overrides)
    return span


def test_exported_span_keeps_the_recorded_timing(tracer_and_exporter):
    tracer, exporter = tracer_and_exporter
    assert OTelBridge(otel_tracer=tracer).export(_span()) is not None

    recorded = exporter.get_finished_spans()
    assert len(recorded) == 1
    assert recorded[0].start_time == 1_000_000_000_000
    assert recorded[0].end_time == 1_001_500_000_000


def test_exported_span_stays_inside_the_recorded_trace(tracer_and_exporter):
    tracer, exporter = tracer_and_exporter
    OTelBridge(otel_tracer=tracer).export(_span())

    recorded = exporter.get_finished_spans()[0]
    assert format(recorded.context.trace_id, "032x") == TRACE_ID
    assert format(recorded.parent.span_id, "016x") == SPAN_ID
    assert recorded.context.trace_flags.sampled


def test_exported_span_carries_kind_status_and_attributes(tracer_and_exporter):
    tracer, exporter = tracer_and_exporter
    OTelBridge(otel_tracer=tracer).export(_span())

    recorded = exporter.get_finished_spans()[0]
    assert recorded.kind.name == "SERVER"
    assert recorded.status.status_code.name == "ERROR"
    assert recorded.status.description == "boom"
    assert dict(recorded.attributes) == {"http.method": "GET"}


@pytest.mark.parametrize(
    "op, kind",
    [
        ("http.server", "SERVER"),
        ("websocket.server", "SERVER"),
        ("rpc.server", "SERVER"),
        ("http.client", "CLIENT"),
        ("db", "CLIENT"),
        ("db.vector", "CLIENT"),
        ("scrapy", "CLIENT"),
        ("queue.publish", "PRODUCER"),
        ("queue.consume", "CONSUMER"),
        ("queue.process", "CONSUMER"),
        ("ai.agent", "INTERNAL"),
        ("data_app", "INTERNAL"),
        ("function", "INTERNAL"),
    ],
)
def test_span_kind_follows_the_operation(op, kind):
    assert to_otel_span(_span(op=op))["kind"] == f"SPAN_KIND_{kind}"


def test_failed_export_is_counted_not_raised(tracer_and_exporter):
    tracer, _ = tracer_and_exporter
    bridge = OTelBridge(otel_tracer=tracer)
    assert bridge.export({"trace_id": "short"}) is None
    assert bridge.stats() == {"exported": 0, "failed": 1}


def test_a_recorded_strelton_span_survives_the_bridge(tracer_and_exporter):
    tracer, exporter = tracer_and_exporter
    recorded: list[dict] = []
    configure_tracing(True, sink=recorded.append)
    try:
        with start_span("GET /orders", op="http.server"):
            pass
    finally:
        configure_tracing(False)

    source = recorded[0]
    assert OTelBridge(otel_tracer=tracer).export(source) is not None
    bridged = exporter.get_finished_spans()[0]
    assert bridged.name == "GET /orders"
    assert bridged.kind.name == "SERVER"
    assert format(bridged.context.trace_id, "032x") == source["trace_id"]
    assert bridged.end_time - bridged.start_time == pytest.approx(
        source["end_time"] * 1e9 - source["start_time"] * 1e9, abs=1
    )
