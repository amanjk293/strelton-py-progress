import json
import os
import subprocess
import sys
from pathlib import Path

from benchmarks.arena import run as arena

ROOT = Path(__file__).resolve().parents[1]


def row(**values):
    base = {"framework": "flask", "rounds": 5, "requests": 300, "expected": 301}
    base.update(values)
    return base


def test_added_p99_is_the_gap_to_the_no_sdk_baseline():
    outcome = {
        "none": row(p50_ms=0.2, p95_ms=0.3, p99_ms=0.5, p99_ms_min=0.4, p99_ms_max=0.6),
        "strelton": row(
            p50_ms=0.5, p95_ms=0.9, p99_ms=1.5, p99_ms_min=1.4, p99_ms_max=1.6,
            delivered=301, complete=True,
        ),
    }
    table = arena.render_error_path(outcome)
    strelton = next(line for line in table.splitlines() if line.startswith("| strelton"))
    assert "| 1.0 |" in strelton
    assert "301/301" in strelton


def test_an_incomplete_delivery_is_marked():
    outcome = {
        "sentry": row(
            p50_ms=2.7, p95_ms=3.2, p99_ms=3.7, p99_ms_min=3.4, p99_ms_max=4.2,
            delivered=240, complete=False,
        )
    }
    table = arena.render_error_path(outcome)
    assert "240/301" in table
    assert table.rstrip().endswith("| no |")


def test_a_failed_row_shows_the_reason():
    table = arena.render_error_path({"sentry": {"error": "ModuleNotFoundError", "rounds": 0}})
    assert "ModuleNotFoundError" in table
    assert table.count("n/a") >= 7


def test_the_child_reports_percentiles_without_any_sdk():
    env = dict(
        os.environ,
        ARENA_SDK="none",
        ARENA_REQUESTS="5",
        ARENA_FRAMEWORK="flask",
        PYTHONPATH=f"{ROOT}:{ROOT / 'packages'}",
    )
    out = subprocess.run(
        [sys.executable, "-m", "benchmarks.arena.apps.error_path"],
        capture_output=True, text=True, env=env, timeout=120, cwd=str(ROOT),
    )
    assert out.returncode == 0, out.stderr[-400:]
    line = next(item for item in out.stdout.splitlines() if item.startswith("ARENA "))
    payload = json.loads(line[len("ARENA "):])
    assert payload == {
        "framework": "flask",
        "sdk": "none",
        "requests": 5,
        "expected": 6,
        "p50_ms": payload["p50_ms"],
        "p95_ms": payload["p95_ms"],
        "p99_ms": payload["p99_ms"],
        "max_ms": payload["max_ms"],
    }
    assert 0 <= payload["p50_ms"] <= payload["p99_ms"] <= payload["max_ms"]
