from __future__ import annotations

import base64
import json
from typing import Any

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
        "type": primary.get("type"),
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
        "request": {
            "url": request.get("url"),
            "method": request.get("method"),
            "headers": request.get("headers"),
            "query_string": request.get("query_string"),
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
        trace = body.get("trace") if isinstance(body, dict) else None
        exc_type = None
        message = None
        frames: list[dict[str, Any]] = []
        if isinstance(trace, dict):
            exc = trace.get("exception") or {}
            exc_type = exc.get("class")
            message = exc.get("message")
            frames = trace.get("frames") or []
        events.append(
            {
                "event_id": data.get("uuid"),
                "type": exc_type,
                "message": message,
                "chain": [],
                "chain_depth": 0,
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
            primary = exceptions[-1] if exceptions else {}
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
                    "request": event.get("request"),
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
                "request": request if isinstance(request, dict) else None,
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


DECODERS = {
    "strelton": decode_sentry_like,
    "sentry": decode_sentry_like,
    "rollbar": decode_rollbar,
    "bugsnag": decode_bugsnag,
    "honeybadger": decode_honeybadger,
    "elastic": decode_elastic,
}


def decode(records: list[dict[str, Any]], sdk: str) -> list[dict[str, Any]]:
    decoder = DECODERS.get(sdk)
    if decoder is None:
        return []
    return decoder(records)
