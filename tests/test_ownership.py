from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import strelton
from strelton.core.stack import capture_exception


def test_in_app_frames_include_codeowners(tmp_path: Path) -> None:
    root = tmp_path / "app"
    (root / ".github").mkdir(parents=True)
    (root / ".github" / "CODEOWNERS").write_text(
        "* @platform\nsrc/* @payments\n", encoding="utf-8"
    )
    (root / "src").mkdir()
    module = root / "src" / "checkout.py"
    module.write_text(
        "def boom():\n    raise RuntimeError('boom')\n",
        encoding="utf-8",
    )
    spec = importlib.util.spec_from_file_location("checkout_owners", module)
    loaded = importlib.util.module_from_spec(spec)
    sys.modules["checkout_owners"] = loaded
    spec.loader.exec_module(loaded)
    try:
        loaded.boom()
    except RuntimeError as exc:
        event = capture_exception(exc, roots=[str(root)])
    finally:
        sys.modules.pop("checkout_owners", None)
    frame = event["frames"][-1]
    assert frame["in_app"] is True
    assert frame["owners"] == ["@payments"]


def test_event_includes_commit_when_release_is_a_git_sha(monkeypatch) -> None:
    commit = "a" * 40
    monkeypatch.setenv("STRELTON_RELEASE", commit)
    events: list[dict] = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
    )
    try:
        strelton.capture_event({"type": "message", "message": "hello"})
    finally:
        strelton.close(0.1)
    assert events[0]["release"] == commit
    assert events[0]["commit"] == {"id": commit}
