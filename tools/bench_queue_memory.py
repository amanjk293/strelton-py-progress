#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import gc
import json
import tracemalloc
import zlib
from pathlib import Path
from typing import Any

import strelton


def _capture(*, context: bool) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
    )
    try:
        if context:
            for index in range(20):
                strelton.add_breadcrumb(
                    category="ui",
                    message=f"step {index}",
                    data={"index": index, "value": "x" * 50},
                )

            def recurse(depth: int) -> None:
                if depth:
                    return recurse(depth - 1)
                raise ValueError("deep failure " + "y" * 200)

            try:
                recurse(30)
            except Exception as exc:
                strelton.capture_exception(exc)
        else:
            strelton.capture_message("queue memory benchmark")
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)
    return events[0]


def _encoded(event: dict[str, Any]) -> bytes:
    raw = json.dumps(event, separators=(",", ":"), default=str).encode("utf-8")
    compressor = zlib.compressobj(6, zlib.DEFLATED, -15)
    return b"\x01" + compressor.compress(raw) + compressor.flush()


def _per_event(event: dict[str, Any], payload: bytes, count: int) -> dict[str, float]:
    gc.collect()
    tracemalloc.start()
    baseline = tracemalloc.get_traced_memory()[0]
    objects = [copy.deepcopy(event) for _ in range(count)]
    current, _ = tracemalloc.get_traced_memory()
    object_bytes = (current - baseline) / count
    del objects
    gc.collect()
    baseline = tracemalloc.get_traced_memory()[0]
    payloads = [bytes(bytearray(payload)) for _ in range(count)]
    current, _ = tracemalloc.get_traced_memory()
    payload_bytes = (current - baseline) / count
    del payloads
    tracemalloc.stop()
    return {
        "object_bytes": round(object_bytes, 2),
        "payload_bytes": round(payload_bytes, 2),
        "reduction": round(object_bytes / payload_bytes, 2) if payload_bytes else 0.0,
        "json_bytes": float(len(json.dumps(event, separators=(",", ":"), default=str))),
        "compressed_bytes": float(len(payload)),
    }


def measure(count: int) -> dict[str, Any]:
    minimal = _capture(context=False)
    realistic = _capture(context=True)
    return {
        "schema": "strelton-queue-memory/1",
        "count": count,
        "minimal": _per_event(minimal, _encoded(minimal), count),
        "realistic": _per_event(realistic, _encoded(realistic), count),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-bench-queue-memory")
    parser.add_argument("--count", type=int, default=200)
    parser.add_argument("--json-out", default=None)
    args = parser.parse_args(argv)
    result = measure(max(10, args.count))
    text = json.dumps(result, indent=2, sort_keys=True)
    print(text)
    if args.json_out:
        path = Path(args.json_out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
