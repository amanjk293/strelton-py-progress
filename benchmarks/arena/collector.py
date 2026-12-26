from __future__ import annotations

import base64
import contextlib
import gzip
import json
import os
import socket
import threading
import time
import zlib
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MODES = ("ok", "slow", "rate_limit", "server_error", "closed", "garbage", "recover")


@dataclass
class Record:
    seq: int
    at: float
    path: str
    method: str
    status: int
    headers: dict[str, str]
    body: bytes

    def as_dict(self) -> dict[str, Any]:
        encoding = self.headers.get("content-encoding", "").lower()
        body = self.body
        if "gzip" in encoding:
            with contextlib.suppress(OSError):
                body = gzip.decompress(body)
        elif "deflate" in encoding:
            with contextlib.suppress(zlib.error):
                body = zlib.decompress(body)
        return {
            "seq": self.seq,
            "at": self.at,
            "path": self.path,
            "method": self.method,
            "status": self.status,
            "headers": self.headers,
            "content_encoding": encoding,
            "wire_bytes": len(self.body),
            "json_bytes": len(body),
            "body_b64": base64.b64encode(body).decode("ascii"),
        }


@dataclass
class Recorder:
    mode: str = "ok"
    delay_ms: int = 0
    records: list[Record] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)
    counter: int = 0
    attempts: int = 0
    fail_first: int = 2
    started_at: float = field(default_factory=time.time)

    def next_seq(self) -> int:
        with self.lock:
            self.counter += 1
            return self.counter

    def note_attempt(self) -> int:
        with self.lock:
            self.attempts += 1
            return self.attempts

    def add(self, record: Record) -> None:
        with self.lock:
            self.records.append(record)

    def snapshot(self) -> list[dict[str, Any]]:
        with self.lock:
            items = list(self.records)
        return [item.as_dict() for item in items]

    def dump(self, path: Path) -> int:
        items = self.snapshot()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as handle:
            for item in items:
                handle.write(json.dumps(item) + "\n")
        return len(items)


NR_CONNECT = json.dumps(
    {
        "return_value": {
            "agent_run_id": 1,
            "data_report_period": 5,
            "transaction_name_filters": [],
            "url_rules": [],
            "metric_name_rules": [],
            "error_collector": {
                "enabled": True,
                "capture_attributes": [],
                "ignore_classes": [],
                "ignore_messages": {},
                "expected_classes": [],
                "expected_messages": {},
                "expected_status_codes": [],
            },
            "transaction_tracer": {
                "enabled": True,
                "transaction_threshold": "apdex_f",
                "record_sql": "obfuscated",
                "stack_trace_threshold": 0.5,
                "explain_enabled": True,
                "explain_threshold": 0.5,
            },
            "cross_process_id": "1#2",
            "encoding_key": "arenakey",
            "trusted_account_ids": [1],
            "trusted_account_key": "1",
            "sampling_target": 10,
            "sampling_target_period_in_seconds": 60,
            "event_harvest_config": {
                "report_period_ms": 5000,
                "harvest_limits": {
                    "analytic_event_data": 1,
                    "custom_event_data": 1,
                    "error_event_data": 1,
                    "log_event_data": 1,
                    "span_event_data": 1,
                },
            },
        }
    }
).encode("utf-8")


def _status_for(mode: str) -> tuple[int, bytes, dict[str, str]]:
    headers = {"Content-Type": "application/json"}
    if mode == "rate_limit":
        headers["Retry-After"] = "1"
        return 429, b'{"detail":"rate limited"}', headers
    if mode == "server_error":
        return 500, b'{"detail":"boom"}', headers
    if mode == "garbage":
        return 200, b"ok", {"Content-Type": "text/plain"}
    return 200, b"{}", headers


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _read_body(self) -> bytes:
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            parts: list[bytes] = []
            while True:
                size_line = self.rfile.readline(65536)
                if not size_line:
                    break
                size = int(size_line.split(b";")[0].strip() or b"0", 16)
                if size == 0:
                    while True:
                        trailer = self.rfile.readline(65536)
                        if trailer in (b"\r\n", b"\n", b""):
                            break
                    break
                parts.append(self.rfile.read(size))
                self.rfile.read(2)
            return b"".join(parts)
        length = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(length) if length else b""

    def _record(self) -> tuple[int, bytes, dict[str, str]]:
        body = self._read_body()
        recorder: Recorder = self.server.recorder
        mode = recorder.mode
        if recorder.delay_ms:
            time.sleep(recorder.delay_ms / 1000.0)
        attempt = recorder.note_attempt()
        if "method=connect" in self.path and mode == "ok":
            return 200, NR_CONNECT, {"Content-Type": "application/json"}
        if mode == "closed":
            self.close_connection = True
            self.connection.close()
            return 0, b"", {}
        if mode == "recover":
            status, payload, headers = _status_for(
                "server_error" if attempt <= recorder.fail_first else "ok"
            )
        else:
            status, payload, headers = _status_for(mode)
        recorder.add(
            Record(
                seq=recorder.next_seq(),
                at=time.time(),
                path=self.path,
                method=self.command,
                status=status,
                headers={k.lower(): v for k, v in self.headers.items()},
                body=body,
            )
        )
        return status, payload, headers

    def do_POST(self) -> None:
        status, payload, headers = self._record()
        if not status:
            return
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        status, payload, headers = self._record()
        if not status:
            return
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_PUT(self) -> None:
        self.do_POST()


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def get_request(self) -> Any:
        sock, addr = super().get_request()
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return sock, addr


class Collector:
    def __init__(self, mode: str = "ok", delay_ms: int = 0, host: str = "127.0.0.1") -> None:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}")
        self.recorder = Recorder(mode=mode, delay_ms=delay_ms)
        self.server = _Server((host, 0), _Handler)
        self.server.recorder = self.recorder
        self.host = self.server.server_address[0]
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def dsn(self) -> str:
        return f"http://arena_key@{self.host}:{self.port}/1"

    def records(self) -> list[dict[str, Any]]:
        return self.recorder.snapshot()

    def dump(self, path: Path) -> int:
        return self.recorder.dump(path)

    def attempts(self) -> int:
        return self.recorder.attempts

    def set_mode(self, mode: str) -> None:
        self.recorder.mode = mode

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def __enter__(self) -> Collector:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def collect(mode: str = "ok", delay_ms: int = 0) -> Collector:
    return Collector(mode=mode, delay_ms=delay_ms)


if __name__ == "__main__":
    mode = os.environ.get("ARENA_COLLECTOR_MODE", "ok")
    out = Path(os.environ.get("ARENA_COLLECTOR_OUT", "collector.jsonl"))
    with collect(mode=mode) as collector:
        print(f"ARENA_COLLECTOR_URL={collector.url}", flush=True)
        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            print(f"wrote {collector.dump(out)} records to {out}", flush=True)
