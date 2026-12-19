from __future__ import annotations

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from strelton.observability.transport import Transport, TransportConfig


class _ResetHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        self.connection.close()


class _SlowHandler(BaseHTTPRequestHandler):
    delay = 0.3

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        time.sleep(type(self).delay)
        body = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _Server:
    def __init__(self, handler: type[BaseHTTPRequestHandler]) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/api/demo/envelope"

    def __enter__(self) -> _Server:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


def _send(config: TransportConfig) -> tuple[bool, dict[str, Any]]:
    transport = Transport(config)
    try:
        sent = transport.send({"event_id": "network-impairment", "message": "probe"})
        transport.flush(2.0)
        return sent, transport.stats()
    finally:
        transport.close(0.5)


def test_connection_reset_is_accounted_and_does_not_raise() -> None:
    with _Server(_ResetHandler) as server:
        sent, stats = _send(
            TransportConfig(
                endpoint=server.endpoint,
                mode="inline",
                timeout=0.2,
                max_retries=1,
                retry_budget=0.0,
                retry_budget_min=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
    assert sent is False
    assert stats["balanced"] is True
    assert stats["http_attempts"] >= 1
    assert stats["failed"] >= 1


def test_timeout_is_accounted_and_does_not_block_forever() -> None:
    with _Server(_SlowHandler) as server:
        started = time.monotonic()
        sent, stats = _send(
            TransportConfig(
                endpoint=server.endpoint,
                mode="inline",
                timeout=0.05,
                max_retries=1,
                retry_budget=0.0,
                retry_budget_min=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        elapsed = time.monotonic() - started
    assert sent is False
    assert elapsed < 1.5
    assert stats["balanced"] is True
    assert stats["http_attempts"] >= 1
    assert stats["failed"] >= 1
