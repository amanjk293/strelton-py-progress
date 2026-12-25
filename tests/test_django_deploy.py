"""Django served the way a deployment serves it: a real uvicorn process, `project.asgi:application`.

The auto installer only wraps `get_asgi_application`/`get_wsgi_application`, and the canonical
project layout imports those names at module scope before `strelton.init()` runs (`init` usually
lives in `AppConfig.ready()` or `settings.py`), so the returned handler was never wrapped and the
request/transaction half of the SDK was dead on those deployments. `install_django` now also patches
`ASGIHandler.__call__`/`WSGIHandler.__call__`, which covers handlers built before `init()`.

Each case runs `tests/_asgi_deploy_probe.py` in a subprocess so the django settings module is fresh.
The probe polls for the expected events instead of flushing once: the response reaches the client
before the middleware's `finally` runs, so a single `flush()` after the request can legitimately
return while the events are still undelivered (observed as a 1-in-3 flake under suite load).
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("uvicorn") is None or importlib.util.find_spec("django") is None,
    reason="needs uvicorn and django installed",
)

PROBE = Path(__file__).with_name("_asgi_deploy_probe.py")
ROOT = Path(__file__).resolve().parents[1]


def _run(mode: str) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "packages"), str(ROOT)])
    proc = subprocess.run(
        [sys.executable, str(PROBE), mode],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    lines = [line for line in proc.stdout.splitlines() if line.startswith("{")]
    assert lines, proc.stdout + proc.stderr
    return json.loads(lines[-1])


def _errors(result: dict) -> int:
    return result["kinds"].get("ValueError", 0) + result["kinds"].get("RuntimeError", 0)


@pytest.mark.parametrize("mode", ["init-after", "init-before", "wsgi-prebuilt"])
def test_deployed_django_reports_one_error_and_one_request(mode: str):
    result = _run(mode)
    assert result["status"] == 500, result
    assert result["exception_type"] == "ValueError", result
    assert _errors(result) == 1, result
    assert result["kinds"].get("request") == 1, result
    assert result["route"] == "/orders/<str:order_id>", result
    assert result["leaked"] is False, result


def test_handler_built_before_init_is_wrapped_by_the_class_patch():
    result = _run("init-after")
    assert result["app_type"] == "ASGIHandler"


def test_long_lived_app_is_still_wrapped_by_the_middleware():
    result = _run("init-before")
    assert result["app_type"] == "ASGIMiddleware"
    # the middleware also sees the lifespan scope; it must not report django's refusal as an error
    assert result["kinds"].get("lifespan") == 1
