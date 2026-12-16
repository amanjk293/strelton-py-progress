from __future__ import annotations

import json

import strelton
from tests.test_transport_reliability import _EnvelopeServer


def test_real_pipeline_delivers_error_trace_log_and_metric():
    with _EnvelopeServer() as server:
        port = server.httpd.server_address[1]
        dsn = f"http://bra_test_{'f' * 24}@127.0.0.1:{port}/1"
        assert strelton.init(
            dsn=dsn,
            environment="delivery-proof",
            release="proof@1.0",
            tracing=True,
            traces_sample_rate=1.0,
            mode="thread",
        )
        try:
            assert strelton.capture_exception(RuntimeError("delivery proof"))
            assert strelton.capture_log("delivery proof log", level="info")
            assert strelton.metrics.count("delivery.proof", 1)
            with strelton.start_span(name="delivery-proof", op="function"):
                pass
            assert strelton.flush(10.0) is True
            stats = strelton.stats()
        finally:
            strelton.close(0.5)
        assert stats["delivered"] >= 4, stats
        assert server.requests, "no HTTP request reached the ingest server"
        payload = b"".join(request["body"] for request in server.requests)
        text = payload.decode("utf-8", "replace")
        assert "delivery proof" in text
        assert "delivery proof log" in text
        assert "delivery.proof" in text
        assert "proof@1.0" in text
        proof = {
            "requests": len(server.requests),
            "bytes": len(payload),
            "delivered": stats["delivered"],
            "drop_reasons": stats["drop_reasons"],
        }
        json.dumps(proof)


def test_real_pipeline_counts_and_identifies_every_event() -> None:
    with _EnvelopeServer() as server:
        port = server.httpd.server_address[1]
        dsn = f"http://bra_test_{'i' * 24}@127.0.0.1:{port}/1"
        assert strelton.init(
            dsn=dsn,
            environment="delivery-counts",
            release="counts@1.0",
            tracing=True,
            traces_sample_rate=1.0,
            mode="thread",
            wire_format="envelope",
        )
        expected: list[str] = []
        try:
            expected.append(strelton.capture_exception(RuntimeError("counted error")))
            expected.append(strelton.capture_message("counted message"))
            expected.append(strelton.capture_log("counted log", level="info"))
            expected.append(strelton.metrics.count("counted.counter", 7))
            expected.append(strelton.metrics.gauge("counted.gauge", 3.5))
            expected.append(strelton.metrics.timing("counted.timing", 12.5, unit="ms"))
            with strelton.start_transaction(
                "counted transaction", op="test"
            ), strelton.start_span("counted span", op="test"):
                pass
            expected.append(
                strelton.capture_event(
                    {
                        "event_id": "unknown-item-1",
                        "event_type": "future.telemetry",
                        "name": "unknown item",
                        "payload": {"kept": True},
                    }
                )
            )
            assert strelton.flush(10.0) is True
            stats = strelton.stats()
        finally:
            strelton.close(5.0)

        received = [
            item
            for request in server.requests
            for item in request["items"]
        ]
        received_ids = {str(item.get("event_id")) for item in received}
        expected_ids = {str(item) for item in expected if item}
        expected_total = len(expected_ids) + 2
        assert stats["generated"] == expected_total
        assert stats["sent"] == expected_total
        assert stats["dropped"] == 0
        assert stats["queued"] == 0
        assert stats["in_flight"] == 0
        assert stats["balanced"] is True
        assert stats["http_attempts"] >= 1
        assert stats["http_accepted"] == stats["http_attempts"]
        assert stats["http_bytes"] > 0
        assert len(received_ids) == expected_total
        assert expected_ids <= received_ids
        unknown = next(item for item in received if item.get("event_id") == "unknown-item-1")
        assert unknown["event_type"] == "future.telemetry"
        assert unknown["payload"] == {"kept": True}
        spans = [item for item in received if item.get("event_type") == "span"]
        assert len(spans) == 2
        root_event = next(item for item in spans if item["name"] == "counted transaction")
        child_event = next(item for item in spans if item["name"] == "counted span")
        assert root_event["trace_id"] == child_event["trace_id"]
        assert child_event["parent_span_id"] == root_event["span_id"]
        assert root_event["parent_span_id"] == ""
