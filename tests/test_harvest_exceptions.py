from __future__ import annotations

from pathlib import Path

from tools.harvest_exceptions import harvest


def test_harvest_finds_raise_sites(tmp_path: Path):
    source = tmp_path / "sample.py"
    source.write_text("def f():\n    raise ValueError('x')\n")
    sites = harvest(tmp_path)
    assert sites == [{"file": str(source), "line": 2, "exception": "ValueError"}]
