from __future__ import annotations

import base64
import contextlib
import gzip
import json
import os
import threading
import time
import zlib
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

MODES = ("ok", "slow", "rate_limit", "server_error", "closed", "garbage")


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
            "body_b64": base64.b64encode(body).decode("ascii"),
        }


@dataclass
class Recorder:
    mode: str = "ok"
    delay_ms: int = 0
    records: list[Record] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)
    counter: int = 0
    started_at: float = field(default_factory=time.time)

    def next_seq(self) -> int:
        with self.lock:
            self.counter += 1
            return self.counter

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

    def _record(self) -> tuple[int, bytes, dict[str, str]]:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        recorder: Recorder = self.server.recorder
        mode = recorder.mode
        if recorder.delay_ms:
            time.sleep(recorder.delay_ms / 1000.0)
        if mode == "closed":
            self.close_connection = True
            self.connection.close()
            return 0, b"", {}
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


class Collector:
    def __init__(self, mode: str = "ok", delay_ms: int = 0, host: str = "127.0.0.1") -> None:
        if mode not in MODES:
            raise ValueError(f"unknown mode {mode!r}")
        self.recorder = Recorder(mode=mode, delay_ms=delay_ms)
        self.server = ThreadingHTTPServer((host, 0), _Handler)
        self.server.daemon_threads = True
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
