from __future__ import annotations

import hashlib
from functools import lru_cache
from typing import Any

import pytest

from strelton.observability.transport import Transport, TransportConfig


def _transport(**overrides: Any) -> Transport:
    options: dict[str, Any] = {
        "endpoint": "http://example.invalid/e",
        "mode": "thread",
        "workers": 1,
        "client_reports": False,
        "max_queue": 100000,
    }
    options.update(overrides)
    return Transport(TransportConfig(**options))


@lru_cache(maxsize=1024)
def _filler(index: int, size: int) -> str:
    block = hashlib.sha256(str(index).encode()).digest()
    chunks: list[str] = []
    produced = 0
    while produced < size:
        block = hashlib.sha256(block).digest()
        chunks.append(block.hex())
        produced += 64
    return "".join(chunks)[:size]


def _event(index: int, payload_bytes: int = 512) -> dict[str, Any]:
    return {
        "event_id": f"evt-{index}",
        "type": "error",
        "message": f"{index}:" + _filler(index, payload_bytes),
    }


def test_byte_ceiling_rejects_events_by_bytes_not_only_by_count() -> None:
    transport = _transport(queue_max_bytes=64 * 1024)
    transport._batch_lock.acquire()
    try:
        for index in range(400):
            transport.send(_event(index, payload_bytes=2048))
        stats = transport.stats()
        assert stats["queued_bytes_overflow"] > 0
        assert stats["queue_depth"] < 400
        assert stats["queued_bytes"] <= 64 * 1024 + 4 * stats["event_json_bytes"]
    finally:
        transport._batch_lock.release()
        transport.close(timeout=0.2)


def test_byte_ceiling_off_by_default_keeps_count_based_admission() -> None:
    transport = _transport()
    transport._batch_lock.acquire()
    try:
        for index in range(400):
            assert transport.send(_event(index)) is True
        stats = transport.stats()
        assert stats["queue_max_bytes"] == 0
        assert stats["queued_bytes_overflow"] == 0
        assert stats["queue_rejected"] == 0
        assert stats["queued_bytes"] > 0
    finally:
        transport._batch_lock.release()
        transport.close(timeout=0.2)


def test_drop_oldest_under_the_byte_ceiling_keeps_admitting() -> None:
    transport = _transport(queue_max_bytes=32 * 1024, queue_policy="drop_oldest")
    transport._batch_lock.acquire()
    try:
        for index in range(300):
            assert transport.send(_event(index)) is True
        stats = transport.stats()
        assert stats["queued_bytes_overflow"] > 0
        assert stats["queued_bytes"] <= 32 * 1024 + 4 * stats["event_json_bytes"]
    finally:
        transport._batch_lock.release()
        transport.close(timeout=0.2)


def test_queued_bytes_is_zero_for_an_empty_queue() -> None:
    transport = _transport(queue_max_bytes=1024 * 1024)
    try:
        transport._queue_encoded_bytes = 4096
        transport._queue_encoded_items = 1
        assert transport._queued_json_bytes() == 0
        assert transport._queue_encoded_items == 0
    finally:
        transport.close(timeout=0.2)


def test_encoded_payloads_are_tracked_and_untracked() -> None:
    transport = _transport(queue_encoding="zlib")
    try:
        assert transport._queued_json_bytes() == 0
        transport.send(_event(0, payload_bytes=4096))
        item = transport._queue.get(timeout=1.0)
        transport._queue.task_done()
        transport._decode_queue_payload(item[2])
        assert transport._queue_encoded_items == 0
        assert transport._queue_encoded_bytes == 0
    finally:
        transport.close(timeout=0.2)


def test_event_json_bytes_estimate_moves_towards_observed_sizes() -> None:
    transport = _transport()
    try:
        for _ in range(10):
            transport._observe_event_json_bytes(20000)
        assert 15000 <= transport._event_json_bytes <= 20000
    finally:
        transport.close(timeout=0.2)


def test_negative_byte_ceiling_is_rejected() -> None:
    with pytest.raises(ValueError):
        TransportConfig(endpoint="http://example.invalid/e", mode="dry_run", queue_max_bytes=-1)
