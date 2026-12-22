from __future__ import annotations

import json
from pathlib import Path

from tools import release_quality_gate as release_gate


def _soak(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "passed": True,
        "sdk_growth_mb": 0.0341,
        "max_sdk_growth_mb": 8.0,
        "sdk_slope_mb_per_hour": 0.0031,
        "sdk_slope_limit": 1.0,
        "rss_growth_mb": 7.149,
        "max_growth_mb": 16.0,
        "rss_slope_mb_per_hour": 0.234,
        "rss_slope_limit": 10.0,
        "peak_threads": 6,
        "max_threads": 16,
        "samples_balanced": True,
        "samples": [{"balanced": True}, {"balanced": True}],
        "error": "",
    }
    data.update(overrides)
    return data


def _bench(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "p50_ms": 0.01,
        "p999_ms": 0.08,
        "events_per_request": 62.0,
        "redaction_enabled": True,
        "zero_loss": True,
        "balanced": True,
        "unaccounted": 0,
        "dropped": 0,
        "rejected": 0,
        "pending": 0,
    }
    data.update(overrides)
    return data


def _write(tmp_path: Path, data: dict[str, object]) -> Path:
    path = tmp_path / "result.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_soak_gate_accepts_a_clean_six_hour_result(tmp_path: Path) -> None:
    checks = release_gate._soak_checks(_write(tmp_path, _soak()))
    assert all(check["ok"] for check in checks), checks


def test_soak_gate_rejects_growth_and_unbalanced_samples(tmp_path: Path) -> None:
    checks = release_gate._soak_checks(
        _write(
            tmp_path,
            _soak(
                sdk_slope_mb_per_hour=11.36,
                samples=[{"balanced": True}, {"balanced": False}],
            ),
        )
    )
    failures = {check["name"] for check in checks if not check["ok"]}
    assert failures == {"soak_sdk_slope", "soak_accounting"}


def test_committed_soak_summary_passes_the_gate() -> None:
    summary = Path(__file__).resolve().parents[1] / "docs" / "benchmarks" / "soak-1.5.4.json"
    checks = release_gate._soak_checks(summary)
    assert all(check["ok"] for check in checks), checks


def test_slow_sink_limit_stays_strict_on_quiet_hosts() -> None:
    assert release_gate._slow_p999_limit(0.04) == 0.25
    assert release_gate._slow_p999_limit(0.08) == 0.4


def test_zero_loss_counts_rejected_and_pending_events() -> None:
    from tools.bench_capture import _zero_loss

    assert _zero_loss({"dropped": 0, "rejected": 0, "unaccounted": 0, "pending": 0})
    assert not _zero_loss({"dropped": 0, "rejected": 1, "unaccounted": 0, "pending": 0})
    assert not _zero_loss({"dropped": 0, "rejected": 0, "unaccounted": 0, "pending": 1})


def test_target_checks_accept_the_release_target() -> None:
    checks = release_gate._target_checks(_bench(), [_bench(), _bench()])
    assert all(check["ok"] for check in checks), checks


def test_target_checks_reject_latency_batch_and_loss_regressions() -> None:
    dead = _bench(p50_ms=0.2)
    slow = [
        _bench(events_per_request=49.0, p50_ms=0.15),
        _bench(events_per_request=49.0, p50_ms=0.15, zero_loss=False),
        _bench(redaction_enabled=False),
    ]
    checks = release_gate._target_checks(dead, slow)
    failures = {check["name"] for check in checks if not check["ok"]}
    assert failures == {
        "dead_sink_p50",
        "slow_sink_p50",
        "slow_sink_events_per_request",
        "slow_sink_redaction",
        "slow_sink_zero_loss",
    }


def test_doctor_gate_has_an_actionable_next_step() -> None:
    check = release_gate._doctor_gate()
    assert check["ok"] is True, check
    assert "actionable=True" in check["detail"]


def _synthetic_wheel(path: Path, omit: str | None = None) -> Path:
    import zipfile

    from tools import release_gate as wheel_release_gate

    with zipfile.ZipFile(path, "w") as archive:
        for name in sorted(wheel_release_gate.wheel_audit().source_names()):
            if name != omit:
                archive.writestr(name, "")
        archive.writestr(
            "strelton-1.6.7.dist-info/METADATA",
            "Metadata-Version: 2.4\nName: strelton\nVersion: 1.6.7\n",
        )
    return path


def test_wheel_info_rejects_a_wheel_that_drops_a_runtime_module(tmp_path: Path):
    from tools import release_gate as wheel_release_gate

    wheel = _synthetic_wheel(tmp_path / "partial.whl", omit="strelton/_json.py")
    problems = wheel_release_gate.wheel_info(wheel, "1.6.7")["problems"]
    assert any("_json.py" in problem for problem in problems), problems


def test_wheel_info_accepts_a_complete_wheel(tmp_path: Path):
    from tools import release_gate as wheel_release_gate

    wheel = _synthetic_wheel(tmp_path / "complete.whl")
    assert wheel_release_gate.wheel_info(wheel, "1.6.7")["problems"] == []
