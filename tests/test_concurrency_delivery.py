from __future__ import annotations

import threading
from typing import Any

import strelton
from strelton.observability.transport import Priority, Transport, TransportConfig
from tests.test_transport_reliability import _EnvelopeServer


def _event(event_id: str) -> dict[str, Any]:
    return {"event_id": event_id, "message": f"message {event_id}"}


def test_concurrent_producers_flush_delivers_every_event_exactly_once() -> None:
    total = 20_000
    producers = 16
    produced: list[str] = []
    lock = threading.Lock()

    with _EnvelopeServer(delay=0.001) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                max_queue=total * 2,
                batch_size=32,
                workers=4,
                wire_format="envelope",
                compress=True,
                max_retries=1,
                timeout=5.0,
            )
        )
        try:
            def work(worker: int) -> None:
                for offset in range(total // producers):
                    event_id = f"{worker:02d}-{offset:08d}"
                    with lock:
                        produced.append(event_id)
                    assert transport.send(_event(event_id), Priority.DEFAULT)

            threads = [
                threading.Thread(target=work, args=(worker,))
                for worker in range(producers)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()

            assert len(produced) == total
            assert transport.flush(60.0) is True
            stats = transport.stats()
            assert stats["generated"] == total
            assert stats["sent"] == total
            assert stats["dropped"] == 0
            assert stats["queued"] == 0
            assert stats["in_flight"] == 0
            assert stats["balanced"] is True

            received = [
                item["event_id"]
                for request in server.requests
                for item in request["items"]
            ]
            assert len(received) == total
            assert set(received) == set(produced)
            assert len(received) == len(set(received))
        finally:
            closed = transport.close(5.0)
        assert closed["shutdown_remaining"] == 0


def test_flush_blocks_until_in_flight_batch_finishes() -> None:
    total = 256
    entered = threading.Event()
    release = threading.Event()

    class PausingTransport(Transport):
        def _deliver_batch(
            self, events: list[dict[str, Any]], *, record_failure: bool = True
        ) -> tuple[bool, bool, list[bool]]:
            entered.set()
            assert release.wait(5.0)
            return super()._deliver_batch(events, record_failure=record_failure)

    with _EnvelopeServer() as server:
        transport = PausingTransport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                max_queue=total,
                batch_size=total,
                workers=1,
                wire_format="envelope",
                compress=False,
                max_retries=0,
                timeout=5.0,
            )
        )
        try:
            for index in range(total):
                assert transport.send(_event(f"flush-{index:04d}"))
            assert entered.wait(5.0)
            finished = threading.Event()

            def flush() -> None:
                assert transport.flush(10.0) is True
                finished.set()

            thread = threading.Thread(target=flush)
            thread.start()
            assert not finished.wait(0.2)
            release.set()
            thread.join(timeout=10.0)
            assert finished.is_set()
            assert sum(len(request["items"]) for request in server.requests) == total
        finally:
            release.set()
            transport.close(5.0)


def test_close_drains_accepted_events_without_shutdown_drops() -> None:
    total = 5_000
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                max_queue=total,
                batch_size=64,
                workers=2,
                wire_format="envelope",
                compress=False,
                max_retries=0,
                timeout=5.0,
            )
        )
        for index in range(total):
            assert transport.send(_event(f"close-{index:05d}"))
        result = transport.close(30.0)
        assert result["flushed"] is True
        assert result["shutdown_remaining"] == 0
        assert transport.stats()["dropped"] == 0
        received = sum(len(request["items"]) for request in server.requests)
        assert received == total


def test_queue_wait_is_measured_separately_from_capture() -> None:
    total = 2_000
    with _EnvelopeServer(delay=0.001) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                max_queue=total,
                batch_size=16,
                workers=2,
                wire_format="envelope",
                compress=False,
                max_retries=0,
                timeout=5.0,
                collect_queue_wait=True,
            )
        )
        try:
            for index in range(total):
                assert transport.send(_event(f"wait-{index:05d}"))
            assert transport.flush(30.0) is True
            stats = transport.stats()
        finally:
            transport.close(5.0)
        assert stats["queue_wait_count"] == total
        assert stats["queue_wait_avg_ms"] >= 0.0
        assert stats["queue_wait_p50_ms"] >= 0.0
        assert stats["queue_wait_p95_ms"] >= stats["queue_wait_p50_ms"]
        assert stats["queue_wait_p99_ms"] >= stats["queue_wait_p95_ms"]
        assert stats["queue_wait_p999_ms"] >= stats["queue_wait_p99_ms"]
        assert stats["queue_wait_max_ms"] >= stats["queue_wait_p999_ms"]
        assert stats["queue_depth"] >= 0
        assert stats["inflight_deliveries"] >= 0
        assert sum(len(request["items"]) for request in server.requests) == total


def test_concurrent_capture_assigns_unique_ids_and_loses_nothing() -> None:
    total = 10_000
    workers = 10
    events: list[dict[str, Any]] = []
    lock = threading.Lock()

    def handler(event: dict[str, Any]) -> None:
        with lock:
            events.append(event)

    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=handler,
        max_queue=total,
    )
    try:
        def work(worker: int) -> None:
            for offset in range(total // workers):
                strelton.capture_exception(ValueError(f"worker {worker} event {offset}"))

        threads = [
            threading.Thread(target=work, args=(worker,))
            for worker in range(workers)
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert strelton.flush(30.0) is True
        stats = strelton.stats()
        assert stats["generated"] == total
        assert stats["sent"] == total
        assert stats["dropped"] == 0
        assert len(events) == total
        assert len({event["event_id"] for event in events}) == total
    finally:
        strelton.close(5.0)
