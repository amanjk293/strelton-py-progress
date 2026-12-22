from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_claims_are_current_and_backed_by_tests() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "claims.py"), "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "claims ok" in result.stdout


def test_claims_have_no_experimental_or_untested_rows() -> None:
    claims = (ROOT / "CLAIMS.md").read_text(encoding="utf-8")
    assert "EXPERIMENTAL" not in claims
    assert "UNTESTED" not in claims
    rows = [
        line
        for line in claims.splitlines()
        if line.startswith("| ") and not line.startswith("| Integration")
    ]
    assert rows
    assert all("| VERIFIED |" in line for line in rows)
