from __future__ import annotations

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
