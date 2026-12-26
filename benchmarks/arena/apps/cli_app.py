from __future__ import annotations

import json
import os
import sys
import time
import warnings
from typing import Any

from benchmarks.arena import adapters, workload

USER = {"id": "9912", "email": "alice.chen@example.com", "username": "alice"}
TAGS = {"app": "checkout", "region": "eu-west-1", "version": "4.2.1"}
CONTEXT = {"order": {"id": "48213", "total": 149.99, "currency": "EUR"}}


def _prepare(adapter: Any) -> None:
    adapter.set_user(USER)
    for key, value in TAGS.items():
        adapter.set_tag(key, value)
    adapter.set_context("order", {"id": "48213", "total": 149.99})
    for step in ("cart.loaded", "coupon.applied", "payment.attempted"):
        adapter.breadcrumb(step, "checkout", {"step": step})


def _emit(payload: dict[str, Any]) -> None:
    sys.stdout.write("ARENA " + json.dumps(payload) + "\n")
    sys.stdout.flush()


def sweep(adapter: Any, limit: str | None) -> None:
    _prepare(adapter)
    completed = 0
    for plant in workload.PLANTS:
        if plant.category in {"crash_at_exit", "fork"}:
            continue
        if limit and plant.id != limit:
            continue
        started = time.perf_counter()
        adapter.set_tag("plant", plant.id)
        try:
            workload.raise_plant(plant)
        except BaseException as exc:
            adapter.capture(exc, plant.payload())
        finally:
            elapsed = time.perf_counter() - started
            completed += 1
            _emit({"plant": plant.id, "capture_ms": elapsed * 1000.0})
    adapter.flush()
    _emit({"completed": completed})


def single(adapter: Any, plant_id: str) -> None:
    _prepare(adapter)
    plant = workload.PLANT_BY_ID[plant_id]
    adapter.set_tag("plant", plant.id)
    try:
        workload.raise_plant(plant)
    except BaseException as exc:
        adapter.capture(exc, plant.payload())
    adapter.flush()
    _emit({"completed": 1})


def unhandled(adapter: Any, plant_id: str) -> None:
    _prepare(adapter)
    plant = workload.PLANT_BY_ID[plant_id]
    workload.raise_plant(plant)


def _env_flag(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {"1", "true", "yes", "on"}


def perf(adapter: Any, iterations: int) -> None:
    _prepare(adapter)
    plant = workload.PLANT_BY_ID["unhandled/ValueError"]
    unique = _env_flag("ARENA_UNIQUE")

    def raise_once(index: int) -> None:
        if unique:
            raise ValueError(f"invalid literal for int() with base 10: 'twelve-{index}'")
        workload.raise_plant(plant)

    for index in range(max(20, iterations // 10)):
        try:
            raise_once(index)
        except ValueError as exc:
            adapter.capture(exc, plant.payload())
    adapter.flush()
    latencies: list[float] = []
    for index in range(iterations):
        started = time.perf_counter()
        adapter.set_tag("plant", plant.id)
        try:
            raise_once(index)
        except ValueError as exc:
            adapter.capture(exc, plant.payload())
        latencies.append((time.perf_counter() - started) * 1000.0)
    adapter.flush()
    latencies.sort()
    _emit(
        {
            "iterations": len(latencies),
            "p50_ms": latencies[len(latencies) // 2],
            "p99_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.99))],
            "mean_ms": sum(latencies) / len(latencies),
        }
    )


def _rss_kb() -> int:
    with open("/proc/self/statm") as handle:
        return int(handle.read().split()[1]) * (os.sysconf("SC_PAGE_SIZE") // 1024)


def memory(adapter: Any, iterations: int) -> None:
    import gc
    import tracemalloc

    _prepare(adapter)
    plant = workload.PLANT_BY_ID["unhandled/ValueError"]

    def capture_all(count: int) -> None:
        for index in range(count):
            try:
                raise ValueError(f"invalid literal for int() with base 10: 'twelve-{index}'")
            except ValueError as exc:
                adapter.capture(exc, plant.payload())

    capture_all(max(20, iterations // 10))
    adapter.flush()
    gc.collect()
    rss_before = _rss_kb()
    collections_before = sum(stat["collections"] for stat in gc.get_stats())
    tracemalloc.start()
    capture_all(iterations)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    adapter.flush()
    gc.collect()
    rss_after = _rss_kb()
    _emit(
        {
            "iterations": iterations,
            "rss_before_kb": rss_before,
            "rss_after_kb": rss_after,
            "peak_bytes": peak,
            "gc_collections": sum(stat["collections"] for stat in gc.get_stats())
            - collections_before,
        }
    )


def http(adapter: Any, plant_id: str) -> None:
    from flask import Flask

    plant = workload.PLANT_BY_ID[plant_id]
    app = Flask("arena")
    adapter.instrument_app(app)

    @app.route("/orders/<order_id>")
    def order(order_id: str) -> str:
        adapter.set_tag("plant", plant.id)
        workload.raise_plant(plant)
        return "unreachable"

    client = app.test_client()
    response = client.get(
        "/orders/48213?expand=items&currency=EUR",
        headers={"X-Request-Id": "req-77"},
    )
    _emit({"http_status": response.status_code, "plant": plant.id})
    adapter.flush()


def main(argv: list[str]) -> int:
    sdk = os.environ["ARENA_SDK"]
    dsn = os.environ["ARENA_DSN"]
    endpoint = os.environ.get("ARENA_ENDPOINT", "")
    mode = os.environ.get("ARENA_MODE", "sweep")
    options = {
        "release": os.environ.get("ARENA_RELEASE", "arena@1.0.0"),
        "environment": os.environ.get("ARENA_ENVIRONMENT", "arena"),
        "dedupe_window": float(os.environ.get("ARENA_DEDUPE_WINDOW", "0") or 0),
        "mode": os.environ.get("ARENA_SDK_MODE", ""),
    }
    warnings.simplefilter("always")
    adapter = adapters.build(sdk)
    adapter.init(dsn, endpoint, options)
    if mode == "sweep":
        sweep(adapter, os.environ.get("ARENA_PLANT"))
    elif mode == "single":
        single(adapter, os.environ["ARENA_PLANT"])
    elif mode == "unhandled":
        unhandled(adapter, os.environ["ARENA_PLANT"])
    elif mode == "http":
        http(adapter, os.environ["ARENA_PLANT"])
    elif mode == "perf":
        perf(adapter, int(os.environ.get("ARENA_ITERATIONS", "200")))
    elif mode == "memory":
        memory(adapter, int(os.environ.get("ARENA_ITERATIONS", "500")))
    else:
        raise SystemExit(f"unknown ARENA_MODE {mode!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
