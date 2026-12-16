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
