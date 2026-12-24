import importlib
import json
import threading
import time
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Optional

_STATUS_CODES = {
    "unset": "STATUS_CODE_UNSET",
    "ok": "STATUS_CODE_OK",
    "error": "STATUS_CODE_ERROR",
}
_KINDS = {
    "server": "SPAN_KIND_SERVER",
    "client": "SPAN_KIND_CLIENT",
    "producer": "SPAN_KIND_PRODUCER",
    "consumer": "SPAN_KIND_CONSUMER",
    "internal": "SPAN_KIND_INTERNAL",
}
_KIND_BY_OP = {
    "http.server": "SPAN_KIND_SERVER",
    "websocket.server": "SPAN_KIND_SERVER",
    "rpc.server": "SPAN_KIND_SERVER",
    "http.client": "SPAN_KIND_CLIENT",
    "rpc.client": "SPAN_KIND_CLIENT",
    "db": "SPAN_KIND_CLIENT",
    "db.vector": "SPAN_KIND_CLIENT",
    "scrapy": "SPAN_KIND_CLIENT",
    "queue.publish": "SPAN_KIND_PRODUCER",
    "queue.consume": "SPAN_KIND_CONSUMER",
    "queue.process": "SPAN_KIND_CONSUMER",
}


class OTelError(ValueError):
    pass


@dataclass
class OTelBridge:
    exporter: Optional[Callable[[dict[str, Any]], Any]] = None
    resource: Mapping[str, Any] = field(default_factory=dict)
    otel_tracer: Any = None
    metric_exporter: Optional[Callable[[dict[str, Any]], Any]] = None
    log_exporter: Optional[Callable[[dict[str, Any]], Any]] = None
    _exported: int = field(default=0, init=False)
    _failed: int = field(default=0, init=False)
    _metrics_exported: int = field(default=0, init=False)
    _metrics_failed: int = field(default=0, init=False)
    _logs_exported: int = field(default=0, init=False)
    _logs_failed: int = field(default=0, init=False)
    _lock: threading.Lock = field(
        default_factory=threading.Lock,
        init=False,
        repr=False,
    )

    def export(self, span: Any) -> Optional[dict[str, Any]]:
        try:
            payload = to_otel_span(span, resource=self.resource)
            if self.otel_tracer is not None:
                export_to_otel(payload, self.otel_tracer)
            if self.exporter is not None:
                self.exporter(payload)
        except Exception:
            with self._lock:
                self._failed += 1
            return None
        with self._lock:
            self._exported += 1
        return payload

    def export_many(self, spans: list[Any]) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for span in spans:
            payload = self.export(span)
            if payload is not None:
                result.append(payload)
        return result

    def export_metric(self, metric: Any) -> Optional[dict[str, Any]]:
        try:
            payload = to_otel_metric(metric, resource=self.resource)
            if self.metric_exporter is not None:
                self.metric_exporter(payload)
        except Exception:
            with self._lock:
                self._metrics_failed += 1
            return None
        with self._lock:
            self._metrics_exported += 1
        return payload

    def export_log(self, record: Any) -> Optional[dict[str, Any]]:
        try:
            payload = to_otel_log(record, resource=self.resource)
            if self.log_exporter is not None:
                self.log_exporter(payload)
        except Exception:
            with self._lock:
                self._logs_failed += 1
            return None
        with self._lock:
            self._logs_exported += 1
        return payload

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"exported": self._exported, "failed": self._failed}

    def all_stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "spans_exported": self._exported,
                "spans_failed": self._failed,
                "metrics_exported": self._metrics_exported,
                "metrics_failed": self._metrics_failed,
                "logs_exported": self._logs_exported,
                "logs_failed": self._logs_failed,
            }


def to_otel_span(
    span: Any,
    *,
    resource: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    data = span.to_dict() if hasattr(span, "to_dict") else span
    if not isinstance(data, Mapping):
        raise OTelError("span must be a mapping or expose to_dict")
    trace_id = _identifier(data.get("trace_id"), 32, "trace_id")
    span_id = _identifier(data.get("span_id"), 16, "span_id")
    parent = data.get("parent_span_id") or ""
    parent_span_id = (
        _identifier(parent, 16, "parent_span_id") if parent else None
    )
    start = _timestamp(data.get("start_time"))
    end = _timestamp(data.get("end_time") or data.get("start_time"))
    status = str(data.get("status", "unset")).lower()
    payload: dict[str, Any] = {
        "trace_id": trace_id,
        "span_id": span_id,
        "parent_span_id": parent_span_id,
        "name": str(data.get("name", "")),
        "kind": _span_kind(data.get("op")),
        "start_time_unix_nano": start,
        "end_time_unix_nano": end,
        "attributes": dict(data.get("attributes") or {}),
        "status": {
            "code": _STATUS_CODES.get(status, "STATUS_CODE_UNSET"),
            "message": str(data.get("status_message", "")),
        },
        "links": _links(data.get("links") or []),
    }
    if resource:
        payload["resource"] = dict(resource)
    return payload


def _span_kind(op: Any) -> str:
    text = str(op or "").lower()
    if text in _KIND_BY_OP:
        return _KIND_BY_OP[text]
    if text in _KINDS:
        return _KINDS[text]
    if text.endswith(".server"):
        return "SPAN_KIND_SERVER"
    if text.endswith(".client"):
        return "SPAN_KIND_CLIENT"
    return "SPAN_KIND_INTERNAL"


def export_to_otel(payload: dict[str, Any], tracer: Any) -> Any:
    try:
        module = importlib.import_module("opentelemetry.trace")
    except ImportError as exc:
        raise OTelError("opentelemetry-api is not installed") from exc
    link_type = module.Link
    span_context = module.SpanContext
    span_kind = module.SpanKind
    status_type = module.Status
    status_code_enum = module.StatusCode
    kind = getattr(
        span_kind,
        str(payload.get("kind", "SPAN_KIND_INTERNAL")).removeprefix("SPAN_KIND_"),
        span_kind.INTERNAL,
    )
    status = payload.get("status", {})
    code = str(status.get("code", "STATUS_CODE_UNSET")).removeprefix("STATUS_CODE_")
    status_code = {
        "OK": status_code_enum.OK,
        "ERROR": status_code_enum.ERROR,
    }.get(code, status_code_enum.UNSET)
    links = []
    for link in payload.get("links", []):
        links.append(
            link_type(
                span_context(
                    trace_id=int(str(link["trace_id"]), 16),
                    span_id=int(str(link["span_id"]), 16),
                    is_remote=True,
                ),
                dict(link.get("attributes") or {}),
            )
        )
    attributes = {
        str(key): value
        for key, value in dict(payload.get("attributes") or {}).items()
        if isinstance(value, (str, bool, int, float))
    }
    span = tracer.start_span(
        str(payload.get("name", "")),
        context=_trace_context(module, payload),
        kind=kind,
        attributes=attributes,
        links=links,
        start_time=_nanoseconds(payload.get("start_time_unix_nano")),
    )
    span.set_status(status_type(status_code, str(status.get("message", ""))))
    span.end(end_time=_nanoseconds(payload.get("end_time_unix_nano")))
    return span


def _trace_context(module: Any, payload: Mapping[str, Any]) -> Any:
    """Park the bridge span inside the recorded trace.

    The OTel API has no way to pin an exact span id, so the bridged span is
    parented on the span it mirrors: the trace id survives and the original
    span id still shows up in the tree.
    """
    trace_id = str(payload.get("trace_id") or "")
    span_id = str(payload.get("parent_span_id") or payload.get("span_id") or "")
    try:
        span_context = module.SpanContext(
            trace_id=int(trace_id, 16),
            span_id=int(span_id, 16),
            is_remote=True,
            trace_flags=_sampled(module),
        )
    except (TypeError, ValueError):
        return None
    return module.set_span_in_context(module.NonRecordingSpan(span_context))


def _sampled(module: Any) -> Any:
    """Build a sampled TraceFlags value.

    Without it the SDK's parent-based sampler reads an unsampled parent and
    drops the bridged span, so nothing reaches the exporter at all.
    """
    flags = getattr(module, "TraceFlags", None)
    if flags is None:
        return None
    try:
        return flags(flags.SAMPLED)
    except Exception:
        return None


def _nanoseconds(value: Any) -> Optional[int]:
    try:
        nanoseconds = int(value)
    except (TypeError, ValueError):
        return None
    return nanoseconds or None


def _identifier(value: Any, length: int, field_name: str) -> str:
    text = str(value or "")
    lowered = text.lower()
    if len(lowered) != length or any(
        character not in "0123456789abcdef" for character in lowered
    ):
        raise OTelError(f"{field_name} must be {length} hexadecimal characters")
    return text.lower()


def _timestamp(value: Any) -> int:
    try:
        return int(float(value) * 1_000_000_000)
    except (TypeError, ValueError) as exc:
        raise OTelError("span timestamps must be numeric") from exc


def _links(values: Any) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for value in values:
        if not isinstance(value, Mapping):
            continue
        result.append(
            {
                "trace_id": _identifier(value.get("trace_id"), 32, "link trace_id"),
                "span_id": _identifier(value.get("span_id"), 16, "link span_id"),
                "attributes": dict(value.get("attributes") or {}),
            }
        )
    return result


def to_otel_metric(
    metric: Any,
    *,
    resource: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    data = metric if isinstance(metric, Mapping) else {}
    name = str(data.get("name", "")).strip()
    if not name:
        raise OTelError("metric name is required")
    kind = str(data.get("type", "gauge")).lower()
    if kind not in {"counter", "gauge", "histogram"}:
        raise OTelError("metric type must be counter, gauge or histogram")
    value = data.get("value")
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise OTelError("metric value must be numeric")
    payload: dict[str, Any] = {
        "name": name,
        "type": kind,
        "unit": str(data.get("unit", "")),
        "value": float(value),
        "timestamp_unix_nano": _timestamp(data.get("timestamp", time.time())),
        "attributes": _attributes(data.get("attributes")),
    }
    if kind == "histogram":
        payload["count"] = int(data.get("count", 1))
        payload["sum"] = float(data.get("sum", value))
        payload["min"] = float(data.get("min", value))
        payload["max"] = float(data.get("max", value))
    if resource:
        payload["resource"] = dict(resource)
    return payload


def to_otel_log(
    record: Any,
    *,
    resource: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    data = record if isinstance(record, Mapping) else {}
    body = data.get("body", data.get("message", ""))
    severity = str(data.get("severity", data.get("level", "info"))).upper()
    payload: dict[str, Any] = {
        "timestamp_unix_nano": _timestamp(data.get("timestamp", time.time())),
        "severity_text": severity,
        "severity_number": _severity_number(severity),
        "body": str(body),
        "attributes": _attributes(data.get("attributes")),
    }
    trace_id = data.get("trace_id")
    span_id = data.get("span_id")
    if trace_id:
        payload["trace_id"] = _identifier(trace_id, 32, "trace_id")
    if span_id:
        payload["span_id"] = _identifier(span_id, 16, "span_id")
    if resource:
        payload["resource"] = dict(resource)
    return payload


def _attributes(values: Any) -> dict[str, Any]:
    if not isinstance(values, Mapping):
        return {}
    return {
        str(key): value
        for key, value in values.items()
        if isinstance(value, (str, bool, int, float))
    }


def _severity_number(severity: str) -> int:
    return {
        "TRACE": 1,
        "DEBUG": 5,
        "INFO": 9,
        "WARN": 13,
        "WARNING": 13,
        "ERROR": 17,
        "FATAL": 21,
        "CRITICAL": 21,
    }.get(severity, 9)


class OTLPHTTPExporter:
    def __init__(
        self,
        endpoint: str,
        *,
        headers: Optional[Mapping[str, str]] = None,
        timeout: float = 5.0,
        resource: Optional[Mapping[str, Any]] = None,
    ) -> None:
        self.endpoint = str(endpoint).rstrip("/")
        self.headers = dict(headers or {})
        self.timeout = max(0.1, float(timeout))
        self.resource = dict(resource or {})

    def send_spans(self, spans: Sequence[Any]) -> bool:
        payload = otlp_traces_payload(spans, resource=self.resource)
        return self._post("/v1/traces", payload)

    def send_metrics(self, metrics: Sequence[Any]) -> bool:
        payload = otlp_metrics_payload(metrics, resource=self.resource)
        return self._post("/v1/metrics", payload)

    def send_logs(self, logs: Sequence[Any]) -> bool:
        payload = otlp_logs_payload(logs, resource=self.resource)
        return self._post("/v1/logs", payload)

    def _post(self, path: str, payload: Mapping[str, Any]) -> bool:
        request = urllib.request.Request(
            f"{self.endpoint}{path}",
            data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers={"content-type": "application/json", **self.headers},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return 200 <= int(response.status) < 300
        except Exception:
            return False


def otlp_traces_payload(
    spans: Sequence[Any],
    *,
    resource: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    records = [to_otel_span(span, resource=None) for span in spans]
    return {
        "resourceSpans": [
            {
                "resource": _otlp_resource(resource),
                "scopeSpans": [
                    {
                        "scope": {"name": "strelton"},
                        "spans": [_otlp_span(record) for record in records],
                    }
                ],
            }
        ]
    }


def otlp_metrics_payload(
    metrics: Sequence[Any],
    *,
    resource: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    records = [to_otel_metric(metric, resource=None) for metric in metrics]
    return {
        "resourceMetrics": [
            {
                "resource": _otlp_resource(resource),
                "scopeMetrics": [
                    {
                        "scope": {"name": "strelton"},
                        "metrics": [_otlp_metric(record) for record in records],
                    }
                ],
            }
        ]
    }


def otlp_logs_payload(
    logs: Sequence[Any],
    *,
    resource: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    records = [to_otel_log(log, resource=None) for log in logs]
    return {
        "resourceLogs": [
            {
                "resource": _otlp_resource(resource),
                "scopeLogs": [
                    {
                        "scope": {"name": "strelton"},
                        "logRecords": [_otlp_log(record) for record in records],
                    }
                ],
            }
        ]
    }


def _otlp_span(record: Mapping[str, Any]) -> dict[str, Any]:
    span: dict[str, Any] = {
        "traceId": record["trace_id"],
        "spanId": record["span_id"],
        "name": record["name"],
        "kind": record["kind"],
        "startTimeUnixNano": str(record["start_time_unix_nano"]),
        "endTimeUnixNano": str(record["end_time_unix_nano"]),
        "attributes": _otlp_attributes(record.get("attributes")),
        "status": record["status"],
    }
    if record.get("parent_span_id"):
        span["parentSpanId"] = record["parent_span_id"]
    links = record.get("links") or []
    if links:
        span["links"] = [
            {
                "traceId": link["trace_id"],
                "spanId": link["span_id"],
                "attributes": _otlp_attributes(link.get("attributes")),
            }
            for link in links
        ]
    return span


def _otlp_metric(record: Mapping[str, Any]) -> dict[str, Any]:
    point: dict[str, Any] = {
        "timeUnixNano": str(record["timestamp_unix_nano"]),
        "attributes": _otlp_attributes(record.get("attributes")),
    }
    kind = record["type"]
    if kind == "histogram":
        point.update(
            {
                "count": record["count"],
                "sum": record["sum"],
                "min": record["min"],
                "max": record["max"],
            }
        )
    else:
        point["asDouble"] = record["value"]
    metric: dict[str, Any] = {
        "name": record["name"],
        "unit": record["unit"],
    }
    metric[kind] = {"dataPoints": [point]}
    return metric


def _otlp_log(record: Mapping[str, Any]) -> dict[str, Any]:
    log: dict[str, Any] = {
        "timeUnixNano": str(record["timestamp_unix_nano"]),
        "severityText": record["severity_text"],
        "severityNumber": record["severity_number"],
        "body": {"stringValue": record["body"]},
        "attributes": _otlp_attributes(record.get("attributes")),
    }
    if record.get("trace_id"):
        log["traceId"] = record["trace_id"]
    if record.get("span_id"):
        log["spanId"] = record["span_id"]
    return log


def _otlp_attributes(values: Any) -> list[dict[str, Any]]:
    if not isinstance(values, Mapping):
        return []
    result: list[dict[str, Any]] = []
    for key, value in values.items():
        if isinstance(value, bool):
            encoded: dict[str, Any] = {"boolValue": value}
        elif isinstance(value, int):
            encoded = {"intValue": str(value)}
        elif isinstance(value, float):
            encoded = {"doubleValue": value}
        elif isinstance(value, str):
            encoded = {"stringValue": value}
        else:
            continue
        result.append({"key": str(key), "value": encoded})
    return result


def _otlp_resource(resource: Optional[Mapping[str, Any]]) -> dict[str, Any]:
    return {"attributes": _otlp_attributes(resource or {})}


__all__ = [
    "OTLPHTTPExporter",
    "OTelBridge",
    "OTelError",
    "export_to_otel",
    "otlp_logs_payload",
    "otlp_metrics_payload",
    "otlp_traces_payload",
    "to_otel_log",
    "to_otel_metric",
    "to_otel_span",
]
