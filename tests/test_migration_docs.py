from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "migration"


def test_migration_pages_exist_and_link_codemod():
    pages = ["sentry", "bugsnag", "rollbar", "datadog", "newrelic", "opentelemetry"]
    for name in pages:
        path = DOCS / f"{name}.md"
        assert path.is_file(), name
        assert path.read_text(encoding="utf-8").strip()
    index = (DOCS / "README.md").read_text(encoding="utf-8")
    assert "strelton migrate from-sentry" in index
    sentry = (DOCS / "sentry.md").read_text(encoding="utf-8")
    assert "strelton migrate from-sentry" in sentry
    assert "strelton verify" in sentry
