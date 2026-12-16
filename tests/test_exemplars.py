from __future__ import annotations

import strelton
from strelton.observability import tracing


def test_metric_exemplar_links_to_active_trace_and_span():
    events: list[dict] = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
    )
    try:
        with strelton.start_span(name="db.query", op="db") as span:
            strelton.metrics.distribution("db.queries", 0.5)
            trace_id, span_id = span.trace_id, span.span_id
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    metric = next(event for event in events if event.get("event_type") == "metric")
    exemplars = metric["value"]["exemplars"]
    assert exemplars
    assert exemplars[0]["trace_id"] == trace_id
    assert exemplars[0]["span_id"] == span_id


def test_distribution_exemplar_has_no_span_outside_trace():
    events: list[dict] = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
    )
    try:
        assert tracing.current_span() is None
        strelton.metrics.distribution("latency", 0.25)
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    metric = next(event for event in events if event.get("event_type") == "metric")
    exemplar = metric["value"]["exemplars"][0]
    assert "trace_id" not in exemplar or not exemplar["trace_id"]
