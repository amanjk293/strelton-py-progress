from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from strelton.observability.transport import Transport, TransportConfig
from strelton.runtime.green import GreenRuntime, green_runtime, green_runtime_facts

_ROOT = Path(__file__).resolve().parents[1]


def _has(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def _run(script: str) -> dict[str, object]:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(_ROOT / "packages"), str(_ROOT)])
    env.pop("PYTHONWARNINGS", None)
    completed = subprocess.run(
        [sys.executable, "-W", "ignore", "-c", script],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout.strip().splitlines()[-1])


def test_plain_interpreter_reports_no_green_runtime() -> None:
    assert green_runtime() is None
    facts = green_runtime_facts()
    assert facts == {
        "kind": None,
        "threads_green": False,
        "sockets_green": False,
        "delivery_stalls_hub": False,
    }


def test_delivery_stalls_hub_only_when_sockets_are_left_blocking() -> None:
    patched = GreenRuntime("eventlet", threads_green=True, sockets_green=True)
    half = GreenRuntime("eventlet", threads_green=True, sockets_green=False)
    sockets_only = GreenRuntime("gevent", threads_green=False, sockets_green=True)
    assert patched.delivery_stalls_hub is False
    assert half.delivery_stalls_hub is True
    assert sockets_only.delivery_stalls_hub is False


def test_transport_stats_report_the_green_state(tmp_path: Path) -> None:
    transport = Transport(
        TransportConfig(
            endpoint="http://127.0.0.1:9/api/demo/envelope",
            mode="thread",
            workers=1,
            client_reports=False,
            spool_dir=str(tmp_path / "spool"),
        )
    )
    try:
        stats = transport.stats()
        assert stats["green_runtime"] is None
        assert stats["green_threads_green"] is False
        assert stats["green_sockets_green"] is False
        assert stats["green_delivery_stalls_hub"] is False
    finally:
        transport.close(timeout=1.0)


_EVENTLET_PROBE = """
import json
import logging
import eventlet

eventlet.monkey_patch(thread=True, socket=False)

from strelton.observability.transport import Transport, TransportConfig
from strelton.runtime.green import green_runtime_facts

records = []


class Capture(logging.Handler):
    def emit(self, record):
        records.append(record.getMessage())


logging.getLogger("strelton.transport").addHandler(Capture())
logging.getLogger("strelton.transport").setLevel(logging.WARNING)

transport = Transport(
    TransportConfig(
        endpoint="http://127.0.0.1:9/api/demo/envelope",
        mode="thread",
        workers=1,
        client_reports=False,
    )
)
stats = transport.stats()
transport.close(timeout=1.0)
print(
    json.dumps(
        {
            "facts": green_runtime_facts(),
            "stats": {
                "green_runtime": stats["green_runtime"],
                "green_delivery_stalls_hub": stats["green_delivery_stalls_hub"],
            },
            "warnings": records,
        }
    )
)
"""


@pytest.mark.skipif(not _has("eventlet"), reason="eventlet is not installed here")
def test_eventlet_with_blocking_sockets_is_named_once() -> None:
    result = _run(_EVENTLET_PROBE)
    facts = result["facts"]
    assert facts["kind"] == "eventlet"
    assert facts["threads_green"] is True
    assert facts["sockets_green"] is False
    assert facts["delivery_stalls_hub"] is True
    assert result["stats"] == {"green_runtime": "eventlet", "green_delivery_stalls_hub": True}
    warnings = [line for line in result["warnings"] if "eventlet" in line]
    assert len(warnings) == 1
    assert "eventlet.monkey_patch()" in warnings[0]


_EVENTLET_FULL_PROBE = """
import json
import eventlet
import eventlet.tpool

eventlet.monkey_patch()
eventlet.tpool.killall()

from strelton.runtime.green import green_runtime_facts

print(json.dumps(green_runtime_facts()))
"""

_GEVENT_PROBE = """
import json
import gevent.monkey

gevent.monkey.patch_all()

from strelton.runtime.green import green_runtime_facts

print(json.dumps(green_runtime_facts()))
"""


@pytest.mark.skipif(not _has("eventlet"), reason="eventlet is not installed here")
def test_eventlet_full_patch_is_hub_safe() -> None:
    facts = _run(_EVENTLET_FULL_PROBE)
    assert facts["kind"] == "eventlet"
    assert facts["threads_green"] is True
    assert facts["sockets_green"] is True
    assert facts["delivery_stalls_hub"] is False


@pytest.mark.skipif(not _has("gevent"), reason="gevent is not installed here")
def test_gevent_full_patch_is_hub_safe() -> None:
    facts = _run(_GEVENT_PROBE)
    assert facts["kind"] == "gevent"
    assert facts["threads_green"] is True
    assert facts["sockets_green"] is True
    assert facts["delivery_stalls_hub"] is False


def test_doctor_reports_the_green_runtime() -> None:
    from strelton.ops.doctor import run_doctor

    report = run_doctor(env={})
    assert report["checks"]["green_runtime"] == {
        "kind": None,
        "threads_green": False,
        "sockets_green": False,
        "delivery_stalls_hub": False,
    }
