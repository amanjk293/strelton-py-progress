from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tools import changelog_audit

ROOT = Path(__file__).resolve().parents[1]

GOOD = """# Changelog

## Unreleased

### Fixed

- something.

## [1.2.0] - 2026-02-02

## [1.1.0] - 2026-01-02

## [1.0.0] - 2026-01-01
"""


def test_the_repository_changelog_is_consistent() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "changelog_audit.py")],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "changelog ok" in result.stdout


def test_a_forward_moving_date_is_reported() -> None:
    text = GOOD.replace("## [1.1.0] - 2026-01-02", "## [1.1.0] - 2026-03-02")
    issues = changelog_audit.problems(text, version="1.2.0")
    assert any("2026-03-02" in issue for issue in issues)


def test_versions_must_descend() -> None:
    text = GOOD.replace("## [1.1.0]", "## [1.3.0]")
    issues = changelog_audit.problems(text, version="1.3.0")
    assert any("not newer" in issue for issue in issues)


def test_newest_release_must_match_the_package_version() -> None:
    issues = changelog_audit.problems(GOOD, version="9.9.9")
    assert any("9.9.9" in issue for issue in issues)


def test_unreleased_must_come_first() -> None:
    text = GOOD.replace("## Unreleased\n", "").replace(
        "## [1.2.0] - 2026-02-02", "## [1.2.0] - 2026-02-02\n\n## Unreleased"
    )
    issues = changelog_audit.problems(text, version="1.2.0")
    assert any("not Unreleased" in issue for issue in issues)


def test_a_malformed_date_is_reported() -> None:
    text = GOOD.replace("2026-01-01", "2026-1-1")
    issues = changelog_audit.problems(text, version="1.2.0")
    assert any("not YYYY-MM-DD" in issue for issue in issues)
