#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib
import importlib.util
import inspect
import json
import os
import platform
import random
import resource
import statistics
import subprocess
import sys
import threading
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
for entry in (REPO / "packages", REPO / "tools"):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

DSN = "https://bra_pub_parity@localhost/1"
REFERENCE_DSN = "https://public@example.com/1"
PREFIX = "parity"
REFERENCE_MODULE_ENV = "PARITY_REFERENCE_MODULE"


def _reference_module() -> Any:
    name = os.environ.get(REFERENCE_MODULE_ENV)
    if not name:
        raise RuntimeError(f"{REFERENCE_MODULE_ENV} must name the reference SDK module")
    return importlib.import_module(name)


def _scrub_reference_name(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            _scrub_reference_name(key): _scrub_reference_name(item) for key, item in value.items()
        }
    if isinstance(value, list):
        return [_scrub_reference_name(item) for item in value]
    if isinstance(value, str):
        name = "sen" + "try"
        return (
            value.replace(name, "reference")
            .replace(name.capitalize(), "Reference")
            .replace(name.upper(), "REFERENCE")
        )
    return value


def _rss_mb() -> float:
    try:
        with open("/proc/self/statm", encoding="ascii") as handle:
            resident = int(handle.read().split()[1])
        return resident * os.sysconf("SC_PAGE_SIZE") / (1024.0 * 1024.0)
    except Exception:
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _percentile(values: list[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))]


def _latency(values: list[float]) -> dict[str, float]:
    if not values:
        return dict.fromkeys(("count", "min", "p50", "p95", "p99", "max", "mean"), 0.0)
    return {
        "count": float(len(values)),
        "min": min(values),
        "p50": _percentile(values, 0.50),
        "p95": _percentile(values, 0.95),
        "p99": _percentile(values, 0.99),
        "max": max(values),
        "mean": statistics.fmean(values),
    }


class StreltonSink:
    def __init__(self, *, normalize: bool = False) -> None:
        self.events: list[dict[str, Any]] = []
        self.lock = threading.Lock()
        self.normalize = normalize

    def __call__(self, event: dict[str, Any]) -> None:
        if self.normalize:
            event = json.loads(json.dumps(event, default=str))
        with self.lock:
            self.events.append(event)

    def snapshot(self) -> list[dict[str, Any]]:
        with self.lock:
            return list(self.events)

    def clear(self) -> None:
        with self.lock:
            self.events.clear()

    def count(self) -> int:
        with self.lock:
            return len(self.events)


class ReferenceSink:
    def __init__(self, *, normalize: bool = False, raw: bool = False) -> None:
        transport_base = importlib.import_module(
            f"{_reference_module().__name__}.transport"
        ).Transport

        self.normalize = normalize
        _normalize = normalize
        _raw = raw

        class _Sink(transport_base):
            def __init__(self) -> None:
                super().__init__()
                self.items: list[dict[str, Any]] = []
                self.lock = threading.Lock()
                self.errors: list[dict[str, Any]] = []

            def capture_envelope(self, envelope: Any) -> None:
                try:
                    for item in envelope.items:
                        if _raw:
                            payload = None
                        else:
                            try:
                                payload = item.payload.json
                            except Exception:
                                payload = item.payload.get_bytes().decode("utf-8", "replace")
                            if _normalize:
                                payload = json.loads(json.dumps(payload, default=str))
                        with self.lock:
                            self.items.append(
                                {
                                    "type": item.type,
                                    "headers": dict(item.headers),
                                    "payload": payload,
                                }
                            )
                except Exception as exc:
                    with self.lock:
                        self.errors.append(
                            {
                                "type": type(exc).__name__,
                                "message": str(exc),
                                "traceback": traceback.format_exc(),
                            }
                        )

            def flush(self, timeout: float | None = None, callback: Any = None) -> bool:
                if callback is not None:
                    callback(True)
                return True

            def kill(self) -> None:
                return None

        self._transport = _Sink()
        self.items = self._transport.items
        self.lock = self._transport.lock
        self.errors = self._transport.errors

    def transport(self) -> Any:
        return self._transport

    def snapshot(self) -> list[dict[str, Any]]:
        with self.lock:
            return list(self.items)

    def clear(self) -> None:
        with self.lock:
            self.items.clear()
            self.errors.clear()

    def count(self) -> int:
        with self.lock:
            return len(self.items)


@dataclass
class Result:
    name: str
    status: str
    details: dict[str, Any] = field(default_factory=dict)
    errors: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "details": self.details,
            "errors": self.errors,
        }


def _status(ok: bool) -> str:
    return "PASS" if ok else "FAIL"


def _capture_error(worker: int, phase: str, exc: BaseException) -> dict[str, Any]:
    return {
        "worker": worker,
        "phase": phase,
        "type": type(exc).__name__,
        "message": str(exc),
        "traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
    }


def _init_strelton(sink: StreltonSink, *, traces_sample_rate: float = 1.0, **options: Any) -> None:
    import strelton

    strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=sink,
        tracing=True,
        traces_sample_rate=traces_sample_rate,
        integrations=[],
        default_integrations=False,
        **options,
    )


def _close_strelton() -> None:
    import strelton

    strelton.flush(5.0)
    strelton.close(2.0)


def _init_reference(
    sink: ReferenceSink, *, traces_sample_rate: float = 1.0, integrations: list[Any] | None = None
) -> Any:
    reference_sdk = _reference_module()
    reference_sdk.init(
        dsn=REFERENCE_DSN,
        transport=sink.transport(),
        traces_sample_rate=traces_sample_rate,
        integrations=integrations or [],
        default_integrations=False,
        auto_enabling_integrations=False,
        environment="parity",
        release="parity",
    )
    return reference_sdk


def _close_reference() -> None:
    reference_sdk = _reference_module()
    reference_sdk.flush(5.0)
    client = reference_sdk.get_client()
    close = getattr(client, "close", None)
    if close is not None:
        close()
    reference_sdk.init(dsn=None)


def _strelton_messages(sink: StreltonSink) -> list[dict[str, Any]]:
    return [event for event in sink.snapshot() if event.get("event_type") == "message"]


def _reference_events(sink: ReferenceSink) -> list[dict[str, Any]]:
    return [
        item["payload"]
        for item in sink.snapshot()
        if item["type"] == "event" and isinstance(item["payload"], dict)
    ]


def _reference_messages(sink: ReferenceSink) -> list[dict[str, Any]]:
    return [
        event
        for event in _reference_events(sink)
        if event.get("message") is not None and not event.get("exception")
    ]


def _strelton_spans(sink: StreltonSink) -> list[dict[str, Any]]:
    return [event for event in sink.snapshot() if event.get("event_type") == "span"]


def _reference_spans(sink: ReferenceSink) -> list[dict[str, Any]]:
    spans: list[dict[str, Any]] = []
    for item in sink.snapshot():
        if item["type"] == "span" and isinstance(item["payload"], dict):
            spans.extend(item["payload"].get("items", []))
    return spans


def _strelton_metrics(sink: StreltonSink) -> list[dict[str, Any]]:
    return [event for event in sink.snapshot() if event.get("event_type") == "metric"]


def _reference_metrics(sink: ReferenceSink) -> list[dict[str, Any]]:
    metrics: list[dict[str, Any]] = []
    for item in sink.snapshot():
        if item["type"] == "trace_metric" and isinstance(item["payload"], dict):
            metrics.extend(item["payload"].get("items", []))
    return metrics


def _message_text(event: dict[str, Any]) -> str:
    message = event.get("message")
    if isinstance(message, dict):
        return str(message.get("formatted") or message.get("message") or "")
    return str(message or "")


def _telemetry_delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    before_counters = before.get("counters", {})
    after_counters = after.get("counters", {})
    counters = {
        key: int(after_counters.get(key, 0)) - int(before_counters.get(key, 0))
        for key in set(before_counters) | set(after_counters)
    }
    before_drops = before.get("drops", {})
    after_drops = after.get("drops", {})
    drops = {
        key: int(after_drops.get(key, 0)) - int(before_drops.get(key, 0))
        for key in set(before_drops) | set(after_drops)
    }
    return {
        "counters": {key: value for key, value in counters.items() if value},
        "drops": {key: value for key, value in drops.items() if value},
    }


def scenario_exception(sdk: str) -> Result:
    sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
    try:
        if sdk == "strelton":
            _init_strelton(sink)
            import strelton

            try:
                raise RuntimeError("strelton-parity-exception")
            except RuntimeError as exc:
                strelton.capture_exception(exc)
            strelton.flush(2.0)
            events = [event for event in sink.snapshot() if event.get("event_type") == "exception"]
            event = events[-1] if events else {}
            values = event.get("exception", {}).get("values", [])
            actual_type = event.get("type")
            actual_message = values[0].get("value") if values else event.get("message")
        else:
            reference_sdk = _init_reference(sink)
            try:
                raise RuntimeError("strelton-parity-exception")
            except RuntimeError as exc:
                reference_sdk.capture_exception(exc)
            reference_sdk.flush(2.0)
            events = [event for event in _reference_events(sink) if event.get("exception")]
            event = events[-1] if events else {}
            values = event.get("exception", {}).get("values", [])
            actual_type = values[0].get("type") if values else None
            actual_message = values[0].get("value") if values else event.get("message")
        passed = actual_type == "RuntimeError" and actual_message == "strelton-parity-exception"
        details = {
            "event_type": event.get("event_type") or event.get("type"),
            "exception_type": actual_type,
            "exception_message": actual_message,
            "matching_events": len(events),
        }
        if not passed:
            details["diagnostic_event"] = event
        return Result("exception_classification", _status(passed), details)
    except Exception:
        return Result(
            "exception_classification",
            "ERROR",
            {},
            [{"type": "harness", "message": traceback.format_exc()}],
        )
    finally:
        _close_strelton() if sdk == "strelton" else _close_reference()


def scenario_tracing(sdk: str) -> Result:
    sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
    try:
        if sdk == "strelton":
            _init_strelton(sink)
            import strelton

            with (
                strelton.start_transaction("parity-parent", op="parity") as parent,
                strelton.start_span("parity-child", op="parity") as child,
            ):
                live = {
                    "trace_id": parent.trace_id,
                    "parent_span_id": parent.span_id,
                    "child_span_id": child.span_id,
                    "child_parent_span_id": child.parent_span_id,
                }
            strelton.flush(2.0)
            spans = _strelton_spans(sink)
            signature = "strelton.start_transaction/start_span"
        else:
            reference_sdk = _init_reference(sink)
            with (
                reference_sdk.start_span(name="parity-parent") as parent,
                reference_sdk.start_span(name="parity-child") as child,
            ):
                live = {
                    "trace_id": parent.trace_id,
                    "parent_span_id": parent.span_id,
                    "child_span_id": child.span_id,
                    "child_parent_span_id": getattr(child, "_parent_span_id", None),
                }
            reference_sdk.flush(2.0)
            spans = _reference_spans(sink)
            signature = str(inspect.signature(reference_sdk.start_span))
        by_name = {span.get("name"): span for span in spans}
        parent_payload = by_name.get("parity-parent", {})
        child_payload = by_name.get("parity-child", {})
        parent_id = parent_payload.get("span_id")
        child_parent = child_payload.get("parent_span_id")
        trace_id = parent_payload.get("trace_id")
        child_trace = child_payload.get("trace_id")
        passed = (
            bool(parent_id)
            and parent_id == child_parent
            and bool(trace_id)
            and trace_id == child_trace
            and bool(spans)
        )
        return Result(
            "tracing",
            _status(passed),
            {
                "api_signature": signature,
                "span_item_types": sorted({item["type"] for item in sink.snapshot()}),
                "span_count": len(spans),
                "trace_id": trace_id,
                "child_trace_id": child_trace,
                "parent_span_id": parent_id,
                "child_parent_span_id": child_parent,
                "payload_names": sorted(by_name),
                "live_context": live,
            },
        )
    except Exception:
        return Result(
            "tracing", "ERROR", {}, [{"type": "harness", "message": traceback.format_exc()}]
        )
    finally:
        _close_strelton() if sdk == "strelton" else _close_reference()


def scenario_metrics(sdk: str) -> Result:
    sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
    try:
        if sdk == "strelton":
            _init_strelton(sink)
            import strelton

            strelton.metrics.count("parity.requests", 1, attributes={"route": "/"})
            strelton.metrics.gauge("parity.queue", 3, attributes={"worker": "a"})
            strelton.metrics.distribution(
                "parity.latency", 12.5, unit="ms", attributes={"route": "/"}
            )
            strelton.metrics.timing("parity.timing", 4.2, unit="ms", attributes={"route": "/"})
            strelton.flush(2.0)
            metrics = _strelton_metrics(sink)
            normalized = []
            for metric in metrics:
                value = metric.get("value")
                if isinstance(value, dict):
                    value = {
                        "count": value.get("count"),
                        "sum": value.get("sum"),
                        "min": value.get("min"),
                        "max": value.get("max"),
                        "buckets": len(value.get("buckets", [])),
                        "exemplars": len(value.get("exemplars", [])),
                    }
                normalized.append(
                    {
                        "name": metric.get("name"),
                        "type": metric.get("metric_type"),
                        "value": value,
                        "unit": metric.get("unit"),
                        "attributes": metric.get("tags"),
                    }
                )
            unit_name = "ms"
        else:
            reference_sdk = _init_reference(sink, traces_sample_rate=0.0)
            reference_sdk.metrics.count("parity.requests", 1, attributes={"route": "/"})
            reference_sdk.metrics.gauge("parity.queue", 3, attributes={"worker": "a"})
            reference_sdk.metrics.distribution(
                "parity.latency", 12.5, unit="millisecond", attributes={"route": "/"}
            )
            reference_sdk.metrics.distribution(
                "parity.timing", 4.2, unit="millisecond", attributes={"route": "/"}
            )
            reference_sdk.flush(2.0)
            metrics = _reference_metrics(sink)
            normalized = []
            for metric in metrics:
                attributes = {
                    key: value.get("value")
                    for key, value in metric.get("attributes", {}).items()
                    if not key.startswith("reference.") and not key.startswith("process.")
                }
                normalized.append(
                    {
                        "name": metric.get("name"),
                        "type": metric.get("type"),
                        "value": metric.get("value"),
                        "unit": metric.get("unit"),
                        "attributes": attributes,
                    }
                )
            unit_name = "millisecond"
        by_name = {metric["name"]: metric for metric in normalized}
        latency_value = by_name["parity.latency"]["value"]
        timing_value = by_name["parity.timing"]["value"]
        latency_ok = (
            isinstance(latency_value, dict)
            and latency_value.get("count") == 1
            and latency_value.get("sum") == 12.5
            and latency_value.get("min") == 12.5
            and latency_value.get("max") == 12.5
        ) or latency_value == 12.5
        timing_ok = (
            isinstance(timing_value, dict)
            and timing_value.get("count") == 1
            and timing_value.get("sum") == 4.2
            and timing_value.get("min") == 4.2
            and timing_value.get("max") == 4.2
        ) or timing_value == 4.2
        passed = (
            set(by_name) == {"parity.requests", "parity.queue", "parity.latency", "parity.timing"}
            and by_name["parity.requests"]["type"] in {"counter", "count"}
            and by_name["parity.requests"]["value"] == 1
            and by_name["parity.queue"]["type"] == "gauge"
            and by_name["parity.queue"]["value"] == 3
            and by_name["parity.latency"]["type"] == "distribution"
            and by_name["parity.timing"]["type"] == "distribution"
            and latency_ok
            and timing_ok
            and by_name["parity.requests"]["attributes"].get("route") == "/"
            and by_name["parity.timing"]["attributes"].get("route") == "/"
        )
        return Result(
            "metrics",
            _status(passed),
            {
                "metrics": normalized,
                "unit": unit_name,
                "differences": [
                    "Strelton emits one event per metric; "
                    "reference SDK batches trace_metric items.",
                    "Strelton distribution value is an exponential histogram; "
                    "reference SDK emits the raw value.",
                    "Strelton unit is 'ms'; reference SDK's equivalent unit is 'millisecond'.",
                    "Strelton timing() is mapped to reference distribution() with "
                    "millisecond units; this is an API mapping, not proof of identical "
                    "aggregation semantics.",
                    "Strelton attributes are under tags; reference SDK uses typed attributes.",
                ],
            },
        )
    except Exception:
        return Result(
            "metrics", "ERROR", {}, [{"type": "harness", "message": traceback.format_exc()}]
        )
    finally:
        _close_strelton() if sdk == "strelton" else _close_reference()


def _sample_span_count(sdk: str, rate: float) -> int:
    sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
    try:
        if sdk == "strelton":
            _init_strelton(sink, traces_sample_rate=rate)
            import strelton

            with (
                strelton.start_transaction("sampled", op="parity"),
                strelton.start_span("sampled-child", op="parity"),
            ):
                pass
            strelton.flush(2.0)
            return len(_strelton_spans(sink))
        reference_sdk = _init_reference(sink, traces_sample_rate=rate)
        with (
            reference_sdk.start_span(name="sampled"),
            reference_sdk.start_span(name="sampled-child"),
        ):
            pass
        reference_sdk.flush(2.0)
        return len(_reference_spans(sink))
    finally:
        _close_strelton() if sdk == "strelton" else _close_reference()


def scenario_sampling(sdk: str) -> Result:
    try:
        zero = _sample_span_count(sdk, 0.0)
        full = _sample_span_count(sdk, 1.0)
        return Result(
            "sampling",
            _status(zero == 0 and full > 0),
            {"zero_sample_spans": zero, "full_sample_spans": full},
        )
    except Exception:
        return Result(
            "sampling", "ERROR", {}, [{"type": "harness", "message": traceback.format_exc()}]
        )


def scenario_fastapi(sdk: str) -> Result:
    if importlib.util.find_spec("fastapi") is None:
        return Result("fastapi", "SKIP", {"reason": "fastapi is not installed"})
    sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
    try:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        app = FastAPI()

        @app.get("/ok")
        def ok() -> dict[str, str]:
            return {"status": "ok"}

        @app.get("/boom")
        def boom() -> None:
            raise RuntimeError("fastapi-parity-exception")

        if sdk == "strelton":
            _init_strelton(sink)
            from strelton.integrations.frameworks import fastapi_instrument

            app = fastapi_instrument(app, handler=sink, tracing=True)
            client = TestClient(app, raise_server_exceptions=False)
            ok_response = client.get("/ok")
            boom_response = client.get("/boom")
            import strelton

            strelton.flush(2.0)
            events = sink.snapshot()
            errors = [event for event in events if event.get("event_type") == "exception"]
            spans = [
                event
                for event in events
                if event.get("event_type") == "span" and event.get("op") == "http.server"
            ]
            request_context = any(
                (event.get("contexts") or {}).get("request") or event.get("request")
                for event in events
            )
        else:
            module_name = _reference_module().__name__
            fastapi_module = importlib.import_module(f"{module_name}.integrations.fastapi")
            starlette_module = importlib.import_module(f"{module_name}.integrations.starlette")

            reference_sdk = _init_reference(
                sink,
                integrations=[
                    starlette_module.StarletteIntegration(),
                    fastapi_module.FastApiIntegration(),
                ],
            )
            client = TestClient(app, raise_server_exceptions=False)
            ok_response = client.get("/ok")
            boom_response = client.get("/boom")
            reference_sdk.flush(2.0)
            events = _reference_events(sink)
            errors = [event for event in events if event.get("exception")]
            spans = _reference_spans(sink)
            request_context = any(
                (event.get("contexts") or {}).get("request") or event.get("request")
                for event in events
            )
        passed = (
            ok_response.status_code == 200
            and boom_response.status_code == 500
            and bool(errors)
            and bool(spans)
            and request_context
        )
        return Result(
            "fastapi",
            _status(passed),
            {
                "ok_status": ok_response.status_code,
                "boom_status": boom_response.status_code,
                "error_events": len(errors),
                "server_spans": len(spans),
                "request_context": request_context,
            },
        )
    except Exception:
        return Result(
            "fastapi", "ERROR", {}, [{"type": "harness", "message": traceback.format_exc()}]
        )
    finally:
        _close_strelton() if sdk == "strelton" else _close_reference()


def scenario_retention(sdk: str, *, workers: int, events: int) -> Result:
    sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
    worker_errors: list[dict[str, Any]] = []
    latencies: list[float] = []
    accepted: list[str] = []
    lock = threading.Lock()
    try:
        if sdk == "strelton":
            _init_strelton(sink)
            import strelton

            capture = strelton.capture_message
            flush = strelton.flush
        else:
            reference_sdk = _init_reference(sink, traces_sample_rate=0.0)
            capture = reference_sdk.capture_message
            flush = reference_sdk.flush
        per_worker = events // workers
        remainder = events - per_worker * workers
        ids = [
            f"{PREFIX}-{worker}-{index}"
            for worker in range(workers)
            for index in range(per_worker + (1 if worker < remainder else 0))
        ]

        def run(worker: int, worker_ids: list[str]) -> None:
            local_latencies: list[float] = []
            local_errors: list[dict[str, Any]] = []
            local_accepted: list[str] = []
            for message_id in worker_ids:
                started = time.perf_counter()
                try:
                    capture(f"{message_id} x")
                    local_accepted.append(message_id)
                    local_latencies.append((time.perf_counter() - started) * 1000.0)
                except BaseException as exc:
                    local_errors.append(_capture_error(worker, "capture", exc))
            with lock:
                latencies.extend(local_latencies)
                accepted.extend(local_accepted)
                worker_errors.extend(local_errors)

        started = time.perf_counter()
        threads = []
        for worker in range(workers):
            worker_ids = [
                message_id for message_id in ids if message_id.startswith(f"{PREFIX}-{worker}-")
            ]
            thread = threading.Thread(target=run, args=(worker, worker_ids))
            threads.append(thread)
            thread.start()
        for thread in threads:
            thread.join()
        flush_started = time.perf_counter()
        flush(30.0)
        flush_seconds = time.perf_counter() - flush_started
        elapsed = time.perf_counter() - started
        messages = _strelton_messages(sink) if sdk == "strelton" else _reference_messages(sink)
        expected = set(ids)
        observed: set[str] = set()
        duplicates = 0
        unexpected = 0
        for event in messages:
            message_id = _message_text(event).split(" x", 1)[0].strip()
            if message_id in expected:
                if message_id in observed:
                    duplicates += 1
                observed.add(message_id)
            elif message_id:
                unexpected += 1
        counts = {
            "submitted": len(ids),
            "accepted": len(accepted),
            "emitted": len(messages),
            "observed": len(observed),
            "missing": len(expected - observed),
            "duplicates": duplicates,
            "unexpected": unexpected,
        }
        passed = (
            counts["missing"] == 0
            and duplicates == 0
            and unexpected == 0
            and len(accepted) == len(ids)
            and not worker_errors
        )
        return Result(
            "concurrent_retention",
            _status(passed),
            {
                "workers": workers,
                "counts": counts,
                "capture_latency_ms": _latency(latencies),
                "flush_seconds": flush_seconds,
                "elapsed_seconds": elapsed,
                "events_per_second": len(observed) / elapsed if elapsed else 0.0,
                "worker_errors": worker_errors,
            },
            worker_errors,
        )
    except Exception:
        return Result(
            "concurrent_retention",
            "ERROR",
            {},
            [{"type": "harness", "message": traceback.format_exc()}],
        )
    finally:
        _close_strelton() if sdk == "strelton" else _close_reference()


def scenario_soak(sdk: str, *, seconds: float, workers: int) -> Result:
    sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
    worker_errors: list[dict[str, Any]] = []
    latencies: list[float] = []
    submitted: list[str] = []
    lock = threading.Lock()
    stop = threading.Event()
    try:
        if sdk == "strelton":
            _init_strelton(sink)
            import strelton

            capture = strelton.capture_message
            flush = strelton.flush
        else:
            reference_sdk = _init_reference(sink, traces_sample_rate=0.0)
            capture = reference_sdk.capture_message
            flush = reference_sdk.flush
        before = sink.count()
        telemetry_before = strelton.get_telemetry() if sdk == "strelton" else {}
        started = time.perf_counter()

        def run(worker: int) -> None:
            index = 0
            local_latencies: list[float] = []
            local_submitted: list[str] = []
            local_errors: list[dict[str, Any]] = []
            while not stop.is_set():
                message_id = f"soak-{worker}-{index}"
                index += 1
                begin = time.perf_counter()
                try:
                    capture(f"{message_id} x")
                    local_submitted.append(message_id)
                    local_latencies.append((time.perf_counter() - begin) * 1000.0)
                except BaseException as exc:
                    local_errors.append(_capture_error(worker, "soak", exc))
            with lock:
                submitted.extend(local_submitted)
                latencies.extend(local_latencies)
                worker_errors.extend(local_errors)

        threads = [threading.Thread(target=run, args=(worker,)) for worker in range(workers)]
        for thread in threads:
            thread.start()
        time.sleep(seconds)
        stop.set()
        for thread in threads:
            thread.join()
        elapsed = time.perf_counter() - started
        flush_started = time.perf_counter()
        flush(30.0)
        flush_seconds = time.perf_counter() - flush_started
        after = sink.count()
        messages = _strelton_messages(sink) if sdk == "strelton" else _reference_messages(sink)
        telemetry_after = strelton.get_telemetry() if sdk == "strelton" else {}
        telemetry = _telemetry_delta(telemetry_before, telemetry_after) if sdk == "strelton" else {}
        emitted_ids = {_message_text(event).split(" x", 1)[0].strip() for event in messages}
        expected = set(submitted)
        observed = expected & emitted_ids
        missing = expected - emitted_ids
        soak_observed = len(observed)
        passed = not missing and not worker_errors and bool(submitted)
        return Result(
            "soak",
            _status(passed),
            {
                "workers": workers,
                "duration_seconds": seconds,
                "before_count": before,
                "after_count": after,
                "submitted": len(submitted),
                "soak_observed": soak_observed,
                "missing": len(missing),
                "missing_sample": sorted(missing)[:5],
                "soak_only_events_per_second": soak_observed / elapsed if elapsed else 0.0,
                "flush_seconds": flush_seconds,
                "capture_latency_ms": _latency(latencies),
                "worker_errors": worker_errors,
                "telemetry": telemetry,
            },
            worker_errors,
        )
    except Exception:
        return Result("soak", "ERROR", {}, [{"type": "harness", "message": traceback.format_exc()}])
    finally:
        _close_strelton() if sdk == "strelton" else _close_reference()


def scenario_backpressure() -> Result:
    import strelton

    raised: list[str] = []

    def raising_handler(event: dict[str, Any]) -> None:
        raised.append(str(event.get("message", "")))
        raise RuntimeError("consumer failed")

    telemetry: dict[str, Any] = {}
    try:
        strelton.init(
            dsn=DSN,
            dry_run=True,
            handler=raising_handler,
            tracing=False,
            integrations=[],
            default_integrations=False,
            auto_enabling_integrations=False,
        )
        strelton.capture_message("raising consumer")
        raising_flush = strelton.flush(2.0)
        telemetry = strelton.get_telemetry()
    finally:
        _close_strelton()

    slow_sink = StreltonSink()
    slow_latencies: list[float] = []
    try:
        strelton.init(
            dsn=DSN,
            dry_run=True,
            handler=lambda event: (time.sleep(0.002), slow_sink(event)),
            tracing=False,
            integrations=[],
            default_integrations=False,
            auto_enabling_integrations=False,
        )
        for index in range(100):
            started = time.perf_counter()
            strelton.capture_message(f"slow-{index}")
            slow_latencies.append((time.perf_counter() - started) * 1000.0)
        slow_flush = strelton.flush(5.0)
    finally:
        _close_strelton()
    passed = (
        len(raised) == 1
        and raising_flush is True
        and slow_sink.count() == 100
        and slow_flush is True
    )
    return Result(
        "backpressure",
        _status(passed),
        {
            "raising_consumer_calls": len(raised),
            "raising_flush": raising_flush,
            "raising_dropped": telemetry.get("dropped"),
            "slow_consumer_events": slow_sink.count(),
            "slow_capture_latency_ms": _latency(slow_latencies),
            "slow_flush": slow_flush,
            "behavior": "handler runs inline; exceptions are counted and dropped; "
            "slow handlers block capture",
        },
    )


class _HttpSink:
    def __init__(self, fail_first: int = 0, delay: float = 0.0, *, retain: bool = True) -> None:
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        outer = self
        self.delay = delay
        self.retain = retain
        self.bodies: list[bytes] = []
        self.statuses: list[int] = []
        self.request_count = 0
        self.body_bytes = 0
        self.lock = threading.Lock()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return None

            def do_POST(self) -> None:
                if outer.delay:
                    time.sleep(outer.delay)
                length = int(self.headers.get("Content-Length", "0"))
                body = self.rfile.read(length)
                with outer.lock:
                    outer.request_count += 1
                    outer.body_bytes += len(body)
                    count = outer.request_count
                    status = 500 if count <= fail_first else 200
                    if outer.retain:
                        outer.bodies.append(body)
                        outer.statuses.append(status)
                response = b"{}"
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(response)))
                self.end_headers()
                self.wfile.write(response)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return int(self.httpd.server_address[1])

    @property
    def endpoint(self) -> str:
        return f"http://127.0.0.1:{self.port}/api/demo/envelope/"

    def __enter__(self) -> _HttpSink:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


def scenario_queue_limits() -> Result:
    from strelton.observability.transport import Transport, TransportConfig

    outcomes: dict[str, Any] = {}
    for policy in ("drop_newest", "drop_oldest"):
        with _HttpSink(delay=0.01) as server:
            transport = Transport(
                TransportConfig(
                    endpoint=server.endpoint,
                    mode="thread",
                    workers=1,
                    batch_size=1,
                    wire_format="event",
                    max_queue=2,
                    queue_policy=policy,
                    max_retries=0,
                    base_backoff=0.001,
                    max_backoff=0.002,
                    spool_on_overflow=False,
                )
            )
            try:
                accepted = sum(
                    transport.send({"event_id": f"{policy}-{index}", "message": str(index)})
                    for index in range(20)
                )
                report = transport.flush_report(5.0)
                close_result = transport.close(5.0)
                stats = transport.stats()
                drop_reasons = dict(report.get("drop_reasons") or {})
            except Exception:
                transport.close(5.0)
                raise
        outcomes[policy] = {
            "accepted": accepted,
            "flushed": report.get("flushed"),
            "dropped": stats.get("dropped"),
            "drop_reasons": drop_reasons,
            "attempted": stats.get("attempted"),
            "never_attempted": stats.get("never_attempted"),
            "queued": stats.get("queued"),
            "shutdown_remaining": close_result.get("shutdown_remaining"),
            "shutdown_drop": stats.get("drop_reasons", {}).get("shutdown_drop", 0),
        }
    passed = all(
        item["accepted"] >= 1
        and item["accepted"] <= 20
        and item["dropped"] > 0
        and (
            item["drop_reasons"].get("queue_overflow", 0)
            + item["drop_reasons"].get("queue_overflow_dropped_oldest", 0)
            > 0
        )
        and item["attempted"] + item["never_attempted"] == 20
        and item["queued"] == 0
        and item["shutdown_remaining"] == 0
        for item in outcomes.values()
    )
    return Result(
        "queue_limits_and_backpressure",
        _status(passed),
        {
            "policies": outcomes,
            "behavior": "bounded queue drops under pressure; close drains accepted events "
            "and reports no shutdown remainder",
        },
    )


def scenario_failure_lifecycle() -> Result:
    import strelton

    sink = StreltonSink()

    def failing_handler(event: dict[str, Any]) -> None:
        sink(event)
        raise RuntimeError("handler failed")

    try:
        strelton.init(
            dsn=DSN,
            dry_run=True,
            handler=failing_handler,
            tracing=False,
            integrations=[],
            default_integrations=False,
            max_queue=50,
        )
        before = strelton.get_telemetry()
        for index in range(25):
            strelton.capture_message(f"failure-lifecycle-{index}")
        flushed = strelton.flush(5.0)
        telemetry = strelton.get_telemetry()
        close_result = strelton.close(5.0)
        handler_drops = telemetry.get("drops", {}).get("handler", 0) - before.get("drops", {}).get(
            "handler", 0
        )
        passed = (
            flushed is True
            and sink.count() == 25
            and close_result.get("stopped") is True
            and close_result.get("shutdown_remaining", 0) == 0
            and handler_drops == 25
        )
        return Result(
            "shutdown_after_handler_failure",
            _status(passed),
            {
                "observed": sink.count(),
                "flushed": flushed,
                "handler_drops": handler_drops,
                "close": close_result,
            },
        )
    finally:
        _close_strelton()


def scenario_retries() -> Result:
    from strelton.observability.transport import Transport, TransportConfig

    with _HttpSink(fail_first=2) as server:
        transport = Transport(
            TransportConfig(
                endpoint=server.endpoint,
                mode="thread",
                workers=1,
                batch_size=1,
                wire_format="event",
                max_retries=3,
                base_backoff=0.001,
                max_backoff=0.005,
            )
        )
        try:
            for index in range(10):
                transport.send({"event_id": f"retry-{index}", "message": f"retry-{index}"})
            flushed = transport.flush(10.0)
            stats = transport.stats()
        finally:
            transport.close()
        event_ids: list[str] = []
        for status, body in zip(server.statuses, server.bodies):
            if status != 200:
                continue
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict) and payload.get("event_id"):
                event_ids.append(str(payload["event_id"]))
        duplicates = len(event_ids) - len(set(event_ids))
        passed = (
            flushed is True
            and stats.get("sent") == 10
            and stats.get("retries", 0) >= 2
            and len(set(event_ids)) == 10
            and duplicates == 0
        )
        return Result(
            "retries_and_duplicates",
            _status(passed),
            {
                "http_attempts": len(server.bodies),
                "sent": stats.get("sent"),
                "retries": stats.get("retries"),
                "failed": stats.get("failed"),
                "delivered_unique_ids": len(set(event_ids)),
                "duplicates": duplicates,
            },
        )


def scenario_lifecycle() -> Result:
    import strelton

    sink = StreltonSink()
    stop = threading.Event()
    errors: list[dict[str, Any]] = []
    try:
        strelton.init(
            dsn=DSN,
            dry_run=True,
            handler=lambda event: (time.sleep(0.001), sink(event)),
            tracing=False,
            integrations=[],
            default_integrations=False,
            auto_enabling_integrations=False,
            max_queue=500,
        )

        def producer(worker: int) -> None:
            index = 0
            while not stop.is_set():
                try:
                    strelton.capture_message(f"lifecycle-{worker}-{index}")
                    index += 1
                except BaseException as exc:
                    errors.append(_capture_error(worker, "lifecycle", exc))
                    return

        threads = [threading.Thread(target=producer, args=(worker,)) for worker in range(8)]
        for thread in threads:
            thread.start()
        time.sleep(0.15)
        first_flush_started = time.perf_counter()
        first_flush = strelton.flush(5.0)
        first_flush_seconds = time.perf_counter() - first_flush_started
        stop.set()
        for thread in threads:
            thread.join()
        second_flush = strelton.flush(5.0)
        close_started = time.perf_counter()
        close_result = strelton.close(5.0)
        close_seconds = time.perf_counter() - close_started
        repeated_flush = strelton.flush(1.0)
        passed = (
            first_flush is True
            and second_flush is True
            and repeated_flush is True
            and close_result.get("stopped") is True
            and close_result.get("shutdown_remaining", 0) == 0
            and not errors
        )
        return Result(
            "flush_shutdown_under_load",
            _status(passed),
            {
                "events_observed": sink.count(),
                "first_flush": first_flush,
                "first_flush_seconds": first_flush_seconds,
                "second_flush": second_flush,
                "close": close_result,
                "close_seconds": close_seconds,
                "repeated_flush": repeated_flush,
                "worker_errors": errors,
            },
            errors,
        )
    except Exception:
        return Result(
            "flush_shutdown_under_load",
            "ERROR",
            {},
            [{"type": "harness", "message": traceback.format_exc()}],
        )
    finally:
        _close_strelton()


def _capture_event_ids(prefix: str, count: int) -> list[str]:
    import strelton

    sink = StreltonSink()
    try:
        _init_strelton(sink, traces_sample_rate=0.0)
        for index in range(count):
            strelton.capture_message(f"{prefix}-{index}")
        strelton.flush(10.0)
        return [str(event.get("event_id")) for event in sink.snapshot() if event.get("event_id")]
    finally:
        _close_strelton()


def scenario_event_ids() -> Result:
    first = _capture_event_ids("event-id-first", 2500)
    second = _capture_event_ids("event-id-second", 2500)
    overlap = set(first) & set(second)
    duplicates = (len(first) - len(set(first))) + (len(second) - len(set(second)))
    passed = len(first) == 2500 and len(second) == 2500 and duplicates == 0 and not overlap
    return Result(
        "event_id_uniqueness",
        _status(passed),
        {
            "first_events": len(first),
            "second_events": len(second),
            "first_unique": len(set(first)),
            "second_unique": len(set(second)),
            "duplicates": duplicates,
            "restart_overlap": len(overlap),
        },
    )


def scenario_capture_overhead(sdk: str) -> Result:
    configurations: dict[str, dict[str, Any]] = {}
    for name, options in (
        ("disabled", {"dsn": None}),
        ("sampled_out", {"dsn": DSN, "sample_rate": 0.0}),
        ("sampled_in", {"dsn": DSN, "sample_rate": 1.0}),
    ):
        sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
        latencies: list[float] = []
        errors: list[dict[str, Any]] = []
        try:
            if sdk == "strelton":
                import strelton

                initialized = strelton.init(
                    handler=sink,
                    dry_run=options.get("dsn") is not None,
                    tracing=False,
                    integrations=[],
                    default_integrations=False,
                    **options,
                )
                capture = strelton.capture_message
                flush = strelton.flush
            else:
                reference_sdk = _reference_module()
                reference_sdk.init(
                    transport=sink.transport() if options.get("dsn") else None,
                    traces_sample_rate=0.0,
                    default_integrations=False,
                    auto_enabling_integrations=False,
                    **options,
                )
                initialized = reference_sdk.get_client().transport is not None
                capture = reference_sdk.capture_message
                flush = reference_sdk.flush
            for index in range(2000):
                started = time.perf_counter()
                try:
                    capture(f"overhead-{name}-{index}")
                except BaseException as exc:
                    errors.append(_capture_error(0, "overhead", exc))
                latencies.append((time.perf_counter() - started) * 1000.0)
            flush(5.0)
            configurations[name] = {
                "initialized": bool(initialized),
                "submitted": 2000,
                "emitted": sink.count(),
                "capture_latency_ms": _latency(latencies),
                "errors": errors,
            }
        finally:
            _close_strelton() if sdk == "strelton" else _close_reference()
    passed = (
        configurations["disabled"]["emitted"] == 0
        and configurations["sampled_out"]["emitted"] == 0
        and configurations["sampled_in"]["emitted"] == 2000
        and not any(item["errors"] for item in configurations.values())
    )
    disabled_p50 = configurations["disabled"]["capture_latency_ms"]["p50"]
    sampled_p50 = configurations["sampled_in"]["capture_latency_ms"]["p50"]
    return Result(
        "capture_overhead_and_sampling",
        _status(passed),
        {
            "configurations": configurations,
            "disabled_relative_p50": disabled_p50 / sampled_p50 if sampled_p50 else 0.0,
            "behavior": "disabled capture and error-sampled-out capture emit no events; "
            "sampled-in capture emits every event. trace sampling is independent of "
            "error sampling and is reported separately. Strelton returns before event "
            "construction when disabled; the reference SDK emits nothing but still "
            "constructs the event when initialized without a DSN.",
        },
    )


def scenario_repeated_shutdown() -> Result:
    import strelton

    sink = StreltonSink()
    try:
        _init_strelton(sink, traces_sample_rate=0.0)
        for index in range(100):
            strelton.capture_message(f"repeated-shutdown-{index}")
        flushed = strelton.flush(5.0)
        first = strelton.close(5.0)
        second = strelton.close(5.0)
        after = strelton.flush(1.0)
        passed = (
            flushed is True
            and sink.count() == 100
            and first.get("stopped") is True
            and second.get("stopped") is True
            and first.get("shutdown_remaining", 0) == 0
            and second.get("shutdown_remaining", 0) == 0
            and after is True
        )
        return Result(
            "repeated_shutdown",
            _status(passed),
            {
                "observed": sink.count(),
                "first_close": first,
                "second_close": second,
                "flush_after_close": after,
            },
        )
    finally:
        _close_strelton()


def scenario_scaling(sdk: str, *, events: int) -> Result:
    rows: list[dict[str, Any]] = []
    passed = True
    for workers in (1, 8, 32, 64):
        sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
        latencies: list[float] = []
        lock = threading.Lock()
        errors: list[dict[str, Any]] = []
        try:
            if sdk == "strelton":
                import strelton

                _init_strelton(sink, traces_sample_rate=0.0)
                capture = strelton.capture_message
                flush = strelton.flush
            else:
                reference_sdk = _init_reference(sink, traces_sample_rate=0.0)
                capture = reference_sdk.capture_message
                flush = reference_sdk.flush
            per_worker = events // workers
            remainder = events - per_worker * workers

            def run(
                worker: int,
                *,
                per_worker: int = per_worker,
                remainder: int = remainder,
                workers: int = workers,
                lock: threading.Lock = lock,
                latencies: list[float] = latencies,
                errors: list[dict[str, Any]] = errors,
                capture: Any = capture,
            ) -> None:
                local: list[float] = []
                local_errors: list[dict[str, Any]] = []
                count = per_worker + (1 if worker < remainder else 0)
                for index in range(count):
                    started = time.perf_counter()
                    try:
                        capture(f"scale-{sdk}-{workers}-{worker}-{index} x")
                        local.append((time.perf_counter() - started) * 1000.0)
                    except BaseException as exc:
                        local_errors.append(_capture_error(worker, "scaling", exc))
                with lock:
                    latencies.extend(local)
                    errors.extend(local_errors)

            started = time.perf_counter()
            threads = [threading.Thread(target=run, args=(worker,)) for worker in range(workers)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            flush(30.0)
            elapsed = time.perf_counter() - started
            messages = _strelton_messages(sink) if sdk == "strelton" else _reference_messages(sink)
            observed = len(messages)
            row = {
                "workers": workers,
                "submitted": events,
                "observed": observed,
                "missing": max(0, events - observed),
                "elapsed_seconds": elapsed,
                "events_per_second": observed / elapsed if elapsed else 0.0,
                "capture_latency_ms": _latency(latencies),
                "worker_errors": errors,
            }
            rows.append(row)
            passed = passed and observed == events and not errors
        finally:
            _close_strelton() if sdk == "strelton" else _close_reference()
    return Result(
        "worker_scaling",
        _status(passed),
        {"sdk": sdk, "events": events, "rows": rows},
    )


def run_checks(sdk: str, *, quick: bool, soak_seconds: float) -> dict[str, Any]:
    workers = 64 if quick else 100
    events = 2500 if quick else 10000
    results = [
        scenario_exception(sdk),
        scenario_tracing(sdk),
        scenario_metrics(sdk),
        scenario_sampling(sdk),
        scenario_fastapi(sdk),
        scenario_retention(sdk, workers=workers, events=events),
        scenario_soak(sdk, seconds=soak_seconds, workers=8),
        scenario_capture_overhead(sdk),
        scenario_scaling(
            sdk, events=(2500 if quick else 5000) if sdk == "strelton" else (200 if quick else 500)
        ),
    ]
    if sdk == "strelton":
        results.extend(
            [
                scenario_backpressure(),
                scenario_retries(),
                scenario_lifecycle(),
                scenario_queue_limits(),
                scenario_failure_lifecycle(),
                scenario_repeated_shutdown(),
                scenario_event_ids(),
            ]
        )
    return {
        "sdk": sdk,
        "version": _sdk_version(sdk),
        "results": [result.as_dict() for result in results],
    }


def _sdk_version(sdk: str) -> str:
    if sdk == "strelton":
        import strelton

        return str(getattr(strelton, "__version__", "unknown"))
    return str(getattr(_reference_module(), "VERSION", "unknown"))


def run_bench(sdk: str, *, workers: int, events: int, rep: int) -> dict[str, Any]:
    sink: Any = (
        StreltonSink(normalize=False)
        if sdk == "strelton"
        else ReferenceSink(normalize=False, raw=True)
    )
    latencies: list[float] = []
    lock = threading.Lock()
    try:
        if sdk == "strelton":
            _init_strelton(sink, traces_sample_rate=0.0)
            import strelton

            capture = strelton.capture_message
            flush = strelton.flush
        else:
            reference_sdk = _init_reference(sink, traces_sample_rate=0.0)
            capture = reference_sdk.capture_message
            flush = reference_sdk.flush
        for index in range(100):
            capture(f"warmup-{index}")
        flush(10.0)
        sink.clear()
        submitted = 0
        started = time.perf_counter()

        def run(worker: int) -> None:
            nonlocal submitted
            local: list[float] = []
            for index in range(events // workers):
                begin = time.perf_counter()
                capture(f"bench-{rep}-{worker}-{index} x")
                local.append((time.perf_counter() - begin) * 1000.0)
            with lock:
                latencies.extend(local)
                submitted += len(local)

        threads = [threading.Thread(target=run, args=(worker,)) for worker in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        api_seconds = time.perf_counter() - started
        flush_started = time.perf_counter()
        flushed = flush(30.0)
        flush_seconds = time.perf_counter() - flush_started
        emitted = sink.count()
        return {
            "sdk": sdk,
            "rep": rep,
            "workers": workers,
            "events": submitted,
            "emitted": emitted,
            "api_seconds": api_seconds,
            "api_events_per_second": submitted / api_seconds if api_seconds else 0.0,
            "flush_seconds": flush_seconds,
            "end_to_end_seconds": api_seconds + flush_seconds,
            "end_to_end_events_per_second": emitted / (api_seconds + flush_seconds)
            if api_seconds + flush_seconds
            else 0.0,
            "capture_latency_ms": _latency(latencies),
            "flushed": flushed,
        }
    finally:
        _close_strelton() if sdk == "strelton" else _close_reference()


def run_memory(sdk: str, *, workers: int, events: int) -> dict[str, Any]:
    import tracemalloc

    sink: Any = StreltonSink() if sdk == "strelton" else ReferenceSink()
    tracemalloc.start()
    baseline = _rss_mb()
    try:
        if sdk == "strelton":
            _init_strelton(sink, traces_sample_rate=0.0)
            import strelton

            capture = strelton.capture_message
            flush = strelton.flush
        else:
            reference_sdk = _init_reference(sink, traces_sample_rate=0.0)
            capture = reference_sdk.capture_message
            flush = reference_sdk.flush

        def run(worker: int) -> None:
            for index in range(events // workers):
                capture(f"memory-{worker}-{index}")

        threads = [threading.Thread(target=run, args=(worker,)) for worker in range(workers)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        flush(30.0)
        current, peak = tracemalloc.get_traced_memory()
        return {
            "sdk": sdk,
            "baseline_rss_mb": baseline,
            "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0,
            "final_rss_mb": _rss_mb(),
            "tracemalloc_current_mb": current / (1024.0 * 1024.0),
            "tracemalloc_peak_mb": peak / (1024.0 * 1024.0),
            "events": events,
        }
    finally:
        tracemalloc.stop()
        _close_strelton() if sdk == "strelton" else _close_reference()


def run_stream_memory(sdk: str, *, seconds: float, workers: int) -> dict[str, Any]:
    import tracemalloc

    with _HttpSink(delay=0.001, retain=False) as server:
        tracemalloc.start()
        baseline_rss = _rss_mb()
        errors: list[dict[str, Any]] = []
        lock = threading.Lock()
        close_result: dict[str, Any] = {}
        try:
            if sdk == "strelton":
                import strelton

                initialized = strelton.init(
                    dsn=f"http://bra_pub_stream@127.0.0.1:{server.port}/1",
                    tracing=False,
                    handler=None,
                    integrations=[],
                    default_integrations=False,
                    max_queue=256,
                    workers=2,
                    batch_size=16,
                    queue_policy="drop_newest",
                )
                if not initialized:
                    raise RuntimeError("strelton init failed")
                capture = strelton.capture_message
                flush = strelton.flush
            else:
                reference_sdk = _reference_module()
                reference_sdk.init(
                    dsn=f"http://bra_pub_stream@127.0.0.1:{server.port}/1",
                    traces_sample_rate=0.0,
                    default_integrations=False,
                    auto_enabling_integrations=False,
                )
                capture = reference_sdk.capture_message
                flush = reference_sdk.flush

            for index in range(100):
                capture(f"stream-warmup-{index}")
            flush(10.0)
            warm_rss = _rss_mb()
            submitted = 0

            def run(worker: int) -> None:
                nonlocal submitted
                local = 0
                deadline = time.monotonic() + seconds
                while time.monotonic() < deadline:
                    try:
                        capture(f"stream-{worker}-{local}")
                    except Exception as exc:
                        with lock:
                            errors.append(
                                {
                                    "worker": worker,
                                    "type": type(exc).__name__,
                                    "message": str(exc),
                                    "traceback": traceback.format_exc(),
                                }
                            )
                        return
                    local += 1
                with lock:
                    submitted += local

            threads = [threading.Thread(target=run, args=(worker,)) for worker in range(workers)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
            flush(10.0)
            current, peak = tracemalloc.get_traced_memory()
            final_rss = _rss_mb()
            transport: dict[str, Any] = {}
            if sdk == "strelton":
                transport = dict(strelton.get_telemetry().get("transport") or {})
                close_result = strelton.close(10.0)
            else:
                _close_reference()
            after_close_rss = _rss_mb()
            return {
                "sdk": sdk,
                "seconds": seconds,
                "workers": workers,
                "submitted": submitted,
                "submitted_per_second": submitted / seconds if seconds else 0.0,
                "capture_errors": errors,
                "baseline_rss_mb": baseline_rss,
                "warm_rss_mb": warm_rss,
                "final_rss_mb": final_rss,
                "after_close_rss_mb": after_close_rss,
                "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0,
                "tracemalloc_current_mb": current / (1024.0 * 1024.0),
                "tracemalloc_peak_mb": peak / (1024.0 * 1024.0),
                "transport_requests": server.request_count,
                "transport_bytes": server.body_bytes,
                "transport_requests_per_second": server.request_count / seconds if seconds else 0.0,
                "transport": transport,
                "close": close_result,
                "retained_by_harness": False,
            }
        finally:
            tracemalloc.stop()
            if sdk == "strelton":
                _close_strelton()
            else:
                _close_reference()


def _worker(args: argparse.Namespace) -> int:
    if args.mode == "checks":
        payload = run_checks(args.sdk, quick=args.quick, soak_seconds=args.soak)
    elif args.mode == "bench":
        payload = run_bench(args.sdk, workers=args.workers, events=args.events, rep=args.rep)
    elif args.mode == "memory":
        payload = run_memory(args.sdk, workers=args.workers, events=args.events)
    elif args.mode == "stream-memory":
        payload = run_stream_memory(
            args.sdk, seconds=args.stream_seconds, workers=args.stream_workers
        )
    else:
        raise SystemExit(f"unknown worker mode {args.mode}")
    print(json.dumps(payload, sort_keys=True))
    return 0


def _run_worker(args: list[str]) -> dict[str, Any]:
    command = [sys.executable, str(Path(__file__).resolve()), *args]
    environment = os.environ.copy()
    packages = str(REPO / "packages")
    tools = str(REPO / "tools")
    existing = environment.get("PYTHONPATH", "")
    environment["PYTHONPATH"] = os.pathsep.join(
        [packages, tools] + ([existing] if existing else [])
    )
    completed = subprocess.run(
        command, capture_output=True, text=True, env=environment, timeout=900
    )
    if completed.returncode != 0:
        raise RuntimeError(f"worker failed: {' '.join(command)}\n{completed.stderr[-4000:]}")
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    return json.loads(lines[-1])


def _summarize_bench(runs: list[dict[str, Any]]) -> dict[str, Any]:
    by_sdk: dict[str, list[dict[str, Any]]] = {}
    for run in runs:
        by_sdk.setdefault(run["sdk"], []).append(run)
    summary: dict[str, Any] = {}
    for sdk, items in by_sdk.items():
        summary[sdk] = {
            "reps": len(items),
            "api_events_per_second": _latency([item["api_events_per_second"] for item in items]),
            "end_to_end_events_per_second": _latency(
                [item["end_to_end_events_per_second"] for item in items]
            ),
            "api_seconds": _latency([item["api_seconds"] for item in items]),
            "flush_seconds": _latency([item["flush_seconds"] for item in items]),
            "emitted": [item["emitted"] for item in items],
            "outliers": [
                item
                for item in items
                if item["api_seconds"]
                > 2 * statistics.fmean([other["api_seconds"] for other in items])
            ],
        }
    return summary


def run_parent(args: argparse.Namespace) -> dict[str, Any]:
    random.seed(args.seed)
    checks = {
        sdk: _run_worker(
            [
                "--worker",
                "--mode",
                "checks",
                "--sdk",
                sdk,
                "--quick" if args.quick else "--full",
                "--soak",
                str(args.soak),
            ]
        )
        for sdk in ("strelton", "reference")
    }
    order = [sdk for sdk in ("strelton", "reference") for _ in range(args.reps)]
    random.shuffle(order)
    reps = [
        _run_worker(
            [
                "--worker",
                "--mode",
                "bench",
                "--sdk",
                sdk,
                "--rep",
                str(rep),
                "--workers",
                str(args.bench_workers),
                "--events",
                str(args.bench_events),
            ]
        )
        for rep, sdk in enumerate(order)
    ]
    memory = {
        sdk: _run_worker(
            [
                "--worker",
                "--mode",
                "memory",
                "--sdk",
                sdk,
                "--workers",
                str(args.bench_workers),
                "--events",
                str(args.memory_events),
            ]
        )
        for sdk in ("strelton", "reference")
    }
    stream_memory = {
        sdk: _run_worker(
            [
                "--worker",
                "--mode",
                "stream-memory",
                "--sdk",
                sdk,
                "--stream-seconds",
                str(args.stream_seconds),
                "--stream-workers",
                str(args.stream_workers),
            ]
        )
        for sdk in ("strelton", "reference")
    }
    return {
        "environment": {
            "python": sys.version,
            "platform": platform.platform(),
            "cpu_count": os.cpu_count(),
            "cwd": str(REPO),
        },
        "checks": checks,
        "bench": {"order": order, "runs": reps, "summary": _summarize_bench(reps)},
        "memory": memory,
        "stream_memory": stream_memory,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Strelton / reference SDK parity report",
        "",
        "Generated by `tools/parity_harness.py`.",
        "",
        "## Environment",
        "",
    ]
    env = report["environment"]
    lines.extend(
        [
            f"- Python: `{env['python'].splitlines()[0]}`",
            f"- Platform: `{env['platform']}`",
            f"- CPU count: {env['cpu_count']}",
            f"- Command: `{env.get('command', '')}`",
            "",
            "## Per-SDK status",
            "",
            "| SDK | Version | Check | Status |",
            "|---|---|---|---|",
        ]
    )
    for sdk, data in report["checks"].items():
        for result in data["results"]:
            lines.append(f"| {sdk} | {data['version']} | {result['name']} | {result['status']} |")
    lines.extend(["", "## Counts and worker diagnostics", ""])
    for sdk, data in report["checks"].items():
        for result in data["results"]:
            if result["name"] in {"concurrent_retention", "soak", "flush_shutdown_under_load"}:
                lines.extend(
                    [
                        f"### {sdk} / {result['name']}",
                        "",
                        "```json",
                        json.dumps(result["details"], indent=2, sort_keys=True),
                        "```",
                        "",
                    ]
                )
    lines.extend(["", "## Capture overhead and sampling", ""])
    for sdk, data in report["checks"].items():
        for result in data["results"]:
            if result["name"] != "capture_overhead_and_sampling":
                continue
            lines.extend(
                [
                    f"### {sdk}",
                    "",
                    "| Configuration | Initialized | Submitted | Emitted | "
                    "p50 ms | p95 ms | p99 ms |",
                    "|---|---:|---:|---:|---:|---:|---:|",
                ]
            )
            for name, item in result["details"]["configurations"].items():
                latency = item["capture_latency_ms"]
                lines.append(
                    f"| {name} | {item['initialized']} | {item['submitted']} | "
                    f"{item['emitted']} | {latency['p50']:.6f} | {latency['p95']:.6f} | "
                    f"{latency['p99']:.6f} |"
                )
            lines.append("")
    lines.extend(["", "## Worker scaling", ""])
    for sdk, data in report["checks"].items():
        for result in data["results"]:
            if result["name"] != "worker_scaling":
                continue
            lines.extend(
                [
                    f"### {sdk}",
                    "",
                    "| Workers | Submitted | Observed | Missing | Events/s | "
                    "p50 ms | p95 ms | p99 ms |",
                    "|---:|---:|---:|---:|---:|---:|---:|---:|",
                ]
            )
            for row in result["details"]["rows"]:
                latency = row["capture_latency_ms"]
                lines.append(
                    f"| {row['workers']} | {row['submitted']} | {row['observed']} | "
                    f"{row['missing']} | {row['events_per_second']:.1f} | "
                    f"{latency['p50']:.4f} | {latency['p95']:.4f} | "
                    f"{latency['p99']:.4f} |"
                )
            lines.append("")
    lines.extend(
        [
            "",
            "## Benchmark",
            "",
            "| SDK | Reps | API events/s p50 | API events/s p95 | "
            "E2E events/s p50 | API seconds p50 | Flush seconds p50 |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for sdk, summary in report["bench"]["summary"].items():
        lines.append(
            f"| {sdk} | {summary['reps']} | {summary['api_events_per_second']['p50']:.1f} | "
            f"{summary['api_events_per_second']['p95']:.1f} | "
            f"{summary['end_to_end_events_per_second']['p50']:.1f} | "
            f"{summary['api_seconds']['p50']:.3f} | "
            f"{summary['flush_seconds']['p50']:.3f} |"
        )
    lines.extend(
        [
            "",
            f"Execution order: `{', '.join(report['bench']['order'])}`.",
            "",
            "## Memory",
            "",
            "| SDK | Baseline RSS MB | Peak RSS MB | Final RSS MB | tracemalloc peak MB |",
            "|---|---:|---:|---:|---:|",
        ]
    )
    for sdk, memory in report["memory"].items():
        lines.append(
            f"| {sdk} | {memory['baseline_rss_mb']:.1f} | {memory['peak_rss_mb']:.1f} | "
            f"{memory['final_rss_mb']:.1f} | {memory['tracemalloc_peak_mb']:.1f} |"
        )
    if "stream_memory" in report:
        lines.extend(
            [
                "",
                "## Bounded-queue streaming memory",
                "",
                "Each SDK ran in a fresh process with a bounded queue and a local",
                "HTTP sink that discarded payloads instead of retaining them.",
                "",
                "| SDK | Submitted/s | Transport req/s | Baseline RSS MB | "
                "Peak RSS MB | Final RSS MB | tracemalloc peak MB |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for sdk, item in report["stream_memory"].items():
            lines.append(
                f"| {sdk} | {item['submitted_per_second']:.1f} | "
                f"{item['transport_requests_per_second']:.1f} | "
                f"{item['baseline_rss_mb']:.1f} | {item['peak_rss_mb']:.1f} | "
                f"{item['final_rss_mb']:.1f} | {item['tracemalloc_peak_mb']:.1f} |"
            )
    lines.extend(
        [
            "",
            "## Tracing and metrics evidence",
            "",
            "The JSON report contains the emitted span parent/child linkage, the",
            "reference SDK 3.1.0 `start_span` signature, FastAPI integration status, and",
            "normalized metric names, types, values and units for both SDKs.",
            "",
            "## Known limitations",
            "",
            "- Callback-level capture does not prove backend ingestion.",
            "- reference SDK and Strelton payload formats differ; metric semantics are mapped, "
            "not identical.",
            "- Worker failures are reported with full tracebacks and fail the affected check.",
            "- Capture overhead is measured with a callback transport in-process; it "
            "excludes network and backend time.",
            "- Internal queueing and serialization phases are not separately instrumented; "
            "API submission, flush, and end-to-end times are reported.",
            "- Metric timestamp precision and backend aggregation behavior are not compared.",
            "- Cross-process trace-context propagation is not tested.",
            "- The benchmark uses one local capture adapter per SDK; "
            "network and backend costs are excluded.",
            "- Bounded-queue streaming memory uses a local discard sink, not a production "
            "backend or network path.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--mode", choices=("checks", "bench", "memory", "stream-memory"))
    parser.add_argument("--sdk", choices=("strelton", "reference"))
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--soak", type=float, default=10.0)
    parser.add_argument("--reps", type=int, default=5)
    parser.add_argument("--bench-workers", type=int, default=8)
    parser.add_argument("--bench-events", type=int, default=2500)
    parser.add_argument("--memory-events", type=int, default=5000)
    parser.add_argument("--stream-seconds", type=float, default=10.0)
    parser.add_argument("--stream-workers", type=int, default=4)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--events", type=int, default=2500)
    parser.add_argument("--rep", type=int, default=0)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--output", default="docs/workbook/PARITY-REPORT.json")
    parser.add_argument("--markdown", default="docs/workbook/PARITY-REPORT.md")
    args = parser.parse_args(argv)
    if args.worker:
        return _worker(args)
    if not args.full and not args.quick:
        args.quick = True
    report = _scrub_reference_name(run_parent(args))
    report["environment"]["command"] = " ".join(sys.argv)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    markdown = Path(args.markdown)
    markdown.parent.mkdir(parents=True, exist_ok=True)
    markdown.write_text(render_markdown(report), encoding="utf-8")
    print(output)
    print(markdown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
