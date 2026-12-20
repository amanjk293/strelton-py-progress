from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest

from strelton.observability.diskqueue import DiskQueue, DiskQueueError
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
            f"http://bra_test_{'a' * 24}@127.0.0.1:{self.httpd.server_address[1]}/api/1/envelope/"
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


_CRASH_CHILD = r"""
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
"""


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


_ACK_CRASH_CHILD = r"""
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
"""


_LOCK_CHILD = r"""
import sys

from strelton.observability.diskqueue import DiskQueue, DiskQueueError

try:
    DiskQueue(sys.argv[1], lock=True)
except DiskQueueError:
    raise SystemExit(0)
raise SystemExit(1)
"""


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
            event for status, event in zip(_EventSink.statuses, sink.events) if status == 200
        ]
    assert [event["event_id"] for event in accepted] == ["retry-once"]
    assert stats["retries"] == 1
    assert stats["delivered"] == 1


_TERM_CHILD = r"""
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
"""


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


_SPOOL_WRITE_CRASH_CHILD = r"""
import os
import signal
import sys
import threading
import time

from strelton.observability.diskqueue import DiskQueue

queue = DiskQueue(sys.argv[1], fsync=True, max_events=1_000_000)
log = open(sys.argv[2], "a", encoding="utf-8")
first_write = threading.Event()

def killer():
    first_write.wait()
    time.sleep(0.02)
    os.kill(os.getpid(), signal.SIGKILL)

threading.Thread(target=killer, daemon=True).start()
for index in range(100):
    event_id = f"spool-crash-{os.getpid()}-{index}"
    queue.enqueue({"event_id": event_id, "message": "payload"})
    log.write(event_id + "\n")
    log.flush()
    first_write.set()
time.sleep(10)
"""


def test_sigkill_during_spool_writes_preserves_every_completed_write(
    tmp_path: Path,
) -> None:
    queue_dir = tmp_path / "spool"
    queue_dir.mkdir()
    log_path = tmp_path / "generated.log"
    env = dict(os.environ)
    packages = str(Path(__file__).resolve().parents[1] / "packages")
    env["PYTHONPATH"] = packages + os.pathsep + env.get("PYTHONPATH", "")
    child = subprocess.run(
        [sys.executable, "-c", _SPOOL_WRITE_CRASH_CHILD, str(queue_dir), str(log_path)],
        env=env,
        capture_output=True,
        timeout=30,
    )
    assert child.returncode == -signal.SIGKILL, child.stderr.decode()

    recorded = [
        line
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.startswith("spool-crash-")
    ]
    queue = DiskQueue(str(queue_dir))
    persisted = queue.peek(1_000_000)
    queue.close()
    persisted_ids = [item.payload["event_id"] for item in persisted]

    assert recorded
    assert set(recorded) <= set(persisted_ids)
    assert len(persisted_ids) == len(set(persisted_ids))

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
                max_retries=0,
                workers=1,
            )
        )
        try:
            assert transport.flush(30.0) is True
            stats = transport.stats()
        finally:
            transport.close(1.0)
        delivered = sink.events

    assert [event["event_id"] for event in delivered] == persisted_ids
    assert stats["spool_events"] == 0
    assert stats["dropped"] == 0
    assert stats["balanced"] is True


def test_disk_full_rejects_without_leaving_partial_items(tmp_path: Path) -> None:
    queue = DiskQueue(str(tmp_path), max_bytes=16, fsync=False)
    with pytest.raises(DiskQueueError):
        queue.enqueue({"event_id": "too-large", "message": "x" * 100})
    assert queue.stats() == {"events": 0, "bytes": 0, "corrupt": 0}
    assert list(tmp_path.glob("*.tmp")) == []


def test_transport_reports_disk_full_as_drop_without_raising(tmp_path: Path) -> None:
    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:1/api/1/envelope/",
            mode="inline",
            spool_dir=str(tmp_path),
            spool_max_bytes=16,
            spool_fsync=False,
            wire_format="event",
            compress=False,
            max_retries=0,
            timeout=0.1,
            breaker_threshold=1000,
        )
    )
    try:
        assert transport.send({"event_id": "disk-full", "message": "x" * 100}) is False
        stats = transport.stats()
    finally:
        transport.close(0.2)
    assert stats["dropped"] >= 1
    assert stats["spool_events"] == 0
    assert stats["spool_corrupt"] == 0


_PER_PID_CHILD = r"""
import json
import sys

from strelton.observability.transport import Transport, TransportConfig

transport = Transport(
    TransportConfig(
        endpoint="http://127.0.0.1:1/api/1/envelope/",
        mode="inline",
        spool_dir=sys.argv[1],
        spool_per_pid=True,
        spool_fsync=False,
        wire_format="event",
        compress=False,
        max_retries=0,
    )
)
transport._spool_event({"event_id": "child-" + str(__import__("os").getpid()), "message": "x"})
transport.close(0.1)
print(__import__("os").getpid(), flush=True)
"""


def test_spool_per_pid_isolates_worker_directories(tmp_path: Path) -> None:
    env = dict(os.environ)
    packages = str(Path(__file__).resolve().parents[1] / "packages")
    env["PYTHONPATH"] = packages + os.pathsep + env.get("PYTHONPATH", "")
    child = subprocess.run(
        [sys.executable, "-c", _PER_PID_CHILD, str(tmp_path)],
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert child.returncode == 0, child.stderr
    child_pid = int(child.stdout.strip())

    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:1/api/1/envelope/",
            mode="inline",
            spool_dir=str(tmp_path),
            spool_per_pid=True,
            spool_fsync=False,
            wire_format="event",
            compress=False,
            max_retries=0,
        )
    )
    try:
        transport._spool_event({"event_id": f"parent-{os.getpid()}", "message": "x"})
    finally:
        transport.close(0.1)

    child_dir = tmp_path / str(child_pid)
    parent_dir = tmp_path / str(os.getpid())
    assert child_dir.is_dir()
    assert parent_dir.is_dir()
    child_events = DiskQueue(str(child_dir)).peek(10)
    parent_events = DiskQueue(str(parent_dir)).peek(10)
    assert [item.payload["event_id"] for item in child_events] == [f"child-{child_pid}"]
    assert [item.payload["event_id"] for item in parent_events] == [f"parent-{os.getpid()}"]
