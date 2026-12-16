from __future__ import annotations

from strelton.ai.silent_failures import SilentFailureMonitor


def test_silent_failure_monitor_flags_nan_zero_and_stalls():
    monitor = SilentFailureMonitor(patience=2)
    assert "loss_nan" in monitor.observe("loss", float("nan"))
    assert "zero_loss" in monitor.observe("loss", 0.0)
    monitor.observe("accuracy", 0.5)
    monitor.observe("accuracy", 0.5)
    assert "accuracy_stalled" in monitor.observe("accuracy", 0.5)
    assert monitor.empty_batches([])
