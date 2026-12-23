"""Extract a compact, deduplicated request dict from each framework."""
from __future__ import annotations

from typing import Any, Dict, Optional

from ..utils import trim_string

_DROP_HEADERS = {"content-length", "content-type", "host", "connection"}


def _headers(pairs) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for raw_key, value in pairs:
        key = str(raw_key)
        low = key.lower()
        if low in _DROP_HEADERS:
            continue
        if low not in {k.lower() for k in out}:
            out[key] = trim_string(str(value), 512)
    return out


def from_flask() -> Optional[Dict[str, Any]]:
    try:
        from flask import request
    except Exception:
        return None
    if not request:
        return None
    data: Dict[str, Any] = {
        "method": request.method,
        "url": request.url,
        "query_string": request.query_string.decode("utf-8", "replace"),
        "headers": _headers(request.headers.items()),
    }
    if request.args:
        data["query_params"] = dict(request.args)
    try:
        if request.is_json:
            data["data"] = request.get_json(silent=True)
    except Exception:
        pass
    return data


def from_starlette(request) -> Dict[str, Any]:
    headers = _headers(request.headers.items()) if request is not None else {}
    data: Dict[str, Any] = {
        "method": getattr(request, "method", None),
        "url": str(getattr(request, "url", "")),
        "query_string": getattr(getattr(request, "url", None), "query", "") or "",
        "headers": headers,
    }
    try:
        if request.query_params:
            data["query_params"] = dict(request.query_params)
    except Exception:
        pass
    return data


def from_django(request) -> Dict[str, Any]:
    headers = {}
    try:
        headers = _headers(request.headers.items())
    except Exception:
        for key, value in getattr(request, "META", {}).items():
            if key.startswith("HTTP_"):
                headers[key[5:].replace("_", "-").title()] = trim_string(str(value), 512)
    data: Dict[str, Any] = {
        "method": request.method,
        "url": request.build_absolute_uri(),
        "query_string": getattr(request, "META", {}).get("QUERY_STRING", ""),
        "headers": headers,
        "path": getattr(request, "path", ""),
    }
    try:
        if request.GET:
            data["query_params"] = dict(request.GET)
    except Exception:
        pass
    return data
