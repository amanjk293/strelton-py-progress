import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "release_notes", ROOT / "tools" / "release_notes.py"
)
assert SPEC is not None and SPEC.loader is not None
release_notes = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release_notes)


def test_build_body_uses_changelog_section() -> None:
    body = release_notes.build_body("1.4.6")
    assert body.startswith(
        "This release was prepared by an AI agent (OpenHands) on behalf of the "
        "repository owner."
    )
    assert "Session envelope items now follow the standard session schema" in body
    assert "Check-in envelope items expose `environment`" in body
    assert "python -m pip install --upgrade strelton==1.4.6" in body
    assert "https://pypi.org/project/strelton/1.4.6/" in body
    assert "compare/v1.4.5...v1.4.6" in body


def test_build_body_accepts_v_prefixed_version() -> None:
    assert release_notes.build_body("v1.4.6") == release_notes.build_body("1.4.6")


def test_build_body_rejects_unknown_version() -> None:
    with pytest.raises(SystemExit, match="no changelog section"):
        release_notes.build_body("9.9.9")
