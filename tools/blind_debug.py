#!/usr/bin/env python3

from __future__ import annotations

import argparse
import builtins
import json
from collections.abc import Callable
from typing import Any

import strelton

_DSN = "https://bra_test_" + "b" * 24 + "@localhost/1"


def _raise_zero_division() -> None:
    numerator = 10
    divisor = 0
    numerator / divisor


def _raise_key_error() -> None:
    payload = {"user": {"name": "ada"}}
    payload["account"]["balance"]


def _raise_attribute_error() -> None:
    response = None
    _ = response.status_code


def _raise_value_error() -> None:
    setting = "not-a-number"
    int(setting)


def _raise_file_error() -> None:
    path = "/tmp/strelton-does-not-exist/config.yml"
    with open(path, encoding="utf-8"):
        pass


def _raise_type_error() -> None:
    def total(items: list[int]) -> int:
        return sum(items, 0)

    total("not-a-list")


def _raise_chained() -> None:
    try:
        _raise_key_error()
    except Exception as cause:
        raise RuntimeError("account lookup failed") from cause


def _raise_group() -> None:
    errors = [ValueError("first"), TypeError("second")]
    group = getattr(builtins, "ExceptionGroup", None)
    if group is None:
        raise RuntimeError("batch failed: first; second")
    raise group("batch failed", errors)


def _raise_with_breadcrumbs() -> None:
    strelton.add_breadcrumb(message="GET /accounts/42", category="http")
    strelton.add_breadcrumb(message="SELECT accounts", category="db")
    raise RuntimeError("account page failed")


def _raise_with_extra() -> None:
    raise RuntimeError("checkout failed")


def _raise_with_request() -> None:
    raise RuntimeError("request failed")


def _raise_with_release() -> None:
    raise RuntimeError("release failed")


def _run_one(raiser: Callable[[], None], *, profile: str) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=_DSN,
        dry_run=True,
        handler=events.append,
        profile=profile,
        release="1.6.2.post1",
        environment="blind-debug",
        max_breadcrumbs=100,
        strict=True,
    )
    try:
        try:
            raiser()
        except BaseException as exc:
            extra: dict[str, Any] = {}
            if raiser is _raise_with_extra:
                extra["order_id"] = "ord_123"
            if raiser is _raise_with_request:
                extra["request"] = {
                    "method": "POST",
                    "url": "https://shop.example/checkout?token=secret",
                    "headers": {"Authorization": "Bearer secret"},
                }
            strelton.capture_exception(exc, **extra)
        strelton.flush(1.0)
    finally:
        strelton.close(0.2)
    return events[0] if events else {}


def _values(event: dict[str, Any]) -> list[dict[str, Any]]:
    exception = event.get("exception")
    if not isinstance(exception, dict):
        return []
    values = exception.get("values")
    return [item for item in values if isinstance(item, dict)] if isinstance(values, list) else []


def _frames(event: dict[str, Any]) -> list[dict[str, Any]]:
    values = _values(event)
    if not values:
        return []
    stacktrace = values[0].get("stacktrace")
    if not isinstance(stacktrace, dict):
        return []
    frames = stacktrace.get("frames")
    return [item for item in frames if isinstance(item, dict)] if isinstance(frames, list) else []


def _has_source(event: dict[str, Any]) -> bool:
    return any(frame.get("context_line") for frame in _frames(event))


def _has_locals(event: dict[str, Any]) -> bool:
    return any(
        isinstance(frame.get("locals"), dict) and frame["locals"]
        for frame in _frames(event)
    )


def _has_breadcrumb(event: dict[str, Any]) -> bool:
    breadcrumbs = event.get("breadcrumbs")
    return isinstance(breadcrumbs, list) and bool(breadcrumbs)


def _root_type(event: dict[str, Any]) -> str:
    root = event.get("root_cause")
    return str(root.get("type", "")) if isinstance(root, dict) else ""


def _group_children(event: dict[str, Any]) -> list[Any]:
    values = _values(event)
    if not values:
        return []
    children = values[0].get("exceptions")
    return children if isinstance(children, list) else []


def _scenarios() -> list[tuple[str, Callable[[], None], Callable[[dict[str, Any]], bool]]]:
    return [
        ("zero_division", _raise_zero_division, lambda event: _has_locals(event)),
        ("key_error", _raise_key_error, lambda event: _has_locals(event)),
        ("attribute_error", _raise_attribute_error, lambda event: _has_locals(event)),
        ("value_error", _raise_value_error, lambda event: _has_source(event)),
        ("file_error", _raise_file_error, lambda event: _has_locals(event)),
        ("type_error", _raise_type_error, lambda event: _has_source(event)),
        ("chained", _raise_chained, lambda event: _root_type(event) == "KeyError"),
        (
            "exception_group",
            _raise_group,
            lambda event: len(_group_children(event)) == 2,
        ),
        ("breadcrumbs", _raise_with_breadcrumbs, _has_breadcrumb),
        (
            "custom_extra",
            _raise_with_extra,
            lambda event: event.get("order_id") == "ord_123",
        ),
        (
            "request_context",
            _raise_with_request,
            lambda event: isinstance(event.get("request"), dict)
            and event["request"].get("method") == "POST",
        ),
        (
            "release_context",
            _raise_with_release,
            lambda event: event.get("release") == "1.6.2.post1"
            and event.get("environment") == "blind-debug"
            and isinstance(event.get("contexts"), dict),
        ),
    ]


def run(profile: str) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for name, raiser, check in _scenarios():
        event = _run_one(raiser, profile=profile)
        rows.append(
            {
                "scenario": name,
                "passed": bool(event and check(event)),
                "type": (_values(event) or [{}])[0].get("type", ""),
                "has_source": _has_source(event),
                "has_locals": _has_locals(event),
                "has_breadcrumbs": _has_breadcrumb(event),
                "root_cause": _root_type(event),
            }
        )
    passed = sum(1 for row in rows if row["passed"])
    return {
        "profile": profile,
        "passed": passed,
        "total": len(rows),
        "score": round(passed / len(rows), 3),
        "scenarios": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=("strict", "recommended", "minimal"), default="strict")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = run(args.profile)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"{result['passed']}/{result['total']} diagnostic scenarios passed "
            f"({result['profile']})"
        )
        for row in result["scenarios"]:
            mark = "ok" if row["passed"] else "miss"
            print(f"  {mark:4} {row['scenario']}: {row['type']}")
    return 0 if result["passed"] == result["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
