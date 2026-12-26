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


def test_plain_interpreter_needs_no_blocking_runner() -> None:
    from strelton.runtime.green import blocking_runner

    assert blocking_runner() is None


def test_blocking_runner_tracks_the_patch_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    import strelton.runtime.green as green

    tpool = types.SimpleNamespace(execute=lambda fn, *args: fn(*args))
    monkeypatch.setitem(sys.modules, "eventlet.tpool", tpool)
    monkeypatch.setattr(green, "green_runtime", lambda: GreenRuntime("eventlet", True, False))
    runner = green.blocking_runner()
    assert runner is not None
    assert runner(lambda value: value + 1, (41,)) == 42

    monkeypatch.setattr(green, "green_runtime", lambda: GreenRuntime("eventlet", True, True))
    assert green.blocking_runner() is None


def test_gevent_runner_uses_the_hub_threadpool(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    import strelton.runtime.green as green

    seen: list[tuple[object, ...]] = []
    hub = types.SimpleNamespace(
        threadpool=types.SimpleNamespace(apply=lambda fn, args: (seen.append(args), fn(*args))[1])
    )
    monkeypatch.setitem(sys.modules, "gevent", types.SimpleNamespace(get_hub=lambda: hub))
    monkeypatch.setattr(green, "green_runtime", lambda: GreenRuntime("gevent", True, False))
    runner = green.blocking_runner()
    assert runner is not None
    assert runner(lambda left, right: left * right, (6, 7)) == 42
    assert seen == [(6, 7)]


_EVENTLET_STALL_PROBE = """
import json
import os
import time

real_sleep = time.sleep

import eventlet

eventlet.monkey_patch(thread=True, time=True)
import eventlet.tpool

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import strelton
from strelton.runtime.green import green_runtime_facts

posts = [0]


class Slow(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        posts[0] += 1
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        real_sleep(0.4)
        body = b'{"accepted": 1}'
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        return


server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
eventlet.spawn(eventlet.tpool.execute, server.serve_forever)
strelton.init(
    dsn=f"http://bra_test_stall@127.0.0.1:{server.server_port}/1",
    mode="thread",
)

gaps = []
state = {"stop": False}


def ticker():
    last = time.monotonic()
    while not state["stop"]:
        eventlet.sleep(0.005)
        now = time.monotonic()
        gaps.append(now - last)
        last = now


eventlet.spawn(ticker)
eventlet.sleep(0.05)
strelton.capture_exception(ValueError("hub stall probe"))
flushed = strelton.flush(timeout=5.0)
eventlet.sleep(0.05)
state["stop"] = True
eventlet.sleep(0.05)
stats = strelton.stats() or {}
print(
    json.dumps(
        {
            "facts": green_runtime_facts(),
            "posts": posts[0],
            "flushed": flushed,
            "worst_gap_ms": round((max(gaps) if gaps else 0.0) * 1000, 1),
            "off_hub": stats.get("green_off_hub_delivery"),
        }
    ),
    flush=True,
)
os._exit(0)
"""


@pytest.mark.skipif(not _has("eventlet"), reason="eventlet is not installed here")
def test_eventlet_delivers_without_stalling_the_hub() -> None:
    result = _run(_EVENTLET_STALL_PROBE)
    assert result["facts"]["delivery_stalls_hub"] is True
    assert result["posts"] == 1
    assert result["flushed"] is True
    assert result["off_hub"] is True
    assert result["worst_gap_ms"] < 250, result


def test_join_thread_absorbs_a_green_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    from strelton.runtime.green import is_green_timeout, join_thread

    class Timeout(BaseException):
        pass

    Timeout.__module__ = "eventlet.timeout"

    class Busy:
        def join(self, timeout=None):
            raise Timeout("0.25 seconds")

        def is_alive(self):
            return True

    class Idle(Busy):
        def join(self, timeout=None):
            return None

        def is_alive(self):
            return False

    assert is_green_timeout(Timeout()) is True
    assert is_green_timeout(ValueError()) is False
    assert join_thread(Busy(), 0.25) is False
    assert join_thread(Idle(), 0.25) is True

    class Broken(Busy):
        def join(self, timeout=None):
            raise ValueError("boom")

    with pytest.raises(ValueError):
        join_thread(Broken(), 0.25)

    class Interrupted(Busy):
        def join(self, timeout=None):
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        join_thread(Interrupted(), 0.25)


_EVENTLET_CLOSE_PROBE = """
import json
import os
import time
import traceback

real_sleep = time.sleep

import eventlet

eventlet.monkey_patch(thread=True, time=True)
import eventlet.tpool

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import strelton


class Slow(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        real_sleep(5.0)
        try:
            self.send_response(200)
            self.send_header("Content-Length", "16")
            self.end_headers()
            self.wfile.write(b'{"accepted": 1}')
        except OSError:
            return

    def log_message(self, *args):
        return


server = ThreadingHTTPServer(("127.0.0.1", 0), Slow)
eventlet.spawn(eventlet.tpool.execute, server.serve_forever)
strelton.init(
    dsn=f"http://bra_test_close@127.0.0.1:{server.server_port}/1",
    mode="thread",
)
strelton.capture_exception(ValueError("close probe"))
eventlet.sleep(0.2)

started = time.monotonic()
error = None
report = {}
try:
    report = strelton.close(timeout=0.5)
except BaseException:
    error = traceback.format_exc().strip().splitlines()[-1]
elapsed = time.monotonic() - started
print(
    json.dumps(
        {
            "close_s": round(elapsed, 2),
            "error": error,
            "stopped": report.get("stopped"),
            "incomplete": report.get("shutdown_incomplete"),
            "remaining": report.get("shutdown_remaining"),
        }
    ),
    flush=True,
)
os._exit(0)
"""


@pytest.mark.skipif(not _has("eventlet"), reason="eventlet is not installed here")
def test_eventlet_close_with_a_delivery_in_flight_is_bounded() -> None:
    result = _run(_EVENTLET_CLOSE_PROBE)
    assert result["error"] is None
    assert 0.3 <= result["close_s"] <= 2.0, result
    assert result["stopped"] is False
    assert result["incomplete"] is True
    assert result["remaining"] == 1


_EVENTLET_INLINE_WARNING_PROBE = """
import json
import logging

import eventlet

eventlet.monkey_patch(thread=True, time=True)

import strelton

seen = []


class Capture(logging.Handler):
    def emit(self, record):
        seen.append(record.getMessage())


logging.getLogger().addHandler(Capture())
logging.getLogger().setLevel(logging.DEBUG)

strelton.init(
    dsn="http://bra_test_inline@127.0.0.1:9/1",
    mode="inline",
    integrations=[],
    default_integrations=False,
)
strelton.init(
    dsn="http://bra_test_inline@127.0.0.1:9/1",
    mode="dry_run",
    integrations=[],
    default_integrations=False,
)
strelton.close(0.1)
print(json.dumps({"green": [line for line in seen if "green" in line]}), flush=True)
"""


@pytest.mark.skipif(not _has("eventlet"), reason="eventlet is not installed here")
def test_inline_mode_warns_that_deliveries_stall_the_hub() -> None:
    result = _run(_EVENTLET_INLINE_WARNING_PROBE)
    lines = result["green"]
    assert len(lines) == 1, lines
    assert "mode='inline'" in lines[0]
    assert "caller's greenlet" in lines[0]
    assert "eventlet.monkey_patch()" in lines[0]
