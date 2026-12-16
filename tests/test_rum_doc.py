from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_rum_quickstart_has_loader_and_privacy_note():
    text = (ROOT / "docs" / "rum" / "QUICKSTART.md").read_text(encoding="utf-8")
    assert "Sentry.init" in text
    assert "bra_pub_" in text
    assert "replaysSessionSampleRate" in text
    assert "application/x-sentry-envelope" in text
