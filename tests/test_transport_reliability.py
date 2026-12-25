from __future__ import annotations

import base64
import gzip
import json
import logging
import random
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import strelton
from strelton.core.redaction import RedactionPolicy, Redactor
from strelton.observability.diskqueue import DiskQueue
from strelton.observability.transport import Priority, Transport, TransportConfig


class _Recorder(BaseHTTPRequestHandler):
    status = 200
    retry_after = ""
    requests: ClassVar[list[dict[str, Any]]] = []

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        type(self).requests.append(
            {
                "body": raw,
                "headers": dict(self.headers.items()),
            }
        )
        body = b"{}"
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        if type(self).retry_after:
            self.send_header("Retry-After", type(self).retry_after)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _Server:
    def __init__(self, status: int, retry_after: str = "") -> None:
        _Recorder.status = status
        _Recorder.retry_after = retry_after
        _Recorder.requests = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Recorder)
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

    @property
    def requests(self) -> list[dict[str, Any]]:
        return _Recorder.requests


class _SequenceRecorder(BaseHTTPRequestHandler):
    statuses: ClassVar[list[int]] = []
    retry_after = ""
    seen = 0
    requests: ClassVar[list[dict[str, Any]]] = []
    lock = threading.Lock()

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        with type(self).lock:
            index = min(type(self).seen, len(type(self).statuses) - 1)
            status = type(self).statuses[index]
            type(self).seen += 1
            type(self).requests.append({"body": raw, "status": status})
        body = b"{}"
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        if status == 429 and type(self).retry_after:
            self.send_header("Retry-After", type(self).retry_after)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _SequenceServer:
    def __init__(self, statuses: list[int], retry_after: str = "", port: int = 0) -> None:
        _SequenceRecorder.statuses = statuses
        _SequenceRecorder.retry_after = retry_after
        _SequenceRecorder.seen = 0
        _SequenceRecorder.requests = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), _SequenceRecorder)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return int(self.httpd.server_address[1])

    @property
    def requests(self) -> list[dict[str, Any]]:
        return _SequenceRecorder.requests

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.port}/api/demo/envelope"

    def __enter__(self) -> _SequenceServer:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


class _EnvelopeRecorder(BaseHTTPRequestHandler):
    mode = "accept"
    delay = 0.0
    strict_path = False
    requests: ClassVar[list[dict[str, Any]]] = []

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        if type(self).delay:
            time.sleep(type(self).delay)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        encoding = self.headers.get("Content-Encoding", "")
        content_type = self.headers.get("Content-Type", "")
        if encoding == "gzip":
            raw = gzip.decompress(raw)
        type(self).requests.append(
            {
                "path": self.path,
                "accept": self.headers.get("Accept", ""),
                "content_type": content_type,
                "encoding": encoding,
                "body": raw,
                "items": (
                    _parse_envelope(raw)
                    if content_type.startswith("application/x-strelton")
                    else []
                ),
                "item_headers": (
                    _parse_envelope_headers(raw)
                    if content_type.startswith("application/x-strelton")
                    else []
                ),
                "item_parts": (
                    _parse_envelope_parts(raw)
                    if content_type.startswith("application/x-strelton")
                    else []
                ),
            }
        )
        reject_envelope = type(self).mode == "reject_envelope" and content_type.startswith(
            "application/x-strelton"
        )
        reject_gzip = type(self).mode == "reject_gzip" and encoding == "gzip"
        reject_all = type(self).mode == "reject_all"
        status = 400 if reject_all or reject_envelope or reject_gzip else 200
        if type(self).strict_path and self.path.endswith("/"):
            status = 404
        body = b"{}"
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _parse_envelope_parts(
    raw: bytes,
) -> list[tuple[dict[str, Any], bytes]]:
    if b"\n" not in raw:
        return []
    position = raw.find(b"\n") + 1
    parts: list[tuple[dict[str, Any], bytes]] = []
    while position < len(raw):
        newline = raw.find(b"\n", position)
        if newline < 0:
            break
        try:
            header = json.loads(raw[position:newline])
        except json.JSONDecodeError:
            break
        position = newline + 1
        length = header.get("length")
        if length is None:
            end = raw.find(b"\n", position)
            if end < 0:
                end = len(raw)
            body = raw[position:end]
            position = min(end + 1, len(raw))
        else:
            size = int(length)
            body = raw[position : position + size]
            position += size
            if raw[position : position + 1] == b"\n":
                position += 1
        parts.append((header, body))
    return parts


def _parse_envelope(raw: bytes) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for header, body in _parse_envelope_parts(raw):
        if header.get("type") == "attachment":
            continue
        items.append(json.loads(body))
    return items


def _parse_envelope_headers(raw: bytes) -> list[dict[str, Any]]:
    return [header for header, _ in _parse_envelope_parts(raw)]


class _EnvelopeServer:
    def __init__(
        self,
        mode: str = "accept",
        delay: float = 0.0,
        strict_path: bool = False,
    ) -> None:
        _EnvelopeRecorder.mode = mode
        _EnvelopeRecorder.delay = delay
        _EnvelopeRecorder.strict_path = strict_path
        _EnvelopeRecorder.requests = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _EnvelopeRecorder)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/api/demo/envelope/"

    def __enter__(self) -> _EnvelopeServer:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    @property
    def requests(self) -> list[dict[str, Any]]:
        return _EnvelopeRecorder.requests


def _send(status: int, retries: int = 3) -> tuple[bool, dict[str, Any], int]:
    with _Server(status) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="inline",
                max_retries=retries,
                compress=False,
                client_reports=False,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            sent = transport.send({"event_id": "evt-1", "message": "hello"})
            stats = transport.stats()
        finally:
            transport.close()
        return sent, stats, len(server.requests)


def test_permanent_400_is_not_retried() -> None:
    sent, stats, requests = _send(400)
    assert sent is False
    assert requests == 1
    assert stats["retries"] == 0
    assert stats["failed"] == 1


def test_permanent_404_is_not_retried() -> None:
    sent, stats, requests = _send(404)
    assert sent is False
    assert requests == 1
    assert stats["retries"] == 0


def test_batch_permanent_400_attempts_every_event() -> None:
    with _EnvelopeServer(mode="reject_all") as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=10,
                wire_format="auto",
                max_retries=3,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            for index in range(10):
                assert transport.send({"event_id": f"evt-{index}"})
            transport.flush(5.0)
            stats = transport.stats()
        finally:
            transport.close()
        assert len(server.requests) == 12
        assert stats["attempted"] == 10
        assert stats["rejected"] == 10
        assert stats["never_attempted"] == 0
        assert stats["http_attempts"] == 12
        assert stats["failed"] == 10
        assert stats["retries"] == 0


def test_envelope_fallback_sends_raw_batch() -> None:
    with _EnvelopeServer(mode="reject_envelope") as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=10,
                wire_format="auto",
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            for index in range(10):
                assert transport.send({"event_id": f"evt-{index}"})
            assert transport.flush(5.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        assert stats["sent"] == 10
        assert len(server.requests) == 12


def test_at_exit_flushes_spool(tmp_path: Path) -> None:
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="at_exit",
                spool_dir=str(tmp_path),
            )
        )
        try:
            assert transport._spool_event({"event_id": "spooled"})
            assert transport.flush(5.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        assert stats["spool_events"] == 0
        assert [request["items"] for request in server.requests] == [[{"event_id": "spooled"}]]


def test_server_errors_are_retried() -> None:
    for status in (500, 502, 503, 504):
        sent, stats, requests = _send(status)
        assert sent is False
        assert requests == 4
        assert stats["retries"] == 3


def test_rate_limit_is_retried() -> None:
    sent, stats, requests = _send(429)
    assert sent is False
    assert requests == 4
    assert stats["retries"] == 3


def test_long_retry_after_stops_retrying() -> None:
    with _Server(429, retry_after="120") as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="inline",
                max_retries=3,
                client_reports=False,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            sent = transport.send({"event_id": "evt-1"})
            stats = transport.stats()
        finally:
            transport.close()
        assert sent is False
        assert len(server.requests) == 1
        assert stats["retries"] == 0
        assert stats["last_retry_after"] == 120.0
        assert stats["last_status"] == 429


def test_permanent_rejection_attempts_every_queued_event() -> None:
    with _EnvelopeServer(mode="reject_all") as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=10,
                wire_format="auto",
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            for index in range(1000):
                assert transport.send({"event_id": f"evt-{index}"})
            report = transport.flush_report(30.0)
            assert report["flushed"] is True
            assert report["ok"] is False
            stats = transport.stats()
        finally:
            transport.close()
        assert stats["attempted"] == 1000
        assert stats["rejected"] == 1000
        assert stats["never_attempted"] == 0
        assert stats["dropped"] == 0
        assert stats["http_attempts"] == 1002


def test_drop_oldest_keeps_queue_bounded() -> None:
    with _EnvelopeServer(delay=0.02) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                wire_format="event",
                max_queue=1,
                max_retries=0,
                queue_policy="drop_oldest",
                spool_on_overflow=False,
            )
        )
        try:
            for index in range(20):
                transport.send({"event_id": f"evt-{index}"})
            report = transport.flush_report(10.0)
            assert report["flushed"] is True
            assert report["ok"] is False
            stats = transport.stats()
        finally:
            transport.close()
        assert stats["queue_policy"] == "drop_oldest"
        assert stats["dropped"] > 0
        assert stats["attempted"] + stats["never_attempted"] == 20


def test_enqueue_timeout_applies_backpressure() -> None:
    with _EnvelopeServer(delay=0.02) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                wire_format="event",
                max_queue=1,
                max_retries=0,
                enqueue_timeout=0.5,
            )
        )
        try:
            for index in range(10):
                assert transport.send({"event_id": f"evt-{index}"})
            assert transport.flush(10.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        assert stats["dropped"] == 0
        assert stats["sent"] == 10


def test_finalizer_runs_once_across_retries() -> None:
    with _SequenceServer([500, 200]) as server:
        calls: list[str] = []

        def finalize(event: dict[str, Any]) -> dict[str, Any]:
            calls.append(str(event["event_id"]))
            prepared = dict(event)
            prepared["message"] = "finalized"
            return prepared

        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                max_retries=3,
                base_backoff=0.01,
                max_backoff=0.02,
                compress=False,
                finalize=finalize,
            )
        )
        try:
            assert transport.send({"event_id": "evt-1", "message": "raw"})
            assert transport.flush(10.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        assert calls == ["evt-1"]
        assert stats["sent"] == 1
        assert any(b"finalized" in request["body"] for request in server.requests)


def test_finalizer_runs_off_capture_thread() -> None:
    threads: list[str] = []

    def finalize(event: dict[str, Any]) -> dict[str, Any]:
        threads.append(threading.current_thread().name)
        return event

    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                finalize=finalize,
            )
        )
        try:
            assert transport.send({"event_id": "evt-1"})
            assert transport.flush(10.0) is True
        finally:
            transport.close()
    assert threads
    assert threads[0] != threading.current_thread().name


def test_spool_persists_only_finalized_events(tmp_path: Path) -> None:
    def finalize(event: dict[str, Any]) -> dict[str, Any]:
        prepared = dict(event)
        prepared["message"] = str(prepared["message"]).replace("hunter2", "[Filtered]")
        return prepared

    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:9",
            mode="thread",
            spool_dir=tmp_path,
            finalize=finalize,
        )
    )
    try:
        assert transport._spool_event({"event_id": "evt-1", "message": "password=hunter2"})
    finally:
        transport.close()
    contents = b"".join(path.read_bytes() for path in tmp_path.rglob("*") if path.is_file())
    assert b"hunter2" not in contents
    assert b"[Filtered]" in contents


def test_success_is_sent_once() -> None:
    sent, stats, requests = _send(200)
    assert sent is True
    assert requests == 1
    assert stats["sent"] == 1
    assert stats["retries"] == 0


def test_init_dedupe_window_zero_disables_suppression(monkeypatch: Any) -> None:
    monkeypatch.delenv("STRELTON_DEDUPE_WINDOW", raising=False)
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        dedupe_window=0,
    )
    try:
        for _ in range(100):
            strelton.capture_exception(ValueError("same failure"))
    finally:
        strelton.close()
    assert len(events) == 100


def test_init_dedupe_window_default_sends_repeats(monkeypatch: Any) -> None:
    monkeypatch.delenv("STRELTON_DEDUPE_WINDOW", raising=False)
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
    )
    try:
        for _ in range(100):
            strelton.capture_exception(ValueError("same failure"))
    finally:
        strelton.close()
    assert len(events) == 100


def test_init_dedupe_window_opt_in_suppresses(monkeypatch: Any) -> None:
    monkeypatch.delenv("STRELTON_DEDUPE_WINDOW", raising=False)
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        dedupe_window=60,
    )
    try:
        for _ in range(100):
            strelton.capture_exception(ValueError("same failure"))
    finally:
        strelton.close()
    assert len(events) == 1


def test_email_is_redacted_in_messages(monkeypatch: Any) -> None:
    monkeypatch.delenv("STRELTON_DEDUPE_WINDOW", raising=False)
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        dedupe_window=0,
    )
    try:
        strelton.capture_message("contact alice@example.com about the invoice")
    finally:
        strelton.close()
    serialized = json.dumps(events)
    assert "alice@example.com" not in serialized
    assert "[Filtered]" in serialized


def test_redactor_handles_email_without_entropy() -> None:
    redactor = Redactor(RedactionPolicy(entropy=False))
    assert redactor.redact("mail alice@example.com now") == "mail [Filtered] now"


def test_batches_into_gzip_envelopes() -> None:
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=2,
                batch_size=5,
                compress=True,
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            for index in range(20):
                assert transport.send({"event_id": f"evt-{index}", "message": str(index)})
            assert transport.flush(10.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        envelopes = [
            request
            for request in server.requests
            if request["content_type"].startswith("application/x-strelton")
        ]
        assert envelopes
        assert all(request["encoding"] == "gzip" for request in envelopes)
        items = [item for request in envelopes for item in request["items"]]
        assert len(items) == 20
        assert stats["sent"] == 20
        assert stats["queued"] == 0


def test_envelope_items_use_standard_telemetry_types() -> None:
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=10,
                compress=False,
                wire_format="envelope",
                adaptive_batching=False,
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        events = [
            {"event_id": "err", "event_type": "exception", "type": "ValueError"},
            {"event_id": "txn", "event_type": "transaction"},
            {"event_id": "span", "event_type": "span"},
            {"event_id": "session", "event_type": "session"},
            {"event_id": "check", "event_type": "job", "type": "check_in"},
            {"event_id": "profile", "event_type": "profile"},
            {"event_id": "replay", "event_type": "replay_event"},
        ]
        try:
            for event in events:
                assert transport.send(event)
            assert transport.flush(10.0) is True
        finally:
            transport.close()
        headers = [header for request in server.requests for header in request["item_headers"]]
        assert [header["type"] for header in headers] == [
            "event",
            "transaction",
            "span",
            "session",
            "check_in",
            "profile",
            "replay_event",
        ]
        assert all(header["length"] > 0 for header in headers)


def test_envelope_normalizes_sessions_and_check_ins() -> None:
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=10,
                compress=False,
                wire_format="envelope",
                adaptive_batching=False,
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        events = [
            {
                "event_id": "session-1",
                "event_type": "session",
                "session_id": "sid-123",
                "name": "checkout",
                "mode": "request",
                "status": "errored",
                "duration": 2.5,
                "errors": 0,
                "timestamp": 1700000000.0,
                "release": "1.2.3",
                "environment": "production",
                "process": {"process_id": "process-1"},
            },
            {
                "event_id": "check-in-1",
                "type": "check_in",
                "event_type": "job",
                "check_in_id": "check-1",
                "monitor_slug": "nightly",
                "status": "ok",
                "duration": 1.5,
                "check_in_environment": "production",
                "release": "1.2.3",
            },
        ]
        try:
            for event in events:
                assert transport.send(event)
            assert transport.flush(10.0) is True
        finally:
            transport.close()
        envelopes = [
            request
            for request in server.requests
            if request["content_type"].startswith("application/x-strelton")
        ]
        assert len(envelopes) == 1
        session, check_in = envelopes[0]["items"]
        assert session["sid"] == "sid-123"
        assert session["did"] == "process-1"
        assert session["init"] is True
        assert session["status"] == "exited"
        assert session["errors"] == 1
        assert session["duration"] == 2.5
        assert session["timestamp"] == "2023-11-14T22:13:20.000000Z"
        assert session["started"] == "2023-11-14T22:13:17.500000Z"
        assert session["attrs"] == {
            "release": "1.2.3",
            "environment": "production",
        }
        assert check_in["environment"] == "production"
        assert check_in["release"] == "1.2.3"


def test_envelope_attachment_items_preserve_binary_payload() -> None:
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=10,
                compress=False,
                wire_format="envelope",
                adaptive_batching=False,
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        payload = b"attachment\x00payload\nsecond line"
        events = [
            {
                "event_id": "with-attachment",
                "event_type": "exception",
                "attachments": [
                    {
                        "name": "../private.txt",
                        "content_type": "text/plain",
                        "size": len(payload),
                        "sha256": "abc",
                        "data": base64.b64encode(payload).decode("ascii"),
                    }
                ],
            },
            {
                "event_id": "metadata-only",
                "event_type": "message",
                "attachments": [
                    {
                        "name": "metadata.txt",
                        "content_type": "text/plain",
                        "size": 4,
                        "sha256": "def",
                    }
                ],
            },
        ]
        try:
            for event in events:
                assert transport.send(event)
            assert transport.flush(10.0) is True
        finally:
            transport.close()
        envelopes = [
            request
            for request in server.requests
            if request["content_type"].startswith("application/x-strelton")
        ]
        assert len(envelopes) == 1
        headers = envelopes[0]["item_headers"]
        assert [header["type"] for header in headers] == [
            "event",
            "attachment",
            "event",
        ]
        attachment_header, attachment_body = envelopes[0]["item_parts"][1]
        assert attachment_header["filename"] == "private.txt"
        assert attachment_header["content_type"] == "text/plain"
        assert attachment_header["length"] == len(payload)
        assert attachment_body == payload
        assert "attachments" not in envelopes[0]["items"][0]
        assert envelopes[0]["items"][1]["attachments"][0]["name"] == "metadata.txt"


def test_envelope_fallback_keeps_raw_event_receivers_working() -> None:
    with _EnvelopeServer(mode="reject_envelope") as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=5,
                wire_format="auto",
                compress=True,
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            for index in range(20):
                assert transport.send({"event_id": f"evt-{index}", "message": str(index)})
            assert transport.flush(10.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        raw = [
            request for request in server.requests if request["content_type"] == "application/json"
        ]
        assert len(raw) == 20
        assert stats["sent"] == 20
        assert stats["retries"] == 0


def test_gzip_falls_back_to_plain_envelope() -> None:
    with _EnvelopeServer(mode="reject_gzip") as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=5,
                compress=True,
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            for index in range(20):
                assert transport.send({"event_id": f"evt-{index}", "message": str(index)})
            assert transport.flush(10.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        envelopes = [
            request
            for request in server.requests
            if request["content_type"].startswith("application/x-strelton")
        ]
        assert any(request["encoding"] == "gzip" for request in envelopes)
        assert any(request["encoding"] == "" for request in envelopes)
        assert stats["sent"] == 20


def test_overflow_spools_and_drains(tmp_path: Path) -> None:
    with _EnvelopeServer(delay=0.01) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                wire_format="event",
                max_queue=1,
                max_retries=0,
                spool_dir=str(tmp_path),
            )
        )
        try:
            for index in range(50):
                assert transport.send({"event_id": f"evt-{index}", "message": str(index)})
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                before = transport.stats()
                if before["spooled"]:
                    break
                time.sleep(0.01)
            assert before["spooled"] > 0
            assert transport.flush(10.0) is True
            after = transport.stats()
        finally:
            transport.close()
        assert after["sent"] == 50
        assert after["dropped"] == 0
        assert after["spool_events"] == 0


def test_spooled_events_drain_on_start(tmp_path: Path) -> None:
    queue = DiskQueue(str(tmp_path), fsync=False)
    queue.enqueue({"event_id": "pending", "message": "pending"})
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                wire_format="event",
                max_retries=0,
                spool_dir=str(tmp_path),
            )
        )
        try:
            assert transport.flush(10.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        assert stats["sent"] == 1
        assert stats["spool_events"] == 0


def test_flush_drains_under_slow_receiver() -> None:
    with _EnvelopeServer(delay=0.02) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=4,
                batch_size=20,
                max_queue=5000,
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            for index in range(1000):
                assert transport.send({"event_id": f"evt-{index}", "message": str(index)})
            assert transport.flush(20.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        assert stats["sent"] == 1000
        assert stats["queued"] == 0
        assert stats["spool_events"] == 0


def test_spool_overflow_is_not_duplicated(tmp_path: Path) -> None:
    with _EnvelopeServer(delay=0.005) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=4,
                batch_size=5,
                max_queue=10,
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
                spool_dir=str(tmp_path),
            )
        )
        try:
            for index in range(200):
                assert transport.send({"event_id": f"evt-{index}", "message": str(index)})
            assert transport.flush(20.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        delivered = sum(
            len(request["items"]) or (1 if request["body"] else 0) for request in server.requests
        )
        assert stats["sent"] == 200
        assert stats["dropped"] == 0
        assert stats["spooled"] > 0
        assert delivered == 200


def test_envelope_uses_standard_path_and_accept() -> None:
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=2,
                max_retries=0,
            )
        )
        try:
            for index in range(2):
                assert transport.send({"event_id": f"evt-{index}"})
            assert transport.flush(5.0) is True
        finally:
            transport.close()
        envelopes = [
            request
            for request in server.requests
            if request["content_type"].startswith("application/x-strelton")
        ]
        assert envelopes
        assert all(request["path"] == "/api/demo/envelope/" for request in envelopes)
        assert all(request["accept"] == "application/x-strelton-envelope" for request in envelopes)


def test_envelope_falls_back_to_no_slash_path() -> None:
    with _EnvelopeServer(strict_path=True) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=2,
                max_retries=0,
            )
        )
        try:
            for index in range(2):
                assert transport.send({"event_id": f"evt-{index}"})
            assert transport.flush(5.0) is True
            stats = transport.stats()
        finally:
            transport.close()
        paths = [request["path"] for request in server.requests]
        assert "/api/demo/envelope/" in paths
        assert "/api/demo/envelope" in paths
        assert stats["sent"] == 2
        assert stats["last_status"] == 200


def test_flush_report_is_structured_and_bounded() -> None:
    with _EnvelopeServer(delay=0.1) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                wire_format="event",
                max_queue=10,
                max_retries=0,
            )
        )
        try:
            for index in range(20):
                transport.send({"event_id": f"evt-{index}"})
            report = transport.flush_report(0.01)
        finally:
            transport.close(1.0)
        assert report["flushed"] is False
        assert report["remaining"] > 0
        assert report["timed_out"] is True


def test_client_report_carries_drop_reasons() -> None:
    with _EnvelopeServer(delay=0.02) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                wire_format="event",
                max_queue=1,
                max_retries=0,
                client_reports=True,
                spool_on_overflow=False,
            )
        )
        try:
            for index in range(20):
                transport.send({"event_id": f"evt-{index}"})
            report = transport.flush_report(10.0)
            stats = transport.stats()
        finally:
            transport.close()
        assert report["flushed"] is True
        assert report["drop_reasons"]["queue_overflow"] > 0
        assert stats["client_reports_sent"] >= 1
        reports = [
            item
            for request in server.requests
            for item in request["items"]
            if isinstance(item, dict) and "discarded_events" in item
        ]
        assert reports
        assert any(
            event["reason"] == "queue_overflow"
            for report in reports
            for event in report["discarded_events"]
        )


def test_attachment_metadata_is_redacted(monkeypatch: Any) -> None:
    monkeypatch.delenv("STRELTON_DEDUPE_WINDOW", raising=False)
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        dedupe_window=0,
    )
    try:
        strelton.add_attachment(b"payload", filename="alice@example.com.txt")
        strelton.capture_message("attachment privacy")
    finally:
        strelton.close()
    assert events
    attachments = json.dumps(events[0].get("attachments"))
    assert "alice@example.com" not in attachments
    assert "[Filtered]" in attachments


def test_ten_thousand_randomized_events_reach_server_exactly_once() -> None:
    randomizer = random.Random(20261213)
    total = 10_000
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                max_queue=total * 2,
                batch_size=50,
                workers=2,
                wire_format="envelope",
                compress=False,
                max_retries=0,
                timeout=5.0,
            )
        )
        try:
            for _ in range(total):
                event = {
                    "event_id": f"{randomizer.getrandbits(64):016x}",
                    "message": "x" * randomizer.randint(1, 50),
                }
                priority = Priority.ERROR if randomizer.random() < 0.2 else Priority.DEFAULT
                assert transport.send(event, priority) is True
            assert transport.flush(120.0) is True
            stats = transport.stats()
            received = sum(len(request["items"]) for request in server.requests)
            assert stats["generated"] == total
            assert stats["sent"] == total
            assert stats["dropped"] == 0
            assert stats["balanced"] is True
            assert received == total
        finally:
            transport.close(timeout=1.0)


def test_retryable_failure_preserves_events_and_recovers() -> None:
    for status in (429, 503):
        with _SequenceServer([status, status, 200], retry_after="0.05") as server:
            transport = Transport(
                TransportConfig(
                    endpoint=server.endpoint,
                    mode="thread",
                    workers=2,
                    batch_size=10,
                    wire_format="event",
                    max_retries=0,
                    breaker_threshold=100,
                    base_backoff=0.001,
                    max_backoff=0.002,
                )
            )
            try:
                for index in range(100):
                    assert transport.send({"event_id": f"evt-{index}"})
                report = transport.flush_report(15.0)
                stats = transport.stats()
            finally:
                transport.close()
        assert report["ok"] is True, (status, report)
        assert report["delivered"] == 100
        assert report["pending"] == 0
        assert report["dropped"] == 0
        assert stats["sent"] == 100
        assert stats["retries"] == 0
        assert sum(1 for request in server.requests if request["status"] == 200) == 100


def test_unreachable_sink_does_not_burn_the_flush_deadline(tmp_path: Path) -> None:
    """A refused connection cannot be fixed by retrying, so shutdown must not wait it out."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    transport = Transport(
        TransportConfig(
            endpoint=f"http://127.0.0.1:{port}/api/demo/envelope",
            mode="thread",
            workers=2,
            batch_size=10,
            wire_format="event",
            max_retries=5,
            breaker_threshold=100,
            base_backoff=0.05,
            max_backoff=0.1,
            spool_dir=str(tmp_path),
        )
    )
    try:
        assert transport.send({"event_id": "evt-unreachable"})
        started = time.monotonic()
        report = transport.flush_report(8.0)
        elapsed = time.monotonic() - started
    finally:
        transport.close()
    assert elapsed < 4.0, elapsed
    assert report["dropped"] == 0
    assert report["spool_events"] >= 1


def test_close_does_not_wait_out_the_worker_poll() -> None:
    """Stop has to wake workers parked in queue.get, not let their poll interval expire."""
    with _SequenceServer([200]) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=4,
                batch_size=10,
                wire_format="event",
            )
        )
        try:
            assert transport.send({"event_id": "evt-close"})
            assert transport.flush(5.0) is True
            started = time.monotonic()
            transport.close()
            elapsed = time.monotonic() - started
        finally:
            transport.close()
    assert elapsed < 0.15, elapsed


def test_dead_sink_preserves_events_until_destination_returns(tmp_path: Path) -> None:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    endpoint = f"http://127.0.0.1:{port}/api/demo/envelope"
    transport = Transport(
        TransportConfig(
            endpoint=endpoint,
            mode="thread",
            workers=2,
            batch_size=10,
            wire_format="event",
            max_retries=0,
            breaker_threshold=100,
            spool_dir=str(tmp_path),
        )
    )
    try:
        for index in range(100):
            assert transport.send({"event_id": f"evt-{index}"})
        down = transport.flush_report(0.5)
        assert down["ok"] is False
        assert down["delivered"] == 0
        assert down["pending"] == 100
        assert down["dropped"] == 0
        with _SequenceServer([200], port=port) as server:
            up = transport.flush_report(15.0)
            stats = transport.stats()
        assert up["ok"] is True, up
        assert up["delivered"] == 100
        assert up["pending"] == 0
        assert up["dropped"] == 0
        assert stats["sent"] == 100
        assert sum(1 for request in server.requests if request["status"] == 200) == 100
    finally:
        transport.close()


def test_shutdown_preserves_configured_spool(tmp_path: Path) -> None:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = int(sock.getsockname()[1])
    sock.close()
    transport = Transport(
        TransportConfig(
            endpoint=f"http://127.0.0.1:{port}/api/demo/envelope",
            mode="thread",
            workers=1,
            batch_size=10,
            wire_format="event",
            max_retries=0,
            breaker_threshold=100,
            spool_dir=str(tmp_path),
        )
    )
    for index in range(20):
        assert transport.send({"event_id": f"evt-{index}"})
    result = transport.close(0.5)
    assert result["spool_preserved"] == 20
    assert result["shutdown_remaining"] == 20
    assert DiskQueue(str(tmp_path), fsync=False).stats()["events"] == 20


def test_batching_stays_efficient_under_load() -> None:
    with _EnvelopeServer(delay=0.002) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=4,
                batch_size=64,
                max_queue=10000,
                max_retries=0,
            )
        )
        try:
            for index in range(5000):
                assert transport.send({"event_id": f"evt-{index}"})
            report = transport.flush_report(20.0)
            stats = transport.stats()
        finally:
            transport.close()
        assert report["ok"] is True
        assert stats["events_per_request"] >= 50
        assert stats["http_attempts"] < 100


def test_default_wire_format_uses_envelope_for_single_event() -> None:
    with _EnvelopeServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="inline",
                compress=False,
                client_reports=False,
            )
        )
        try:
            assert transport.send({"event_id": "solo"}) is True
        finally:
            transport.close()
        assert len(server.requests) == 1
        request = server.requests[0]
        assert request["content_type"].startswith("application/x-strelton")
        assert request["items"] == [{"event_id": "solo"}]


def test_stats_expose_health_and_breaker_state() -> None:
    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:1/e",
            mode="inline",
            timeout=0.2,
            max_retries=0,
            breaker_threshold=100,
            client_reports=False,
        )
    )
    try:
        assert transport.send({"event_id": "x"}) is False
        stats = transport.stats()
    finally:
        transport.close(timeout=0.1)
    assert stats["health"] == "degraded"
    assert stats["breaker_state"] == "closed"
    assert "health_reason" in stats


def test_client_reports_are_on_by_default() -> None:
    assert TransportConfig(endpoint="http://127.0.0.1:1/e").client_reports is True


def test_outage_backlog_survives_close_and_restart(tmp_path: Path) -> None:
    for attempt in range(3):
        spool = tmp_path / f"run-{attempt}"
        dead = Transport(
            TransportConfig(
                endpoint="http://127.0.0.1:1/api/demo/envelope",
                mode="thread",
                workers=1,
                batch_size=64,
                max_queue=10000,
                max_retries=0,
                base_backoff=0.001,
                max_backoff=0.002,
                spool_dir=str(spool),
                client_reports=False,
            )
        )
        try:
            for index in range(10000):
                assert dead.send({"event_id": f"evt-{index}"})
        finally:
            closed = dead.close(5.0)
        assert closed["spool_preserved"] == 10000, closed
        assert closed["durable"] is True, closed
        assert closed["memory_only"] == 0, closed
        assert closed["dropped"] == 0, closed

        with _EnvelopeServer() as server:
            live = Transport(
                TransportConfig(
                    endpoint=server.endpoint,
                    mode="thread",
                    workers=4,
                    batch_size=64,
                    max_retries=0,
                    spool_dir=str(spool),
                    client_reports=False,
                )
            )
            try:
                before = live.stats()
                assert before["spool_recovered"] == 10000, before
                assert before["total"] == 10000, before
                assert before["pending"] == 10000, before
                assert before["balanced"] is True, before
                assert live.flush(30.0) is True
                stats = live.stats()
            finally:
                live.close(5.0)
            delivered = [
                item["event_id"] for request in server.requests for item in request["items"]
            ]
        assert len(delivered) == 10000, len(delivered)
        assert len(set(delivered)) == 10000
        assert stats["spool_events"] == 0
        assert stats["spool_recovered"] == 10000
        assert stats["total"] == 10000
        assert stats["pending"] == 0
        assert stats["balanced"] is True
        assert stats["dropped"] == 0


def test_outage_without_spool_counts_discarded_events() -> None:
    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:1/api/demo/envelope",
            mode="thread",
            workers=1,
            batch_size=64,
            max_queue=1000,
            max_retries=0,
            spool_on_overflow=False,
            client_reports=False,
        )
    )
    try:
        for index in range(1000):
            assert transport.send({"event_id": f"evt-{index}"})
        report = transport.flush_report(0.2)
        assert report["durable"] is False
        assert report["memory_only"] > 0
        assert report["lossless"] is False
        closed = transport.close(5.0)
    finally:
        pass
    assert closed["spool_preserved"] == 0
    assert closed["memory_only"] > 0
    assert closed["dropped"] == 1000
    assert closed["durable"] is False


def test_overflow_handoff_does_not_block_the_caller(tmp_path: Path) -> None:
    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:1/api/demo/envelope",
            mode="thread",
            workers=1,
            batch_size=1,
            max_queue=1,
            max_retries=0,
            spool_dir=str(tmp_path),
            client_reports=False,
        )
    )
    try:
        started = time.monotonic()
        for index in range(5000):
            assert transport.send({"event_id": f"evt-{index}"})
        elapsed = time.monotonic() - started
        assert elapsed < 2.0, elapsed
    finally:
        transport.close(5.0)


def test_successful_flush_reports_zero_pending_and_in_flight() -> None:
    with _EnvelopeServer(delay=0.002) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=2,
                batch_size=10,
                max_retries=0,
                client_reports=False,
            )
        )
        try:
            for index in range(200):
                assert transport.send({"event_id": f"evt-{index}"})
            report = transport.flush_report(10.0)
            stats = transport.stats()
        finally:
            transport.close()
        assert report["ok"] is True, report
        assert report["pending"] == 0, report
        assert report["active"] == 0, report
        assert stats["pending"] == 0
        assert stats["in_flight"] == 0
        assert stats["queued"] == 0


def test_send_accounting_is_exact_when_queue_is_full(tmp_path: Path) -> None:
    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:1/api/demo/envelope",
            mode="thread",
            workers=1,
            batch_size=1,
            max_queue=10,
            max_retries=0,
            base_backoff=0.001,
            max_backoff=0.002,
            spool_dir=str(tmp_path / "accounting"),
            spool_on_overflow=False,
            client_reports=False,
        )
    )
    try:
        for index in range(1000):
            transport.send({"event_id": f"accounting-{index}"})
        stats = transport.stats()
    finally:
        transport.close(0.2)
    assert stats["generated"] == 1000
    assert stats["admitted"] + stats["rejected"] == 1000
    assert stats["queue_admitted"] + stats["queue_rejected"] == 1000
    assert stats["send_balanced"] is True


def test_drop_oldest_accounting_keeps_generated_balanced() -> None:
    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:1/api/demo/envelope",
            mode="thread",
            workers=1,
            batch_size=1,
            max_queue=10,
            max_retries=0,
            base_backoff=0.001,
            max_backoff=0.002,
            spool_on_overflow=False,
            queue_policy="drop_oldest",
            client_reports=False,
        )
    )
    try:
        for index in range(1000):
            transport.send({"event_id": f"oldest-{index}"})
        stats = transport.stats()
    finally:
        transport.close(0.2)
    assert stats["generated"] == 1000
    assert stats["admitted"] + stats["rejected"] == 1000
    assert stats["send_balanced"] is True
    assert stats["dropped"] > 0


def _threaded(endpoint: str, **overrides: Any) -> Transport:
    options: dict[str, Any] = {
        "endpoint": endpoint,
        "mode": "thread",
        "workers": 1,
        "max_retries": 5,
        "client_reports": False,
        "base_backoff": 0.02,
        "max_backoff": 0.2,
    }
    options.update(overrides)
    return Transport(TransportConfig(**options))


def test_flush_stops_waiting_after_the_retry_window_on_server_errors() -> None:
    with _Server(500) as server:
        transport = _threaded(server.endpoint, retry_window=1.0)
        try:
            transport.send({"event_id": "evt-1"})
            started = time.monotonic()
            report = transport.flush_report(timeout=10.0)
            elapsed = time.monotonic() - started
        finally:
            transport.close(timeout=0.5)
        assert elapsed < 3.0, elapsed
        assert report["flushed"] is False
        assert server.requests


def test_flush_stops_waiting_while_a_rate_limit_is_in_force() -> None:
    with _Server(429, retry_after="1") as server:
        transport = _threaded(server.endpoint, retry_window=1.0)
        try:
            transport.send({"event_id": "evt-1"})
            started = time.monotonic()
            report = transport.flush_report(timeout=10.0)
            elapsed = time.monotonic() - started
        finally:
            transport.close(timeout=0.5)
        assert elapsed < 3.0, elapsed
        assert report["flushed"] is False


def test_a_healthy_collector_is_still_awaited() -> None:
    with _Server(200) as server:
        transport = _threaded(server.endpoint, retry_window=1.0)
        try:
            transport.send({"event_id": "evt-1"})
            report = transport.flush_report(timeout=5.0)
        finally:
            transport.close(timeout=0.5)
        assert report["flushed"] is True
        assert report["ok"] is True
        assert server.requests


def test_zero_window_keeps_the_old_wait_forever_behaviour() -> None:
    with _Server(500) as server:
        transport = _threaded(server.endpoint, retry_window=0.0, max_retries=0)
        try:
            transport.send({"event_id": "evt-1"})
            started = time.monotonic()
            transport.flush_report(timeout=1.0)
            elapsed = time.monotonic() - started
        finally:
            transport.close(timeout=0.5)
        assert elapsed >= 0.9


class _AuthRecorder(BaseHTTPRequestHandler):
    status = 401
    requests: ClassVar[list[int]] = []

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        self.rfile.read(length)
        type(self).requests.append(int(self.headers.get("X-Strelton-Key", "") == "good"))
        body = b"{}"
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _AuthServer:
    def __init__(self) -> None:
        _AuthRecorder.status = 401
        _AuthRecorder.requests = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _AuthRecorder)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/api/demo/envelope"

    def __enter__(self) -> _AuthServer:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


def test_rejected_key_warns_once_and_recovers_after_the_key_is_fixed(
    caplog: Any,
) -> None:
    with _AuthServer() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                key="bad",
                mode="inline",
                max_retries=0,
                compress=False,
                client_reports=False,
            )
        )
        try:
            with caplog.at_level(logging.WARNING, logger="strelton.transport"):
                assert transport.send({"event_id": "a", "message": "one"}) is False
                assert transport.send({"event_id": "b", "message": "two"}) is False
                blocked = transport.stats()
                _AuthRecorder.status = 200
                assert transport.send({"event_id": "c", "message": "three"}) is True
                recovered = transport.stats()
                _AuthRecorder.status = 401
                assert transport.send({"event_id": "d", "message": "four"}) is False
                rearmed = transport.stats()
        finally:
            transport.close()
    warnings = [r.message for r in caplog.records if "rejected the key" in r.message]
    assert len(warnings) == 2, warnings
    assert blocked["auth_rejected"] == 2
    assert blocked["auth_blocked"] is True
    assert blocked["health_reason"] == "auth_rejected"
    assert recovered["auth_blocked"] is False
    assert recovered["auth_recovered"] == 1
    assert recovered["health_reason"] != "auth_rejected"
    assert recovered["auth_rejected"] == 2
    assert rearmed["auth_blocked"] is True
