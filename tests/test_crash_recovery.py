from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

from strelton.observability.diskqueue import DiskQueue
from strelton.observability.transport import Transport, TransportConfig


class _EventSink(BaseHTTPRequestHandler):
    bodies: ClassVar[list[bytes]] = []
    statuses: ClassVar[list[int]] = []

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length)
        index = len(type(self).bodies)
        status = type(self).statuses[index] if index < len(type(self).statuses) else 200
        type(self).bodies.append(body)
        payload = b"{}"
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class _Sink:
    def __init__(self, statuses: list[int] | None = None) -> None:
        _EventSink.bodies = []
        _EventSink.statuses = list(statuses or [])
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _EventSink)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/api/1/envelope/"

    @property
    def dsn_endpoint(self) -> str:
        return (
            f"http://bra_test_{'a' * 24}@127.0.0.1:"
            f"{self.httpd.server_address[1]}/api/1/envelope/"
        )

    def __enter__(self) -> _Sink:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    @property
    def events(self) -> list[dict[str, Any]]:
        return [json.loads(body) for body in _EventSink.bodies]


_CRASH_CHILD = r'''
import os
import signal
import sys
import strelton

queue_dir = sys.argv[1]
strelton.init(
    dsn="http://bra_test_" + "a" * 24 + "@127.0.0.1:1/api/1/envelope/",
    mode="thread",
    queue_dir=queue_dir,
    spool_fsync=True,
    batch_size=1,
    max_retries=0,
    breaker_threshold=1000,
    workers=1,
    max_queue=100,
)
for index in range(10):
    strelton.capture_message(f"crash event {index}")
strelton.flush(3.0)
os.kill(os.getpid(), signal.SIGKILL)
'''


def test_sigkill_spool_is_recovered_without_duplicates(tmp_path: Path) -> None:
    queue_dir = tmp_path / "queue"
    queue_dir.mkdir()
    env = dict(os.environ)
    packages = str(Path(__file__).resolve().parents[1] / "packages")
    env["PYTHONPATH"] = packages + os.pathsep + env.get("PYTHONPATH", "")
    child = subprocess.run(
        [sys.executable, "-c", _CRASH_CHILD, str(queue_dir)],
        env=env,
        capture_output=True,
        timeout=30,
    )
    assert child.returncode == -9, child.stderr.decode()
    queue = DiskQueue(str(queue_dir))
    recovered = queue.peek(20)
    assert len(recovered) == 10
    event_ids = [item.payload["event_id"] for item in recovered]
    assert len(set(event_ids)) == 10

    with _Sink() as sink:
        transport = Transport(
            TransportConfig(
                endpoint=sink.endpoint,
                mode="thread",
                spool_dir=str(queue_dir),
                spool_fsync=True,
                wire_format="event",
                compress=False,
                batch_size=1,
                max_retries=2,
                workers=1,
            )
        )
        try:
            assert transport.flush(10.0)
            stats = transport.stats()
        finally:
            transport.close(1.0)
        delivered = sink.events
    assert sorted(event["event_id"] for event in delivered) == sorted(event_ids)
    assert stats["spool_events"] == 0
    assert stats["duplicates"] == 0
    assert stats["balanced"] is True


def test_partial_temp_files_are_removed_on_recovery(tmp_path: Path) -> None:
    queue_dir = tmp_path / "queue"
    queue_dir.mkdir()
    (queue_dir / "stale.item.tmp").write_bytes(b'{"event_id":"partial"}')
    queue = DiskQueue(str(queue_dir))
    assert queue.stats()["events"] == 0
    assert not (queue_dir / "stale.item.tmp").exists()


def test_corrupt_spool_item_is_quarantined(tmp_path: Path) -> None:
    queue_dir = tmp_path / "queue"
    queue_dir.mkdir()
    bad = queue_dir / "00000000000000000000-bad.item"
    bad.write_bytes(b'{"broken"')
    queue = DiskQueue(str(queue_dir), fsync=False)
    queue.enqueue({"event_id": "good", "message": "good"})

    items = queue.peek(10)
    stats = queue.stats()

    assert [item.payload["event_id"] for item in items] == ["good"]
    assert stats["events"] == 1
    assert stats["corrupt"] == 1
    assert not bad.exists()
    assert (queue_dir / "corrupt" / bad.name).read_bytes() == b'{"broken"'
    assert DiskQueue(str(queue_dir), fsync=False).stats()["corrupt"] == 1


def test_corrupt_spool_does_not_block_transport(tmp_path: Path) -> None:
    queue = DiskQueue(str(tmp_path), fsync=False)
    queue.enqueue({"event_id": "good", "message": "good"})
    bad = tmp_path / "00000000000000000000-bad.item"
    bad.write_bytes(b'{"broken"')

    with _Sink() as sink:
        transport = Transport(
            TransportConfig(
                endpoint=sink.endpoint,
                mode="thread",
                spool_dir=str(tmp_path),
                spool_fsync=False,
                wire_format="event",
                compress=False,
                batch_size=1,
                max_retries=0,
                workers=1,
            )
        )
        try:
            report = transport.flush_report(10.0)
            stats = transport.stats()
        finally:
            transport.close(1.0)

    assert report["flushed"] is True
    assert report["ok"] is False
    assert report["unrecoverable"] == 1
    assert report["lossless"] is False
    assert stats["sent"] == 1
    assert stats["spool_corrupt"] == 1
    assert stats["unrecoverable"] == 1
    assert stats["balanced"] is True
    assert [event["event_id"] for event in sink.events] == ["good"]


_ACK_CRASH_CHILD = r'''
import os
import sys

from strelton.observability.transport import Transport, TransportConfig

Transport._ack_spool = lambda self, item: os._exit(0)
transport = Transport(
    TransportConfig(
        endpoint=sys.argv[1],
        mode="thread",
        spool_dir=sys.argv[2],
        spool_fsync=False,
        wire_format="event",
        compress=False,
        batch_size=1,
        max_retries=0,
        workers=1,
    )
)
transport._spool_event({"event_id": "replay-once", "message": "once"})
transport.flush(10.0)
raise SystemExit(2)
'''


_LOCK_CHILD = r'''
import sys

from strelton.observability.diskqueue import DiskQueue, DiskQueueError

try:
    DiskQueue(sys.argv[1], lock=True)
except DiskQueueError:
    raise SystemExit(0)
raise SystemExit(1)
'''


def test_spool_lock_rejects_a_second_process(tmp_path: Path) -> None:
    env = dict(os.environ)
    packages = str(Path(__file__).resolve().parents[1] / "packages")
    env["PYTHONPATH"] = packages + os.pathsep + env.get("PYTHONPATH", "")
    queue = DiskQueue(str(tmp_path), lock=True)
    try:
        blocked = subprocess.run(
            [sys.executable, "-c", _LOCK_CHILD, str(tmp_path)],
            env=env,
            capture_output=True,
            timeout=20,
        )
    finally:
        queue.close()
    assert blocked.returncode == 0, blocked.stderr.decode()
    allowed = subprocess.run(
        [sys.executable, "-c", _LOCK_CHILD, str(tmp_path)],
        env=env,
        capture_output=True,
        timeout=20,
    )
    assert allowed.returncode == 1, allowed.stderr.decode()


def test_crash_after_accept_replays_event_at_least_once(tmp_path: Path) -> None:
    spool = tmp_path / "spool"
    spool.mkdir()
    env = dict(os.environ)
    packages = str(Path(__file__).resolve().parents[1] / "packages")
    env["PYTHONPATH"] = packages + os.pathsep + env.get("PYTHONPATH", "")

    with _Sink() as sink:
        child = subprocess.run(
            [sys.executable, "-c", _ACK_CRASH_CHILD, sink.endpoint, str(spool)],
            env=env,
            capture_output=True,
            timeout=30,
        )
        assert child.returncode == 0, child.stderr.decode()
        assert len(sink.events) == 1
        assert DiskQueue(str(spool), fsync=False).stats()["events"] == 1

        transport = Transport(
            TransportConfig(
                endpoint=sink.endpoint,
                mode="thread",
                spool_dir=str(spool),
                spool_fsync=False,
                wire_format="event",
                compress=False,
                batch_size=1,
                max_retries=0,
                workers=1,
            )
        )
        try:
            assert transport.flush(10.0) is True
            stats = transport.stats()
        finally:
            transport.close(1.0)
        replayed = sink.events

    assert len(replayed) == 2
    assert [event["event_id"] for event in replayed] == ["replay-once", "replay-once"]
    assert stats["duplicates"] == 0
    assert stats["spool_events"] == 0


def test_retry_does_not_repeat_an_accepted_event() -> None:
    with _Sink(statuses=[500, 200]) as sink:
        transport = Transport(
            TransportConfig(
                endpoint=sink.endpoint,
                mode="inline",
                wire_format="event",
                compress=False,
                max_retries=1,
                base_backoff=0.001,
                breaker_threshold=100,
            )
        )
        try:
            assert transport.send({"event_id": "retry-once", "message": "hello"})
            stats = transport.stats()
        finally:
            transport.close(0.2)
        accepted = [
            event
            for status, event in zip(_EventSink.statuses, sink.events)
            if status == 200
        ]
    assert [event["event_id"] for event in accepted] == ["retry-once"]
    assert stats["retries"] == 1
    assert stats["delivered"] == 1


_TERM_CHILD = r'''
import os
import signal
import sys
import time
import strelton

strelton.init(
    dsn=sys.argv[1],
    mode="thread",
    wire_format="event",
    compress=False,
    batch_size=10,
    workers=1,
    max_queue=1000,
    max_retries=0,
    breaker_threshold=1000,
)
for index in range(50):
    strelton.capture_message(f"term event {index}")
print("queued", flush=True)
os.kill(os.getpid(), signal.SIGTERM)
time.sleep(10)
'''


def test_sigterm_flushes_queued_events() -> None:
    with _Sink() as sink:
        env = dict(os.environ)
        packages = str(Path(__file__).resolve().parents[1] / "packages")
        env["PYTHONPATH"] = packages + os.pathsep + env.get("PYTHONPATH", "")
        child = subprocess.run(
            [sys.executable, "-c", _TERM_CHILD, sink.dsn_endpoint],
            env=env,
            capture_output=True,
            text=True,
            timeout=20,
        )
        assert "queued" in child.stdout, child.stderr
        assert child.returncode in (-15, 0), (child.returncode, child.stderr)
        events = sink.events
    assert len(events) == 50
    assert len({event["event_id"] for event in events}) == 50
