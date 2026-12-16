from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_bench():
    spec = importlib.util.spec_from_file_location(
        "bench_coldstart", ROOT / "tools" / "bench_coldstart.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_coldstart_import_and_init_are_bounded():
    result = _load_bench().bench(runs=2)
    assert result["import_ms"]["p50"] < 500.0, result
    assert result["init_ms"]["p50"] < 500.0, result
