from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from strelton.observability.diskqueue import DiskQueue
from strelton.observability.transport import Transport, TransportConfig
from tests.test_crash_recovery import _Sink

_CHILD = r"""
import json
import os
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
        max_queue=1000,
    )
)
ids = []
for index in range(count):
    event_id = f"{os.getpid()}-{index}"
    if transport.send({"event_id": event_id, "message": "durable"}):
        ids.append(event_id)
report = transport.close(3.0)
with open(log_path, "w", encoding="utf-8") as handle:
    json.dump({"pid": os.getpid(), "ids": ids, "report": report}, handle)
"""


def test_each_worker_recovers_only_its_own_spool(tmp_path: Path) -> None:
    env = dict(os.environ)
    packages = str(Path(__file__).resolve().parents[1] / "packages")
    env["PYTHONPATH"] = packages + os.pathsep + env.get("PYTHONPATH", "")
    workers = 3
    count = 25
    children = []
    for index in range(workers):
        log_path = tmp_path / f"worker-{index}.json"
        child = subprocess.Popen(
            [sys.executable, "-c", _CHILD, str(tmp_path), str(log_path), str(count)],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        children.append((child, log_path))
    results = []
    for child, log_path in children:
        stdout, stderr = child.communicate(timeout=60)
        assert child.returncode == 0, (stdout, stderr)
        results.append(json.loads(log_path.read_text(encoding="utf-8")))

    pids = [result["pid"] for result in results]
    assert len(set(pids)) == workers
    for result in results:
        pid = result["pid"]
        spool = tmp_path / str(pid)
        assert spool.is_dir()
        queue = DiskQueue(str(spool))
        persisted = [item.payload["event_id"] for item in queue.peek(1000)]
        queue.close()
        assert persisted == result["ids"]
        assert len(persisted) == count
        assert len(set(persisted)) == count
        assert all(event_id.startswith(f"{pid}-") for event_id in persisted)

    for result in results:
        pid = result["pid"]
        with _Sink() as sink:
            transport = Transport(
                TransportConfig(
                    endpoint=sink.endpoint,
                    mode="thread",
                    spool_dir=str(tmp_path / str(pid)),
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
        assert [event["event_id"] for event in sink.events] == result["ids"]
        assert stats["spool_events"] == 0
        assert stats["dropped"] == 0
        assert stats["balanced"] is True


def test_shared_spool_is_rejected_without_corrupting_owner(tmp_path: Path) -> None:
    owner = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:1/api/1/envelope/",
            mode="inline",
            spool_dir=str(tmp_path),
            spool_fsync=False,
            wire_format="event",
            compress=False,
            max_retries=0,
        )
    )
    try:
        assert owner._spool_event({"event_id": "owner", "message": "x"}) is True
        second = Transport(
            TransportConfig(
                endpoint="http://127.0.0.1:1/api/1/envelope/",
                mode="inline",
                spool_dir=str(tmp_path),
                spool_fsync=False,
                wire_format="event",
                compress=False,
                max_retries=0,
            )
        )
        try:
            assert second.send({"event_id": "intruder", "message": "x"}) is False
            stats = second.stats()
        finally:
            second.close(0.2)
        assert stats["dropped"] >= 1
        queue = DiskQueue(str(tmp_path))
        events = [item.payload["event_id"] for item in queue.peek(10)]
        queue.close()
        assert events == ["owner"]
    finally:
        owner.close(0.2)


def test_spool_environment_aliases() -> None:
    from strelton.core.config import Config

    config = Config.from_environment(
        {
            "STRELTON_SPOOL": "/tmp/worker-spool",
            "STRELTON_SPOOL_PER_PID": "1",
        }
    )
    assert config.queue_dir == "/tmp/worker-spool"
    assert config.spool_per_pid is True

    explicit = Config.from_environment(
        {
            "STRELTON_QUEUE_DIR": "/tmp/explicit",
            "STRELTON_SPOOL": "/tmp/alias",
        }
    )
    assert explicit.queue_dir == "/tmp/explicit"
    assert explicit.spool_per_pid is False


def test_init_accepts_spool_per_pid_option(tmp_path: Path) -> None:
    import strelton

    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        queue_dir=str(tmp_path),
        spool_per_pid=True,
        handler=lambda event: None,
    )
    try:
        assert (tmp_path / str(os.getpid())).is_dir()
    finally:
        strelton.close(1.0)
