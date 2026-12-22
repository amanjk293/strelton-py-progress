from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PYTHON = sys.executable
SECRET = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
APPS = [
    "plain",
    "flask_app",
    "fastapi_app",
    "django_app",
    "celery_app",
    "stress",
    "process_app",
    "mp_app",
]
SDKS = ["strelton", "sentry"]
CHECK_KEYS = (
    "captured",
    "type",
    "stack",
    "source",
    "context",
    "no_secret",
    "mechanism",
    "bounded",
    "bounded_time",
    "bounded_delivery",
)
GROUP_CASES = [
    ("plain", "plain_value_error"),
    ("plain", "plain_chain"),
    ("flask_app", "flask_value"),
]


def cases() -> list[tuple[str, str, dict]]:
    sys.path.insert(0, os.path.join(HERE, "apps"))
    found = []
    for app in APPS:
        try:
            module = importlib.import_module(app)
        except Exception as exc:
            print(f"skip {app}: {type(exc).__name__}: {exc}")
            continue
        for name, spec in module.FAILURES.items():
            found.append((app, name, spec))
    return found


def child_env(base: dict | None = None) -> dict:
    env = dict(os.environ if base is None else base)
    if env.get("STRELTON_SCORECARD_INSTALLED") == "1":
        env.pop("PYTHONPATH", None)
    else:
        env["PYTHONPATH"] = os.path.join(ROOT, "packages")
    return env


def run(sdk: str, app: str, failure: str) -> dict:
    env = child_env()
    started = time.time()
    proc = subprocess.run(
        [PYTHON, os.path.join(HERE, "runner.py"), sdk, app, failure],
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
    )
    for line in proc.stdout.splitlines():
        if line.startswith("__SCORECARD__"):
            payload = json.loads(line[len("__SCORECARD__") :])
            payload["elapsed"] = time.time() - started
            return payload
    return {
        "sdk": sdk,
        "app": app,
        "failure": failure,
        "events": [],
        "error": (proc.stderr or proc.stdout or "no output")[-600:],
        "overhead_us": None,
        "peak_bytes": None,
        "elapsed": time.time() - started,
    }


def signature(event: dict) -> str:
    values = (event.get("exception") or {}).get("values") or [{}]
    first = values[0]
    frames = (first.get("stacktrace") or {}).get("frames") or []
    app_frames = [f.get("function") for f in frames if f.get("in_app")]
    return "|".join([str(first.get("type")), *[str(name) for name in app_frames[-3:]]])


def error_events(payload: dict) -> list:
    return [
        event
        for event in payload["events"]
        if event.get("exception")
        or event.get("event_type") == "exception"
        or event.get("level") == "error"
    ]


def checks(payload: dict, spec: dict) -> dict:
    events = error_events(payload)
    result = {
        "captured": len(events) == 1,
        "type": False,
        "stack": False,
        "source": False,
        "context": None,
        "no_secret": None,
        "error": payload["error"],
    }
    if not events:
        return result
    event = events[0]
    values = (event.get("exception") or {}).get("values") or [{}]
    first = values[0]
    result["type"] = first.get("type") == spec["expect_type"]
    frames = (first.get("stacktrace") or {}).get("frames") or []
    result["stack"] = any(f.get("function") == spec["expect_function"] for f in frames)
    result["source"] = any(
        str(f.get("context_line") or "").strip() for f in frames if f.get("in_app")
    )
    if spec.get("expect_request"):
        request = event.get("request")
        result["context"] = isinstance(request, dict) and bool(
            request.get("path") or request.get("headers")
        )
    elif payload["app"] == "celery_app":
        blob = json.dumps(event)
        result["context"] = "task" in blob or "celery" in blob.lower()
    if spec.get("expect_mechanism"):
        mechanism = event.get("mechanism") or {}
        result["mechanism"] = mechanism.get("type") == spec["expect_mechanism"]
    rendered = json.dumps(event)
    if spec.get("expect_values"):
        result["values"] = len(values) >= spec["expect_values"]
    if spec.get("expect_group_children"):
        children = (values[0] or {}).get("exceptions") or []
        result["group"] = len(children) >= spec["expect_group_children"]
    if spec.get("expect_breadcrumbs"):
        crumbs = event.get("breadcrumbs") or []
        messages = [str(crumb.get("message") or "") for crumb in crumbs if isinstance(crumb, dict)]
        wanted = ["step one", "step two", "step three"]
        result["breadcrumbs"] = len(crumbs) >= spec["expect_breadcrumbs"] and all(
            any(step in message for message in messages) for step in wanted
        )
    if spec.get("expect_locals"):
        names = []
        for frame in frames:
            captured_locals = frame.get("locals")
            if isinstance(captured_locals, dict):
                names.extend(captured_locals)
        result["locals"] = all(name in names for name in spec["expect_locals"])
        result["locals_private"] = SECRET not in rendered
    if spec.get("max_event_bytes"):
        result["bounded"] = len(rendered.encode("utf-8")) <= spec["max_event_bytes"]
    if spec.get("max_capture_ms"):
        capture_ms = payload.get("capture_ms")
        result["bounded_time"] = (
            capture_ms is not None and capture_ms <= spec["max_capture_ms"]
        )
    if spec.get("max_deliver_ms"):
        deliver_ms = payload.get("deliver_ms")
        result["bounded_delivery"] = (
            deliver_ms is not None and deliver_ms <= spec["max_deliver_ms"]
        )
    leaked = "abcdefghijklmnopqrstuvwxyz0123456789"
    result["no_secret"] = SECRET not in rendered and leaked not in rendered
    return result


def group_stability() -> dict:
    out = {}
    for sdk in SDKS:
        for app, failure in GROUP_CASES:
            first = run(sdk, app, failure)
            second = run(sdk, app, failure)
            key = f"{sdk}:{failure}"
            if not first["events"] or not second["events"]:
                out[key] = False
                continue
            out[key] = signature(first["events"][0]) == signature(second["events"][0])
    return out


def main() -> int:
    all_cases = cases()
    rows = []
    for app, failure, spec in all_cases:
        for sdk in SDKS:
            payload = run(sdk, app, failure)
            result = checks(payload, spec)
            rows.append(
                {
                    "app": app,
                    "failure": failure,
                    "sdk": sdk,
                    **result,
                    "overhead_us": payload["overhead_us"],
                    "peak_bytes": payload["peak_bytes"],
                    "capture_ms": payload.get("capture_ms"),
                    "deliver_ms": payload.get("deliver_ms"),
                }
            )
            flags = "".join(
                "Y" if result.get(key) else ("n" if result.get(key) is False else "-")
                for key in (
                    "captured",
                    "type",
                    "stack",
                    "source",
                    "context",
                    "no_secret",
                    "mechanism",
                    "bounded",
                    "bounded_time",
                    "bounded_delivery",
                )
            )
            print(
                f"{app:14s} {failure:24s} {sdk:9s} {flags} "
                f"overhead={payload['overhead_us'] or 0:8.1f}us "
                f"peak={((payload['peak_bytes'] or 0) / 1024):7.1f}kB"
                + (f" err={result['error'][:60]}" if result["error"] else "")
            )
    stability = group_stability()
    totals = {}
    for sdk in SDKS:
        sdk_rows = [row for row in rows if row["sdk"] == sdk]
        counts = {}
        for key in CHECK_KEYS:
            values = [row.get(key) for row in sdk_rows if row.get(key) is not None]
            counts[key] = (sum(1 for value in values if value), len(values))
        overheads = [row["overhead_us"] for row in sdk_rows if row["overhead_us"]]
        peaks = [row["peak_bytes"] for row in sdk_rows if row["peak_bytes"]]
        stable = [value for key, value in stability.items() if key.startswith(sdk + ":")]
        bounded = [
            row.get("bounded_time")
            for row in sdk_rows
            if row.get("bounded_time") is not None
        ]
        delivered = [
            row.get("bounded_delivery")
            for row in sdk_rows
            if row.get("bounded_delivery") is not None
        ]
        totals[sdk] = {
            "checks": counts,
            "overhead_us": sum(overheads) / len(overheads) if overheads else 0,
            "peak_kb": (sum(peaks) / len(peaks) / 1024) if peaks else 0,
            "group_stable": (sum(1 for v in stable if v), len(stable)),
            "bounded_time": (sum(1 for v in bounded if v), len(bounded)),
            "bounded_delivery": (sum(1 for v in delivered if v), len(delivered)),
            "rows": sdk_rows,
        }
    lines = ["# SCORES", ""]
    lines.append(f"Generated: {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}")
    lines.append(f"Cases: {len(all_cases)} planted failures across {len(APPS)} apps")
    lines.append("")
    lines.append("| check | strelton | sentry-sdk |")
    lines.append("|---|---|---|")
    for key in CHECK_KEYS:
        left = totals["strelton"]["checks"][key]
        right = totals["sentry"]["checks"][key]
        if not left[1] and not right[1]:
            continue
        lines.append(f"| {key} | {left[0]}/{left[1]} | {right[0]}/{right[1]} |")
    stable_left = totals["strelton"]["group_stable"]
    stable_right = totals["sentry"]["group_stable"]
    lines.append(
        f"| group stable | {stable_left[0]}/{stable_left[1]}"
        f" | {stable_right[0]}/{stable_right[1]} |"
    )
    lines.append(
        f"| capture call (us, median) | {totals['strelton']['overhead_us']:.1f}"
        f" | {totals['sentry']['overhead_us']:.1f} |"
    )
    lines.append(
        f"| peak memory per capture (kB) | {totals['strelton']['peak_kb']:.1f}"
        f" | {totals['sentry']['peak_kb']:.1f} |"
    )
    bt_left = totals["strelton"]["bounded_time"]
    bt_right = totals["sentry"]["bounded_time"]
    bd_left = totals["strelton"]["bounded_delivery"]
    bd_right = totals["sentry"]["bounded_delivery"]
    lines.append(
        f"| capture bounded (<= max_capture_ms) | {bt_left[0]}/{bt_left[1]}"
        f" | {bt_right[0]}/{bt_right[1]} |"
    )
    lines.append(
        f"| delivery bounded (<= max_deliver_ms) | {bd_left[0]}/{bd_left[1]}"
        f" | {bd_right[0]}/{bd_right[1]} |"
    )
    lines.append("")
    lines.append("## Failing cases")
    for sdk in SDKS:
        broken = [
            row
            for row in totals[sdk]["rows"]
            if not all(row.get(key) is not False for key in CHECK_KEYS)
        ]
        lines.append(f"### {sdk}: {len(broken)}")
        for row in broken:
            flags = [
                key
                for key in CHECK_KEYS
                if row.get(key) is False
            ]
            lines.append(f"- {row['failure']}: {', '.join(flags)}")
    with open(os.path.join(ROOT, ".agent", "SCORES.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    print()
    for sdk in SDKS:
        print(
            f"{sdk}: captured={totals[sdk]['checks']['captured']} "
            f"type={totals[sdk]['checks']['type']} source={totals[sdk]['checks']['source']} "
            f"secret={totals[sdk]['checks']['no_secret']} "
            f"overhead={totals[sdk]['overhead_us']:.1f}us peak={totals[sdk]['peak_kb']:.1f}kB"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
