from __future__ import annotations

import atexit
import contextlib
import gzip
import itertools
import json
import queue
import random
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Optional

from strelton import __version__

from .diskqueue import DiskQueue, QueueItem
from .tracing import _suppress_http_requests

_ENVELOPE_FALLBACK = frozenset({400, 404, 405, 413, 415, 422})
_ENVELOPE_TYPE = "application/x-sentry-envelope"


class Priority(IntEnum):
    CRITICAL = 0
    ERROR = 1
    TRANSACTION = 2
    DEFAULT = 3


@dataclass
class TransportConfig:
    endpoint: str
    mode: str = "thread"
    max_queue: int = 10000
    timeout: float = 2.0
    max_retries: int = 3
    base_backoff: float = 0.05
    max_backoff: float = 1.0
    breaker_threshold: int = 5
    breaker_reset: float = 5.0
    headers: dict[str, str] = field(default_factory=dict)
    wire_version: str = "auto"
    workers: int = 4
    batch_size: int = 10
    batch_bytes: int = 512 * 1024
    compress: bool = True
    wire_format: str = "auto"
    spool_dir: str = ""
    spool_max_events: int = 100000
    spool_max_bytes: int = 100 * 1024 * 1024
    spool_fsync: bool = False

    def __post_init__(self) -> None:
        if self.mode not in {"inline", "thread", "at_exit", "dry_run"}:
            raise ValueError(f"unknown transport mode: {self.mode}")
        if self.max_queue < 1:
            raise ValueError("max_queue must be at least 1")
        if self.wire_version not in {"auto", "1", "2"}:
            raise ValueError("wire_version must be auto, 1 or 2")
        if self.workers < 1:
            raise ValueError("workers must be at least 1")
        if self.batch_size < 1:
            raise ValueError("batch_size must be at least 1")
        if self.batch_bytes < 1:
            raise ValueError("batch_bytes must be at least 1")
        if self.wire_format not in {"auto", "event", "envelope"}:
            raise ValueError("wire_format must be auto, event or envelope")
        if self.spool_max_events < 1 or self.spool_max_bytes < 1:
            raise ValueError("spool limits must be positive")


class Transport:
    def __init__(self, config: TransportConfig) -> None:
        self._config = config
        self._queue: queue.PriorityQueue[tuple[int, int, dict[str, Any]]] = (
            queue.PriorityQueue(maxsize=config.max_queue)
        )
        self._lock = threading.Lock()
        self._spool_lock = threading.Lock()
        self._sequence = itertools.count(1)
        self._sent = 0
        self._failed = 0
        self._dropped = 0
        self._purged = 0
        self._retries = 0
        self._spooled = 0
        self._failures = 0
        self._active = 0
        self._wire_version = 1 if config.wire_version == "auto" else int(config.wire_version)
        self._open_until = 0.0
        self._rate_limited_until = 0.0
        self._rate_limit_reason = ""
        self._rate_limited = 0
        self._idle = threading.Event()
        self._idle.set()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._at_exit: list[dict[str, Any]] = []
        self._envelope_supported: Optional[bool] = None
        self._compression_supported: Optional[bool] = None
        self._spool_retry_after = 0.0
        self._spool: Optional[DiskQueue] = None
        self._open_spool()
        if config.mode == "thread":
            self._start_workers()
            atexit.register(self._flush_at_exit)
        elif config.mode == "at_exit":
            atexit.register(self.flush)

    def _open_spool(self) -> None:
        if not self._config.spool_dir:
            return
        with contextlib.suppress(Exception):
            self._spool = DiskQueue(
                self._config.spool_dir,
                max_events=self._config.spool_max_events,
                max_bytes=self._config.spool_max_bytes,
                fsync=self._config.spool_fsync,
            )
            if self._spool.stats()["events"]:
                self._idle.clear()

    def _start_workers(self) -> None:
        for index in range(self._config.workers):
            thread = threading.Thread(
                target=self._worker,
                name=f"strelton-transport-{index}",
                daemon=True,
            )
            thread.start()
            self._threads.append(thread)

    def send(
        self,
        event: dict[str, Any],
        priority: Priority = Priority.DEFAULT,
    ) -> bool:
        if self._config.mode == "inline":
            return self._deliver_batch([event])[0]
        if self._config.mode == "at_exit":
            with self._lock:
                self._at_exit.append(event)
            return True
        if self._config.mode == "dry_run":
            with self._lock:
                self._sent += 1
            return True
        if self._rate_limit_active():
            with self._lock:
                self._rate_limited += 1
            return False
        item = (int(priority), next(self._sequence), event)
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            if self._spool_event(event):
                return True
            with self._lock:
                self._dropped += 1
            return False
        self._idle.clear()
        return True

    def _spool_event(self, event: dict[str, Any]) -> bool:
        if self._spool is None:
            return False
        try:
            self._spool.enqueue(event)
        except Exception:
            return False
        with self._lock:
            self._spooled += 1
        self._idle.clear()
        return True

    def _flush_at_exit(self) -> None:
        if self._stop.is_set():
            return
        with contextlib.suppress(Exception):
            self.close(timeout=2.0)

    def flush(self, timeout: Optional[float] = None) -> bool:
        if self._config.mode in {"inline", "dry_run"}:
            return True
        if self._config.mode == "at_exit":
            with self._lock:
                pending = list(self._at_exit)
                self._at_exit.clear()
            ok = True
            for event in pending:
                ok = self._deliver_batch([event])[0] and ok
            attempts = 0
            while self._spool_pending():
                attempts += 1
                if attempts > 1000 or not self._drain_spool():
                    return False
            return ok and not self._spool_pending()
        return self._idle.wait(timeout)

    def close(self, timeout: Optional[float] = None) -> None:
        if self._config.mode == "thread":
            self.flush(timeout)
            self._stop.set()
            for thread in self._threads:
                thread.join(timeout)
            self._threads.clear()
        elif self._config.mode == "at_exit":
            self.flush(timeout)

    def after_fork(self) -> None:
        self._lock = threading.Lock()
        self._spool_lock = threading.Lock()
        self._queue = queue.PriorityQueue(maxsize=self._config.max_queue)
        self._sequence = itertools.count(1)
        self._stop = threading.Event()
        self._idle = threading.Event()
        self._idle.set()
        self._active = 0
        self._threads = []
        self._at_exit = []
        self._sent = 0
        self._failed = 0
        self._dropped = 0
        self._purged = 0
        self._retries = 0
        self._spooled = 0
        self._failures = 0
        self._rate_limited = 0
        self._rate_limited_until = 0.0
        self._rate_limit_reason = ""
        self._open_until = 0.0
        self._wire_version = (
            1
            if self._config.wire_version == "auto"
            else int(self._config.wire_version)
        )
        self._envelope_supported = None
        self._compression_supported = None
        self._spool = None
        self._spool_retry_after = 0.0
        self._open_spool()
        if self._config.mode == "thread":
            self._start_workers()

    def stats(self) -> dict[str, Any]:
        spool = self._spool.stats() if self._spool is not None else {"events": 0, "bytes": 0}
        with self._lock:
            return {
                "sent": self._sent,
                "failed": self._failed,
                "dropped": self._dropped,
                "purged": self._purged,
                "retries": self._retries,
                "queued": self._queue.qsize(),
                "active": self._active,
                "spooled": self._spooled,
                "spool_events": spool["events"],
                "spool_bytes": spool["bytes"],
                "workers": self._config.workers,
                "batch_size": self._config.batch_size,
                "wire_format": self._config.wire_format,
                "wire_version": self._wire_version,
                "rate_limited": self._rate_limited,
                "rate_limited_for": max(
                    0.0, round(self._rate_limited_until - time.monotonic(), 3)
                ),
                "rate_limit_reason": self._rate_limit_reason,
            }

    def purge(self) -> int:
        purged = 0
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
            else:
                self._queue.task_done()
                purged += 1
        with self._lock:
            purged += len(self._at_exit)
            self._at_exit.clear()
            self._purged += purged
            if self._queue.empty():
                self._idle.set()
        if self._spool is not None:
            purged += self._spool.purge()
        return purged

    def _worker(self) -> None:
        while not self._stop.is_set():
            try:
                _, _, event = self._queue.get(timeout=0.1)
            except queue.Empty:
                if self._drain_spool():
                    continue
                self._maybe_idle()
                continue
            if event.get("__stop__"):
                self._queue.task_done()
                return
            batch = [event]
            while len(batch) < self._config.batch_size:
                try:
                    _, _, following = self._queue.get_nowait()
                except queue.Empty:
                    break
                if following.get("__stop__"):
                    self._queue.task_done()
                    break
                batch.append(following)
            with self._lock:
                self._active += 1
            try:
                self._deliver_batch(batch)
            finally:
                for _ in batch:
                    self._queue.task_done()
                with self._lock:
                    self._active -= 1
                self._maybe_idle()

    def _drain_spool(self) -> bool:
        if self._spool is None:
            return False
        if not self._spool_lock.acquire(blocking=False):
            return False
        try:
            if time.monotonic() < self._spool_retry_after:
                return False
            try:
                items = self._spool.peek(self._config.batch_size)
            except Exception:
                return False
            if not items:
                return False
            with self._lock:
                self._active += 1
            try:
                _, permanent, results = self._deliver_batch(
                    [item.payload for item in items]
                )
                for item, delivered in zip(items, results):
                    if delivered or permanent:
                        self._ack_spool(item)
                if not any(results) and not permanent:
                    self._spool_retry_after = time.monotonic() + 0.5
            finally:
                with self._lock:
                    self._active -= 1
                self._maybe_idle()
            return True
        finally:
            self._spool_lock.release()

    def _ack_spool(self, item: QueueItem) -> None:
        if self._spool is None:
            return
        with contextlib.suppress(Exception):
            self._spool.ack(item)

    def _maybe_idle(self) -> None:
        with self._lock:
            if (
                self._queue.empty()
                and self._active == 0
                and not self._spool_pending()
            ):
                self._idle.set()

    def _spool_pending(self) -> bool:
        if self._spool is None:
            return False
        try:
            return self._spool.stats()["events"] > 0
        except Exception:
            return False

    def _deliver_batch(
        self, events: list[dict[str, Any]]
    ) -> tuple[bool, bool, list[bool]]:
        if not events:
            return True, False, []
        if self._rate_limit_active():
            with self._lock:
                self._rate_limited += len(events)
            return False, False, [False] * len(events)
        if self._breaker_open():
            with self._lock:
                self._failed += len(events)
            return False, False, [False] * len(events)
        ok, permanent, results = self._send_batch(events)
        sent = sum(1 for result in results if result)
        failed = len(events) - sent
        with self._lock:
            self._sent += sent
            if failed:
                self._failed += failed
                self._failures += 1
                if self._failures >= self._config.breaker_threshold:
                    self._open_until = time.monotonic() + self._config.breaker_reset
            else:
                self._failures = 0
        return ok, permanent, results

    def _breaker_open(self) -> bool:
        if self._open_until <= time.monotonic():
            return False
        with self._lock:
            return self._open_until > time.monotonic()

    def _rate_limit_active(self) -> bool:
        if self._rate_limited_until <= time.monotonic():
            return False
        with self._lock:
            return self._rate_limited_until > time.monotonic()

    def _apply_rate_limit(self, seconds: float, reason: str) -> None:
        if seconds <= 0:
            return
        with self._lock:
            until = time.monotonic() + seconds
            if until > self._rate_limited_until:
                self._rate_limited_until = until
                self._rate_limit_reason = reason

    def _send_batch(
        self, events: list[dict[str, Any]]
    ) -> tuple[bool, bool, list[bool]]:
        if not events:
            return True, False, []
        if len(events) == 1 or self._config.wire_format == "event":
            return self._send_individual(events)
        if self._envelope_supported is False:
            return self._send_individual(events)
        sizes = [_encoded_size(event) for event in events]
        if len(events) > 1 and sum(sizes) > self._config.batch_bytes:
            midpoint = max(1, len(events) // 2)
            first = self._send_batch(events[:midpoint])
            second = self._send_batch(events[midpoint:])
            return (
                first[0] and second[0],
                first[1] and second[1],
                first[2] + second[2],
            )
        ok, permanent, status = self._send_envelope_with_retry(events)
        if ok:
            return True, False, [True] * len(events)
        if self._config.wire_format == "auto" and status in _ENVELOPE_FALLBACK:
            self._envelope_supported = False
            first = self._send_individual(events[:1])
            if not first[0]:
                return False, first[1], [False] * len(events)
            rest = self._send_individual(events[1:])
            return (
                rest[0],
                first[1] and rest[1],
                first[2] + rest[2],
            )
        return False, permanent, [False] * len(events)

    def _send_individual(
        self, events: list[dict[str, Any]]
    ) -> tuple[bool, bool, list[bool]]:
        results: list[bool] = []
        permanent = True
        for event in events:
            sent, failed_permanently = self._send_with_retry(event)
            results.append(sent)
            if not sent and not failed_permanently:
                permanent = False
        return all(results), permanent, results

    def _send_with_retry(self, event: dict[str, Any]) -> tuple[bool, bool]:
        attempts = max(0, self._config.max_retries) + 1
        for attempt in range(attempts):
            ok, retry_after, retryable = self._post(event)
            if ok:
                return True, False
            if not retryable:
                return False, True
            if attempt + 1 >= attempts:
                return False, False
            self._backoff(attempt, retry_after)
        return False, False

    def _send_envelope_with_retry(
        self, events: list[dict[str, Any]]
    ) -> tuple[bool, bool, int]:
        attempts = max(0, self._config.max_retries) + 1
        for attempt in range(attempts):
            ok, retry_after, retryable, status = self._post_envelope(events)
            if ok:
                return True, False, status
            if not retryable:
                return False, True, status
            if attempt + 1 >= attempts:
                return False, False, status
            self._backoff(attempt, retry_after)
        return False, False, 0

    def _backoff(self, attempt: int, retry_after: Optional[float]) -> None:
        delay = min(
            self._config.max_backoff,
            self._config.base_backoff * (2**attempt),
        )
        delay *= 0.5 + random.random()
        if retry_after is not None:
            delay = min(delay, retry_after)
        time.sleep(delay)
        with self._lock:
            self._retries += 1

    def _post(self, event: dict[str, Any]) -> tuple[bool, Optional[float], bool]:
        try:
            payload = json.dumps(event, separators=(",", ":")).encode("utf-8")
        except Exception:
            return False, None, False
        return self._post_bytes(
            payload,
            content_type="application/json",
            event_id=event.get("event_id"),
            batch_size=1,
            compressed=False,
        )[:3]

    def _post_envelope(
        self, events: list[dict[str, Any]]
    ) -> tuple[bool, Optional[float], bool, int]:
        payload = _encode_envelope(events)
        compressed = bool(self._config.compress) and self._compression_supported is not False
        result = self._post_bytes(
            payload,
            content_type=_ENVELOPE_TYPE,
            event_id=events[0].get("event_id") if events else None,
            batch_size=len(events),
            compressed=compressed,
        )
        if not result[0] and compressed and result[3] in {400, 415}:
            self._compression_supported = False
            result = self._post_bytes(
                payload,
                content_type=_ENVELOPE_TYPE,
                event_id=events[0].get("event_id") if events else None,
                batch_size=len(events),
                compressed=False,
            )
        return result

    def _post_bytes(
        self,
        payload: bytes,
        *,
        content_type: str,
        event_id: Any,
        batch_size: int,
        compressed: bool,
    ) -> tuple[bool, Optional[float], bool, int]:
        headers = {
            "Content-Type": content_type,
            "User-Agent": f"strelton-python/{__version__}",
            "X-Strelton-Wire": str(self._wire_version),
            "X-Strelton-Wire-Supported": "1,2",
            "X-Strelton-Batch-Size": str(batch_size),
        }
        if event_id:
            headers["X-Strelton-Event-Id"] = str(event_id)
        if compressed:
            payload = gzip.compress(payload)
            headers["Content-Encoding"] = "gzip"
        headers.update(self._config.headers)
        request = urllib.request.Request(
            self._config.endpoint,
            data=payload,
            headers=headers,
            method="POST",
        )
        try:
            with _suppress_http_requests(), urllib.request.urlopen(
                request,
                timeout=self._config.timeout,
            ) as response:
                self._negotiate_wire(response.headers.get("X-Strelton-Wire"))
                return 200 <= response.status < 300, None, False, response.status
        except urllib.error.HTTPError as exc:
            retry_after = _retry_after(exc.headers.get("Retry-After"))
            header = None
            for name, value in exc.headers.items():
                if name.lower().endswith("rate-limits"):
                    header = value
                    break
            header_seconds = _rate_limit_seconds(header)
            if exc.code == 429 or header_seconds is not None:
                seconds = max(retry_after or 0.0, header_seconds or 0.0)
                self._apply_rate_limit(seconds or 60.0, f"http_{exc.code}")
            return False, retry_after, _retryable_status(exc.code), exc.code
        except Exception:
            return False, None, True, 0

    def _negotiate_wire(self, value: Optional[str]) -> None:
        if value not in {"1", "2"}:
            return
        version = int(value)
        if self._config.wire_version == "1":
            return
        if self._config.wire_version == "2" and version != 1:
            return
        self._wire_version = version


def _encoded_size(event: dict[str, Any]) -> int:
    try:
        return len(json.dumps(event, separators=(",", ":")).encode("utf-8"))
    except Exception:
        return 0


def _encode_envelope(events: list[dict[str, Any]]) -> bytes:
    header = {
        "event_id": str(events[0].get("event_id") or uuid.uuid4().hex),
        "sent_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "sdk": {"name": "strelton-python", "version": __version__},
    }
    chunks = [json.dumps(header, separators=(",", ":")).encode("utf-8")]
    for event in events:
        body = json.dumps(event, separators=(",", ":")).encode("utf-8")
        item = {"type": "event", "length": len(body)}
        chunks.append(json.dumps(item, separators=(",", ":")).encode("utf-8"))
        chunks.append(body)
    return b"\n".join(chunks) + b"\n"


def _retryable_status(status: int) -> bool:
    return status in {408, 425, 429} or 500 <= status <= 599


def _rate_limit_seconds(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    windows = []
    for part in value.split(","):
        candidate = part.strip().split(":", 1)[0].strip()
        try:
            windows.append(float(candidate))
        except ValueError:
            continue
    if not windows:
        return None
    return max(0.0, min(max(windows), 3600.0))


def _retry_after(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    try:
        seconds = float(value)
    except ValueError:
        return None
    return max(0.0, min(seconds, 5.0))


__all__ = ["Priority", "Transport", "TransportConfig"]
