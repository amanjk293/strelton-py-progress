from __future__ import annotations

import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

import strelton
from strelton.observability.transport import Transport, TransportConfig

DSN = "http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


class _Slow(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    delay = 0.3

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        self.rfile.read(length)
        time.sleep(type(self).delay)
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


def _server(delay: float) -> ThreadingHTTPServer:
    _Slow.delay = delay
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Slow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def _transport(endpoint: str, **options: Any) -> Transport:
    return Transport(
        TransportConfig(
            endpoint=endpoint,
            mode="thread",
            batch_size=1,
            client_reports=False,
            **options,
        )
    )


def test_flush_report_counts_filtered_events() -> None:
    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=lambda event: None,
        before_send=lambda event, hint: None,
        integrations=[],
        default_integrations=False,
    )
    strelton.capture_message("one")
    strelton.capture_message("two")
    report = strelton.flush_report(1.0)
    assert report["filtered"] == 2
    assert report["delivered"] == 0
    assert report["dropped"] == 0
    assert report["ok"] is True


def test_flush_report_is_not_ok_when_the_deadline_beats_the_endpoint() -> None:
    server = _server(2.0)
    transport = _transport(f"http://127.0.0.1:{server.server_address[1]}/1", timeout=10.0)
    try:
        for index in range(2):
            transport.send({"event_id": f"e{index}"})
        report = transport.flush_report(0.4)
    finally:
        transport.close(0.5)
        server.shutdown()
    assert report["ok"] is False
    assert report["timed_out"] is True
    assert report["flushed"] is False
    assert report["pending"] == 2
    assert report["delivered"] == 0


def test_flush_report_waits_for_a_slow_endpoint() -> None:
    server = _server(0.3)
    transport = _transport(f"http://127.0.0.1:{server.server_address[1]}/1", timeout=10.0)
    try:
        for index in range(2):
            transport.send({"event_id": f"e{index}"})
        report = transport.flush_report(5.0)
    finally:
        transport.close(0.5)
        server.shutdown()
    assert report["ok"] is True
    assert report["delivered"] == 2
    assert report["pending"] == 0
    assert report["timed_out"] is False


def test_flush_report_is_not_ok_while_events_sit_in_the_spool() -> None:
    with tempfile.TemporaryDirectory() as spool:
        transport = _transport(
            "http://127.0.0.1:9/1",
            timeout=0.2,
            max_retries=0,
            spool_dir=spool,
        )
        try:
            for index in range(2):
                transport.send({"event_id": f"e{index}"})
            report = transport.flush_report(2.0)
        finally:
            transport.close(0.5)
    assert report["ok"] is False
    assert report["flushed"] is False
    assert report["pending"] == 2
    assert report["spool_events"] == 2
    assert report["durable"] is True
    assert report["lossless"] is True
    assert report["delivered"] == 0


def test_close_report_includes_filtered() -> None:
    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=lambda event: None,
        before_send=lambda event, hint: None,
        integrations=[],
        default_integrations=False,
    )
    strelton.capture_message("one")
    report = strelton.close(0.5)
    assert report["filtered"] == 1
    assert report["delivered"] == 0
