from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_changelog_policy_and_entry_exist():
    policy = (ROOT / "docs" / "CHANGELOG_POLICY.md").read_text(encoding="utf-8")
    assert "Keep a Changelog" in policy
    assert "Unreleased" in policy
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "## Unreleased" in changelog
    assert "strelton verify" in changelog
