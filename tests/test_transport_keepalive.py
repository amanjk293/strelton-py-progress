from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

from strelton.observability.transport import Transport, TransportConfig


class _KeepAliveRecorder(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    requests: ClassVar[list[dict[str, Any]]] = []

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        type(self).requests.append({"connection": self.headers.get("Connection", "")})
        body = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _KeepAliveServer:
    def __init__(self) -> None:
        _KeepAliveRecorder.requests = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _KeepAliveRecorder)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def requests(self) -> list[dict[str, Any]]:
        return _KeepAliveRecorder.requests

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/api/demo/envelope"

    def __enter__(self) -> _KeepAliveServer:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


def test_transport_reuses_http_connections() -> None:
    with _KeepAliveServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                batch_window=0.0,
                reuse_connections=True,
                max_retries=0,
            )
        )
        try:
            for index in range(3):
                assert transport.send({"event_id": f"keepalive-{index}"})
            assert transport.flush(5.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        assert len(server.requests) == 3
        assert stats["connections_opened"] == 1, stats
        assert stats["connection_reuses"] == 2, stats


def test_transport_can_disable_connection_reuse() -> None:
    with _KeepAliveServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                batch_window=0.0,
                reuse_connections=False,
                max_retries=0,
            )
        )
        try:
            for index in range(2):
                assert transport.send({"event_id": f"no-reuse-{index}"})
            assert transport.flush(5.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        assert len(server.requests) == 2
        assert stats["connections_opened"] == 0, stats
        assert stats["connection_reuses"] == 0, stats
