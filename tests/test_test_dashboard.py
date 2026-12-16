from __future__ import annotations

from tools.dashboard import render


def test_dashboard_renders_outcomes():
    page = render(
        {
            "summary": {"passed": 1, "failed": 1},
            "tests": [
                {"nodeid": "tests/test_a.py::test_ok", "outcome": "passed", "duration": 0.1},
                {"nodeid": "tests/test_b.py::test_bad", "outcome": "failed", "duration": 0.2},
            ],
        }
    )
    assert "test_ok" in page and "failed: 1" in page and "test_bad" in page
