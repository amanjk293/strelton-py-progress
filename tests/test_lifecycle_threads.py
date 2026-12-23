from __future__ import annotations

import threading
import time

from strelton.observability.transport import Priority, Transport, TransportConfig
from tests.test_transport_reliability import _EnvelopeServer


def _wait_for_threads(baseline: int, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while threading.active_count() > baseline and time.monotonic() < deadline:
        time.sleep(0.01)


def test_thread_transport_close_joins_workers() -> None:
    with _EnvelopeServer() as server:
        baseline = threading.active_count()
        for _ in range(3):
            transport = Transport(
                TransportConfig(
                    endpoint=server.endpoint,
                    mode="thread",
                    max_queue=64,
                    batch_size=8,
                    workers=4,
                    wire_format="envelope",
                    compress=True,
                    max_retries=0,
                    timeout=2.0,
                )
            )
            assert threading.active_count() > baseline
            assert transport.send(
                {"event_id": "evt-1", "message": "lifecycle"}, Priority.DEFAULT
            )
            assert transport.flush(10.0) is True
            assert isinstance(transport.close(5.0), dict)
            _wait_for_threads(baseline)
            leaked = [
                thread.name
                for thread in threading.enumerate()
                if thread is not threading.main_thread()
            ]
            assert threading.active_count() <= baseline, leaked
