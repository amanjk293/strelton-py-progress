from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

from strelton.observability.diskqueue import DiskQueue
from strelton.observability.transport import Transport, TransportConfig


class _DelayedSink(BaseHTTPRequestHandler):
    bodies: ClassVar[list[bytes]] = []
    received: ClassVar[threading.Event] = threading.Event()
    delay: ClassVar[float] = 0.0

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        type(self).bodies.append(self.rfile.read(length))
        type(self).received.set()
        time.sleep(type(self).delay)
        payload = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        with contextlib.suppress(BrokenPipeError, ConnectionResetError):
            self.wfile.write(payload)


class _Sink:
    def __init__(self, delay: float = 0.0) -> None:
        _DelayedSink.bodies = []
        _DelayedSink.received = threading.Event()
        _DelayedSink.delay = delay
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _DelayedSink)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.httpd.server_address[1]}/api/1/envelope/"

    def __enter__(self) -> _Sink:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    @property
    def events(self) -> list[dict[str, Any]]:
        return [json.loads(body) for body in _DelayedSink.bodies]


def _child_env() -> dict[str, str]:
    env = dict(os.environ)
    packages = str(Path(__file__).resolve().parents[1] / "packages")
    env["PYTHONPATH"] = packages + os.pathsep + env.get("PYTHONPATH", "")
    return env


_WORKER_CRASH_CHILD = r"""
import contextlib
import json
import os
import signal
import sys

from strelton.observability.transport import Transport, TransportConfig

base, log_path, count = sys.argv[1], sys.argv[2], int(sys.argv[3])
transport = Transport(
    TransportConfig(
        endpoint="http://127.0.0.1:1/api/1/envelope/",
        mode="thread",
        spool_dir=base,
        spool_per_pid=True,
        spool_fsync=True,
        wire_format="event",
        compress=False,
        batch_size=1,
        max_retries=0,
        workers=1,
        max_queue=10,
    )
)
ids = []
for index in range(count):
    event_id = f"{os.getpid()}-{index}"
    assert transport._spool_event({"event_id": event_id, "message": "worker-crash"})
    ids.append(event_id)
with open(log_path, "w", encoding="utf-8") as handle:
    json.dump({"pid": os.getpid(), "ids": ids}, handle)
    handle.flush()
    os.fsync(handle.fileno())
os.kill(os.getpid(), signal.SIGKILL)
"""


def test_sigkill_worker_spools_recover_exactly(tmp_path: Path) -> None:
    env = _child_env()
    workers = 3
    count = 25
    children = []
    for index in range(workers):
        log_path = tmp_path / f"worker-{index}.json"
        child = subprocess.Popen(
            [sys.executable, "-c", _WORKER_CRASH_CHILD, str(tmp_path), str(log_path), str(count)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        children.append((child, log_path))

    results = []
    for child, log_path in children:
        stdout, stderr = child.communicate(timeout=60)
        assert child.returncode == -signal.SIGKILL, (child.returncode, stdout, stderr)
        results.append(json.loads(log_path.read_text(encoding="utf-8")))

    pids = [result["pid"] for result in results]
    assert len(set(pids)) == workers

    for result in results:
        pid = result["pid"]
        spool = tmp_path / str(pid)
        queue = DiskQueue(str(spool))
        persisted = [item.payload["event_id"] for item in queue.peek(1000)]
        queue.close()
        assert persisted == result["ids"]
        assert len(persisted) == count
        assert len(set(persisted)) == count
        assert all(event_id.startswith(f"{pid}-") for event_id in persisted)

        with _Sink() as sink:
            transport = Transport(
                TransportConfig(
                    endpoint=sink.endpoint,
                    mode="thread",
                    spool_dir=str(spool),
                    spool_fsync=True,
                    wire_format="event",
                    compress=False,
                    batch_size=1,
                    max_retries=0,
                    workers=1,
                )
            )
            try:
                report = transport.flush_report(30.0)
                stats = transport.stats()
            finally:
                transport.close(1.0)
            delivered = sink.events

        assert [event["event_id"] for event in delivered] == result["ids"]
        assert stats["spool_recovered"] == count
        assert report["delivered"] == count
        assert report["pending"] == 0
        assert report["dropped"] == 0
        assert report["unrecoverable"] == 0
        assert report["unaccounted"] == 0
        assert report["balanced"] is True
        assert report["lossless"] is True


_DELAYED_ACK_CHILD = r"""
import sys
import time

from strelton.observability.transport import Transport, TransportConfig

transport = Transport(
    TransportConfig(
        endpoint=sys.argv[1],
        mode="thread",
        spool_dir=sys.argv[2],
        spool_fsync=True,
        wire_format="event",
        compress=False,
        batch_size=1,
        max_retries=0,
        workers=1,
        max_queue=10,
        timeout=10.0,
    )
)
assert transport._spool_event({"event_id": "delayed-ack", "message": "accepted-before-ack"})
print("spooled", flush=True)
time.sleep(30)
"""


def test_sigkill_during_delayed_ack_replays_without_loss(tmp_path: Path) -> None:
    spool = tmp_path / "spool"
    spool.mkdir()
    env = _child_env()

    with _Sink(delay=1.0) as sink:
        child = subprocess.Popen(
            [sys.executable, "-c", _DELAYED_ACK_CHILD, sink.endpoint, str(spool)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert _DelayedSink.received.wait(10.0), "server did not receive the event"
        os.kill(child.pid, signal.SIGKILL)
        stdout, stderr = child.communicate(timeout=10)
        assert child.returncode == -signal.SIGKILL, (child.returncode, stdout, stderr)
        assert [json.loads(body)["event_id"] for body in _DelayedSink.bodies] == ["delayed-ack"]

    queue = DiskQueue(str(spool))
    persisted = [item.payload["event_id"] for item in queue.peek(10)]
    queue.close()
    assert persisted == ["delayed-ack"]

    with _Sink() as replay:
        transport = Transport(
            TransportConfig(
                endpoint=replay.endpoint,
                mode="thread",
                spool_dir=str(spool),
                spool_fsync=True,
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
        replayed = replay.events

    assert [event["event_id"] for event in replayed] == ["delayed-ack"]
    assert stats["spool_recovered"] == 1
    assert stats["duplicates"] == 0
    assert report["delivered"] == 1
    assert report["pending"] == 0
    assert report["dropped"] == 0
    assert report["unrecoverable"] == 0
    assert report["unaccounted"] == 0
    assert report["balanced"] is True


_LOCK_RACE_CHILD = r"""
import sys
import time

from strelton.observability.diskqueue import DiskQueue, DiskQueueError

root, start = sys.argv[1], float(sys.argv[2])
while time.time() < start:
    time.sleep(0.001)
try:
    queue = DiskQueue(root, lock=True)
except DiskQueueError:
    print("blocked", flush=True)
    raise SystemExit(0)
print("owner", flush=True)
time.sleep(3.0)
queue.close()
"""


def test_simultaneous_spool_acquisition_has_one_owner(tmp_path: Path) -> None:
    env = _child_env()
    start = time.time() + 1.0
    contenders = 6
    children = [
        subprocess.Popen(
            [sys.executable, "-c", _LOCK_RACE_CHILD, str(tmp_path), str(start)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(contenders)
    ]
    outcomes = []
    for child in children:
        stdout, stderr = child.communicate(timeout=20)
        assert child.returncode == 0, (stdout, stderr)
        outcomes.append(stdout.strip())
    assert outcomes.count("owner") == 1
    assert outcomes.count("blocked") == contenders - 1


_MULTI_DELIVERY_CRASH_CHILD = r"""
import sys

from strelton.observability.transport import Transport, TransportConfig

count = int(sys.argv[3])
transport = Transport(
    TransportConfig(
        endpoint=sys.argv[1],
        mode="thread",
        spool_dir=sys.argv[2],
        spool_fsync=True,
        wire_format="event",
        compress=False,
        batch_size=5,
        max_retries=0,
        workers=1,
        max_queue=100,
        timeout=10.0,
    )
)
for index in range(count):
    assert transport._spool_event({"event_id": f"delivery-{index:03d}", "message": "crash"})
print("spooled", flush=True)
transport.flush(30.0)
raise SystemExit(2)
"""


def test_sigkill_during_multi_event_delivery_replays_every_spooled_event(
    tmp_path: Path,
) -> None:
    spool = tmp_path / "spool"
    spool.mkdir()
    count = 20
    env = _child_env()

    with _Sink(delay=2.0) as sink:
        child = subprocess.Popen(
            [
                sys.executable,
                "-c",
                _MULTI_DELIVERY_CRASH_CHILD,
                sink.endpoint,
                str(spool),
                str(count),
            ],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert _DelayedSink.received.wait(10.0), "server did not receive the first batch"
        os.kill(child.pid, signal.SIGKILL)
        stdout, stderr = child.communicate(timeout=10)
        assert child.returncode == -signal.SIGKILL, (child.returncode, stdout, stderr)
        accepted_before_crash = {json.loads(body)["event_id"] for body in _DelayedSink.bodies}

    queue = DiskQueue(str(spool))
    persisted = [item.payload["event_id"] for item in queue.peek(100)]
    queue.close()
    assert persisted == [f"delivery-{index:03d}" for index in range(count)]
    assert accepted_before_crash
    assert accepted_before_crash <= set(persisted)

    with _Sink() as replay:
        transport = Transport(
            TransportConfig(
                endpoint=replay.endpoint,
                mode="thread",
                spool_dir=str(spool),
                spool_fsync=True,
                wire_format="event",
                compress=False,
                batch_size=5,
                max_retries=0,
                workers=1,
            )
        )
        try:
            report = transport.flush_report(30.0)
            stats = transport.stats()
        finally:
            transport.close(1.0)
        replayed = [event["event_id"] for event in replay.events]

    assert set(replayed) == set(persisted)
    assert len(replayed) == len(set(replayed)) == count
    assert accepted_before_crash <= set(replayed)
    assert accepted_before_crash | set(replayed) == set(persisted)
    assert report["delivered"] == count
    assert report["pending"] == 0
    assert report["dropped"] == 0
    assert report["unrecoverable"] == 0
    assert report["balanced"] is True
    assert stats["spool_recovered"] == count
    assert stats["spool_events"] == 0
