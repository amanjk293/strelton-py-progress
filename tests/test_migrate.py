from __future__ import annotations

from pathlib import Path

from strelton.ops.migrate import migrate_from_sentry

SOURCE = '''import sentry_sdk
from sentry_sdk.integrations.django import DjangoIntegration

sentry_sdk.init(
    dsn="https://0123456789abcdef0123456789abcdef@example.invalid/1",
    auto_session_tracking=False,
)
'''


def test_migrate_preview_does_not_write(tmp_path: Path):
    path = tmp_path / "app.py"
    path.write_text(SOURCE)
    report = migrate_from_sentry(tmp_path)
    assert report["files_changed"] == 1
    assert report["unsupported_options"] == ["auto_session_tracking"]
    assert path.read_text() == SOURCE
    assert "strelton.compat" in report["files"][0]["diff"]


def test_migrate_write_rewrites_imports(tmp_path: Path):
    path = tmp_path / "app.py"
    path.write_text(SOURCE)
    migrate_from_sentry(tmp_path, write=True)
    updated = path.read_text()
    assert "\nimport sentry_sdk" not in "\n" + updated
    assert "from strelton.compat import sentry_sdk" in updated
    assert "from strelton.compat.sentry_sdk import DjangoIntegration" in updated
    namespace: dict = {}
    exec(compile(updated, str(path), "exec"), namespace)
    assert namespace["DjangoIntegration"] is not None


def test_migrate_ignores_unrelated_files(tmp_path: Path):
    (tmp_path / "plain.py").write_text("print('hello')\n")
    report = migrate_from_sentry(tmp_path)
    assert report["files"] == []
    assert report["files_changed"] == 0
