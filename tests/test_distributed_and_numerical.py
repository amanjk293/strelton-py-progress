from __future__ import annotations

from strelton.ai.distributed import detect, summarize
from strelton.ai.numerical import assert_finite, inspect


def test_distributed_detection_and_summary():
    context = detect({"RANK": "1", "LOCAL_RANK": "0", "WORLD_SIZE": "2", "MASTER_ADDR": "h"})
    assert context.is_distributed and context.as_dict()["rank"] == 1
    assert summarize([context])["complete"] is False
    assert detect({}).world_size == 1


def test_numerical_inspection_flags_nan_and_infinity():
    result = inspect([1.0, float("nan"), float("inf")])
    assert result["nan"] == 1 and result["infinite"] == 1
    try:
        assert_finite([float("nan")])
    except FloatingPointError as exc:
        assert "NaN" in str(exc)
    else:
        raise AssertionError("expected FloatingPointError")
