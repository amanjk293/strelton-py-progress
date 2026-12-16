from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_privacy_page_lists_categories_and_controls():
    text = (ROOT / "docs" / "privacy" / "DATA_COLLECTION.md").read_text(
        encoding="utf-8"
    )
    for category in (
        "Errors",
        "Breadcrumbs",
        "Traces",
        "Logs",
        "Metrics",
        "Profiles",
        "Replays",
    ):
        assert category in text
    assert "strelton privacy-test" in text
    assert "STRELTON_ENABLED=0" in text
    assert "Never collected by default" in text
