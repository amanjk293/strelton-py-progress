from __future__ import annotations

import time

from strelton.observability.profiling import MixedProfiler


def _busy(seconds: float = 0.15) -> None:
    deadline = time.perf_counter() + seconds
    total = 0
    while time.perf_counter() < deadline:
        total += 1


def test_mixed_profiler_collects_samples_links_and_allocations():
    profiler = MixedProfiler(interval=0.005, allocations=True).start("span-1")
    try:
        _busy()
        snapshot = profiler.snapshot()
    finally:
        profiler.stop()
    assert snapshot["sampling"]["samples"] > 0
    assert snapshot["links"]["linked_spans"] >= 1
    assert profiler.linker.stacks("span-1")
    assert "allocations" in snapshot
    assert snapshot["allocations"]["total_bytes"] >= 0


def test_mixed_profiler_without_allocations():
    profiler = MixedProfiler(interval=0.01, allocations=False)
    assert profiler.allocations is None
    assert "allocations" not in profiler.snapshot()
