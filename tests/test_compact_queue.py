from __future__ import annotations

import json
import sys
import time

import strelton
from strelton.observability.transport import Priority, Transport, TransportConfig
from tools.ingest.simulator import IngestServer


def _deep_size(value, seen=None):
    if seen is None:
        seen = set()
    identity = id(value)
    if identity in seen:
        return 0
    seen.add(identity)
    size = sys.getsizeof(value)
    if isinstance(value, dict):
        size += sum(_deep_size(key, seen) + _deep_size(item, seen) for key, item in value.items())
    elif isinstance(value, (list, tuple, set, frozenset)):
        size += sum(_deep_size(item, seen) for item in value)
    return size


def _large_event():
    events = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
    )
    try:
        for index in range(20):
            strelton.add_breadcrumb(
                category="ui",
                message=f"step {index}",
                data={"index": index, "value": "x" * 50},
            )

        def recurse(depth):
            if depth:
                return recurse(depth - 1)
            raise ValueError("deep failure " + "y" * 200)

        try:
            recurse(30)
        except Exception as exc:
            strelton.capture_exception(exc)
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    event = events[0]
    event.pop("attachments", None)
    return event


def _transport(monkeypatch, **options):
    monkeypatch.setattr(Transport, "_start_workers", lambda self: None)
    monkeypatch.setattr(Transport, "_start_spool_writer", lambda self: None)
    return Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:1/e",
            mode="thread",
            workers=1,
            max_queue=64,
            spool_on_overflow=False,
            **options,
        )
    )


def test_compressed_queue_roundtrip_reduces_memory(monkeypatch):
    event = _large_event()
    transport = _transport(monkeypatch, queue_encoding="zlib")
    try:
        assert transport.send(event, Priority.ERROR)
        payload = next(iter(transport._queue.queue))[2]
        assert isinstance(payload, bytes)
        decoded = transport._decode_queue_payload(payload)
        assert decoded["event_id"] == event["event_id"]
        assert decoded["message"] == event["message"]
        ratio = _deep_size(event) / len(payload)
        assert ratio > 10
        stats = transport.stats()
        assert stats["queue_encoded"] == 1
        assert stats["queue_compression_ratio"] > 10
    finally:
        transport._stop.set()
        if transport._spool is not None:
            transport._spool.purge()


def test_auto_compaction_starts_after_threshold(monkeypatch):
    event = _large_event()
    transport = _transport(
        monkeypatch,
        queue_encoding="auto",
        queue_compact_after=2,
    )
    try:
        transport.send(event)
        transport.send(event)
        transport.send(event)
        payloads = [item[2] for item in list(transport._queue.queue)]
        assert isinstance(payloads[0], dict)
        assert isinstance(payloads[1], dict)
        assert isinstance(payloads[2], bytes)
    finally:
        transport._stop.set()
        if transport._spool is not None:
            transport._spool.purge()


def test_queue_encoding_off_keeps_objects(monkeypatch):
    event = _large_event()
    transport = _transport(monkeypatch, queue_encoding="off")
    try:
        transport.send(event)
        assert isinstance(next(iter(transport._queue.queue))[2], dict)
        assert transport.stats()["queue_encoded"] == 0
    finally:
        transport._stop.set()
        if transport._spool is not None:
            transport._spool.purge()


def test_queue_wait_samples_are_bounded(monkeypatch):
    transport = _transport(monkeypatch, collect_queue_wait=True, queue_wait_sample_limit=2)
    try:
        for sequence in range(1, 6):
            transport._enqueue_times[sequence] = time.monotonic()
            transport._record_queue_wait(sequence)
        assert len(transport._queue_wait_samples) == 2
        assert transport.stats()["queue_wait_sample_limit"] == 2
    finally:
        transport._stop.set()
        if transport._spool is not None:
            transport._spool.purge()


def test_compressed_event_is_delivered(tmp_path):
    server = IngestServer(record_path=tmp_path / "ingest.jsonl").start()
    transport = Transport(
        TransportConfig(
            endpoint=server.base_url,
            mode="thread",
            workers=1,
            max_queue=8,
            queue_encoding="zlib",
            compress=False,
            client_reports=False,
        )
    )
    event = _large_event()
    try:
        assert transport.send(event, Priority.ERROR)
        report = transport.flush_report(5.0)
        assert report["ok"], json.dumps(report, default=str, sort_keys=True)
        requests = server.requests()
        assert len(requests) == 1
        assert requests[0]["payload"]["event_id"] == event["event_id"]
        assert requests[0]["payload"]["message"] == event["message"]
        assert transport.stats()["queue_decoded"] >= 1
    finally:
        transport.close(0.5)
        server.stop()


def test_at_exit_backlog_is_compressed_and_flushed(tmp_path):
    server = IngestServer(record_path=tmp_path / "at-exit.jsonl").start()
    transport = Transport(
        TransportConfig(
            endpoint=server.base_url,
            mode="at_exit",
            queue_encoding="zlib",
            compress=False,
            client_reports=False,
        )
    )
    event = _large_event()
    try:
        assert transport.send(event, Priority.ERROR)
        assert isinstance(transport._at_exit[0], bytes)
        report = transport.flush_report(5.0)
        assert report["ok"], json.dumps(report, default=str, sort_keys=True)
        assert len(server.requests()) == 1
    finally:
        transport.close(0.5)
        server.stop()
