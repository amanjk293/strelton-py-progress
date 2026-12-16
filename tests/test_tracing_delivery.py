from __future__ import annotations

import time

import strelton
from tests.test_transport_reliability import _EnvelopeServer


def test_transaction_and_span_payloads_deliver_with_relationships() -> None:
    with _EnvelopeServer() as server:
        port = server.httpd.server_address[1]
        dsn = f"http://bra_test_{'t' * 24}@127.0.0.1:{port}/1"
        assert strelton.init(
            dsn=dsn,
            tracing=True,
            traces_sample_rate=1.0,
            mode="thread",
            wire_format="envelope",
        )
        try:
            with strelton.start_transaction("GET /checkout", op="http.server") as root:
                with strelton.start_span("db.query", op="db") as child:
                    child.set_attribute("db.system", "sqlite")
                    child.set_attribute("db.rows", 3)
                with strelton.start_span("cache.get", op="cache"):
                    pass
            assert strelton.flush(10.0) is True
            stats = strelton.stats()
        finally:
            strelton.close(5.0)

        spans = [
            item
            for request in server.requests
            for item in request["items"]
            if item.get("event_type") == "span"
        ]
        assert len(spans) == 3, spans
        by_name = {item["name"]: item for item in spans}
        assert set(by_name) == {"GET /checkout", "db.query", "cache.get"}
        root_event = by_name["GET /checkout"]
        assert root_event["parent_span_id"] == ""
        assert root_event["trace_id"] == root.trace_id
        assert root_event["span_id"] == root.span_id
        for name in ("db.query", "cache.get"):
            item = by_name[name]
            assert item["trace_id"] == root.trace_id
            assert item["parent_span_id"] == root.span_id
            assert item["span_id"] != root.span_id
            assert item["start_time"] >= root_event["start_time"]
            assert item["end_time"] >= item["start_time"]
            assert item["duration_ms"] >= 0
        assert by_name["db.query"]["attributes"] == {
            "db.system": "sqlite",
            "db.rows": 3,
        }
        assert stats["sent"] == 3
        assert stats["dropped"] == 0


def test_flush_reports_pending_spans_and_waits_for_completion() -> None:
    events: list[dict[str, object]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
    )
    span = strelton.start_transaction("open transaction", op="test")
    try:
        started = time.monotonic()
        report = strelton.flush_report(0.05)
        elapsed = time.monotonic() - started
        assert report["flushed"] is False
        assert report["spans_pending"] == 1
        assert report["timed_out"] is True
        assert elapsed < 1.0
        assert events == []

        span.finish()
        assert strelton.flush(5.0) is True
        assert len(events) == 1
        assert events[0]["name"] == "open transaction"
        assert events[0]["event_type"] == "span"
    finally:
        span.finish()
        strelton.close(5.0)


def test_close_waits_for_open_span_before_disabling_sink() -> None:
    import threading

    events: list[dict[str, object]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
    )
    span = strelton.start_transaction("close transaction", op="test")
    results: list[dict[str, object]] = []

    def close() -> None:
        results.append(strelton.close(5.0))

    thread = threading.Thread(target=close)
    thread.start()
    time.sleep(0.05)
    span.finish()
    thread.join(timeout=5.0)
    assert results and results[0]["spans_pending"] == 0
    assert len(events) == 1
    assert events[0]["name"] == "close transaction"
