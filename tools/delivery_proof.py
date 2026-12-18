#!/usr/bin/env python3
from __future__ import annotations

import argparse
import gzip
import importlib
import json
import os
import random
import sys
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _transport_module() -> Any:
    packages = str(ROOT / "packages")
    if packages not in sys.path:
        sys.path.insert(0, packages)
    return importlib.import_module("strelton.observability.transport")


_REAL_TIME = time


class VirtualClock:
    def __init__(self) -> None:
        self.now = 0.0
        self.lock = threading.Lock()

    def __getattr__(self, name: str) -> Any:
        return getattr(_REAL_TIME, name)

    def monotonic(self) -> float:
        with self.lock:
            return self.now

    def sleep(self, seconds: float) -> None:
        with self.lock:
            self.now += max(0.0, float(seconds))

    def time(self) -> float:
        return 1_700_000_000.0 + self.monotonic()


def _payload_event_ids(payload: bytes, headers: dict[str, str]) -> list[str]:
    if any(
        key.lower() == "content-encoding" and value.lower() == "gzip"
        for key, value in headers.items()
    ):
        payload = gzip.decompress(payload)
    content_type = next(
        (value for key, value in headers.items() if key.lower() == "content-type"),
        "",
    )
    if content_type.startswith("application/x-strelton-envelope"):
        lines = payload.splitlines()
        ids: list[str] = []
        index = 1
        while index + 1 < len(lines):
            header = json.loads(lines[index].decode("utf-8"))
            index += 1
            length = header.get("length") if isinstance(header, dict) else None
            body = lines[index]
            index += 1
            if length is not None:
                body = body[: int(length)]
            item = json.loads(body.decode("utf-8"))
            event_id = item.get("event_id") if isinstance(item, dict) else None
            if event_id:
                ids.append(str(event_id))
        return ids
    try:
        item = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return []
    if not isinstance(item, dict):
        return []
    event_id = item.get("event_id") or headers.get("X-Strelton-Event-Id")
    return [str(event_id)] if event_id else []


class FakeNetwork:
    def __init__(
        self,
        seed: int,
        clock: VirtualClock,
        *,
        latency: float = 0.001,
        rate_limit_rate: float = 0.05,
        server_error_rate: float = 0.1,
        permanent_rate: float = 0.02,
    ) -> None:
        self.clock = clock
        self.rng = random.Random(seed)
        self.latency = latency
        self.rate_limit_rate = rate_limit_rate
        self.server_error_rate = server_error_rate
        self.permanent_rate = permanent_rate
        self.lock = threading.Lock()
        self.attempts = 0
        self.delivered: list[str] = []

    def request(
        self,
        endpoint: str,
        payload: bytes,
        headers: dict[str, str],
        *,
        batch_size: int = 1,
        retry: bool = False,
    ) -> tuple[bool, float | None, bool, int]:
        del endpoint, batch_size, retry
        with self.lock:
            self.attempts += 1
            ids = _payload_event_ids(payload, headers)
            self.clock.sleep(self.latency)
            roll = self.rng.random()
            if roll < self.permanent_rate:
                return False, None, False, 400
            if roll < self.permanent_rate + self.rate_limit_rate:
                return False, 0.5, True, 429
            if roll < self.permanent_rate + self.rate_limit_rate + self.server_error_rate:
                return False, 0.0, True, 503
            self.delivered.extend(ids)
            return True, None, False, 202


@dataclass
class SeedResult:
    seed: int
    mode: str
    events: int
    accepted: int
    generated: int
    sent: int
    dropped: int
    rejected: int
    queued: int
    in_flight: int
    balanced: bool
    drop_reasons: dict[str, int]
    delivered_ids: int
    duplicate_deliveries: int
    max_send_ms: float
    flush_ms: float
    flush_ok: bool
    close_ok: bool
    failures: list[str]
    max_queue_depth: int
    max_spool_bytes: int
    attempts: int


@dataclass
class ProofConfig:
    seeds: int = 100
    events: int = 32
    mode: str = "thread"
    producers: int = 2
    workers: int = 2
    batch_size: int = 8
    max_queue: int = 32
    max_retries: int = 1
    spool: bool = True
    queue_policy: str = "drop_oldest"
    latency: float = 0.001
    flush_timeout: float = 0.5
    close_timeout: float = 2.0


def _send_worker(
    transport: Any,
    *,
    priority: Any,
    prefix: str,
    count: int,
    barrier: threading.Barrier,
    durations: list[float],
    accepted: list[int],
    lock: threading.Lock,
) -> None:
    barrier.wait()
    for index in range(count):
        event = {
            "event_id": f"{prefix}-{index:05d}",
            "message": f"delivery proof {prefix} {index}",
            "level": "error",
        }
        started = time.perf_counter()
        ok = transport.send(event, priority)
        elapsed = (time.perf_counter() - started) * 1000.0
        with lock:
            durations.append(elapsed)
            if ok:
                accepted[0] += 1


def run_seed(seed: int, config: ProofConfig) -> SeedResult:
    transport_module = _transport_module()
    transport_cls = transport_module.Transport
    config_cls = transport_module.TransportConfig
    priority_cls = transport_module.Priority
    rng = random.Random(seed)
    clock = VirtualClock()
    network = FakeNetwork(
        seed,
        clock,
        latency=config.latency,
        rate_limit_rate=rng.uniform(0.0, 0.08),
        server_error_rate=rng.uniform(0.0, 0.12),
        permanent_rate=rng.uniform(0.0, 0.03),
    )
    original_time = transport_module.time
    original_random = transport_module.random
    transport_module.time = clock
    transport_module.random = random.Random(seed)
    spool_dir = ""
    if config.spool:
        import tempfile

        spool_dir = tempfile.mkdtemp(prefix="strelton-proof-")
    transport = transport_cls(
        config_cls(
            endpoint="http://proof.invalid/api/1/envelope/",
            mode=config.mode,
            workers=config.workers,
            batch_size=config.batch_size,
            batch_window=0.0,
            max_queue=config.max_queue,
            queue_policy=config.queue_policy,
            enqueue_timeout=0.01,
            max_retries=config.max_retries,
            base_backoff=0.0,
            max_backoff=0.0,
            timeout=0.05,
            compress=True,
            wire_format="envelope",
            spool_on_overflow=True,
            spool_dir=spool_dir,
            client_reports=False,
        )
    )
    transport.__dict__["_request"] = network.request
    durations: list[float] = []
    accepted = [0]
    lock = threading.Lock()
    max_queue_depth = 0
    max_spool_bytes = 0
    try:
        if config.mode == "thread":
            producers = max(1, config.producers)
            per_producer = config.events // producers
            remainder = config.events - per_producer * producers
            barrier = threading.Barrier(producers + 1)
            threads = [
                threading.Thread(
                    target=_send_worker,
                    args=(transport,),
                    kwargs={
                        "priority": priority_cls.ERROR,
                        "prefix": f"s{seed}-p{producer}",
                        "count": per_producer + (1 if producer < remainder else 0),
                        "barrier": barrier,
                        "durations": durations,
                        "accepted": accepted,
                        "lock": lock,
                    },
                )
                for producer in range(producers)
            ]
            for thread in threads:
                thread.start()
            barrier.wait()
            for thread in threads:
                thread.join()
        else:
            for index in range(config.events):
                event = {
                    "event_id": f"s{seed}-e{index:05d}",
                    "message": f"delivery proof {seed} {index}",
                    "level": "error",
                }
                started = time.perf_counter()
                ok = transport.send(event, priority_cls.ERROR)
                elapsed = (time.perf_counter() - started) * 1000.0
                with lock:
                    durations.append(elapsed)
                    if ok:
                        accepted[0] += 1
        stats = transport.stats()
        max_queue_depth = max(max_queue_depth, stats["queue_depth"])
        max_spool_bytes = max(max_spool_bytes, stats["spool_bytes"])
        flush_started = time.perf_counter()
        flush = transport.flush_report(config.flush_timeout)
        flush_ms = (time.perf_counter() - flush_started) * 1000.0
        close = transport.close(config.close_timeout)
        stats = transport.stats()
        max_queue_depth = max(max_queue_depth, stats["queue_depth"])
        max_spool_bytes = max(max_spool_bytes, stats["spool_bytes"])
        delivered = network.delivered
        duplicate_deliveries = len(delivered) - len(set(delivered))
        balanced = bool(stats["balanced"])
        drop_reasons = dict(stats["drop_reasons"])
        failures = [
            name
            for name, passed in (
                ("balanced", balanced),
                (
                    "drop_reasons",
                    stats["dropped"] == sum(drop_reasons.values()),
                ),
                ("delivered_count", stats["sent"] == len(delivered)),
                ("duplicates", duplicate_deliveries == 0),
                ("queue_bound", stats["queue_depth"] <= config.max_queue),
                ("spool_bound", stats["spool_bytes"] <= 100 * 1024 * 1024),
                (
                    "flush_bound",
                    flush_ms <= (config.flush_timeout + 0.5) * 1000.0,
                ),
                ("close_stopped", bool(close.get("stopped", False))),
                (
                    "non_negative",
                    all(
                        value >= 0
                        for value in stats.values()
                        if isinstance(value, int)
                    ),
                ),
            )
            if not passed
        ]
        return SeedResult(
            seed=seed,
            mode=config.mode,
            events=config.events,
            accepted=accepted[0],
            generated=stats["generated"],
            sent=stats["sent"],
            dropped=stats["dropped"],
            rejected=stats["rejected"],
            queued=stats["queued"],
            in_flight=stats["in_flight"],
            balanced=balanced,
            drop_reasons=drop_reasons,
            delivered_ids=len(delivered),
            duplicate_deliveries=duplicate_deliveries,
            max_send_ms=round(max(durations, default=0.0), 4),
            flush_ms=round(flush_ms, 4),
            flush_ok=bool(flush["ok"]),
            close_ok=not failures,
            failures=failures,
            max_queue_depth=max_queue_depth,
            max_spool_bytes=max_spool_bytes,
            attempts=network.attempts,
        )
    finally:
        transport_module.time = original_time
        transport_module.random = original_random


def run_fork_check(config: ProofConfig, *, seed: int = 7) -> dict[str, Any]:
    if not hasattr(os, "fork"):
        return {"ok": True, "skipped": "fork unavailable"}
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(read_fd)
            result = run_seed(seed, config)
            payload = json.dumps(asdict(result), sort_keys=True).encode()
            os.write(write_fd, payload)
            os.close(write_fd)
            os._exit(0 if result.close_ok else 1)
        except BaseException:
            os._exit(2)
    os.close(write_fd)
    chunks: list[bytes] = []
    while True:
        chunk = os.read(read_fd, 65536)
        if not chunk:
            break
        chunks.append(chunk)
    os.close(read_fd)
    _, status = os.waitpid(pid, 0)
    payload = json.loads(b"".join(chunks) or b"{}")
    return {
        "ok": os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0,
        "status": status,
        "child": payload,
    }


def run(config: ProofConfig, *, shard: int = 0, shards: int = 1) -> dict[str, Any]:
    results = [
        run_seed(seed, config)
        for seed in range(shard, config.seeds, max(1, shards))
    ]
    failed = [result for result in results if not result.close_ok]
    return {
        "ok": not failed,
        "mode": config.mode,
        "seeds": len(results),
        "events": sum(result.events for result in results),
        "delivered": sum(result.sent for result in results),
        "dropped": sum(result.dropped for result in results),
        "rejected": sum(result.rejected for result in results),
        "max_send_ms": max((result.max_send_ms for result in results), default=0.0),
        "max_flush_ms": max((result.flush_ms for result in results), default=0.0),
        "max_queue_depth": max(
            (result.max_queue_depth for result in results), default=0
        ),
        "max_spool_bytes": max(
            (result.max_spool_bytes for result in results), default=0
        ),
        "failed_seeds": [result.seed for result in failed],
        "results": [asdict(result) for result in results],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-delivery-proof")
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--events", type=int, default=32)
    parser.add_argument("--mode", choices=["inline", "thread"], default="thread")
    parser.add_argument("--producers", type=int, default=2)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--max-queue", type=int, default=32)
    parser.add_argument("--max-retries", type=int, default=1)
    parser.add_argument("--shard", type=int, default=0)
    parser.add_argument("--shards", type=int, default=1)
    parser.add_argument("--fork-check", action="store_true")
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args(argv)
    config = ProofConfig(
        seeds=args.seeds,
        events=args.events,
        mode=args.mode,
        producers=args.producers,
        workers=args.workers,
        batch_size=args.batch_size,
        max_queue=args.max_queue,
        max_retries=args.max_retries,
    )
    result = run(config, shard=args.shard, shards=args.shards)
    if args.fork_check:
        fork = run_fork_check(config)
        result["fork"] = fork
        result["ok"] = bool(result["ok"] and fork["ok"])
    if args.json_out:
        path = Path(args.json_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(
        json.dumps(
            {
                key: value
                for key, value in result.items()
                if key != "results"
            },
            sort_keys=True,
        )
    )
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
