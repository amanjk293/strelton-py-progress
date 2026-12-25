"""Redaction loads on first use, not during init.

The facade and the breadcrumb buffer each built a `Redactor` at import, and `init()` warmed the
structural-secret alternation eagerly, so `strelton.core.redaction` - 27 ms of module plus its regex
constants - sat on the init path. Both construction sites are lazy now: init leaves the module
unimported and the first delivery pays the import once on the transport worker, never on the thread
that captured.

A `handler=` alone still delivers on the worker; only `dry_run=True` (which `tools/bench_gate.py`
uses for its cold sample) and `mode="inline"` finalize on the capturing thread, and there the first
capture pays the import once, 21-25 ms. The test below pins the worker case; D124 records why the
other two are not worth warming from init.
"""

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import strelton
from strelton.core import breadcrumbs, redaction


def _wait_for_compile(deadline_seconds: float = 2.0) -> bool:
    deadline = time.monotonic() + deadline_seconds
    while time.monotonic() < deadline:
        if redaction._STRUCTURAL_SECRET is not None:
            return True
        time.sleep(0.01)
    return redaction._STRUCTURAL_SECRET is not None


def test_init_does_not_import_redaction(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": f"{root}{os.pathsep}{root / 'packages'}"}
    script = "\n".join(
        (
            "import sys",
            "import strelton",
            "strelton.init(dsn='http://bra_test_' + 'f' * 24 + '@127.0.0.1:9/1', dry_run=True)",
            "print('redaction-loaded:', 'strelton.core.redaction' in sys.modules)",
            "strelton.close(0.2)",
        )
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        cwd=str(tmp_path),
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.strip().splitlines()[-1] == "redaction-loaded: False"


def test_breadcrumb_redactor_is_built_on_first_use():
    breadcrumbs.configure_breadcrumbs(redactor=None)
    assert breadcrumbs._REDACTOR is None
    breadcrumbs.add_breadcrumb("navigation", message="hello")
    assert breadcrumbs._REDACTOR is not None


def test_state_redactor_builds_at_first_delivery():
    delivered = threading.Event()
    strelton.init(
        dsn="http://bra_test_" + "f" * 24 + "@127.0.0.1:9/1",
        handler=lambda event: delivered.set(),
    )
    try:
        state = strelton._facade._state
        assert state.redactor._redactor is None
        strelton.capture_message("hello")
        assert delivered.wait(5)
        assert state.redactor._redactor is not None
    finally:
        strelton.close(0.5)


def test_warm_runs_at_most_once():
    redaction._WARMED = False
    before = sum(
        1 for thread in threading.enumerate() if thread.name == "strelton-redaction-warm"
    )

    redaction.warm_structural_secret()
    redaction.warm_structural_secret()
    redaction.warm_structural_secret()

    after = sum(
        1 for thread in threading.enumerate() if thread.name == "strelton-redaction-warm"
    )
    assert after - before <= 1


def test_redaction_still_compiles_lazily_without_init():
    redaction._STRUCTURAL_SECRET = None
    assert redaction._structural_secret() is not None
    assert redaction._STRUCTURAL_SECRET is not None


def test_worker_delivery_keeps_redaction_off_the_capturing_thread(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": f"{root}{os.pathsep}{root / 'packages'}"}
    script = "\n".join(
        (
            "import time",
            "import strelton",
            "strelton.init(dsn='http://bra_test_' + 'f' * 24 + '@127.0.0.1:9/1')",
            "elapsed = []",
            "for index in range(2):",
            "    started = time.perf_counter_ns()",
            "    strelton.capture_exception(ValueError(f'capture {index}'))",
            "    elapsed.append((time.perf_counter_ns() - started) / 1_000_000.0)",
            "print('capture-ms: ' + ' '.join(f'{value:.3f}' for value in elapsed))",
            "strelton.close(0.2)",
        )
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        cwd=str(tmp_path),
    )
    assert result.returncode == 0, result.stderr[-2000:]
    line = result.stdout.strip().splitlines()[-1]
    samples = [float(value) for value in line.split(":")[1].split()]
    assert max(samples) < 5.0, result.stdout
