"""Build protocol-shaped event dicts from an exception or message."""
from __future__ import annotations

import os
import platform
import sys
from typing import Any, Dict, List, Optional

from . import grouping, stacktrace, utils
from ._version import SDK_NAME, VERSION


def runtime_context() -> Dict[str, Any]:
    return {
        "name": platform.python_implementation(),
        "version": platform.python_version(),
        "build": sys.version,
        "executable": sys.executable,
        "os": {
            "name": platform.system(),
            "version": platform.release(),
        },
    }


def _apply_mechanism(values: List[Dict[str, Any]], handled: bool) -> None:
    if not values:
        return
    # protocol: only the outermost (last) exception is the one that escaped
    for value in values[:-1]:
        value.setdefault("mechanism", {})["handled"] = True
        value["mechanism"]["type"] = "chained"
    values[-1].setdefault("mechanism", {})["handled"] = handled
    values[-1]["mechanism"]["type"] = "generic"


def build_exception_event(client, exc: BaseException, *, handled: bool = True,
                          level: str = "error", transaction: Optional[str] = None,
                          extra: Optional[Dict[str, Any]] = None,
                          tags: Optional[Dict[str, Any]] = None,
                          request: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    scope = client.scope_snapshot()
    scrub = client.scrub_value
    values = stacktrace.exception_values(
        exc, project_root=client.project_root, with_source=client.with_source,
        with_vars=client.with_vars, scrub=scrub,
    )
    _apply_mechanism(values, handled)
    frames = values[-1]["stacktrace"]["frames"] if values else []
    event = _base_event(client, level=level, transaction=transaction)
    event["exception"] = {"values": values}
    event["fingerprint"] = list(scope.fingerprint) if scope.fingerprint else grouping.compute_fingerprint(
        values[-1]["type"] if values else "Exception",
        values[-1]["value"] if values else "",
        frames,
    )
    _attach_scope(event, scope, extra, tags, request, scrub)
    return event


def build_message_event(client, message: str, *, level: str = "info",
                        transaction: Optional[str] = None,
                        extra: Optional[Dict[str, Any]] = None,
                        tags: Optional[Dict[str, Any]] = None,
                        request: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    scope = client.scope_snapshot()
    scrub = client.scrub_value
    event = _base_event(client, level=level, transaction=transaction)
    event["message"] = {"formatted": utils.trim_string(str(message), 8192)}
    event["fingerprint"] = list(scope.fingerprint) if scope.fingerprint else grouping.message_fingerprint(str(message))
    _attach_scope(event, scope, extra, tags, request, scrub)
    return event


def _base_event(client, *, level: str, transaction: Optional[str]) -> Dict[str, Any]:
    return {
        "event_id": utils.uuid_hex(),
        "timestamp": utils.utcnow_iso(),
        "platform": "python",
        "level": level,
        "environment": client.environment,
        "release": client.release,
        "server_name": client.server_name,
        "transaction": transaction,
        "sdk": {"name": SDK_NAME, "version": VERSION},
        "contexts": {"runtime": runtime_context()},
    }


def _attach_scope(event, scope, extra, tags, request, scrub) -> None:
    if scope.user:
        event["user"] = scrub(scope.user)
    merged_tags = dict(scope.tags)
    if tags:
        merged_tags.update(tags)
    if merged_tags:
        event["tags"] = scrub({str(k): str(v) for k, v in merged_tags.items()})
    merged_extra = dict(scope.extra)
    if extra:
        merged_extra.update(extra)
    if merged_extra:
        event["extra"] = scrub(merged_extra)
    if scope.contexts:
        event["contexts"].update({k: scrub(v) for k, v in scope.contexts.items()})
    if scope.breadcrumbs:
        event["breadcrumbs"] = {"values": [scrub(c) for c in scope.breadcrumbs]}
    req = request if request is not None else scope.request
    if req:
        event["request"] = scrub(req)
    if scope.transaction and not event.get("transaction"):
        event["transaction"] = scope.transaction
