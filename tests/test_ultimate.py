from __future__ import annotations

import gzip
import importlib
import json
import os
import pkgutil
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, ClassVar

import pytest

import strelton
from strelton.observability.transport import Transport, TransportConfig

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ROOT / "packages"
TOOLS = ROOT / "tools"

EXPECTED_PARITY_CHECKS = {
    "exception_classification",
    "tracing",
    "metrics",
    "sampling",
    "fastapi",
    "concurrent_retention",
    "soak",
    "capture_overhead_and_sampling",
    "worker_scaling",
    "backpressure",
    "retries_and_duplicates",
    "flush_shutdown_under_load",
    "queue_limits_and_backpressure",
    "shutdown_after_handler_failure",
    "repeated_shutdown",
    "event_id_uniqueness",
}


class _Recorder(BaseHTTPRequestHandler):
    status = 200
    delay = 0.0
    requests: ClassVar[list[dict[str, Any]]] = []

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        encoding = self.headers.get("Content-Encoding", "")
        if encoding == "gzip":
            raw = gzip.decompress(raw)
        type(self).requests.append(
            {
                "body": raw,
                "path": self.path,
                "content_type": self.headers.get("Content-Type", ""),
                "encoding": encoding,
            }
        )
        if type(self).delay:
            time.sleep(type(self).delay)
        body = b"{}"
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class _Server:
    def __init__(self, status: int = 200, delay: float = 0.0) -> None:
        _Recorder.status = status
        _Recorder.delay = delay
        _Recorder.requests = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Recorder)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return int(self.httpd.server_address[1])

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.port}/demo"

    @property
    def dsn(self) -> str:
        return f"http://bra_test_{'u' * 24}@127.0.0.1:{self.port}/demo"

    @property
    def requests(self) -> list[dict[str, Any]]:
        return _Recorder.requests

    def __enter__(self) -> _Server:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


def _environment() -> dict[str, str]:
    env = os.environ.copy()
    current = env.get("PYTHONPATH", "")
    entries = [str(PACKAGES), str(TOOLS)]
    env["PYTHONPATH"] = os.pathsep.join(entries + ([current] if current else []))
    return env


def _run_script(script: str, dsn: str, timeout: float = 20.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", script, dsn],
        capture_output=True,
        text=True,
        env=_environment(),
        timeout=timeout,
    )


def _parity_report(full: bool) -> dict[str, Any]:
    command = [
        sys.executable,
        str(TOOLS / "parity_harness.py"),
        "--worker",
        "--mode",
        "checks",
        "--sdk",
        "strelton",
        "--full" if full else "--quick",
        "--soak",
        "1.0" if full else "0.2",
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        env=_environment(),
        timeout=600,
    )
    assert completed.returncode == 0, completed.stderr[-4000:]
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    assert lines, completed.stderr[-4000:]
    return json.loads(lines[-1])


@pytest.fixture(autouse=True)
def _reset_sdk() -> Any:
    strelton.close(0.1)
    yield
    strelton.close(0.1)


def test_every_package_module_imports_cleanly() -> None:
    failed: list[str] = []
    for module in pkgutil.walk_packages(strelton.__path__, strelton.__name__ + "."):
        try:
            importlib.import_module(module.name)
        except BaseException as exc:
            failed.append(f"{module.name}: {type(exc).__name__}: {exc}")
    assert failed == []


def test_every_public_export_resolves_to_a_value() -> None:
    missing = [name for name in strelton.__all__ if getattr(strelton, name, None) is None]
    assert missing == []


def test_parity_quick_checks_all_pass() -> None:
    report = _parity_report(full=False)
    assert report["sdk"] == "strelton"
    assert report["version"] == strelton.__version__
    results = report["results"]
    assert {result["name"] for result in results} == EXPECTED_PARITY_CHECKS
    failed = [
        {"name": result["name"], "status": result["status"], "errors": result["errors"]}
        for result in results
        if result["status"] not in ("PASS", "SKIP")
    ]
    assert failed == []


@pytest.mark.skipif(
    os.environ.get("STRELTON_ULTIMATE_FULL") != "1",
    reason="set STRELTON_ULTIMATE_FULL=1 to run the full 100-worker parity matrix",
)
def test_parity_full_checks_all_pass() -> None:
    report = _parity_report(full=True)
    results = report["results"]
    assert {result["name"] for result in results} == EXPECTED_PARITY_CHECKS
    assert [result["name"] for result in results if result["status"] != "PASS"] == []


@pytest.mark.parametrize("status", [400, 401, 403, 404, 413, 422])
def test_permanent_status_matrix_is_terminal(status: int) -> None:
    with _Server(status=status) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="inline",
                max_retries=3,
                compress=False,
                client_reports=False,
                base_backoff=0.001,
                max_backoff=0.002,
            )
        )
        try:
            assert transport.send({"event_id": "evt-1", "message": "hello"}) is False
            stats = transport.stats()
        finally:
            transport.close()
        assert len(server.requests) == 1
        assert stats["retries"] == 0
        assert stats["last_status"] == status
        assert stats["rejected"] == 1


@pytest.mark.parametrize(
    ("policy", "reason"),
    [
        ("drop_newest", "queue_overflow"),
        ("drop_oldest", "queue_overflow_dropped_oldest"),
    ],
)
def test_queue_policy_reports_its_drop_reason(policy: str, reason: str) -> None:
    with _Server(delay=0.02) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                wire_format="event",
                max_queue=1,
                queue_policy=policy,
                max_retries=0,
                spool_on_overflow=False,
            )
        )
        try:
            for index in range(10):
                transport.send({"event_id": f"evt-{index}", "message": str(index)})
            report = transport.flush_report(5.0)
            stats = transport.stats()
        finally:
            transport.close()
        assert report["drop_reasons"].get(reason, 0) > 0
        assert stats["attempted"] + stats["never_attempted"] == 10


def test_outgoing_body_redacts_email() -> None:
    with _Server() as server:
        assert strelton.init(
            dsn=server.dsn,
            mode="thread",
            batch_size=1,
            wire_format="event",
            max_retries=0,
            dedupe_window=0,
            integrations=[],
            default_integrations=False,
        )
        try:
            strelton.capture_message("contact alice@example.com about the invoice")
            assert strelton.flush(5.0) is True
        finally:
            strelton.close(2.0)
        assert server.requests
        body = b"".join(request["body"] for request in server.requests)
        assert b"alice@example.com" not in body
        assert b"[Filtered]" in body


def test_flush_and_close_are_bounded_with_a_slow_receiver() -> None:
    with _Server(delay=0.2) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                wire_format="event",
                max_queue=5,
                max_retries=0,
                spool_on_overflow=False,
            )
        )
        for index in range(20):
            transport.send({"event_id": f"evt-{index}", "message": str(index)})
        started = time.perf_counter()
        report = transport.flush_report(0.05)
        flush_elapsed = time.perf_counter() - started
        started = time.perf_counter()
        closed = transport.close(0.2)
        close_elapsed = time.perf_counter() - started
    assert flush_elapsed < 2.0
    assert close_elapsed < 3.0
    assert report["timed_out"] is True
    assert report["remaining"] >= 0
    assert "remaining" in closed
    assert "timed_out" in closed


def test_sigint_flushes_queued_event(tmp_path: Path) -> None:
    with _Server(delay=0.4) as server:
        marker = tmp_path / "ready"
        script = """
import faulthandler
import pathlib
import signal
import sys
import time
import strelton

signal.signal(signal.SIGINT, signal.default_int_handler)
strelton.init(
    dsn=sys.argv[1],
    mode="thread",
    max_retries=0,
    batch_size=1,
    wire_format="event",
)
strelton.capture_message("sigint flush")
pathlib.Path(sys.argv[2]).write_text("ready")
faulthandler.dump_traceback_later(8, repeat=False)
time.sleep(30)
"""
        process = subprocess.Popen(
            [sys.executable, "-c", script, server.dsn, str(marker)],
            env=_environment(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            deadline = time.monotonic() + 15.0
            while not marker.exists() and time.monotonic() < deadline:
                if process.poll() is not None:
                    break
                time.sleep(0.02)
            if not marker.exists():
                if process.poll() is None:
                    process.kill()
                _, stderr = process.communicate(timeout=5)
                pytest.fail(f"child did not become ready: {stderr}")
            process.send_signal(signal.SIGINT)
            try:
                process.communicate(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate()
                pytest.fail(
                    "child hung after SIGINT\n"
                    f"stdout:\n{stdout}\nstderr:\n{stderr}"
                )
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        assert process.returncode != 0
        assert server.requests


@pytest.mark.skipif(sys.platform != "linux", reason="SIGSEGV exit behavior is checked on Linux")
def test_sigsegv_does_not_claim_delivery() -> None:
    with _Server(delay=0.1) as server:
        script = """
import sys
import time
import strelton

strelton.init(
    dsn=sys.argv[1],
    mode="at_exit",
    max_retries=0,
    batch_size=1,
    wire_format="event",
)
strelton.capture_message("sigsegv exit")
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
            process.send_signal(signal.SIGSEGV)
            process.communicate(timeout=10)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=5)
        assert process.returncode != 0
        assert server.requests == []


def test_os_exit_does_not_flush() -> None:
    with _Server(delay=0.1) as server:
        script = """
import os
import sys
import strelton

strelton.init(
    dsn=sys.argv[1],
    mode="at_exit",
    max_retries=0,
    batch_size=1,
    wire_format="event",
)
strelton.capture_message("os exit")
os._exit(0)
"""
        result = _run_script(script, server.dsn)
        assert result.returncode == 0, result.stderr
        assert server.requests == []


def test_repeated_normal_exit_delivers_each_event_once() -> None:
    with _Server(delay=0.05) as server:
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
strelton.capture_message("normal exit")
"""
        for _ in range(3):
            result = _run_script(script, server.dsn)
            assert result.returncode == 0, result.stderr
        assert len(server.requests) == 3
        assert all(b"normal exit" in request["body"] for request in server.requests)


def test_nested_sensitive_keys_and_values_are_redacted() -> None:
    secrets = {
        "email": "alice@example.com",
        "card": "4111 1111 1111 1111",
        "jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefghijklmnop",
        "github": "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789",
        "aws": "AKIA" + "IOSFODNN7EXAMPLE",
        "password": "hunter2",
        "nested": "nested-secret-value",
    }
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        dedupe_window=0,
        integrations=[],
        default_integrations=False,
    )
    try:
        strelton.capture_event(
            {
                "message": " | ".join(secrets.values()),
                "user_password": secrets["password"],
                "secret_token": [secrets["password"], secrets["nested"]],
                "nested": {
                    "credentials": {
                        "apiKey": secrets["aws"],
                        "items": [secrets["nested"], {"value": secrets["jwt"]}],
                    }
                },
                "benign": {"list": [secrets["email"], secrets["card"], secrets["github"]]},
            }
        )
        assert strelton.flush(2.0) is True
    finally:
        strelton.close(0.2)
    payload = json.dumps(events)
    for secret in secrets.values():
        assert secret not in payload
    redacted = events[0]
    assert redacted["user_password"] == "[Filtered]"
    assert redacted["secret_token"] == ["[Filtered]", "[Filtered]"]
    assert redacted["nested"]["credentials"]["items"][1]["value"] == "[Filtered]"
    assert redacted["benign"]["list"] == ["[Filtered]", "[Filtered]", "[Filtered]"]


def test_capture_accounting_balances_admitted_and_rejected() -> None:
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        dedupe_window=0,
        before_send=lambda event, hint: None if event.get("message") == "drop" else event,
        integrations=[],
        default_integrations=False,
    )
    try:
        start = strelton.get_telemetry()["accounting"]
        strelton.capture_message("keep-1")
        strelton.capture_message("keep-2")
        strelton.capture_message("drop")
        report = strelton.flush_report(2.0)
        assert report["ok"] is True
        assert report["balanced"] is True
        assert report["accounted"] == 3
        assert strelton.stats()["filtered"] == 1
        snapshot = strelton.get_telemetry()
    finally:
        strelton.close(0.2)
    accounting = snapshot["accounting"]
    assert accounting["attempted"] - start["attempted"] == 3
    assert accounting["admitted"] - start["admitted"] == 2
    assert accounting["rejected"] - start["rejected"] == 1
    assert accounting["balanced"] is True
    assert snapshot["transport"]["send_balanced"] is True
    assert [event["message"] for event in events] == ["keep-1", "keep-2"]


def test_batch_metrics_expose_fill_ratio_and_partial_reasons() -> None:
    with _Server() as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=4,
                batch_window=0.0,
                max_retries=0,
                compress=False,
                client_reports=False,
                spool_on_overflow=False,
            )
        )
        try:
            for index in range(5):
                assert transport.send({"event_id": f"evt-{index}", "message": str(index)})
            assert transport.flush(5.0) is True
            stats = transport.stats()
        finally:
            transport.close()
    assert stats["batches"] == 2
    assert stats["avg_batch_size"] == 2.5
    assert stats["batch_fill_ratio"] == 0.625
    assert stats["partial_flush_reasons"] == stats["partial_batch_reasons"]
    assert stats["partial_flush_reasons"]


def test_transport_rejects_before_queueing_and_balances() -> None:
    with _Server(delay=1.0) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                max_queue=2,
                max_retries=0,
                spool_on_overflow=False,
            )
        )
        try:
            for index in range(20):
                if not transport.can_accept():
                    break
                assert transport.send({"event_id": f"evt-{index}", "message": str(index)})
            assert transport.can_accept() is False
            transport.reject("queue_full")
            stats = transport.stats()
        finally:
            transport.close(0.2)
    assert stats["rejected"] == 1
    assert stats["generated"] == stats["accounted"]
    assert stats["unaccounted"] == 0
    assert stats["balanced"] is True
    assert stats["send_balanced"] is True


def test_saturated_capture_rejects_before_redaction() -> None:
    events: list[dict[str, Any]] = []
    with _Server(delay=1.0) as server:
        assert strelton.init(
            dsn=server.dsn,
            mode="thread",
            handler=events.append,
            workers=1,
            max_queue=1,
            spool_on_overflow=False,
            timeout=5.0,
            max_retries=0,
            dedupe_window=0,
            integrations=[],
            default_integrations=False,
        )
        try:
            for index in range(20):
                strelton.capture_message(f"saturated-{index}")
            report = strelton.flush_report(0.2)
            snapshot = strelton.get_telemetry()
        finally:
            strelton.close(0.2)
    assert snapshot["counters"]["capture_rejected"] >= 1
    assert report["rejected"] >= 1
    assert report["balanced"] is True
    assert report["unaccounted"] == 0
    assert snapshot["accounting"]["balanced"] is True


def test_batches_stay_full_under_backpressure() -> None:
    with _Server(status=503) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=2,
                batch_size=16,
                batch_window=0.05,
                adaptive_batching=False,
                max_queue=500,
                max_retries=0,
                timeout=1.0,
                compress=False,
                client_reports=False,
            )
        )
        try:
            for index in range(200):
                transport.send({"event_id": f"evt-{index}", "message": str(index)})
            transport.flush_report(2.0)
            stats = transport.stats()
        finally:
            transport.close(0.5)
    assert stats["batches"] >= 1
    assert stats["full_batches"] >= 1
    assert stats["full_batches"] > stats["partial_batches"]
    assert stats["batch_fill_ratio"] >= 0.85
    assert stats["partial_batches"] <= stats["batches"]


def test_transport_reports_queue_and_spool_memory() -> None:
    with _Server(delay=0.5) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                max_queue=8,
                max_retries=0,
                wire_format="event",
                spool_on_overflow=False,
            )
        )
        try:
            for index in range(20):
                transport.send({"event_id": f"evt-{index}", "message": str(index)})
            stats = transport.stats()
        finally:
            transport.close(1.0)
    assert stats["queue_depth"] > 0
    assert stats["memory"]["queue_bytes"] > 0
    assert stats["memory"]["spool_bytes"] >= 0
    assert stats["memory"]["spool_events"] >= 0
