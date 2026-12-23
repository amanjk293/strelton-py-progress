"""Transports decide where a finished event goes.

Strelton never publishes anywhere by default: MemoryTransport keeps events in
process, FileTransport writes JSON lines locally. HttpTransport exists but must
be explicitly configured with a URL.
"""
from __future__ import annotations

import json
import threading
from typing import Any, Callable, Dict, List, Optional


class Transport:
    def capture(self, event: Dict[str, Any]) -> None:  # pragma: no cover - interface
        raise NotImplementedError

    def flush(self, timeout: Optional[float] = None) -> None:
        pass

    def close(self, timeout: Optional[float] = None) -> None:
        pass


class NullTransport(Transport):
    def capture(self, event: Dict[str, Any]) -> None:
        return None


class MemoryTransport(Transport):
    """Keeps the last N events in memory; the primary transport for tests."""

    def __init__(self, max_events: int = 1000):
        self.max_events = max_events
        self.events: List[Dict[str, Any]] = []
        self._lock = threading.Lock()

    def capture(self, event: Dict[str, Any]) -> None:
        with self._lock:
            self.events.append(event)
            if len(self.events) > self.max_events:
                del self.events[: len(self.events) - self.max_events]

    def clear(self) -> None:
        with self._lock:
            self.events.clear()


class FunctionTransport(Transport):
    def __init__(self, fn: Callable[[Dict[str, Any]], None]):
        self.fn = fn

    def capture(self, event: Dict[str, Any]) -> None:
        self.fn(event)


class FileTransport(Transport):
    """Append each event as one JSON line to a local file."""

    def __init__(self, path: str):
        self.path = path
        self._lock = threading.Lock()

    def capture(self, event: Dict[str, Any]) -> None:
        line = json.dumps(event, default=str, ensure_ascii=False)
        with self._lock:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")


class HttpTransport(Transport):
    """Minimal envelope POSTer. Only used when a URL is configured."""

    def __init__(self, url: str, auth_header: Optional[str] = None, timeout: float = 5.0):
        self.url = url
        self.auth_header = auth_header
        self.timeout = timeout

    def capture(self, event: Dict[str, Any]) -> None:
        import urllib.request

        body = json.dumps({"events": [event]}, default=str).encode()
        headers = {"Content-Type": "application/json"}
        if self.auth_header:
            headers["X-Strelton-Auth"] = self.auth_header
        req = urllib.request.Request(self.url, body, headers, method="POST")
        try:
            urllib.request.urlopen(req, timeout=self.timeout).read()
        except Exception:
            pass  # never let transport errors affect the host app
