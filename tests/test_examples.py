from __future__ import annotations

import runpy
from pathlib import Path

import pytest


@pytest.mark.parametrize("name", ["quickstart.py", "async_app.py"])
def test_example_runs(name: str, capsys):
    path = Path("examples") / name
    runpy.run_path(str(path), run_name="__main__")
    assert path.exists()
