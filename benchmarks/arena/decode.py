from __future__ import annotations

import base64
import json
import re
from typing import Any
from urllib.parse import urlsplit

MAX_FRAMES = 200


def _loads(data: bytes | str) -> Any:
    text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
    text = text.strip()
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def envelope_items(body: bytes) -> list[dict[str, Any]]:
    lines = [line for line in body.decode("utf-8", "replace").splitlines() if line.strip()]
    items: list[dict[str, Any]] = []
    if not lines:
        return items
    header = _loads(lines[0]) or {}
    index = 1
    while index < len(lines):
        item_header = _loads(lines[index]) or {}
        index += 1
        payload: Any = None
        if item_header.get("type") == "attachment":
            if index < len(lines):
                payload = lines[index]
                index += 1
        elif index < len(lines):
            payload = _loads(lines[index])
            index += 1
        items.append({"envelope": header, "header": item_header, "payload": payload})
    return items


def _frames_from_stacktrace(stacktrace: Any) -> list[dict[str, Any]]:
    if not isinstance(stacktrace, dict):
        return []
    frames = stacktrace.get("frames")
    if not isinstance(frames, list):
        return []
    return frames[:MAX_FRAMES]


def _exception_chain(event: dict[str, Any]) -> list[dict[str, Any]]:
    exception = event.get("exception")
    if not isinstance(exception, dict):
        return []
    values = exception.get("values")
    if not isinstance(values, list):
        return []
    chain: list[dict[str, Any]] = []
    for value in values:
        if not isinstance(value, dict):
            continue
        mech = value.get("mechanism")
        if not isinstance(mech, dict):
            mech = {}
        chain.append(
            {
                "type": value.get("type"),
                "value": value.get("value"),
                "module": value.get("module"),
                "handled": mech.get("handled"),
                "mechanism": mech.get("type"),
                "frames": _frames_from_stacktrace(value.get("stacktrace")),
            }
        )
    return chain


def normalize_sentry(event: dict[str, Any]) -> dict[str, Any]:
    chain = _exception_chain(event)
    primary = next((value for value in reversed(chain) if value.get("frames")), {}) or (
        chain[-1] if chain else {}
    )
    request = event.get("request")
    user = event.get("user")
    breadcrumbs = event.get("breadcrumbs")
    crumb_values: list[Any] = []
    if isinstance(breadcrumbs, dict) and isinstance(breadcrumbs.get("values"), list):
        crumb_values = breadcrumbs["values"]
    elif isinstance(breadcrumbs, list):
        crumb_values = breadcrumbs
    contexts = event.get("contexts") or {}
    trace = contexts.get("trace") if isinstance(contexts, dict) else None
    return {
        "event_id": event.get("event_id"),
        "event_type": event.get("event_type") or ("exception" if chain else event.get("type")),
        "type": primary.get("type") or event.get("type"),
        "message": (
            primary.get("value")
            or event.get("message")
            or (event.get("logentry") or {}).get("message")
        ),
        "chain": chain,
        "chain_depth": len(chain),
        "frames": primary.get("frames") or _frames_from_stacktrace(event.get("stacktrace")),
        "platform": event.get("platform"),
        "level": event.get("level"),
        "handled": primary.get("handled"),
        "mechanism": primary.get("mechanism"),
        "user": user if isinstance(user, dict) else None,
        "transaction": event.get("transaction"),
        "request": {
            "url": request.get("url"),
            "method": request.get("method"),
            "headers": request.get("headers"),
            "query_string": request.get("query_string"),
            "route": request.get("route"),
            "path": request.get("path"),
            "status": request.get("status"),
        }
        if isinstance(request, dict)
        else None,
        "breadcrumbs": crumb_values[:100],
        "breadcrumb_count": len(crumb_values),
        "release": event.get("release"),
        "environment": event.get("environment"),
        "fingerprint": event.get("fingerprint"),
        "trace_id": trace.get("trace_id") if isinstance(trace, dict) else None,
        "server_name": event.get("server_name"),
        "sdk": event.get("sdk"),
        "tags": event.get("tags"),
        "extra": event.get("extra"),
        "contexts": contexts,
    }


def decode_sentry_like(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for record in records:
        body = base64.b64decode(record["body_b64"])
        for item in envelope_items(body):
            if item["header"].get("type") != "event":
                continue
            payload = item["payload"]
            if not isinstance(payload, dict):
                continue
            normalized = normalize_sentry(payload)
            normalized["wire_bytes"] = record["wire_bytes"]
            normalized["path"] = record["path"]
            events.append(normalized)
    return events


def decode_rollbar(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for record in records:
        payload = _loads(base64.b64decode(record["body_b64"]))
        if not isinstance(payload, dict):
            continue
        data = payload.get("data")
        if not isinstance(data, dict):
            continue
        body = data.get("body") or {}
        traces: list[dict[str, Any]] = []
        if isinstance(body, dict):
            if isinstance(body.get("trace_chain"), list):
                traces = [item for item in body["trace_chain"] if isinstance(item, dict)]
            elif isinstance(body.get("trace"), dict):
                traces = [body["trace"]]
        primary_trace = traces[0] if traces else {}
        exc = primary_trace.get("exception") or {}
        exc_type = exc.get("class")
        message = exc.get("message")
        frames = primary_trace.get("frames") or []
        chain = [
            {
                "type": (item.get("exception") or {}).get("class"),
                "value": (item.get("exception") or {}).get("message"),
                "frames": item.get("frames") or [],
            }
            for item in traces
        ]
        events.append(
            {
                "event_id": data.get("uuid"),
                "type": exc_type,
                "message": message,
                "chain": chain,
                "chain_depth": len(chain),
                "frames": frames[:MAX_FRAMES],
                "platform": data.get("platform"),
                "level": data.get("level"),
                "handled": None,
                "user": data.get("person"),
                "request": _rollbar_request(data),
                "breadcrumbs": data.get("breadcrumbs") or [],
                "breadcrumb_count": len(data.get("breadcrumbs") or []),
                "release": data.get("code_version"),
                "environment": data.get("environment"),
                "fingerprint": data.get("fingerprint"),
                "trace_id": data.get("trace_id") or data.get("trace_chain_id"),
                "wire_bytes": record["wire_bytes"],
                "path": record["path"],
                "sdk": {"name": "rollbar", "version": None},
            }
        )
    return events


def _rollbar_request(data: dict[str, Any]) -> dict[str, Any] | None:
    request = data.get("request")
    if not isinstance(request, dict):
        return None
    return {
        "url": request.get("url"),
        "method": request.get("method"),
        "headers": request.get("headers"),
        "query_string": request.get("query_string"),
    }


def _bugsnag_request(event: dict[str, Any]) -> dict[str, Any] | None:
    request = (event.get("metaData") or {}).get("request")
    if not isinstance(request, dict):
        return None
    context = str(event.get("context") or "")
    method = context.split(" ", 1)[0] if " " in context else None
    mapped = {
        "url": request.get("url"),
        "method": method,
        "headers": request.get("headers") or None,
        "query_string": request.get("params") or None,
    }
    return mapped if any(mapped.values()) else None


def _honeybadger_request(payload: dict[str, Any]) -> dict[str, Any] | None:
    request = payload.get("request")
    if not isinstance(request, dict):
        return None
    cgi = request.get("cgi_data") or {}
    headers = {
        key: value
        for key, value in cgi.items()
        if str(key).upper().startswith("HTTP_") and str(key).upper() != "HTTP_COOKIE"
    }
    params = request.get("params") or {}
    query = (
        "&".join(
            f"{key}={','.join(map(str, value)) if isinstance(value, list) else value}"
            for key, value in params.items()
        )
        or None
    )
    mapped = {
        "url": request.get("url"),
        "method": cgi.get("REQUEST_METHOD"),
        "headers": headers or None,
        "query_string": query,
    }
    return mapped if any(mapped.values()) else None


def decode_bugsnag(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for record in records:
        payload = _loads(base64.b64decode(record["body_b64"]))
        if not isinstance(payload, dict):
            continue
        for event in payload.get("events") or []:
            if not isinstance(event, dict):
                continue
            exceptions = event.get("exceptions") or []
            primary = exceptions[0] if exceptions else {}
            chain = [
                {
                    "type": item.get("errorClass"),
                    "value": item.get("message"),
                    "frames": item.get("stacktrace") or [],
                }
                for item in exceptions
                if isinstance(item, dict)
            ]
            events.append(
                {
                    "event_id": event.get("id"),
                    "type": primary.get("errorClass"),
                    "message": primary.get("message"),
                    "chain": chain,
                    "chain_depth": len(chain),
                    "frames": (primary.get("stacktrace") or [])[:MAX_FRAMES],
                    "platform": None,
                    "level": event.get("severity"),
                    "handled": (event.get("unhandled") is False),
                    "user": event.get("user"),
                    "request": _bugsnag_request(event),
                    "breadcrumbs": event.get("breadcrumbs") or [],
                    "breadcrumb_count": len(event.get("breadcrumbs") or []),
                    "release": event.get("app", {}).get("releaseStage"),
                    "environment": event.get("app", {}).get("releaseStage"),
                    "fingerprint": None,
                    "trace_id": (event.get("metaData") or {}).get("traceId"),
                    "wire_bytes": record["wire_bytes"],
                    "path": record["path"],
                    "sdk": {"name": "bugsnag", "version": None},
                }
            )
    return events


def decode_honeybadger(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for record in records:
        payload = _loads(base64.b64decode(record["body_b64"]))
        if not isinstance(payload, dict):
            continue
        error = payload.get("error") or {}
        request = payload.get("request") or {}
        events.append(
            {
                "event_id": None,
                "type": error.get("class"),
                "message": error.get("message"),
                "chain": [
                    {
                        "type": error.get("class"),
                        "value": error.get("message"),
                        "frames": error.get("backtrace") or [],
                    }
                ],
                "chain_depth": 1,
                "frames": (error.get("backtrace") or [])[:MAX_FRAMES],
                "platform": None,
                "level": "error",
                "handled": True,
                "user": None,
                "request": _honeybadger_request(payload),
                "breadcrumbs": payload.get("breadcrumbs") or [],
                "breadcrumb_count": len(payload.get("breadcrumbs") or []),
                "release": request.get("revision"),
                "environment": payload.get("environment"),
                "fingerprint": None,
                "trace_id": None,
                "wire_bytes": record["wire_bytes"],
                "path": record["path"],
                "sdk": {"name": "honeybadger", "version": None},
            }
        )
    return events


def decode_elastic(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for record in records:
        body = base64.b64decode(record["body_b64"]).decode("utf-8", "replace")
        for line in body.splitlines():
            item = _loads(line)
            if not isinstance(item, dict) or item.get("error") is None:
                continue
            error = item["error"]
            exception = error.get("exception") or {}
            stacktrace = exception.get("stacktrace") or []
            events.append(
                {
                    "event_id": error.get("id"),
                    "type": exception.get("type"),
                    "message": exception.get("message"),
                    "chain": [
                        {
                            "type": exception.get("type"),
                            "value": exception.get("message"),
                            "frames": stacktrace,
                        }
                    ],
                    "chain_depth": _elastic_chain_depth(exception),
                    "frames": stacktrace[:MAX_FRAMES],
                    "platform": "python",
                    "level": None,
                    "handled": exception.get("handled") is not False,
                    "user": None,
                    "request": None,
                    "breadcrumbs": item.get("breadcrumbs") or [],
                    "breadcrumb_count": len(item.get("breadcrumbs") or []),
                    "release": None,
                    "environment": None,
                    "fingerprint": error.get("grouping_key"),
                    "trace_id": (item.get("trace") or {}).get("id"),
                    "wire_bytes": record["wire_bytes"],
                    "path": record["path"],
                    "sdk": {"name": "elastic-apm", "version": None},
                    "transaction": item.get("transaction"),
                }
            )
    return events


def _elastic_chain_depth(exception: dict[str, Any]) -> int:
    cause = exception.get("cause")
    if isinstance(cause, list):
        return 1 + len(cause)
    return 1


def msgpack_loads(data: bytes) -> Any:
    value, _ = _unpack(data, 0)
    return value


def _unpack(buf: bytes, pos: int) -> tuple[Any, int]:
    code = buf[pos]
    pos += 1
    if code <= 0x7F:
        return code, pos
    if code >= 0xE0:
        return code - 0x100, pos
    if 0x80 <= code <= 0x8F:
        return _unpack_map(buf, pos, code & 0x0F)
    if 0x90 <= code <= 0x9F:
        return _unpack_array(buf, pos, code & 0x0F)
    if 0xA0 <= code <= 0xBF:
        length = code & 0x1F
        return _unpack_str(buf, pos, length)
    if code == 0xC0:
        return None, pos
    if code == 0xC2:
        return False, pos
    if code == 0xC3:
        return True, pos
    if code in (0xC4, 0xC5, 0xC6):
        width = {0xC4: 1, 0xC5: 2, 0xC6: 4}[code]
        length, pos = _unpack_int(buf, pos, width)
        return buf[pos : pos + length], pos + length
    if code in (0xCA, 0xCB):
        import struct

        if code == 0xCA:
            return struct.unpack(">f", buf[pos : pos + 4])[0], pos + 4
        return struct.unpack(">d", buf[pos : pos + 8])[0], pos + 8
    if 0xCC <= code <= 0xCF:
        width = 1 << (code - 0xCC)
        return _unpack_int(buf, pos, width)
    if 0xD0 <= code <= 0xD3:
        width = 1 << (code - 0xD0)
        value, pos = _unpack_int(buf, pos, width)
        if value >= 1 << (width * 8 - 1):
            value -= 1 << (width * 8)
        return value, pos
    if 0xD9 <= code <= 0xDB:
        width = 1 << (code - 0xD9)
        length, pos = _unpack_int(buf, pos, width)
        return _unpack_str(buf, pos, length)
    if code in (0xDC, 0xDD):
        width = 2 if code == 0xDC else 4
        length, pos = _unpack_int(buf, pos, width)
        return _unpack_array(buf, pos, length)
    if code in (0xDE, 0xDF):
        width = 2 if code == 0xDE else 4
        length, pos = _unpack_int(buf, pos, width)
        return _unpack_map(buf, pos, length)
    raise ValueError(f"unsupported msgpack code 0x{code:02x}")


def _unpack_int(buf: bytes, pos: int, width: int) -> tuple[int, int]:
    return int.from_bytes(buf[pos : pos + width], "big"), pos + width


def _unpack_str(buf: bytes, pos: int, length: int) -> tuple[str, int]:
    return buf[pos : pos + length].decode("utf-8", "replace"), pos + length


def _unpack_array(buf: bytes, pos: int, length: int) -> tuple[list[Any], int]:
    items: list[Any] = []
    for _ in range(length):
        value, pos = _unpack(buf, pos)
        items.append(value)
    return items, pos


def _unpack_map(buf: bytes, pos: int, length: int) -> tuple[dict[str, Any], int]:
    mapping: dict[str, Any] = {}
    for _ in range(length):
        key, pos = _unpack(buf, pos)
        value, pos = _unpack(buf, pos)
        if isinstance(key, bytes):
            key = key.decode("utf-8", "replace")
        mapping[str(key)] = value
    return mapping, pos


_TRACEBACK_FRAME = re.compile(r'^  File "(?P<file>[^"]+)", line (?P<line>\d+), in (?P<func>.+)$')


def _ddtrace_frames(stack: str) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    lines = str(stack or "").splitlines()
    for index, line in enumerate(lines):
        match = _TRACEBACK_FRAME.match(line)
        if not match:
            continue
        context = lines[index + 1].strip() if index + 1 < len(lines) else ""
        if context.startswith("~") or context.startswith("^"):
            context = ""
        frames.append(
            {
                "filename": match.group("file"),
                "lineno": int(match.group("line")),
                "function": match.group("func"),
                "context_line": context,
            }
        )
    return frames


def _ddtrace_request(meta: dict[str, Any], resource: Any) -> dict[str, Any] | None:
    url = meta.get("http.url")
    query = urlsplit(str(url)).query if url else None
    headers = {
        key[len("http.request.headers.") :]: value
        for key, value in meta.items()
        if key.startswith("http.request.headers.")
    }
    method = meta.get("http.method")
    if not method and isinstance(resource, str) and " " in resource:
        method = resource.split(" ", 1)[0]
    mapped = {
        "url": url,
        "method": method,
        "headers": headers or None,
        "query_string": query or None,
        "route": meta.get("http.route") or meta.get("flask.url_rule"),
    }
    return mapped if any(mapped.values()) else None


def decode_ddtrace(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for record in records:
        raw = base64.b64decode(record["body_b64"])
        if not raw:
            continue
        payload = msgpack_loads(raw)
        tokens: list[str] = []
        traces: Any = payload
        if (
            isinstance(payload, list)
            and len(payload) == 2
            and isinstance(payload[0], list)
            and payload[0]
            and isinstance(payload[0][0], str)
        ):
            tokens = payload[0]
            traces = payload[1]
        for trace in traces or []:
            for span in trace or []:
                fields = _ddtrace_span(span, tokens)
                if not fields or not fields.get("error"):
                    continue
                meta = fields["meta"]
                error_type = str(meta.get("error.type") or "").rpartition(".")[2]
                message = meta.get("error.message") or meta.get("error.msg")
                frames = _ddtrace_frames(meta.get("error.stack") or "")[:MAX_FRAMES]
                events.append(
                    {
                        "event_id": fields.get("span_id"),
                        "type": error_type or None,
                        "message": message,
                        "chain": [
                            {"type": error_type or None, "value": message, "frames": frames}
                        ],
                        "chain_depth": 1,
                        "frames": frames,
                        "platform": fields.get("type"),
                        "level": "error",
                        "handled": None,
                        "user": None,
                        "request": _ddtrace_request(
                            meta, fields.get("resource")
                        ),
                        "breadcrumbs": [],
                        "breadcrumb_count": 0,
                        "release": meta.get("version") or meta.get("service.version"),
                        "environment": meta.get("env"),
                        "fingerprint": None,
                        "trace_id": fields.get("trace_id"),
                        "wire_bytes": record["wire_bytes"],
                        "path": record["path"],
                        "sdk": {"name": "ddtrace", "version": None},
                        "tags": meta,
                    }
                )
    return events


def _ddtrace_span(span: Any, tokens: list[str]) -> dict[str, Any] | None:
    if isinstance(span, dict):
        return {
            "error": span.get("error"),
            "meta": span.get("meta") or {},
            "type": span.get("type"),
            "trace_id": span.get("trace_id"),
            "span_id": span.get("span_id"),
            "resource": span.get("resource"),
        }
    if not isinstance(span, list) or len(span) < 12:
        return None

    def token(index: Any) -> Any:
        if isinstance(index, int) and 0 <= index < len(tokens):
            return tokens[index]
        return index

    meta = span[9] if isinstance(span[9], dict) else {}
    return {
        "error": span[8],
        "meta": {str(token(int(key))): token(value) for key, value in meta.items()},
        "type": token(span[11]),
        "trace_id": span[3],
        "span_id": span[4],
        "resource": token(span[2]),
    }


_OTEL_SCRIPT = r"""
import base64, json, sys
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

def attrs(items):
    out = {}
    for item in items:
        value = item.value
        key = item.key
        if value.HasField("string_value"):
            out[key] = value.string_value
        elif value.HasField("bool_value"):
            out[key] = value.bool_value
        elif value.HasField("int_value"):
            out[key] = value.int_value
        elif value.HasField("double_value"):
            out[key] = value.double_value
    return out

spans = []
for body in json.load(sys.stdin):
    request = ExportTraceServiceRequest()
    request.ParseFromString(base64.b64decode(body))
    for resource_spans in request.resource_spans:
        resource = attrs(resource_spans.resource.attributes)
        for scope_spans in resource_spans.scope_spans:
            for span in scope_spans.spans:
                exceptions = []
                for event in span.events:
                    if event.name != "exception":
                        continue
                    payload = attrs(event.attributes)
                    exceptions.append(
                        {
                            "type": payload.get("exception.type"),
                            "message": payload.get("exception.message"),
                            "stacktrace": payload.get("exception.stacktrace"),
                        }
                    )
                if not exceptions and span.status.code != 2:
                    continue
                spans.append(
                    {
                        "name": span.name,
                        "status": span.status.message,
                        "trace_id": span.trace_id.hex(),
                        "span_id": span.span_id.hex(),
                        "resource": resource,
                        "span_attributes": attrs(span.attributes),
                        "exceptions": exceptions,
                    }
                )
json.dump(spans, sys.stdout)
"""


def _otel_request(span: dict[str, Any]) -> dict[str, Any] | None:
    attributes = span.get("span_attributes") or {}
    target = attributes.get("http.target") or attributes.get("url.path")
    scheme = attributes.get("http.scheme") or attributes.get("url.scheme")
    host = (
        attributes.get("http.host")
        or attributes.get("net.host.name")
        or attributes.get("server.address")
    )
    url = attributes.get("http.url") or attributes.get("url.full")
    path = target if isinstance(target, str) else None
    query = None
    if isinstance(path, str) and "?" in path:
        path, _, query = path.partition("?")
        query = query or None
    if url is None and isinstance(target, str):
        url = f"{scheme}://{host}{target}" if scheme and host else target
    if path is None and isinstance(url, str):
        split = urlsplit(url)
        path = split.path
        query = query or split.query or None
    method = attributes.get("http.method") or attributes.get("http.request.method")
    route = attributes.get("http.route")
    status = attributes.get("http.status_code") or attributes.get("http.response.status_code")
    headers = {
        key[len("http.request.header.") :]: value
        for key, value in attributes.items()
        if key.startswith("http.request.header.")
    }
    if not any((url, method, route, status, headers, path)):
        return None
    return {
        "url": url,
        "method": method,
        "headers": headers or None,
        "query_string": query,
        "route": route,
        "path": path,
        "status": status,
    }


def decode_otel(records: list[dict[str, Any]], python: Any = None) -> list[dict[str, Any]]:
    if python is None:
        return []
    bodies = [record["body_b64"] for record in records if record["body_b64"]]
    if not bodies:
        return []
    import subprocess

    proc = subprocess.run(
        [str(python), "-c", _OTEL_SCRIPT],
        input=json.dumps(bodies),
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"otel decode failed: {proc.stderr.strip()[-400:]}")
    spans = json.loads(proc.stdout or "[]")
    wire_bytes = sum(record["wire_bytes"] for record in records)
    events: list[dict[str, Any]] = []
    for span in spans:
        exceptions = span.get("exceptions") or [
            {"type": None, "message": span.get("status"), "stacktrace": ""}
        ]
        resource = span.get("resource") or {}
        frames = _ddtrace_frames(exceptions[0].get("stacktrace") or "")[:MAX_FRAMES]
        events.append(
            {
                "event_id": span.get("span_id"),
                "type": exceptions[0].get("type"),
                "message": exceptions[0].get("message") or span.get("status"),
                "chain": [
                    {"type": item.get("type"), "value": item.get("message"), "frames": frames}
                    for item in exceptions
                ],
                "chain_depth": len(exceptions),
                "frames": frames,
                "platform": "python",
                "level": "error",
                "handled": None,
                "user": None,
                "request": _otel_request(span),
                "breadcrumbs": [],
                "breadcrumb_count": 0,
                "release": resource.get("service.version"),
                "environment": resource.get("deployment.environment"),
                "fingerprint": None,
                "trace_id": span.get("trace_id"),
                "wire_bytes": wire_bytes,
                "path": "/v1/traces",
                "sdk": {"name": "otel", "version": None},
                "tags": span.get("span_attributes") or {},
            }
        )
    return events


DECODERS = {
    "strelton": decode_sentry_like,
    "sentry": decode_sentry_like,
    "rollbar": decode_rollbar,
    "bugsnag": decode_bugsnag,
    "honeybadger": decode_honeybadger,
    "elastic": decode_elastic,
    "ddtrace": decode_ddtrace,
    "otel": decode_otel,
}


def decode(
    records: list[dict[str, Any]], sdk: str, python: Any = None
) -> list[dict[str, Any]]:
    decoder = DECODERS.get(sdk)
    if decoder is None:
        return []
    if sdk == "otel":
        return decoder(records, python)
    return decoder(records)
