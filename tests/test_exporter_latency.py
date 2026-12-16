from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_bench():
    spec = importlib.util.spec_from_file_location(
        "bench_export", ROOT / "tools" / "bench_export.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_exporter_enqueue_p99_stays_low():
    result = _load_bench().bench(events=500, workers=2)
    assert result["p99_ms"] < 10.0, result
    assert result["p50_ms"] < 2.0, result
