from __future__ import annotations

from pathlib import Path

import strelton
from tools import release_checklist

ROOT = Path(__file__).resolve().parents[1]


def test_current_stable_version_passes_when_final_is_allowed() -> None:
    assert (
        release_checklist.problems(
            strelton.__version__,
            allow_final=True,
            require_clean=False,
        )
        == []
    )


def test_release_candidate_requires_matching_versions_and_changelog() -> None:
    found = release_checklist.problems(
        "1.6.0rc1",
        allow_final=False,
        require_clean=False,
    )
    assert any("version mismatch" in problem for problem in found)
    assert any("CHANGELOG.md has no section" in problem for problem in found)


def test_invalid_version_is_rejected() -> None:
    assert release_checklist.problems(
        "release-one",
        allow_final=True,
        require_clean=False,
    ) == ["invalid PEP 440 release version: 'release-one'"]


def test_release_docs_and_workflow_exist() -> None:
    for name in ("CHECKLIST.md", "CANARY.md", "ROLLBACK.md"):
        assert (ROOT / "docs" / "release" / name).is_file()
    workflow = (ROOT / ".github" / "workflows" / "release-candidate.yml").read_text(
        encoding="utf-8"
    )
    assert "testpypi" in workflow
    assert "pypa/gh-action-pypi-publish" in workflow
