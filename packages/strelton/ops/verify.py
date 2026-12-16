
from __future__ import annotations

import time
from typing import Any, Optional

from strelton import metrics

_FAKE_DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def _stage(name: str, ok: bool, detail: str, fix: str = "") -> dict[str, Any]:
    return {"stage": name, "ok": bool(ok), "detail": detail, "fix": fix}


def run_verify(
    dsn: Optional[str] = None,
    *,
    framework: Optional[str] = None,
    timeout: float = 2.0,
) -> dict[str, Any]:
    import strelton

    events: list[dict[str, Any]] = []
    dry_run = not dsn
    stages: list[dict[str, Any]] = []
    started = time.monotonic()
    try:
        strelton.init(
            dsn=dsn or _FAKE_DSN,
            dry_run=dry_run,
            handler=events.append,
            tracing=True,
            traces_sample_rate=1.0,
            environment="strelton-verify",
            release="strelton-verify",
        )
        stages.append(_stage("init", True, "SDK initialised", ""))
    except Exception as exc:
        stages.append(
            _stage(
                "init",
                False,
                f"{type(exc).__name__}: {exc}",
                "check STRELTON_DSN and run `strelton doctor`",
            )
        )
        return _result(stages, events, started, framework)

    try:
        error_id = strelton.capture_exception(RuntimeError("strelton verify error"))
        stages.append(
            _stage(
                "error",
                bool(error_id),
                f"event_id={error_id}" if error_id else "no event id returned",
                "enable the framework integration or call capture_exception manually",
            )
        )
    except Exception as exc:
        stages.append(_stage("error", False, str(exc), "report this as an SDK bug"))

    try:
        message_id = strelton.capture_message("strelton verify message")
        stages.append(
            _stage(
                "message",
                bool(message_id),
                f"event_id={message_id}" if message_id else "no event id returned",
                "check before_send and sampling configuration",
            )
        )
    except Exception as exc:
        stages.append(_stage("message", False, str(exc), "report this as an SDK bug"))

    try:
        log_id = strelton.capture_log("strelton verify log", level="info")
        stages.append(
            _stage(
                "log",
                bool(log_id),
                f"event_id={log_id}" if log_id else "no event id returned",
                "enable logs with enable_logs or use capture_log",
            )
        )
    except Exception as exc:
        stages.append(_stage("log", False, str(exc), "enable the logs integration"))

    try:
        metric_id = metrics.count("strelton.verify", 1, unit="count")
        stages.append(
            _stage(
                "metric",
                bool(metric_id),
                f"event_id={metric_id}" if metric_id else "no event id returned",
                "enable metrics or call strelton.metrics.count",
            )
        )
    except Exception as exc:
        stages.append(_stage("metric", False, str(exc), "enable the metrics integration"))

    try:
        transaction = strelton.start_transaction(name="strelton verify", op="verify")
        with strelton.start_span(name="verify-span", op="function") as span:
            span.set_attribute("verify", True)
        transaction.finish()
        stages.append(_stage("trace", True, "transaction and span finished", ""))
    except Exception as exc:
        stages.append(_stage("trace", False, str(exc), "enable tracing with tracing=True"))

    flushed = strelton.flush(timeout)
    stats = strelton.stats()
    delivered = stats.get("delivered", 0)
    ok = flushed and (dry_run or delivered > 0)
    stages.append(
        _stage(
            "transport",
            ok,
            (
                f"dry_run delivered={delivered}"
                if dry_run
                else (
                    f"flushed={flushed} delivered={delivered} "
                    f"last_status={stats.get('last_status')}"
                )
            ),
            "check network access to the DSN host and run `strelton doctor`",
        )
    )
    strelton.close(min(timeout, 0.5))
    return _result(stages, events, started, framework)


def _result(
    stages: list[dict[str, Any]],
    events: list[dict[str, Any]],
    started: float,
    framework: Optional[str],
) -> dict[str, Any]:
    return {
        "ok": all(stage["ok"] for stage in stages),
        "framework": framework or "none",
        "stages": stages,
        "events": len(events),
        "elapsed_ms": round((time.monotonic() - started) * 1000.0, 2),
    }

__all__ = ['run_verify']
