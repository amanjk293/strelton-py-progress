from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "migration"


def test_migration_pages_exist_and_are_indexed():
    pages = ["bugsnag", "rollbar", "datadog", "newrelic", "opentelemetry"]
    for name in pages:
        path = DOCS / f"{name}.md"
        assert path.is_file(), name
        assert path.read_text(encoding="utf-8").strip()
    index = (DOCS / "README.md").read_text(encoding="utf-8")
    for name in pages:
        assert f"[{name}]({name}.md)" in index.lower() or f"]({name}.md)" in index
