from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from tools import claims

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


def _junit(tmp_path: Path, cases: str) -> Path:
    path = tmp_path / "junit.xml"
    path.write_text(f"<testsuites><testsuite>{cases}</testsuite></testsuites>")
    return path


def test_junit_results_read_pytest_classname_entries(tmp_path: Path) -> None:
    junit = _junit(
        tmp_path,
        '<testcase classname="tests.test_framework_error_conformance"'
        ' name="test_django_native_signal"/>'
        '<testcase classname="tests.test_framework_error_conformance"'
        ' name="test_falcon_error_handler"><skipped message="no falcon"/></testcase>',
    )
    results = claims._junit_results(junit)
    prefix = "tests/test_framework_error_conformance.py::"
    assert results[prefix + "test_django_native_signal"] == "passed"
    assert results[prefix + "test_falcon_error_handler"] == "skipped"


def test_check_with_junit_separates_skipped_failed_and_missing(tmp_path: Path, capsys) -> None:
    junit = _junit(
        tmp_path,
        '<testcase classname="tests.test_framework_error_conformance"'
        ' name="test_django_native_signal"/>'
        '<testcase classname="tests.test_framework_error_conformance"'
        ' name="test_falcon_error_handler"><skipped message="no falcon"/></testcase>'
        '<testcase classname="tests.test_framework_error_conformance"'
        ' name="test_tornado_native_hook"><failure message="boom"/></testcase>',
    )
    code = claims.check(junit)
    assert code == 1
    captured = capsys.readouterr().out
    prefix = "tests/test_framework_error_conformance.py::"
    assert "error: Django:" not in captured
    assert f"Falcon: {prefix}test_falcon_error_handler was skipped" in captured
    assert f"Tornado: {prefix}test_tornado_native_hook failed" in captured
    assert f"Flask: {prefix}test_flask_native_signal is absent" in captured
