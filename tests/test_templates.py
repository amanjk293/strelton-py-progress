from __future__ import annotations

import ast
from pathlib import Path

from strelton.ops.templates import TEMPLATES, render_template, write_template


def test_every_template_is_valid_python_and_initialises_sdk():
    for framework in ("plain", "flask", "fastapi", "django"):
        source = render_template(framework)
        ast.parse(source)
        assert "strelton.init(" in source
        assert "STRELTON_DSN" in source


def test_unknown_template_is_rejected():
    try:
        render_template("rails")
    except ValueError as exc:
        assert "unknown framework" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_write_template_creates_file(tmp_path: Path):
    result = write_template("plain", tmp_path / "app.py")
    assert result["ok"] is True
    assert (tmp_path / "app.py").read_text() == TEMPLATES["plain"]
