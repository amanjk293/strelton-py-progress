#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import json
import statistics
from pathlib import Path
from time import perf_counter_ns
from typing import Any, Callable

import strelton

DSN = "http://bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


def _percentiles(samples: list[float]) -> dict[str, float]:
    ordered = sorted(samples)
    last = len(ordered) - 1
    return {
        "p50_ms": round(statistics.median(ordered), 4),
        "p95_ms": round(ordered[int(last * 0.95)], 4),
        "p99_ms": round(ordered[int(last * 0.99)], 4),
        "max_ms": round(ordered[last], 4),
        "mean_ms": round(statistics.fmean(ordered), 4),
    }


def _pool(count: int, template: dict[str, Any]) -> Callable[[], Any]:
    items = [copy.deepcopy(template) for _ in range(count)]
    return items.pop


def _sample(count: int, call: Callable[[], Any]) -> dict[str, Any]:
    for _ in range(5):
        call()
    times: list[float] = []
    for _ in range(count):
        started = perf_counter_ns()
        call()
        times.append((perf_counter_ns() - started) / 1e6)
    return {"samples": len(times), **_percentiles(times)}


def _terminal_exception() -> BaseException:
    try:
        raise ValueError("invalid literal for int() with base 10: 'twelve'")
    except ValueError as exc:
        return exc


def _deep_exception(depth: int = 30) -> BaseException:
    def recurse(down: int) -> None:
        if down:
            return recurse(down - 1)
        raise RuntimeError("deep frame failure " + "y" * 120)

    try:
        recurse(depth)
    except RuntimeError as exc:
        return exc


def _init(**options: Any) -> None:
    strelton.init(
        dsn=DSN,
        handler=lambda event: None,
        max_queue=10000,
        workers=1,
        **options,
    )


def _enriched_event() -> tuple[Any, dict[str, Any]]:
    from strelton._facade import _enrich
    from strelton.core.stack import capture_exception as snapshot

    _init(dedupe_window=1.0)
    state = strelton._facade._state
    assert state is not None
    for index in range(20):
        strelton.add_breadcrumb(
            category="ui", message=f"step {index}", data={"index": index}
        )
    strelton.set_tag("route", "/orders/<id>")
    strelton.set_user({"id": "42", "email": "user@example.com"})
    base = snapshot(_terminal_exception())
    base["event_type"] = "exception"
    base.setdefault("level", "error")
    enriched = _enrich(base, metadata=False)
    strelton.close(0.2)
    return state, enriched


def _micro(enriched: dict[str, Any], count: int) -> dict[str, Any]:
    from strelton._facade import _enrich, _finalize_event
    from strelton._json import dumps_bytes
    from strelton.core.dedupe import event_fingerprint
    from strelton.core.stack import capture_exception as snapshot
    from strelton.observability.transport import Transport, TransportConfig

    _init(dedupe_window=1.0)
    try:
        state = strelton._facade._state
        assert state is not None
        transport = Transport(
            TransportConfig(endpoint="http://127.0.0.1:9/e", mode="thread")
        )
        transport._batch_lock.acquire()
        try:
            terminal = _terminal_exception()
            deep = _deep_exception()
            raw = dumps_bytes(enriched)
            next_copy = _pool(count + 8, enriched)
            return {
                "event_json_bytes": len(raw),
                "snapshot_terminal": _sample(count, lambda: snapshot(terminal)),
                "snapshot_deep_30": _sample(count, lambda: snapshot(deep)),
                "enrich": _sample(count, lambda: _enrich(copy.copy(enriched), metadata=False)),
                "filter": _sample(
                    count,
                    lambda: (
                        state.error_filter.classify(dict(enriched)),
                        state.error_filter.prune_groups(dict(enriched)),
                    ),
                ),
                "dedupe": _sample(
                    count,
                    lambda: state.deduplicator.check(event_fingerprint(dict(enriched))),
                ),
                "json_dumps": _sample(count, lambda: dumps_bytes(enriched)),
                "encode_passthrough": _sample(
                    count, lambda: transport._encode_queue_payload(enriched, exact=False)
                ),
                "encode_exact": _sample(
                    count, lambda: transport._encode_queue_payload(enriched, exact=True)
                ),
                "finalize_redaction": _sample(
                    count, lambda: _finalize_event(state, next_copy())
                ),
                "breadcrumb": _sample(
                    count,
                    lambda: strelton.add_breadcrumb(
                        category="ui", message="step", data={"index": 1}
                    ),
                ),
            }
        finally:
            transport._batch_lock.release()
            transport.close(timeout=0.2)
    finally:
        strelton.close(0.2)


def _capture(config: str, count: int) -> dict[str, Any]:
    options: dict[str, Any] = {}
    if config == "byte_ceiling":
        options["queue_max_bytes"] = 262144
    _init(**options)
    try:
        state = strelton._facade._state
        assert state is not None
        for index in range(20):
            strelton.add_breadcrumb(
                category="ui", message=f"step {index}", data={"index": index}
            )
        strelton.set_tag("route", "/orders/<id>")
        strelton.set_user({"id": "42", "email": "user@example.com"})
        transport = state.transport
        pinned = config != "defaults"
        if pinned:
            transport._batch_lock.acquire()
        try:
            warmup = 5 if config == "idle" else 20
            for _ in range(warmup):
                strelton.capture_exception(_terminal_exception())
            depth = transport.stats()["queue_depth"]
            result = _sample(
                count, lambda: strelton.capture_exception(_terminal_exception())
            )
            stats = transport.stats()
        finally:
            if pinned:
                transport._batch_lock.release()
        return {
            "queue_depth_at_measure": depth,
            "queue_max_bytes": stats["queue_max_bytes"],
            "queued_bytes": stats["queued_bytes"],
            "spooled": stats["spooled"],
            "bytes_overflow": stats["queued_bytes_overflow"],
            "dropped": stats["dropped"],
            **result,
        }
    finally:
        strelton.flush(0.3)
        strelton.close(0.3)


def measure(count: int) -> dict[str, Any]:
    _state, enriched = _enriched_event()
    micro = _micro(enriched, count)
    captures = {
        config: _capture(config, count)
        for config in ("defaults", "idle", "compacted", "byte_ceiling")
    }
    caller = ("snapshot_terminal", "enrich", "filter", "encode_passthrough")
    accounted = sum(micro[name]["p50_ms"] for name in caller)
    default_p50 = captures["defaults"]["p50_ms"]
    return {
        "schema": "strelton-capture-stages/1",
        "count": count,
        "mode": "thread transport to a refused port, worker 1, queue 10000",
        "event_json_bytes": micro.pop("event_json_bytes"),
        "stages": micro,
        "captures": captures,
        "caller_path_p50_sum_ms": round(accounted, 4),
        "default_capture_p50_ms": default_p50,
        "unattributed_p50_ms": round(default_p50 - accounted, 4),
        "byte_ceiling_extra_p50_ms": round(
            captures["byte_ceiling"]["p50_ms"] - default_p50, 4
        ),
        "compacted_extra_p50_ms": round(
            captures["compacted"]["p50_ms"] - default_p50, 4
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-bench-capture-stages")
    parser.add_argument("--count", type=int, default=2000)
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args(argv)
    result = measure(max(50, args.count))
    text = json.dumps(result, indent=2, sort_keys=True)
    print(text)
    if args.json_out:
        path = Path(args.json_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
