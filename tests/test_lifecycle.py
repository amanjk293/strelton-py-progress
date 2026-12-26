from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

import pytest

import strelton
from strelton.integrations.web import ASGIMiddleware

ROOT = Path(__file__).resolve().parents[1]


class _Recorder(BaseHTTPRequestHandler):
    delay = 0.0
    requests: ClassVar[list[bytes]] = []

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        type(self).requests.append(self.rfile.read(length))
        if type(self).delay:
            time.sleep(type(self).delay)
        body = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _Server:
    def __init__(self, delay: float = 0.0) -> None:
        _Recorder.delay = delay
        _Recorder.requests = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Recorder)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def dsn(self) -> str:
        key = "bra_test_" + "d" * 24
        return f"http://{key}@127.0.0.1:{self.httpd.server_address[1]}/demo"

    def __enter__(self) -> _Server:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    @property
    def requests(self) -> list[bytes]:
        return _Recorder.requests


def _environment() -> dict[str, str]:
    env = os.environ.copy()
    current = env.get("PYTHONPATH", "")
    packages = str(ROOT / "packages")
    env["PYTHONPATH"] = packages + (os.pathsep + current if current else "")
    return env


def _run(script: str, dsn: str, timeout: float = 20.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", script, dsn],
        capture_output=True,
        text=True,
        env=_environment(),
        timeout=timeout,
    )


def test_sigterm_flushes_queued_event() -> None:
    with _Server(delay=0.4) as server:
        script = """
import sys
import time
import strelton

strelton.init(
    dsn=sys.argv[1],
    mode="thread",
    max_retries=0,
    batch_size=1,
    wire_format="event",
)
strelton.capture_message("sigterm flush")
time.sleep(30)
"""
        process = subprocess.Popen(
            [sys.executable, "-c", script, server.dsn],
            env=_environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            time.sleep(0.3)
            process.send_signal(signal.SIGTERM)
            process.communicate(timeout=10)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        assert process.returncode != 0
        assert server.requests


def test_explicitly_captured_unhandled_exception_is_not_duplicated() -> None:
    with _Server() as server:
        script = """
import sys
import strelton

strelton.init(
    dsn=sys.argv[1],
    mode="thread",
    max_retries=0,
    batch_size=1,
    wire_format="event",
)
try:
    raise ValueError("only once")
except ValueError as exc:
    strelton.capture_exception(exc)
    raise
"""
        result = _run(script, server.dsn)
        assert result.returncode != 0
        assert len(server.requests) == 1


def test_dedupe_window_zero_disables_suppression(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STRELTON_DEDUPE_WINDOW", raising=False)
    events: list[dict[str, object]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        dedupe_window=0,
    )
    try:
        for _ in range(2):
            try:
                raise ValueError("repeated")
            except ValueError:
                strelton.capture_exception()
    finally:
        strelton.close()
    assert len(events) == 2


def test_fork_child_can_send_events() -> None:
    with _Server() as server:
        script = """
import os
import sys
import strelton

strelton.init(
    dsn=sys.argv[1],
    mode="thread",
    max_retries=0,
    batch_size=1,
    wire_format="event",
)
pid = os.fork()
if pid == 0:
    strelton.capture_message("fork child")
    strelton.flush(10.0)
    os._exit(0)
os.waitpid(pid, 0)
strelton.capture_message("fork parent")
strelton.flush(10.0)
strelton.close(5.0)
"""
        result = _run(script, server.dsn)
        assert result.returncode == 0, result.stderr
        assert len(server.requests) >= 2


def test_init_works_in_subinterpreter(tmp_path: Path) -> None:
    pytest.importorskip("_interpreters")
    marker = tmp_path / "subinterpreter.txt"
    script = f"""
import _interpreters as interpreters
from pathlib import Path

marker = Path({str(marker)!r})
code = '''
import os
import sys
sys.path.insert(0, os.environ["STRELTON_TEST_PACKAGES"])
import strelton
seen = []
assert strelton.init(
    dsn="http://bra_test_{"s" * 24}@127.0.0.1:9/demo",
    dry_run=True,
    mode="inline",
    handler=seen.append,
)
assert strelton.capture_message("subinterpreter")
assert seen
open({str(marker)!r}, "w", encoding="utf-8").write("ok")
'''
interpreter = interpreters.create()
try:
    interpreters.run_string(interpreter, code)
finally:
    interpreters.destroy(interpreter)
assert marker.read_text(encoding="utf-8") == "ok"
"""
    env = _environment()
    env["STRELTON_TEST_PACKAGES"] = str(ROOT / "packages")
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        env=env,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr


def test_signal_handler_opt_out_leaves_sigterm_to_the_server() -> None:
    script = """
import signal
import sys
import strelton


def handler(signum, frame):
    pass


signal.signal(signal.SIGTERM, handler)
strelton.init(dsn=sys.argv[1], dry_run=True)
print(signal.getsignal(signal.SIGTERM) is handler)
strelton.close()
"""
    env = _environment()
    env["STRELTON_DISABLE_SIGNAL_HANDLERS"] = "1"
    result = subprocess.run(
        [sys.executable, "-c", script, "https://public@example.test/1"],
        capture_output=True,
        text=True,
        env=env,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "True"


def test_repeated_init_and_close_delivers_each_event() -> None:
    for index in range(5):
        events: list[dict[str, object]] = []
        assert strelton.init(
            dsn="https://bra_test_" + "a" * 32 + "@localhost/1",
            handler=events.append,
            dry_run=True,
            mode="inline",
            tracing=False,
        )
        assert strelton.capture_message(f"event-{index}")
        strelton.close()
        assert [event.get("message") for event in events] == [f"event-{index}"]
        assert not strelton.is_initialized()


def test_close_flushes_partial_batch() -> None:
    with _Server() as server:
        assert strelton.init(
            dsn=server.dsn,
            mode="thread",
            batch_size=10,
            wire_format="event",
            max_retries=0,
        )
        for index in range(3):
            assert strelton.capture_message(f"partial-{index}")
        report = strelton.close(5.0)
        body = b"".join(server.requests)
    assert report["stopped"] is True
    assert b"partial-0" in body
    assert b"partial-1" in body
    assert b"partial-2" in body


def test_asgi_lifespan_defers_close_until_final_event() -> None:
    events: list[dict[str, object]] = []
    assert strelton.init(
        dsn="https://bra_test_" + "a" * 32 + "@localhost/1",
        handler=events.append,
        dry_run=True,
        mode="inline",
        tracing=False,
    )

    async def app(scope, receive, send):
        message = await receive()
        assert message["type"] == "lifespan.shutdown"
        report = strelton.close()
        assert report["deferred"] is True
        assert strelton.is_initialized()
        strelton.capture_message("during shutdown")
        await send({"type": "lifespan.shutdown.complete"})

    async def run() -> None:
        async def receive():
            return {"type": "lifespan.shutdown"}

        async def send(message):
            return None

        await ASGIMiddleware(app, tracing=False)({"type": "lifespan"}, receive, send)

    asyncio.run(run())
    assert any(event.get("type") == "lifespan" for event in events)
    assert any(event.get("message") == "during shutdown" for event in events)
    assert not strelton.is_initialized()


def test_asgi_lifespan_flushes_shutdown_events_without_explicit_close() -> None:
    with _Server() as server:
        assert strelton.init(
            dsn=server.dsn,
            mode="thread",
            batch_size=1,
            wire_format="event",
        )

        async def app(scope, receive, send):
            message = await receive()
            assert message["type"] == "lifespan.shutdown"
            strelton.capture_message("during shutdown")
            await send({"type": "lifespan.shutdown.complete"})

        async def run() -> None:
            async def receive():
                return {"type": "lifespan.shutdown"}

            async def send(message):
                return None

            await ASGIMiddleware(app, tracing=False)({"type": "lifespan"}, receive, send)

        asyncio.run(run())
        body = b"".join(server.requests)
        assert b"during shutdown" in body
        strelton.close()


def test_asgi_lifespan_close_still_delivers_final_event() -> None:
    with _Server() as server:
        assert strelton.init(
            dsn=server.dsn,
            mode="thread",
            batch_size=1,
            wire_format="event",
        )

        async def app(scope, receive, send):
            message = await receive()
            assert message["type"] == "lifespan.shutdown"
            assert strelton.close()["deferred"] is True
            await send({"type": "lifespan.shutdown.complete"})

        async def run() -> None:
            async def receive():
                return {"type": "lifespan.shutdown"}

            async def send(message):
                return None

            await ASGIMiddleware(app, tracing=False)({"type": "lifespan"}, receive, send)

        asyncio.run(run())
        body = b"".join(server.requests)
        assert b'"type":"lifespan"' in body
        assert not strelton.is_initialized()


def test_asgi_lifespan_cancellation_still_emits_final_event() -> None:
    events: list[dict[str, object]] = []
    assert strelton.init(
        dsn="https://bra_test_" + "a" * 32 + "@localhost/1",
        handler=events.append,
        dry_run=True,
        mode="inline",
        tracing=False,
    )

    async def app(scope, receive, send):
        await receive()
        raise asyncio.CancelledError()

    async def run() -> None:
        async def receive():
            return {"type": "lifespan.shutdown"}

        async def send(message):
            return None

        with pytest.raises(asyncio.CancelledError):
            await ASGIMiddleware(app, tracing=False)({"type": "lifespan"}, receive, send)

    asyncio.run(run())
    assert [event.get("type") for event in events] == ["lifespan"]
    strelton.close()
    assert not strelton.is_initialized()


def test_sigterm_with_server_handler_keeps_transport_open_for_shutdown_events() -> None:
    with _Server() as server:
        script = """
import os
import signal
import sys
import time
import strelton


def handler(signum, frame):
    strelton.capture_message("during signal")


signal.signal(signal.SIGTERM, handler)
strelton.init(
    dsn=sys.argv[1],
    mode="thread",
    max_retries=0,
    batch_size=1,
    wire_format="event",
)
strelton.capture_message("before sigterm")
time.sleep(0.2)
os.kill(os.getpid(), signal.SIGTERM)
time.sleep(0.5)
strelton.close(5.0)
"""
        process = subprocess.Popen(
            [sys.executable, "-c", script, server.dsn],
            env=_environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            output, error = process.communicate(timeout=15)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        assert process.returncode == 0, output + error
        body = b"".join(server.requests)
        assert b"before sigterm" in body
        assert b"during signal" in body


def test_captures_after_close_are_counted_instead_of_vanishing() -> None:
    delivered: list[dict[str, object]] = []
    strelton.init(
        dsn="http://" + "bra_test_" + "c" * 24 + "@127.0.0.1:9/1",
        dry_run=True,
        handler=delivered.append,
        integrations=[],
        default_integrations=False,
    )
    strelton.close(0.5)
    before = strelton.stats()
    strelton.capture_message("after close")
    strelton.capture_exception(ValueError("after close"))
    after = strelton.stats()
    assert delivered == []
    assert after["post_shutdown"] - before["post_shutdown"] == 2
    assert after["dropped"] - before["dropped"] == 2
    assert after["accounted"] == after["generated"]
    assert after["balanced"] is True
    drops = strelton.get_telemetry()["drops"]
    assert drops.get("after_shutdown", 0) >= 2
    strelton.init(
        dsn="http://" + "bra_test_" + "c" * 24 + "@127.0.0.1:9/1",
        dry_run=True,
        handler=delivered.append,
        integrations=[],
        default_integrations=False,
    )
    try:
        assert "post_shutdown" not in strelton.stats()
        strelton.capture_message("after re-init")
        assert strelton.flush_report(1.0)["flushed"] is True
    finally:
        strelton.close(0.5)
    assert [event["message"] for event in delivered] == ["after re-init"]


def test_stats_reports_no_post_shutdown_before_any_init() -> None:
    script = """
import json
import strelton

before = strelton.stats()
strelton.init(
    dsn="http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1",
    dry_run=True,
    handler=lambda event: None,
    integrations=[],
    default_integrations=False,
)
live = strelton.stats()
strelton.close(0.5)
print(json.dumps({"before": before, "live": live}))
"""
    output = subprocess.run(
        [sys.executable, "-c", script],
        env=_environment(),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert output.returncode == 0, output.stderr
    payload = __import__("json").loads(output.stdout.strip().splitlines()[-1])
    stats = payload["before"]
    assert stats["post_shutdown"] == 0
    assert stats["dropped"] == 0
    assert stats["generated"] == 0
    assert stats["accounted"] == 0
    assert stats["balanced"] is True
    assert stats["health"] == "uninitialized"
    assert set(stats) - {"post_shutdown"} == set(payload["live"])


def test_stats_keeps_the_session_summary_after_close() -> None:
    dsn = "http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1"
    strelton.init(
        dsn=dsn,
        dry_run=True,
        handler=lambda event: None,
        integrations=[],
        default_integrations=False,
    )
    for index in range(3):
        strelton.capture_message(f"summary-{index}")
    assert strelton.flush_report(1.0)["flushed"] is True
    live = strelton.stats()
    strelton.close(0.5)
    closed = strelton.stats()
    assert closed["final"] is True
    assert closed["generated"] == live["generated"] == 3
    assert closed["delivered"] == live["delivered"] == 3
    assert closed["post_shutdown"] == 0
    strelton.capture_message("after close")
    dropped = strelton.stats()
    assert dropped["post_shutdown"] == 1
    assert dropped["dropped"] == closed["dropped"] + 1
    assert dropped["accounted"] == closed["accounted"] + 1
    assert dropped["generated"] == closed["generated"] + 1
    assert dropped["generated"] == dropped["accounted"]
    strelton.init(
        dsn=dsn,
        dry_run=True,
        handler=lambda event: None,
        integrations=[],
        default_integrations=False,
    )
    try:
        assert "final" not in strelton.stats()
    finally:
        strelton.close(0.5)
