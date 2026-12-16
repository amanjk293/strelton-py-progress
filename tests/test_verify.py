from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from strelton.ops.verify import run_verify

ROOT = Path(__file__).resolve().parents[1]


def test_verify_pipeline_reports_every_stage():
    result = run_verify(timeout=2.0)
    assert result["ok"] is True
    stages = {stage["stage"]: stage for stage in result["stages"]}
    assert set(stages) == {
        "init",
        "error",
        "message",
        "log",
        "metric",
        "trace",
        "transport",
    }
    assert all(stage["ok"] for stage in stages.values())
    assert result["events"] >= 6


def test_verify_cli_json_and_exit_code():
    result = subprocess.run(
        [sys.executable, "-m", "strelton", "--json", "verify"],
        cwd=ROOT,
        env={"PYTHONPATH": str(ROOT / "packages")},
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["ok"] is True
