"""django-ninja answers most errors itself, so Django's signal never fires.

`NinjaAPI.on_exception` is patched at the class, which covers both the default handler (which
re-raises and would be reported by the Django receiver) and a registered
`@api.exception_handler` that returns a response, where the exception is consumed inside ninja.
The `_is_captured` marker keeps the two paths from reporting the same exception twice.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

if importlib.util.find_spec("ninja") is None:
    pytest.skip("django-ninja is not installed", allow_module_level=True)

ROOT = Path(__file__).resolve().parents[1]
PROBE = ROOT / "tests" / "_ninja_probe.py"


def _run(scenario: str) -> dict:
    env = {**os.environ, "PYTHONPATH": f"{ROOT}{os.pathsep}{ROOT / 'packages'}"}
    result = subprocess.run(
        [sys.executable, str(PROBE), scenario],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        cwd=str(ROOT),
    )
    assert result.returncode == 0, result.stderr[-3000:]
    return json.loads(result.stdout.strip().splitlines()[-1])


def test_handled_ninja_exception_is_reported():
    outcome = _run("handled")
    assert outcome["status"] == 500
    assert outcome["events"] == 1, outcome
    assert outcome["types"] == ["ValueError"]
    assert outcome["exception_type"] == "ValueError"
    assert outcome["framework"] == "django-ninja"
    assert outcome["has_request"] is True
    assert outcome["route"] == "/api/orders/<order_id>"
    assert outcome["method"] == "GET"
    assert outcome["leaked"] is False


def test_handled_ninja_exception_is_reported_through_asgi():
    outcome = _run("handled_asgi")
    assert outcome["status"] == 500
    assert outcome["events"] == 1, outcome
    assert outcome["exception_type"] == "ValueError"
    assert outcome["framework"] == "django-ninja"
    assert outcome["route"] == "/api/orders/<order_id>"
    assert outcome["method"] == "GET"
    assert outcome["leaked"] is False


def test_reraised_ninja_exception_is_reported_once():
    outcome = _run("reraised")
    assert outcome["status"] == 500
    assert outcome["events"] == 1, outcome
    assert outcome["types"] == ["ValueError"]


def test_ninja_http_error_is_not_reported():
    outcome = _run("http_error")
    assert outcome["status"] == 404
    assert outcome["events"] == 0, outcome


def test_successful_ninja_response_reports_nothing():
    outcome = _run("ok_response")
    assert outcome["status"] == 200
    assert outcome["events"] == 0, outcome


def test_import_hook_covers_ninja_imported_after_init():
    outcome = _run("late_import")
    assert outcome["events"] == 1, outcome
    assert outcome["exception_type"] == "ValueError"
    assert outcome["framework"] == "django-ninja"
