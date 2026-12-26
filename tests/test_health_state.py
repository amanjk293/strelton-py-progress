from __future__ import annotations

import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from strelton.observability.transport import Transport, TransportConfig


class _Flaky(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    failures = 0
    requests = 0

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        type(self).requests += 1
        code = 500 if type(self).requests <= type(self).failures else 200
        self.send_response(code)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args: object) -> None:
        return


def _serve(port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), _Flaky)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _free_port() -> int:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def _wait(predicate: Any, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("condition never held")


def test_health_returns_to_healthy_once_delivery_succeeds() -> None:
    _Flaky.requests = 0
    _Flaky.failures = 1
    server = _serve(0)
    transport = Transport(
        TransportConfig(
            endpoint=f"http://127.0.0.1:{server.server_address[1]}/1",
            mode="thread",
            batch_size=1,
            max_retries=0,
            client_reports=False,
        )
    )
    try:
        transport.send({"event_id": "blip"})
        _wait(lambda: transport.stats()["delivered"] >= 1)
        for index in range(3):
            transport.send({"event_id": f"later-{index}"})
        _wait(lambda: transport.stats()["delivered"] >= 4)
        stats = transport.stats()
    finally:
        transport.close(1.0)
        server.shutdown()
    assert stats["failed"] >= 1
    assert stats["issues_since_success"] == 0
    assert stats["health"] == "healthy"
    assert stats["health_reason"] == ""


def test_health_stays_degraded_while_a_failure_is_unresolved() -> None:
    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:9/1",
            mode="inline",
            timeout=0.2,
            max_retries=0,
            breaker_threshold=100,
            client_reports=False,
        )
    )
    try:
        assert transport.send({"event_id": "lost"}) is False
        stats = transport.stats()
    finally:
        transport.close(0.1)
    assert stats["issues_since_success"] >= 1
    assert stats["health"] == "degraded"
    assert stats["health_reason"] == "delivery_issues"


def test_health_recovers_in_place_when_the_endpoint_comes_back() -> None:
    _Flaky.requests = 0
    _Flaky.failures = 0
    port = _free_port()
    transport = Transport(
        TransportConfig(
            endpoint=f"http://127.0.0.1:{port}/1",
            mode="thread",
            batch_size=1,
            max_retries=0,
            retry_window=0.1,
            client_reports=False,
        )
    )
    server = None
    try:
        for index in range(3):
            transport.send({"event_id": f"early-{index}"})
        _wait(lambda: transport.stats()["health"] == "degraded")
        server = _serve(port)
        _wait(lambda: transport.stats()["delivered"] >= 3)
        stats = transport.stats()
    finally:
        transport.close(1.0)
        if server is not None:
            server.shutdown()
    assert stats["failed"] >= 1
    assert stats["issues_since_success"] == 0
    assert stats["health"] == "healthy"


@pytest.mark.parametrize("mode", ["dry_run"])
def test_dry_run_stays_healthy(mode: str) -> None:
    transport = Transport(TransportConfig(endpoint="http://127.0.0.1:9/1", mode=mode))
    try:
        transport.send({"event_id": "dry"})
        stats = transport.stats()
    finally:
        transport.close(0.1)
    assert stats["health"] == "healthy"
    assert stats["issues_since_success"] == 0
