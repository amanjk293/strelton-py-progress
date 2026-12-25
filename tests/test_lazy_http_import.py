"""`init` must not import `http.client` (and with it `ssl`) unless tracing asks for it.

The eager patch cost ~31 ms of every startup and monkey-patched a module the app might never use;
the import hook patches it the moment it does arrive. These run in a subprocess because both
`sys.modules` and the patched class are process-global.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

PROBE = r"""
import json
import sys

import strelton
from strelton.observability import tracing

mode = sys.argv[1]
if mode == "alias-before-init":
    from http.client import HTTPConnection  # noqa: F401

strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    dry_run=True,
    tracing=mode != "late",
    default_integrations=False,
)

report = {
    "imported_at_init": "http.client" in sys.modules,
    "patched_at_init": "http.client" in tracing._instrumented,
}
if mode == "late":
    import http.client  # noqa: F401

report["patched_end"] = "http.client" in tracing._instrumented
strelton.close(0.1)
print(json.dumps(report))
"""


def _run(mode: str) -> dict[str, bool]:
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": f"{root}{os.pathsep}{root / 'packages'}"}
    result = subprocess.run(
        [sys.executable, "-c", PROBE, mode],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_init_without_tracing_does_not_import_http_client():
    report = _run("late")
    assert report["imported_at_init"] is False
    assert report["patched_at_init"] is False
    assert report["patched_end"] is True, "an http.client imported later must still be instrumented"


CONCURRENT_PROBE = r"""
import json
import threading

import strelton
from strelton.observability import tracing

strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    dry_run=True,
    tracing=False,
    default_integrations=False,
)
errors = []


def load():
    try:
        import http.client  # noqa: F401
    except BaseException as exc:  # noqa: BLE001
        errors.append(repr(exc))


threads = [threading.Thread(target=load) for _ in range(8)]
for thread in threads:
    thread.start()
for thread in threads:
    thread.join(30)
print(
    json.dumps(
        {
            "errors": errors,
            "alive": [t.is_alive() for t in threads],
            "patched": "http.client" in tracing._instrumented,
        }
    )
)
"""


def test_concurrent_imports_patch_http_client_once():
    root = Path(__file__).resolve().parents[1]
    env = {**os.environ, "PYTHONPATH": f"{root}{os.pathsep}{root / 'packages'}"}
    result = subprocess.run(
        [sys.executable, "-c", CONCURRENT_PROBE],
        capture_output=True,
        text=True,
        timeout=120,
        env=env,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report["errors"] == []
    assert report["alive"] == [False] * 8
    assert report["patched"] is True


def test_init_with_tracing_patches_http_client_eagerly():
    report = _run("alias-before-init")
    assert report["imported_at_init"] is True
    assert report["patched_at_init"] is True
    assert report["patched_end"] is True
