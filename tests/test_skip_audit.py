from __future__ import annotations

from pathlib import Path

from tools.skip_audit import GROUPS, audit, classify, measure

ROWS = "\n".join(
    f"| {label} | {count} |" for label, count in zip(GROUPS.values(), (3, 2, 1, 1, 1, 1))
)


def _doc(tmp_path: Path, header: str = "**9 passed, 9 skipped in 1 s**") -> Path:
    path = tmp_path / "test-suite.md"
    path.write_text(f"{header}\n\n| Group | Tests | Why |\n|---|---|---|\n{ROWS}\n")
    return path


def _junit(tmp_path: Path, skips: list[str], passed: int = 9) -> Path:
    cases = [
        f'<testcase classname="tests.test_a" name="test_p{index}"/>' for index in range(passed)
    ]
    cases += [
        f'<testcase classname="tests.test_a" name="test_s{index}">'
        f'<skipped message="{message}"/></testcase>'
        for index, message in enumerate(skips)
    ]
    path = tmp_path / "junit.xml"
    path.write_text(f"<testsuites><testsuite>{''.join(cases)}</testsuite></testsuites>")
    return path


SKIPS = (
    ["could not import 'django': No module named 'django'"] * 3
    + ["collection skipped"] * 2
    + ["falcon is not installed here; set STRELTON_REQUIRE_FRAMEWORKS=1 to enforce"]
    + ["needs uvicorn and django installed"]
    + ["kafka client is not importable: No module named 'kafka'"]
    + ["set STRELTON_ULTIMATE_FULL=1 to run the full 100-worker parity matrix"]
)


def test_classify_maps_each_documented_group() -> None:
    assert classify("collection skipped") == "collection"
    assert classify("could not import 'django': No module named 'django'") == "importorskip"
    assert (
        classify("django is not installed here; set STRELTON_REQUIRE_FRAMEWORKS=1 to enforce")
        == "presence"
    )
    assert classify("needs uvicorn and django installed") == "django_deploy"
    assert classify("kafka client is not importable: No module named 'kafka'") == "kafka"
    assert (
        classify("set STRELTON_ULTIMATE_FULL=1 to run the full 100-worker parity matrix")
        == "parity"
    )
    assert classify("something new") == "other"


def test_audit_accepts_a_matching_doc(tmp_path: Path) -> None:
    measured = measure(_junit(tmp_path, SKIPS))
    assert measured["skipped"] == 9
    assert audit(_doc(tmp_path), measured) == []


def test_audit_reports_a_drifted_total(tmp_path: Path) -> None:
    measured = measure(_junit(tmp_path, SKIPS))
    problems = audit(_doc(tmp_path, header="**9 passed, 8 skipped in 1 s**"), measured)
    assert problems == ["doc says 8 skipped, run had 9"]


def test_audit_ignores_the_passed_count(tmp_path: Path) -> None:
    measured = measure(_junit(tmp_path, SKIPS))
    assert audit(_doc(tmp_path, header="**1200 passed, 9 skipped in 1 s**"), measured) == []


def test_audit_reports_a_drifted_group_and_an_unclassified_skip(tmp_path: Path) -> None:
    measured = measure(_junit(tmp_path, [*SKIPS, "a brand new reason"]))
    problems = audit(_doc(tmp_path), measured)
    assert "doc says 9 skipped, run had 10" in problems
    assert "unclassified skip (1): a brand new reason" in problems
