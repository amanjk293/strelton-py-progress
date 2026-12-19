from __future__ import annotations

import json
import random
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from typing import Any, Optional

_STRUCTURAL_KEYS = {
    "category",
    "event_id",
    "id",
    "kind",
    "level",
    "name",
    "op",
    "replay_id",
    "route",
    "segment_id",
    "source",
    "span_id",
    "status",
    "tag",
    "tags",
    "timestamp",
    "trace_id",
    "type",
    "url",
}
_SENSITIVE_MARKERS = (
    "authorization",
    "cookie",
    "credit",
    "password",
    "passwd",
    "secret",
    "session",
    "ssn",
    "token",
    "api_key",
    "apikey",
)
_INPUT_KEYS = {"body", "content", "html", "input", "inputs", "message", "text", "value"}
_MAX_DEPTH = 12


def _is_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(marker in lowered for marker in _SENSITIVE_MARKERS)


def _mask_value(value: Any, *, mask_all_text: bool, mask_all_inputs: bool, key: str = "") -> Any:
    if isinstance(value, Mapping):
        return {
            str(child_key): _mask_value(
                child_value,
                mask_all_text=mask_all_text,
                mask_all_inputs=mask_all_inputs,
                key=str(child_key),
            )
            for child_key, child_value in list(value.items())[:200]
        }
    if isinstance(value, (list, tuple)):
        return [
            _mask_value(
                item,
                mask_all_text=mask_all_text,
                mask_all_inputs=mask_all_inputs,
                key=key,
            )
            for item in list(value)[:500]
        ]
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    if isinstance(value, str):
        lowered = key.lower()
        if _is_sensitive(key) or (lowered in _INPUT_KEYS and mask_all_inputs):
            return "[Filtered]"
        if mask_all_text and lowered not in _STRUCTURAL_KEYS:
            return "[Filtered]"
    return value


class ReplayRecorder:
    def __init__(
        self,
        sender: Callable[[dict[str, Any]], Any],
        *,
        max_events: int = 100,
        max_bytes: int = 256 * 1024,
        segment_size: int = 100,
        mask_all_text: bool = True,
        mask_all_inputs: bool = True,
        sample_rate: float = 1.0,
        on_error_sample_rate: float = 0.0,
        random_source: Callable[[], float] = random.random,
    ) -> None:
        self._sender = sender
        self.max_events = max(1, int(max_events))
        self.max_bytes = max(1024, int(max_bytes))
        self.segment_size = max(1, int(segment_size))
        self.mask_all_text = bool(mask_all_text)
        self.mask_all_inputs = bool(mask_all_inputs)
        self.sample_rate = min(1.0, max(0.0, float(sample_rate)))
        self.on_error_sample_rate = min(1.0, max(0.0, float(on_error_sample_rate)))
        self._random = random_source
        self._lock = threading.Lock()
        self._replay_id: Optional[str] = None
        self._segment_id = 0
        self._buffer: list[dict[str, Any]] = []
        self._buffer_bytes = 0
        self._started_at = 0.0
        self._segments = 0
        self._events = 0
        self._dropped = 0

    @property
    def active(self) -> bool:
        return self._replay_id is not None

    @property
    def replay_id(self) -> Optional[str]:
        return self._replay_id

    def _enabled(self, rate: float, *, force: bool = False) -> bool:
        if force or rate >= 1.0:
            return True
        if rate <= 0.0:
            return False
        return self._random() < rate

    def start(
        self,
        replay_id: Optional[str] = None,
        *,
        user: Optional[Mapping[str, Any]] = None,
        tags: Optional[Mapping[str, Any]] = None,
        timestamp: Optional[float] = None,
        force: bool = False,
    ) -> Optional[str]:
        with self._lock:
            if self._replay_id is not None:
                return self._replay_id
            if not self._enabled(self.sample_rate, force=force):
                return None
            self._replay_id = replay_id or uuid.uuid4().hex
            self._segment_id = 0
            self._buffer = []
            self._buffer_bytes = 0
            self._started_at = time.time() if timestamp is None else float(timestamp)
            event: dict[str, Any] = {
                "type": "replay_start",
                "timestamp": self._started_at,
            }
            if user:
                event["user"] = dict(user)
            if tags:
                event["tags"] = dict(tags)
            self._append_locked(event)
            return self._replay_id

    def start_on_error(self, *, timestamp: Optional[float] = None) -> Optional[str]:
        with self._lock:
            if self._replay_id is not None:
                return self._replay_id
            if not self._enabled(self.on_error_sample_rate):
                return None
        return self.start(timestamp=timestamp, force=True)

    def record(self, event: Mapping[str, Any], *, timestamp: Optional[float] = None) -> bool:
        with self._lock:
            if self._replay_id is None:
                return False
            item = dict(event)
            item.setdefault("timestamp", time.time() if timestamp is None else float(timestamp))
            self._append_locked(item)
            payload = None
            if len(self._buffer) >= self.segment_size or self._buffer_bytes >= self.max_bytes:
                payload = self._drain_locked()
        if payload is not None:
            self._send(payload)
        return True

    def stop(self, *, status: str = "ok", timestamp: Optional[float] = None) -> bool:
        with self._lock:
            if self._replay_id is None:
                return False
            moment = time.time() if timestamp is None else float(timestamp)
            self._append_locked(
                {"type": "replay_end", "status": str(status), "timestamp": moment}
            )
            payload = self._drain_locked()
            self._replay_id = None
        if payload is not None:
            self._send(payload)
        return True

    def flush(self) -> int:
        with self._lock:
            payload = self._drain_locked()
        if payload is None:
            return 0
        return self._send(payload)

    def _append_locked(self, event: dict[str, Any]) -> None:
        if len(self._buffer) >= self.max_events:
            self._dropped += 1
            return
        masked = _mask_value(
            event,
            mask_all_text=self.mask_all_text,
            mask_all_inputs=self.mask_all_inputs,
        )
        encoded = json.dumps(masked, separators=(",", ":"), default=str)
        size = len(encoded.encode("utf-8"))
        if size > self.max_bytes:
            self._dropped += 1
            return
        self._buffer.append(masked)
        self._buffer_bytes += size
        self._events += 1

    def _drain_locked(self) -> Optional[dict[str, Any]]:
        if not self._buffer or self._replay_id is None:
            return None
        events = self._buffer
        self._buffer = []
        self._buffer_bytes = 0
        payload = {
            "replay_id": self._replay_id,
            "segment_id": self._segment_id,
            "started_at": self._started_at,
            "finished_at": events[-1].get("timestamp", time.time()),
            "events": events,
        }
        self._segment_id += 1
        self._segments += 1
        return payload

    def _send(self, payload: dict[str, Any]) -> int:
        count = len(payload["events"])
        try:
            self._sender(payload)
        except Exception:
            with self._lock:
                self._dropped += count
            return 0
        return count

    def stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "active": self._replay_id is not None,
                "replay_id": self._replay_id,
                "segments": self._segments,
                "events": self._events,
                "buffered": len(self._buffer),
                "buffered_bytes": self._buffer_bytes,
                "dropped": self._dropped,
                "sample_rate": self.sample_rate,
            }


__all__ = ["ReplayRecorder"]
