from __future__ import annotations

import contextlib
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

from strelton.observability.transport import Transport, TransportConfig


class _FaultHandler(BaseHTTPRequestHandler):
    resets: ClassVar[int] = 0
    statuses: ClassVar[list[int]] = []
    accepted: ClassVar[list[dict[str, Any]]] = []
    requests: ClassVar[int] = 0

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length)
        type(self).requests += 1
        if type(self).resets > 0:
            type(self).resets -= 1
            with contextlib.suppress(OSError):
                self.connection.shutdown(socket.SHUT_RDWR)
            self.connection.close()
            return
        status = type(self).statuses.pop(0) if type(self).statuses else 200
        if status == 200:
            type(self).accepted.append(json.loads(body))
        payload = b"{}"
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class _FaultSink:
    def __init__(self, *, resets: int = 0, statuses: list[int] | None = None) -> None:
        _FaultHandler.resets = resets
        _FaultHandler.statuses = list(statuses or [])
        _FaultHandler.accepted = []
        _FaultHandler.requests = 0
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _FaultHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/api/1/envelope/"

    def __enter__(self) -> _FaultSink:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    @property
    def accepted(self) -> list[dict[str, Any]]:
        return _FaultHandler.accepted


def _transport(
    endpoint: str, *, retries: int = 5, batch_size: int = 1, workers: int = 1
) -> Transport:
    return Transport(
        TransportConfig(
            endpoint=endpoint,
            mode="thread",
            wire_format="event",
            compress=False,
            batch_size=batch_size,
            workers=workers,
            max_queue=5000,
            max_retries=retries,
            base_backoff=0.001,
            max_backoff=0.005,
            breaker_threshold=1000,
            timeout=2.0,
        )
    )


def test_connection_resets_and_503s_recover_without_loss() -> None:
    with _FaultSink(resets=3, statuses=[503, 503, 429]) as sink:
        transport = _transport(sink.endpoint)
        try:
            for index in range(50):
                assert transport.send({"event_id": f"fault-{index}", "message": "x"})
            report = transport.flush_report(20.0)
            stats = transport.stats()
        finally:
            transport.close(1.0)
        accepted = sink.accepted
    assert report["ok"] is True, report
    assert len(accepted) == 50
    assert {event["event_id"] for event in accepted} == {f"fault-{index}" for index in range(50)}
    assert stats["retries"] >= 4
    assert stats["http_attempts"] > stats["initial_http_requests"]
    assert stats["balanced"] is True
    assert stats["unaccounted"] == 0


def test_sustained_ingestion_survives_intermittent_overload() -> None:
    statuses = [503 if index % 5 == 0 else 200 for index in range(200)]
    with _FaultSink(statuses=statuses) as sink:
        transport = _transport(sink.endpoint, retries=5, batch_size=10, workers=2)
        try:
            for index in range(1000):
                assert transport.send({"event_id": f"load-{index}", "message": "x"})
            report = transport.flush_report(30.0)
            stats = transport.stats()
        finally:
            transport.close(1.0)
        accepted = sink.accepted
    assert report["ok"] is True, report
    assert len(accepted) == 1000
    assert len({event["event_id"] for event in accepted}) == 1000
    assert stats["dropped"] == 0
    assert stats["balanced"] is True
    assert stats["unaccounted"] == 0
