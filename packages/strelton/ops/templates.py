
from __future__ import annotations

from pathlib import Path
from typing import Any

TEMPLATES: dict[str, str] = {
    "plain": '''"""Strelton starter application."""

import os

import strelton

strelton.init(dsn=os.environ["STRELTON_DSN"], environment="development")


def main() -> None:
    try:
        raise RuntimeError("replace me")
    except RuntimeError as exc:
        strelton.capture_exception(exc)
    strelton.flush(2.0)


if __name__ == "__main__":
    main()
''',
    "flask": '''"""Strelton starter for Flask."""

import os

from flask import Flask

import strelton

strelton.init(dsn=os.environ["STRELTON_DSN"], environment="development")
app = Flask(__name__)


@app.get("/")
def index() -> str:
    return "ok"


@app.get("/boom")
def boom() -> str:
    raise RuntimeError("starter failure")


if __name__ == "__main__":
    app.run()
''',
    "fastapi": '''"""Strelton starter for FastAPI."""

import os

from fastapi import FastAPI

import strelton

strelton.init(dsn=os.environ["STRELTON_DSN"], environment="development")
app = FastAPI()


@app.get("/")
def index() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/boom")
def boom() -> dict[str, str]:
    raise RuntimeError("starter failure")
''',
    "django": '''"""Add these lines to settings.py and urls.py."""

# settings.py
import os

import strelton

strelton.init(dsn=os.environ["STRELTON_DSN"], environment="development")

# urls.py
from django.urls import path

from . import views

urlpatterns = [path("", views.index), path("boom/", views.boom)]
''',
}


def render_template(framework: str) -> str:
    try:
        return TEMPLATES[framework]
    except KeyError as exc:
        raise ValueError(
            f"unknown framework {framework!r}; choose {', '.join(sorted(TEMPLATES))}"
        ) from exc


def write_template(framework: str, output: Path) -> dict[str, Any]:
    content = render_template(framework)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")
    return {
        "ok": True,
        "framework": framework,
        "path": str(output),
        "bytes": len(content.encode("utf-8")),
    }

__all__ = ['TEMPLATES', 'render_template', 'write_template']
