
from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any


def inspect(values: Iterable[Any]) -> dict[str, Any]:
    total = 0
    nan = 0
    infinite = 0
    minimum = math.inf
    maximum = -math.inf
    for value in values:
        total += 1
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isnan(number):
            nan += 1
            continue
        if math.isinf(number):
            infinite += 1
            continue
        minimum = min(minimum, number)
        maximum = max(maximum, number)
    return {
        "count": total,
        "nan": nan,
        "infinite": infinite,
        "min": None if minimum is math.inf else minimum,
        "max": None if maximum is -math.inf else maximum,
    }


def assert_finite(values: Iterable[Any], name: str = "tensor") -> None:
    result = inspect(values)
    if result["nan"] or result["infinite"]:
        raise FloatingPointError(
            f"{name} contains {result['nan']} NaN and {result['infinite']} infinite values"
        )


__all__ = ["assert_finite", "inspect"]
