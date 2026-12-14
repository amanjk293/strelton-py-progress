import sys
from pathlib import Path

from strelton.observability.transport import Transport, TransportConfig

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from ingest.simulator import IngestServer


def test_transport_sends_event_id_header_for_retry_safe_delivery():
    server = IngestServer().start()
    try:
        transport = Transport(
            TransportConfig(endpoint=server.base_url, mode="inline", max_retries=0)
        )
        try:
            assert transport.send({"event_id": "abc123", "message": "hello"})
        finally:
            transport.close()
        requests = server.requests()
        assert len(requests) == 1
        assert requests[0]["headers"]["X-Strelton-Event-Id"] == "abc123"
    finally:
        server.stop()
