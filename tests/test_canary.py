from __future__ import annotations

import json
import subprocess
import sys


def test_canary_emits_expected_event():
    result = subprocess.run(
        [sys.executable, "tools/canary.py"],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    assert json.loads(result.stdout)["ok"] is True
