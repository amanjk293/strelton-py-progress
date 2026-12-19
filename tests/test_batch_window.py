from __future__ import annotations

import time

from strelton.observability.transport import Transport, TransportConfig
from tests.test_transport_reliability import _EnvelopeServer


def test_batch_window_groups_rapid_events_into_one_request():
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=10,
                batch_window=0.2,
                adaptive_hysteresis=3,
            )
        )
        try:
            for index in range(3):
                assert transport.send({"event_id": f"evt-{index}"})
                time.sleep(0.01)
            transport.flush(3.0)
        finally:
            transport.close(0.1)
        assert len(server.requests) == 1
        assert len(server.requests[0]["items"]) == 3


def test_zero_batch_window_sends_immediately():
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(endpoint=server.endpoint, mode="thread", workers=1)
        )
        try:
            assert transport.send({"event_id": "evt"})
            transport.flush(2.0)
        finally:
            transport.close(0.1)
        assert len(server.requests) == 1
