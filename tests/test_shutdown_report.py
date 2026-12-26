from __future__ import annotations

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

import strelton

DEAD_DSN = "http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


class _Slow(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        time.sleep(1.0)
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args: object) -> None:
        return


@pytest.fixture(autouse=True)
def _clean() -> Any:
    strelton.close(0.2)
    yield
    strelton.close(0.2)


def test_stats_carries_the_shutdown_outcome_when_close_cannot_finish() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Slow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = server.server_address[1]
    assert (
        strelton.init(
            dsn="http://" + "bra_test_" + "f" * 24 + f"@127.0.0.1:{port}/1",
            mode="thread",
            batch_size=1,
            integrations=[],
            default_integrations=False,
        )
        is True
    )
    for index in range(5):
        strelton.capture_message(f"pending {index}")
    time.sleep(0.2)
    try:
        report = strelton.close(0.2)
    finally:
        server.shutdown()
    assert report["shutdown_incomplete"] is True
    assert report["durable"] is False
    assert report["lossless"] is False
    stats = strelton.stats()
    assert stats["final"] is True
    assert stats["shutdown_incomplete"] is True
    assert stats["shutdown_remaining"] == report["shutdown_remaining"] > 0
    assert stats["memory_only"] == report["memory_only"]
    assert stats["stopped"] is False


def test_stats_reports_a_clean_close_as_durable() -> None:
    assert (
        strelton.init(
            dsn=DEAD_DSN,
            dry_run=True,
            handler=lambda event: None,
            integrations=[],
            default_integrations=False,
        )
        is True
    )
    strelton.capture_message("delivered")
    report = strelton.close(1.0)
    assert report.get("shutdown_incomplete") is None
    stats = strelton.stats()
    assert stats["final"] is True
    assert stats.get("shutdown_incomplete") is None
    assert stats["stopped"] is True
    assert stats["lossless"] is True
