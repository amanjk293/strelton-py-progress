#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gc
import importlib
import json
import os
import resource
import statistics
import sys
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

REPO = Path(__file__).resolve().parents[1]
for entry in (REPO / "packages", REPO / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from ingest.simulator import IngestServer


_BASELINE_ENV = "STRELTON_BASELINE_SDK"


def _baseline_module() -> Any:
    name = os.environ.get(_BASELINE_ENV, "").strip()
    if not name:
        raise ValueError(f"set {_BASELINE_ENV} to the baseline SDK module name")
    return importlib.import_module(name)


class _NullTransportFactory:
    def __new__(cls, options: Any = None) -> Any:
        sdk = _baseline_module()
        transport_module = importlib.import_module(f"{sdk.__name__}.transport")
        base = getattr(transport_module, "Transport", object)

        class _NullTransport(base):
            def capture_envelope(self, envelope: Any) -> None:
                return None

            def flush(self, timeout: float, callback: Any = None) -> None:
                if callback is not None:
                    callback(True)

        return _NullTransport(options)


@dataclass
class Run:
    sdk: str
    kind: str
    workers: int
    events: int
    payload: int
    think_ms: float
    network: bool
    elapsed_s: float
    throughput: float
    avg_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    p999_ms: float
    max_ms: float
    delivered: int = 0
    sent: int = 0
    dropped: int = 0
    failed: int = 0
    retries: int = 0
    queued: int = 0
    rss_baseline_mb: float = 0.0
    rss_peak_mb: float = 0.0
    rss_final_mb: float = 0.0
    rss_growth_mb: float = 0.0
    tracemalloc_peak_mb: float = 0.0


def percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round(fraction * (len(ordered) - 1)))))
    return ordered[index]


def rss_mb() -> float:
    try:
        from strelton.observability.memory import read_rss

        value = read_rss()
        if value:
            return value / (1024.0 * 1024.0)
    except Exception:
        pass
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _close_strelton() -> None:
    import strelton

    strelton.close(5.0)


def _snapshot_telemetry(sdk: str) -> dict[str, Any]:
    if sdk != "strelton":
        return {}
    import strelton

    strelton.flush(30.0)
    return strelton.get_telemetry()


def _apply_transport_stats(result: Run, telemetry: dict[str, Any]) -> None:
    transport = telemetry.get("transport", {}) if telemetry else {}
    result.sent = int(transport.get("sent", 0))
    result.dropped = int(transport.get("dropped", 0))
    result.failed = int(transport.get("failed", 0))
    result.retries = int(transport.get("retries", 0))
    result.queued = int(transport.get("queued", 0))


def _init_strelton(
    *,
    network: bool,
    server: IngestServer | None,
    dedupe_window: float,
    max_queue: int,
) -> tuple[Callable[[str], Any], Callable[[BaseException], Any], Callable[[], None]]:
    import strelton

    os.environ["STRELTON_DEDUPE_WINDOW"] = str(dedupe_window)
    if network:
        if server is None:
            raise RuntimeError("network mode requires an ingest server")
        dsn = f"http://bra_test_{'b' * 24}@127.0.0.1:{server.port}/bench"
        strelton.init(
            dsn=dsn,
            mode="thread",
            handler=lambda event: None,
            max_queue=max_queue,
        )
    else:
        strelton.init(
            dsn="https://bra_pub_example@localhost/1",
            dry_run=True,
            handler=lambda event: None,
        )
    return strelton.capture_message, strelton.capture_exception, _close_strelton


def _init_baseline(
    *,
    network: bool,
    server: IngestServer | None,
    attach_stacktrace: bool,
) -> tuple[Callable[[str], Any], Callable[[BaseException], Any], Callable[[], None]]:
    if network:
        raise ValueError("network benchmarks currently support strelton only")
    sdk = _baseline_module()
    sdk.init(
        dsn="http://public@localhost/1",
        transport=_NullTransportFactory,
        default_integrations=False,
        traces_sample_rate=0,
        attach_stacktrace=attach_stacktrace,
    )

    def close() -> None:
        sdk.flush(timeout=5.0)
        sdk.init(dsn=None)

    return sdk.capture_message, sdk.capture_exception, close


def _init(
    sdk: str,
    *,
    network: bool,
    server: IngestServer | None,
    dedupe_window: float,
    max_queue: int,
    attach_stacktrace: bool,
) -> tuple[Callable[[str], Any], Callable[[BaseException], Any], Callable[[], None]]:
    if sdk == "strelton":
        return _init_strelton(
            network=network,
            server=server,
            dedupe_window=dedupe_window,
            max_queue=max_queue,
        )
    return _init_baseline(
        network=network,
        server=server,
        attach_stacktrace=attach_stacktrace,
    )


def _run_workers(
    *,
    workers: int,
    events: int,
    kind: str,
    payload: int,
    think_ms: float,
    warmup: int,
    capture_message: Callable[[str], Any],
    capture_exception: Callable[[BaseException], Any],
    keep_samples: bool = True,
) -> tuple[list[float], float]:
    suffix = "x" * payload
    per_worker = events // workers
    remainder = events - per_worker * workers
    counts = [per_worker + (1 if worker < remainder else 0) for worker in range(workers)]
    starts = [sum(counts[:worker]) for worker in range(workers)]

    def capture(index: int) -> None:
        if kind == "exception":
            try:
                raise RuntimeError(f"benchmark {index} {suffix}")
            except Exception as exc:
                capture_exception(exc)
        elif kind == "mixed" and index % 2:
            try:
                raise RuntimeError(f"benchmark {index} {suffix}")
            except Exception as exc:
                capture_exception(exc)
        else:
            capture_message(f"benchmark {index} {suffix}")

    for index in range(min(warmup, max(0, events))):
        capture(index)
    gc.collect()

    samples: list[list[float]] = [[] for _ in range(workers)]
    barrier = threading.Barrier(workers + 1)

    def work(worker: int) -> None:
        local: list[float] = []
        barrier.wait()
        for offset in range(counts[worker]):
            index = starts[worker] + offset
            started = time.perf_counter_ns()
            capture(index)
            elapsed = (time.perf_counter_ns() - started) / 1_000_000.0
            if keep_samples:
                local.append(elapsed)
            if think_ms:
                time.sleep(think_ms / 1000.0)
        if keep_samples:
            samples[worker] = local

    threads = [threading.Thread(target=work, args=(worker,)) for worker in range(workers)]
    for thread in threads:
        thread.start()
    started = time.perf_counter()
    barrier.wait()
    for thread in threads:
        thread.join()
    elapsed = time.perf_counter() - started
    if keep_samples:
        return [value for values in samples for value in values], elapsed
    return [], elapsed


def _stats(samples: list[float], elapsed: float) -> dict[str, float]:
    count = len(samples)
    return {
        "elapsed_s": round(elapsed, 4),
        "throughput": round(count / elapsed, 1) if elapsed else 0.0,
        "avg_ms": round(statistics.fmean(samples), 4) if samples else 0.0,
        "p50_ms": round(percentile(samples, 0.50), 4),
        "p95_ms": round(percentile(samples, 0.95), 4),
        "p99_ms": round(percentile(samples, 0.99), 4),
        "p999_ms": round(percentile(samples, 0.999), 4),
        "max_ms": round(max(samples), 4) if samples else 0.0,
    }


def latency_run(
    *,
    sdk: str,
    workers: int,
    events: int,
    payload: int,
    kind: str,
    think_ms: float,
    warmup: int,
    network: bool,
    dedupe_window: float,
    max_queue: int,
    attach_stacktrace: bool,
) -> Run:
    server = IngestServer(fault="ok").start() if network and sdk == "strelton" else None
    try:
        capture_message, capture_exception, close = _init(
            sdk,
            network=network,
            server=server,
            dedupe_window=dedupe_window,
            max_queue=max_queue,
            attach_stacktrace=attach_stacktrace,
        )
        try:
            samples, elapsed = _run_workers(
                workers=workers,
                events=events,
                kind=kind,
                payload=payload,
                think_ms=think_ms,
                warmup=warmup,
                capture_message=capture_message,
                capture_exception=capture_exception,
            )
            telemetry = _snapshot_telemetry(sdk)
        finally:
            close()
        result = Run(
            sdk=sdk,
            kind=kind,
            workers=workers,
            events=events,
            payload=payload,
            think_ms=think_ms,
            network=network,
            delivered=len(server.requests()) if server is not None else 0,
            **_stats(samples, elapsed),
        )
        _apply_transport_stats(result, telemetry)
        return result
    finally:
        if server is not None:
            server.stop()


def memory_run(
    *,
    sdk: str,
    workers: int,
    events: int,
    payload: int,
    kind: str,
    network: bool,
    dedupe_window: float,
    max_queue: int,
    trace: bool,
    attach_stacktrace: bool,
) -> Run:
    import tracemalloc

    server = IngestServer(fault="ok").start() if network and sdk == "strelton" else None
    try:
        capture_message, capture_exception, close = _init(
            sdk,
            network=network,
            server=server,
            dedupe_window=dedupe_window,
            max_queue=max_queue,
            attach_stacktrace=attach_stacktrace,
        )
        try:
            gc.collect()
            baseline = rss_mb()
            peak = [baseline]
            stop = threading.Event()

            def sample() -> None:
                while not stop.wait(0.01):
                    peak[0] = max(peak[0], rss_mb())

            sampler = threading.Thread(target=sample, daemon=True)
            sampler.start()
            if trace:
                tracemalloc.start()
                tracemalloc.reset_peak()
            try:
                samples, elapsed = _run_workers(
                    workers=workers,
                    events=events,
                    kind=kind,
                    payload=payload,
                    think_ms=0.0,
                    warmup=0,
                    capture_message=capture_message,
                    capture_exception=capture_exception,
                    keep_samples=False,
                )
            finally:
                stop.set()
                sampler.join(timeout=1.0)
            gc.collect()
            final = rss_mb()
            traced_peak = 0
            if trace:
                _, traced_peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
            telemetry = _snapshot_telemetry(sdk)
        finally:
            close()
        result = Run(
            sdk=sdk,
            kind=kind,
            workers=workers,
            events=events,
            payload=payload,
            think_ms=0.0,
            network=network,
            delivered=len(server.requests()) if server is not None else 0,
            elapsed_s=round(elapsed, 4),
            throughput=round(events / elapsed, 1) if elapsed else 0.0,
            avg_ms=0.0,
            p50_ms=0.0,
            p95_ms=0.0,
            p99_ms=0.0,
            p999_ms=0.0,
            max_ms=0.0,
            rss_baseline_mb=round(baseline, 3),
            rss_peak_mb=round(max(peak[0], final), 3),
            rss_final_mb=round(final, 3),
            rss_growth_mb=round(final - baseline, 3),
            tracemalloc_peak_mb=round(traced_peak / (1024 * 1024), 3),
        )
        _apply_transport_stats(result, telemetry)
        return result
    finally:
        if server is not None:
            server.stop()


def _ints(value: str) -> list[int]:
    return [int(item) for item in value.split(",") if item.strip()]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-benchmark")
    parser.add_argument("--mode", choices=["latency", "memory"], default="latency")
    parser.add_argument(
        "--sdk", choices=["strelton", "baseline", "both"], default="strelton"
    )
    parser.add_argument("--workers", default="1,10,20,50,100")
    parser.add_argument("--events", type=int, default=10000)
    parser.add_argument("--payload", default="0,256,4096")
    parser.add_argument("--kind", default="message,exception")
    parser.add_argument("--think-ms", type=float, default=0.0)
    parser.add_argument("--warmup", type=int, default=1000)
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--network", action="store_true")
    parser.add_argument("--max-queue", type=int, default=100000)
    parser.add_argument("--no-trace", dest="trace", action="store_false")
    parser.set_defaults(trace=True)
    parser.add_argument(
        "--baseline-no-stacktrace",
        dest="baseline_attach_stacktrace",
        action="store_false",
    )
    parser.set_defaults(baseline_attach_stacktrace=True)
    parser.add_argument("--dedupe-window", type=float, default=0.0)
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args(argv)

    sdks = ["strelton", "baseline"] if args.sdk == "both" else [args.sdk]
    workers = _ints(args.workers)
    payloads = _ints(args.payload)
    kinds = [item.strip() for item in args.kind.split(",") if item.strip()]
    results: list[Run] = []
    for sdk in sdks:
        for kind in kinds:
            for payload in payloads:
                for count in workers:
                    for repeat in range(args.repeat):
                        if args.mode == "memory":
                            result = memory_run(
                                sdk=sdk,
                                workers=count,
                                events=args.events,
                                payload=payload,
                                kind=kind,
                                network=args.network,
                                dedupe_window=args.dedupe_window,
                                max_queue=args.max_queue,
                                trace=args.trace,
                                attach_stacktrace=args.baseline_attach_stacktrace,
                            )
                        else:
                            result = latency_run(
                                sdk=sdk,
                                workers=count,
                                events=args.events,
                                payload=payload,
                                kind=kind,
                                think_ms=args.think_ms,
                                warmup=args.warmup,
                                network=args.network,
                                dedupe_window=args.dedupe_window,
                                max_queue=args.max_queue,
                                attach_stacktrace=args.baseline_attach_stacktrace,
                            )
                        result_payload = asdict(result)
                        result_payload["repeat"] = repeat
                        results.append(result)
                        print(json.dumps(result_payload, sort_keys=True), flush=True)
    if args.json_out:
        path = Path(args.json_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps([asdict(item) for item in results], indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
