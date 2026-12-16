
from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any


class SilentFailureMonitor:
    def __init__(self, patience: int = 3) -> None:
        self.patience = patience
        self._history: dict[str, list[float]] = {}

    def observe(self, name: str, value: float) -> list[str]:
        findings: list[str] = []
        number = float(value)
        if math.isnan(number):
            findings.append(f"{name}_nan")
        elif math.isinf(number):
            findings.append(f"{name}_infinite")
        history = self._history.setdefault(name, [])
        history.append(number)
        if name == "loss" and number == 0.0:
            findings.append("zero_loss")
        if len(history) >= self.patience + 1:
            window = history[-(self.patience + 1) :]
            if len(set(window)) == 1 and name in {"loss", "accuracy"}:
                findings.append(f"{name}_stalled")
        del history[: max(0, len(history) - 100)]
        return findings

    def empty_batches(self, batches: Iterable[Any]) -> bool:
        return not any(True for _ in batches)


__all__ = ["SilentFailureMonitor"]
