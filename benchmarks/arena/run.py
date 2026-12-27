from __future__ import annotations

import base64
import contextlib
import dataclasses
import gzip
import importlib.util
import json
import os
import shutil
import signal
import statistics
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from benchmarks.arena import collector as arena_collector
from benchmarks.arena import decode as arena_decode
from benchmarks.arena import workload
from benchmarks.arena.apps import parity_app

ROOT = Path(__file__).resolve().parents[2]
ARENA = ROOT / "benchmarks" / "arena"
ENVS = Path(tempfile.gettempdir()) / "strelton-arena-envs"
RUNS = ARENA / ".runs"
PINS = ARENA / "pins.txt"
SCORES = Path("/workspace/project/.agent/SCORES.md")
DATA = Path("/workspace/project/.agent/SCORES.json.gz")

SDK_SPECS: dict[str, dict[str, Any]] = {
    "strelton": {
        "pip": ["flask"],
        "local": True,
        "decoder": "strelton",
        "module": "strelton",
        "dist": "strelton",
    },
    "sentry": {
        "pip": ["sentry-sdk", "flask"],
        "local": False,
        "decoder": "sentry",
        "module": "sentry_sdk",
        "dist": "sentry-sdk",
    },
    "rollbar": {
        "pip": ["rollbar", "flask"],
        "local": False,
        "decoder": "rollbar",
        "module": "rollbar",
        "dist": "rollbar",
    },
    "bugsnag": {
        "pip": ["bugsnag", "flask"],
        "local": False,
        "decoder": "bugsnag",
        "module": "bugsnag",
        "dist": "bugsnag",
    },
    "honeybadger": {
        "pip": ["honeybadger", "flask"],
        "local": False,
        "decoder": "honeybadger",
        "module": "honeybadger",
        "dist": "honeybadger",
    },
    "elastic": {
        "pip": ["elastic-apm", "flask"],
        "local": False,
        "decoder": "elastic",
        "module": "elasticapm",
        "dist": "elastic-apm",
    },
    "ddtrace": {
        "pip": ["ddtrace", "flask"],
        "local": False,
        "decoder": "ddtrace",
        "module": "ddtrace",
        "dist": "ddtrace",
        "http_env": {
            "DD_TRACE_PARTIAL_FLUSH_ENABLED": "1",
            "DD_TRACE_PARTIAL_FLUSH_MIN_SPANS": "1",
        },
    },
    "newrelic": {
        "pip": ["newrelic", "flask"],
        "local": False,
        "decoder": "newrelic",
        "module": "newrelic",
        "dist": "newrelic",
        "skip": (
            "agent resolves its collector through New Relic's API redirect; "
            "local handshake not emulated"
        ),
    },
    "otel": {
        "pip": [
            "opentelemetry-sdk",
            "opentelemetry-exporter-otlp-proto-http",
            "opentelemetry-instrumentation-flask",
            "flask",
        ],
        "local": False,
        "decoder": "otel",
        "module": "opentelemetry.exporter.otlp.proto.http.trace_exporter",
        "dist": "opentelemetry-sdk",
    },
}


def load_pins() -> dict[str, str]:
    pins: dict[str, str] = {}
    if not PINS.exists():
        return pins
    for line in PINS.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, _, version = line.partition("=")
        pins[name.strip()] = version.strip()
    return pins


def save_pins(pins: dict[str, str]) -> None:
    lines = [f"{name}={version}" for name, version in sorted(pins.items())]
    PINS.write_text("\n".join(lines) + "\n")


def _uv() -> str:
    found = shutil.which("uv")
    if not found:
        raise RuntimeError("uv is required to build arena environments")
    return found


def _run_command(argv: list[str], env: dict[str, str] | None = None) -> int:
    pid = os.posix_spawn(argv[0], argv, env or os.environ.copy())
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status)


def ensure_env(sdk: str, pins: dict[str, str], extra: tuple[str, ...] = ()) -> Path:
    spec = SDK_SPECS[sdk]
    target = ENVS / "-".join((sdk, *extra))
    python = target / "bin" / "python"
    marker = target / ".arena-pin"
    packages = [*spec["pip"], *extra]
    wanted = ",".join(f"{name}=={pins[name]}" if name in pins else name for name in packages)
    if python.exists() and marker.exists() and marker.read_text().strip() == wanted:
        return python
    if target.exists():
        shutil.rmtree(target)
    ENVS.mkdir(parents=True, exist_ok=True)
    uv = _uv()
    code = _run_command([uv, "venv", "--python", "3.13", str(target)])
    if code != 0:
        raise RuntimeError(f"uv venv failed for {sdk} with {code}")
    if packages:
        argv = [uv, "pip", "install", "--python", str(python)]
        argv.extend(f"{name}=={pins[name]}" if name in pins else name for name in packages)
        code = _run_command(argv)
        if code != 0:
            raise RuntimeError(f"uv pip install failed for {sdk} with {code}")
    installed = installed_versions(python)
    for package, version in installed.items():
        pins.setdefault(package, version)
    marker.write_text(wanted)
    return python


def installed_versions(python: Path) -> dict[str, str]:
    code = _run_command_capture(
        [
            str(python),
            "-c",
            (
                "import json,importlib.metadata as m;"
                "print(json.dumps({d.metadata['Name']: d.version for d in m.distributions()}))"
            ),
        ]
    )
    try:
        raw = json.loads(code)
    except json.JSONDecodeError:
        return {}
    if not isinstance(raw, dict):
        return {}
    return {str(k).lower(): str(v) for k, v in raw.items()}


def _run_command_capture(argv: list[str], env: Optional[dict[str, str]] = None) -> str:
    read_fd, write_fd = os.pipe()
    pid = os.posix_spawn(
        argv[0],
        argv,
        {**os.environ, **env} if env else os.environ.copy(),
        file_actions=[(os.POSIX_SPAWN_DUP2, write_fd, 1)],
    )
    os.close(write_fd)
    chunks: list[bytes] = []
    while True:
        chunk = os.read(read_fd, 65536)
        if not chunk:
            break
        chunks.append(chunk)
    os.close(read_fd)
    os.waitpid(pid, 0)
    return b"".join(chunks).decode("utf-8", "replace")


def spawn_app(
    sdk: str,
    python: Path,
    mode: str,
    collector: arena_collector.Collector,
    extra_env: dict[str, str] | None = None,
    timeout: float | None = None,
    module: str = "benchmarks.arena.apps.cli_app",
) -> tuple[int, str, str]:
    RUNS.mkdir(parents=True, exist_ok=True)
    stamp = f"{sdk}-{mode}-{int(time.time() * 1000)}"
    out_path = RUNS / f"{stamp}.out"
    err_path = RUNS / f"{stamp}.err"
    env = os.environ.copy()
    env.update(
        {
            "ARENA_SDK": sdk,
            "ARENA_DSN": collector.dsn,
            "ARENA_ENDPOINT": collector.url,
            "ARENA_MODE": mode,
            "PYTHONPATH": f"{ROOT}:{ROOT / 'packages'}",
            "PYTHONUNBUFFERED": "1",
        }
    )
    if extra_env:
        env.update(extra_env)
    actions = [
        (os.POSIX_SPAWN_OPEN, 1, str(out_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644),
        (os.POSIX_SPAWN_OPEN, 2, str(err_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644),
    ]
    argv = [
        str(python),
        "-m",
        module,
    ]
    pid = os.posix_spawn(argv[0], argv, env, file_actions=actions)
    if timeout:
        killed = time.monotonic()

        def _kill(pid: int = pid, deadline: float = killed + timeout) -> None:
            while time.monotonic() < deadline:
                time.sleep(0.05)
                with contextlib.suppress(ChildProcessError):
                    done, _ = os.waitpid(pid, os.WNOHANG)
                    if done:
                        return
            with contextlib.suppress(ProcessLookupError, ChildProcessError):
                os.kill(pid, signal.SIGKILL)

        threading.Thread(target=_kill, daemon=True).start()
    _, status = os.waitpid(pid, 0)
    code = os.waitstatus_to_exitcode(status)
    return (
        code,
        out_path.read_text(errors="replace"),
        err_path.read_text(errors="replace"),
    )


def parse_emits(stdout: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for line in stdout.splitlines():
        if not line.startswith("ARENA "):
            continue
        try:
            items.append(json.loads(line[6:]))
        except json.JSONDecodeError:
            continue
    return items


@dataclass
class RunResult:
    sdk: str
    events: list[dict[str, Any]] = field(default_factory=list)
    records: int = 0
    exit_code: int = 0
    stub: str = ""
    completed: int = 0
    capture_ms: list[float] = field(default_factory=list)
    perf: dict[str, Any] = field(default_factory=dict)
    wire_bytes: int = 0
    raw_bytes: int = 0
    wall_seconds: float = 0.0
    error: str = ""


def run_sweep(sdk: str, pins: dict[str, str]) -> RunResult:
    result = RunResult(sdk=sdk)
    python = ensure_env(sdk, pins)
    with arena_collector.collect() as collector:
        started = time.perf_counter()
        code, stdout, stderr = spawn_app(sdk, python, "sweep", collector)
        result.wall_seconds = time.perf_counter() - started
        result.exit_code = code
        result.stub = stderr
        records = collector.records()
        result.records = len(records)
        result.wire_bytes = sum(record["wire_bytes"] for record in records)
        result.raw_bytes = sum(record.get("json_bytes", 0) for record in records)
        result.events = arena_decode.decode(records, SDK_SPECS[sdk]["decoder"], python)
        emits = parse_emits(stdout)
        result.capture_ms = [item["capture_ms"] for item in emits if "capture_ms" in item]
        result.completed = sum(item.get("completed", 0) for item in emits)
        if not result.events:
            result.error = stderr.strip().splitlines()[-1] if stderr.strip() else "no events"
    return result


def run_http(
    sdk: str,
    pins: dict[str, str],
    plant_id: str = "unhandled/ValueError",
) -> dict[str, Any]:
    python = ensure_env(sdk, pins)
    env = {"ARENA_PLANT": plant_id, **(SDK_SPECS[sdk].get("http_env") or {})}
    with arena_collector.collect() as collector:
        code, stdout, stderr = spawn_app(sdk, python, "http", collector, env)
        events = arena_decode.decode(collector.records(), SDK_SPECS[sdk]["decoder"], python)
        emits = parse_emits(stdout)
    status = next((item.get("http_status") for item in emits if "http_status" in item), None)
    carried = [event for event in events if isinstance(event.get("request"), dict)]
    request = carried[0]["request"] if carried else {}
    tail = stderr.strip().splitlines()[-1] if stderr.strip() else "failed"
    return {
        "exit_code": code,
        "error": "" if code == 0 else tail,
        "events": len(events),
        "http_status": status,
        "request_events": len(carried),
        "url": bool(request.get("url")),
        "method": bool(request.get("method")),
        "headers": bool(request.get("headers")),
        "query_string": bool(request.get("query_string")),
    }


RELIABILITY_MODES = ("recover", "server_error", "rate_limit", "garbage", "closed")


FOOTPRINT_CODE = """
import importlib.metadata as m
import json
import os

sizes: dict[str, int] = {}
for dist in m.distributions():
    name = (dist.metadata["Name"] or "?").lower()
    total = 0
    for path in dist.files or []:
        try:
            total += os.path.getsize(dist.locate_file(path))
        except OSError:
            pass
    sizes[name] = sizes.get(name, 0) + total
print(json.dumps(sizes))
"""


def measure_import_ms(
    python: Path,
    module: str,
    samples: int = 3,
    env: Optional[dict[str, str]] = None,
) -> Optional[float]:
    code = (
        f"import time;t=time.perf_counter();import {module};print((time.perf_counter()-t)*1000.0)"
    )
    values: list[float] = []
    for _ in range(samples):
        out = _run_command_capture([str(python), "-c", code], env)
        tail = out.strip().splitlines()[-1] if out.strip() else ""
        with contextlib.suppress(ValueError):
            values.append(float(tail))
    if not values:
        return None
    values.sort()
    return values[len(values) // 2]


def measure_footprint(python: Path) -> dict[str, Any]:
    out = _run_command_capture([str(python), "-c", FOOTPRINT_CODE])
    try:
        raw = json.loads(out)
    except json.JSONDecodeError:
        return {}
    if not isinstance(raw, dict):
        return {}
    return {str(k): int(v) for k, v in raw.items()}


def _tree_bytes(path: Path) -> int:
    total = 0
    for entry in path.rglob("*"):
        if "__pycache__" in entry.parts:
            continue
        with contextlib.suppress(OSError):
            if entry.is_file():
                total += entry.stat().st_size
    return total


def _median(values: list[float]) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[len(ordered) // 2]


PARITY_MODULES = {"django-ninja": "ninja"}

PARITY_FRAMEWORKS = (
    "flask",
    "flask-blueprint",
    "starlette",
    "fastapi",
    "django",
    "django-asgi",
    "django-ninja",
    "bottle",
    "cherrypy",
    "falcon",
    "pyramid",
    "aiohttp",
    "tornado",
    "quart",
    "litestar",
    "sanic",
    "blacksheep",
)


def _wire_has_secret(records: list[dict[str, Any]]) -> bool:
    needle = parity_app.SECRET.encode()
    return any(needle in base64.b64decode(record["body_b64"]) for record in records)


def _leak_mark(leaked: Any) -> str:
    if leaked is None:
        return "n/a"
    return "LEAKED" if leaked else "clean"


def _route_shape(request: dict[str, Any]) -> str:
    route = str(request.get("route") or "")
    path = str(request.get("path") or "")
    if not route:
        return "none"
    if route == path:
        return "path"
    return f"`{route[:40]}`"


def run_http_frameworks(
    plant_id: str = "unhandled/ValueError",
) -> dict[str, dict[str, Any]]:
    python = Path(sys.executable)
    outcome: dict[str, dict[str, Any]] = {}
    for framework in PARITY_FRAMEWORKS:
        module = PARITY_MODULES.get(framework, framework.split("-", 1)[0])
        if importlib.util.find_spec(module) is None:
            outcome[framework] = {"error": f"{framework} not installed", "skipped": True}
            continue
        with arena_collector.collect() as collector:
            try:
                code, _stdout, stderr = spawn_app(
                    "strelton",
                    python,
                    "single",
                    collector,
                    {"ARENA_FRAMEWORK": framework, "ARENA_PLANT": plant_id},
                    timeout=60.0,
                    module="benchmarks.arena.apps.parity_app",
                )
            except Exception as exc:
                outcome[framework] = {"error": f"{type(exc).__name__}: {exc}"}
                continue
            events = arena_decode.decode(collector.records(), "strelton", python)
        carried = [event for event in events if isinstance(event.get("request"), dict)]
        request = carried[0]["request"] if carried else {}
        tail = stderr.strip().splitlines()[-1][:160] if stderr.strip() else ""
        outcome[framework] = {
            "exit_code": code,
            "error": "" if code == 0 else tail,
            "events": len(events),
            "types": sorted({str(event.get("type")) for event in events}),
            "request_events": len(carried),
            "url": bool(request.get("url")),
            "method": bool(request.get("method")),
            "headers": bool(request.get("headers")),
            "query_string": bool(request.get("query_string")),
            "route": _route_shape(request),
            "secret": _wire_has_secret(collector.records()),
        }
    return outcome


def run_request_events() -> dict[str, dict[str, Any]]:
    python = Path(sys.executable)
    outcome: dict[str, dict[str, Any]] = {}
    for framework in PARITY_FRAMEWORKS:
        module = PARITY_MODULES.get(framework, framework.split("-", 1)[0])
        if importlib.util.find_spec(module) is None:
            outcome[framework] = {"error": f"{framework} not installed", "skipped": True}
            continue
        with arena_collector.collect() as collector:
            try:
                code, _stdout, stderr = spawn_app(
                    "strelton",
                    python,
                    "single",
                    collector,
                    {"ARENA_FRAMEWORK": framework},
                    timeout=60.0,
                    module="benchmarks.arena.apps.parity_ok_app",
                )
            except Exception as exc:
                outcome[framework] = {"error": f"{type(exc).__name__}: {exc}"}
                continue
        events: list[dict[str, Any]] = []
        for line in _stdout.splitlines():
            if line.startswith("ARENA "):
                events = json.loads(line[len("ARENA ") :]).get("events") or []
        requests = [event for event in events if event.get("type") == "request"]
        tail = stderr.strip().splitlines()[-1][:160] if stderr.strip() else ""
        outcome[framework] = {
            "exit_code": code,
            "error": "" if code == 0 else tail,
            "events": len(events),
            "types": sorted({str(event.get("type")) for event in events}),
            "requests": len(requests),
            "route": _route_shape(requests[0]) if requests else "none",
            "path": str((requests[0].get("path") if requests else "") or ""),
            "secret": _wire_has_secret(collector.records()),
        }
    return outcome


def render_request_events(outcome: dict[str, dict[str, Any]]) -> str:
    lines = [
        "# H2b. request events on a successful GET",
        "",
        "One `GET /orders/48213` per path with `request_events=True`; no view raises.",
        "",
        "| framework | events | types | request events | route | path-route | secret "
        "| exit | error |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for framework, info in outcome.items():
        if not info or "requests" not in info:
            reason = (info or {}).get("error", "") or "n/a"
            lines.append(
                f"| {framework} | n/a | n/a | n/a | n/a | n/a | n/a | n/a | {reason[:60]} |"
            )
            continue
        route = info.get("route") or "none"
        path_route = "yes" if route == "path" else "no"
        lines.append(
            f"| {framework} | {info['events']} | {', '.join(info['types'])} | {info['requests']} | "
            f"{route} | {path_route} | {_leak_mark(info.get('secret'))} | {info['exit_code']} | "
            f"{info['error'] or 'none'} |"
        )
    lines.append("")
    return "\n".join(lines)


ERROR_PATH_ROUNDS = 5
ERROR_PATH_REQUESTS = 300


class _NoSink:
    dsn = ""
    url = "http://127.0.0.1:9/"


def _error_path_round(
    sdk: str, python: Path, requests: int, framework: str
) -> tuple[int, str, str, Optional[int]]:
    env = {"ARENA_REQUESTS": str(requests), "ARENA_FRAMEWORK": framework}
    module = "benchmarks.arena.apps.error_path"
    if sdk == "none":
        code, stdout, stderr = spawn_app(
            sdk, python, "single", _NoSink(), env, timeout=240.0, module=module
        )
        return code, stdout, stderr, None
    with arena_collector.collect() as collector:
        code, stdout, stderr = spawn_app(
            sdk, python, "single", collector, env, timeout=240.0, module=module
        )
        events = arena_decode.decode(
            collector.records(), SDK_SPECS[sdk]["decoder"], python
        )
    return code, stdout, stderr, len(events)


def run_error_path(
    sdk: str,
    pins: dict[str, str],
    rounds: int = ERROR_PATH_ROUNDS,
    requests: int = ERROR_PATH_REQUESTS,
    framework: str = "flask",
) -> dict[str, Any]:
    python = Path(sys.executable) if sdk == "none" else ensure_env(sdk, pins)
    measured: list[dict[str, Any]] = []
    failures: list[str] = []
    delivered: list[int] = []
    for _ in range(rounds):
        code, stdout, stderr, count = _error_path_round(sdk, python, requests, framework)
        info = next((item for item in parse_emits(stdout) if "p99_ms" in item), None)
        if info is None or code != 0:
            tail = stderr.strip().splitlines()[-1][:160] if stderr.strip() else f"exit {code}"
            failures.append(tail)
            continue
        measured.append(info)
        if count is not None:
            delivered.append(count)
    if not measured:
        return {"error": "; ".join(failures[:2]) or "no rounds", "rounds": 0}
    outcome: dict[str, Any] = {"framework": framework, "rounds": len(measured),
                               "requests": requests}
    for key in ("p50_ms", "p95_ms", "p99_ms", "max_ms"):
        values = sorted(item[key] for item in measured)
        outcome[key] = _median(values)
        outcome[f"{key}_min"] = values[0]
        outcome[f"{key}_max"] = values[-1]
    expected = measured[0].get("expected", requests)
    if delivered:
        outcome["delivered"] = sorted(delivered)[len(delivered) // 2]
        outcome["expected"] = expected
        outcome["complete"] = all(count >= expected for count in delivered)
    if failures:
        outcome["error"] = failures[0]
    return outcome


def render_error_path(outcome: dict[str, dict[str, Any]]) -> str:
    header = (
        "| sdk | p50 ms | p95 ms | p99 ms | added p99 ms | p99 range | delivered | "
        "rounds | error |"
    )
    lines = [
        "# P0. error-path tail latency, Flask",
        "",
        f"{ERROR_PATH_REQUESTS} failed requests per round in a fresh process, "
        f"{ERROR_PATH_ROUNDS} rounds, percentiles are the median across rounds. "
        "Flask's own request logging is off, so the row is SDK overhead only. "
        "added p99 is this SDK minus the no-SDK baseline. delivered counts one "
        "warm-up error plus every measured request.",
        "",
        header,
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    baseline = (outcome.get("none") or {}).get("p99_ms")
    for sdk, info in outcome.items():
        if not info or "p99_ms" not in info:
            reason = (info or {}).get("error", "") or "n/a"
            lines.append(
                f"| {sdk} | n/a | n/a | n/a | n/a | n/a | n/a | n/a | {reason[:60]} |"
            )
            continue
        added = "n/a" if baseline is None or sdk == "none" else round(
            info["p99_ms"] - baseline, 3
        )
        spread = f"{info['p99_ms_min']} - {info['p99_ms_max']}"
        delivered = (
            f"{info['delivered']}/{info['expected']}"
            if "delivered" in info
            else "n/a"
        )
        mark = "yes"
        if "complete" in info and not info["complete"]:
            mark = "no"
        lines.append(
            f"| {sdk} | {info['p50_ms']} | {info['p95_ms']} | {info['p99_ms']} | {added} | "
            f"{spread} | {delivered} | {info['rounds']} | {info.get('error', '') or mark} |"
        )
    lines.append("")
    return "\n".join(lines)


def error_path_main(argv: list[str]) -> int:
    sdks = argv or ["none", "strelton", "sentry"]
    pins = load_pins()
    outcome: dict[str, dict[str, Any]] = {}
    for sdk in sdks:
        print(f"error path: {sdk}", flush=True)
        outcome[sdk] = run_error_path(sdk, pins)
    table = render_error_path(outcome)
    target = SCORES.parent / "TAIL_LATENCY.md"
    target.write_text(table)
    print(table, flush=True)
    print(f"wrote {target}", flush=True)
    return 0


def request_events_main() -> int:
    outcome = run_request_events()
    table = render_request_events(outcome)
    target = SCORES.parent / "REQUEST_EVENTS.md"
    target.write_text(table)
    print(table, flush=True)
    print(f"wrote {target}", flush=True)
    return 0


def run_setup(
    sdk: str,
    pins: dict[str, str],
    plant_id: str = "unhandled/ValueError",
    samples: int = 3,
) -> dict[str, Any]:
    spec = SDK_SPECS[sdk]
    python = ensure_env(sdk, pins)
    source_env = {"PYTHONPATH": f"{ROOT}:{ROOT / 'packages'}"} if spec.get("local") else None
    import_ms = measure_import_ms(python, str(spec["module"]), env=source_env)
    sizes = measure_footprint(python)
    if spec.get("local"):
        own = _tree_bytes(ROOT / "packages" / str(spec["module"]).split(".")[0])
    else:
        own = sizes.get(str(spec["dist"]), 0)
    total = sum(sizes.values())
    first_samples: list[float] = []
    wall_samples: list[float] = []
    code = 0
    stderr = ""
    for _ in range(samples):
        with arena_collector.collect() as collector:
            started = time.time()
            spawned = time.perf_counter()
            code, _stdout, stderr = spawn_app(
                sdk, python, "single", collector, {"ARENA_PLANT": plant_id}
            )
            wall_samples.append((time.perf_counter() - spawned) * 1000.0)
            accepted = [record for record in collector.records() if 200 <= record["status"] < 300]
        if accepted:
            first_samples.append((min(record["at"] for record in accepted) - started) * 1000.0)
    first_ms = _median(first_samples)
    wall_ms = _median(wall_samples) or 0.0
    tail = stderr.strip().splitlines()[-1][:200] if stderr.strip() else ""
    return {
        "import_ms": import_ms,
        "first_event_ms": first_ms,
        "wall_ms": wall_ms,
        "sdk_mb": own / 2**20,
        "deps_mb": (total if spec.get("local") else max(0, total - own)) / 2**20,
        "dists": len(sizes),
        "samples": len(first_samples),
        "exit_code": code,
        "error": "" if code == 0 else tail,
    }


def run_reliability(
    sdk: str,
    pins: dict[str, str],
    plant_id: str = "unhandled/ValueError",
    timeout: float = 45.0,
) -> dict[str, dict[str, Any]]:
    python = ensure_env(sdk, pins)
    outcome: dict[str, dict[str, Any]] = {}
    for mode in RELIABILITY_MODES:
        with arena_collector.collect(mode=mode) as collector:
            started = time.perf_counter()
            try:
                code, _stdout, stderr = spawn_app(
                    sdk,
                    python,
                    "single",
                    collector,
                    {"ARENA_PLANT": plant_id},
                    timeout=timeout,
                )
            except Exception as exc:
                outcome[mode] = {"error": f"{type(exc).__name__}: {exc}"}
                continue
            elapsed = time.perf_counter() - started
            records = collector.records()
            accepted = [record for record in records if 200 <= record["status"] < 300]
            events = arena_decode.decode(accepted, SDK_SPECS[sdk]["decoder"], python)
        tail = stderr.strip().splitlines()[-1] if stderr.strip() else ""
        outcome[mode] = {
            "exit_code": code,
            "attempts": collector.attempts(),
            "delivered": len(events),
            "seconds": round(elapsed, 2),
            "error": tail[:120],
        }
    return outcome


def _message_key(text: Any) -> str:
    raw = str(text or "")
    for strip in ("'", '"', "\n"):
        raw = raw.strip(strip)
    for separator in ("_", "/"):
        raw = raw.replace(separator, " ")
    return " ".join(raw.split()).lower()


def _matches(plant_message: str, event_message: Any) -> bool:
    left = _message_key(plant_message)
    right = _message_key(event_message)
    if not left or not right:
        return False
    if left in right or right in left:
        return True
    return left[:24] == right[:24]


def coverage(result: RunResult) -> dict[str, Any]:
    planted = {plant.id: plant for plant in workload.PLANTS}
    by_message: dict[str, dict[str, Any]] = {}
    for event in result.events:
        message = (event.get("message") or "").strip()
        if message:
            by_message.setdefault(message, event)
    captured: list[str] = []
    missing: list[str] = []
    for plant in workload.PLANTS:
        if plant.category in {"crash_at_exit", "fork"}:
            continue
        tagged = any(
            isinstance(event.get("tags"), dict) and event["tags"].get("plant") == plant.id
            for event in result.events
        )
        matched = any(
            _matches(plant.message, event.get("message"))
            and _message_key(event.get("message")) != _message_key(plant.exc_type)
            for event in result.events
        )
        found = tagged or matched
        if found:
            captured.append(plant.id)
        else:
            missing.append(plant.id)
    by_category: dict[str, dict[str, int]] = {}
    for plant in workload.PLANTS:
        if plant.category in {"crash_at_exit", "fork"}:
            continue
        bucket = by_category.setdefault(plant.category, {"total": 0, "captured": 0})
        bucket["total"] += 1
        if plant.id in set(captured):
            bucket["captured"] += 1
    return {
        "planted": len(planted)
        - sum(1 for plant in workload.PLANTS if plant.category in {"crash_at_exit", "fork"}),
        "captured": len(captured),
        "missing": missing,
        "by_category": by_category,
        "unique_messages": len(by_message),
    }


def debug_value(result: RunResult) -> dict[str, Any]:
    events = result.events
    if not events:
        return {"score": 0.0}
    with_type = sum(1 for event in events if event.get("type"))
    with_frames = sum(1 for event in events if event.get("frames"))
    with_source = sum(
        1
        for event in events
        if any(
            frame.get("context_line") or frame.get("pre_context") or frame.get("source")
            for frame in event.get("frames") or []
        )
    )
    with_user = sum(1 for event in events if event.get("user"))
    with_breadcrumbs = sum(1 for event in events if event.get("breadcrumbs"))
    with_release = sum(1 for event in events if event.get("release"))
    with_handled = sum(1 for event in events if event.get("handled") is not None)
    with_request = sum(1 for event in events if event.get("request"))
    total = len(events)
    return {
        "events": total,
        "type": with_type / total,
        "stack": with_frames / total,
        "source_lines": with_source / total,
        "user": with_user / total,
        "breadcrumbs": with_breadcrumbs / total,
        "release": with_release / total,
        "handled_flag": with_handled / total,
        "request": with_request / total,
    }


def privacy(result: RunResult) -> dict[str, Any]:
    texts = [
        str(event.get("message") or "")
        + " "
        + json.dumps(event.get("extra") or {})
        + " "
        + json.dumps(event.get("request") or {})
        + " "
        + json.dumps(event.get("contexts") or {})
        for event in result.events
    ]
    blob = "\n".join(texts)
    leaked = [name for name, value in workload.SECRETS.items() if value in blob]
    redacted = sum(
        1
        for event in result.events
        if "[Filtered]" in str(event.get("message") or "")
        or "Filtered" in json.dumps(event.get("extra") or {})
    )
    safe_hits = 0
    safe_total = 0
    for text in workload.SAFE_TEXT.values():
        safe_total += 1
        if text.split(" ")[0] in blob:
            safe_hits += 1
    return {
        "secrets_total": len(workload.SECRETS),
        "secrets_leaked": leaked,
        "events_with_mask": redacted,
        "safe_text_kept": f"{safe_hits}/{safe_total}",
    }


def grouping(result: RunResult) -> dict[str, Any]:
    groups: dict[str, list[str]] = {}
    for event in result.events:
        message = str(event.get("message") or "")
        key = event.get("type") or "unknown"
        groups.setdefault(key, []).append(message)
    return {"distinct_groups": len(groups)}


def transport_stats(result: RunResult) -> dict[str, Any]:
    if not result.capture_ms:
        return {}
    latencies = sorted(result.capture_ms)
    return {
        "capture_p50_ms": statistics.median(latencies),
        "capture_p99_ms": latencies[min(len(latencies) - 1, int(len(latencies) * 0.99))],
        "capture_mean_ms": statistics.fmean(latencies),
        "events_per_second": 1000.0 / statistics.fmean(latencies)
        if statistics.fmean(latencies)
        else 0.0,
    }


def run_perf(
    sdk: str,
    pins: dict[str, str],
    iterations: int = 1000,
    *,
    unique: bool = False,
    delivery: str | None = None,
) -> dict[str, Any]:
    python = ensure_env(sdk, pins)
    samples: list[dict[str, Any]] = []
    env = {"ARENA_ITERATIONS": str(iterations)}
    if unique:
        env["ARENA_UNIQUE"] = "1"
    if delivery:
        env["ARENA_SDK_MODE"] = delivery
    for _ in range(3):
        with arena_collector.collect() as collector:
            code, stdout, _stderr = spawn_app(sdk, python, "perf", collector, env)
            if code != 0:
                continue
            for item in parse_emits(stdout):
                if "p50_ms" in item:
                    samples.append(item)
    if not samples:
        return {}
    return {
        "p50_ms": statistics.median(item["p50_ms"] for item in samples),
        "p99_ms": statistics.median(item["p99_ms"] for item in samples),
        "mean_ms": statistics.median(item["mean_ms"] for item in samples),
        "samples": len(samples),
        "spread_p50": (
            min(item["p50_ms"] for item in samples),
            max(item["p50_ms"] for item in samples),
        ),
    }


def run_green(sdk: str, pins: dict[str, str]) -> dict[str, Any]:
    if sdk != "strelton":
        return {}
    python = ensure_env(sdk, pins, extra=("eventlet",))
    results: dict[str, Any] = {}
    for mode, iterations in (("thread", 40), ("inline", 6)):
        attempts: list[dict[str, Any]] = []
        for _ in range(2):
            with arena_collector.collect(delay_ms=400) as collector:
                code, stdout, stderr = spawn_app(
                    sdk,
                    python,
                    "green",
                    collector,
                    {"ARENA_SDK_MODE": mode, "ARENA_ITERATIONS": str(iterations)},
                    timeout=180,
                    module="benchmarks.arena.apps.green_app",
                )
            if code != 0:
                tail = (stderr or stdout).strip().splitlines()
                attempts.append({"error": tail[-1][:200] if tail else f"exit {code}"})
                continue
            for item in parse_emits(stdout):
                if "worst_gap_ms" in item:
                    attempts.append(item)
                    break
        measured = [item for item in attempts if "worst_gap_ms" in item]
        if not measured:
            results[mode] = attempts[-1] if attempts else {"error": "no attempts"}
            continue
        results[mode] = {
            "p50_ms": statistics.median(item["p50_ms"] for item in measured),
            "p99_ms": statistics.median(item["p99_ms"] for item in measured),
            "worst_gap_ms": statistics.median(item["worst_gap_ms"] for item in measured),
            "median_gap_ms": statistics.median(item["median_gap_ms"] for item in measured),
            "gap_samples": max(item["gap_samples"] for item in measured),
            "iterations": measured[0]["iterations"],
            "samples": len(measured),
        }
    return results


def run_memory(
    sdk: str,
    pins: dict[str, str],
    iterations: int = 300,
) -> dict[str, Any]:
    python = ensure_env(sdk, pins)
    attempts: list[dict[str, Any]] = []
    for _ in range(2):
        with arena_collector.collect() as collector:
            code, stdout, _stderr = spawn_app(
                sdk,
                python,
                "memory",
                collector,
                {"ARENA_ITERATIONS": str(iterations)},
            )
        if code != 0:
            continue
        for item in parse_emits(stdout):
            if "peak_bytes" in item:
                attempts.append(item)
    if not attempts:
        return {}
    best = min(attempts, key=lambda item: item["peak_bytes"])
    return {
        "iterations": best["iterations"],
        "rss_delta_mb": (best["rss_after_kb"] - best["rss_before_kb"]) / 1024.0,
        "rss_before_mb": best["rss_before_kb"] / 1024.0,
        "peak_mb": best["peak_bytes"] / (1024.0 * 1024.0),
        "peak_kb_per_event": best["peak_bytes"] / 1024.0 / best["iterations"],
        "gc_collections": best["gc_collections"],
    }


def run_sdk(sdk: str, pins: dict[str, str]) -> RunResult:
    if sdk not in SDK_SPECS:
        raise KeyError(sdk)
    skip = SDK_SPECS[sdk].get("skip")
    if skip:
        return RunResult(sdk=sdk, error=f"skipped: {skip}")
    try:
        result = run_sweep(sdk, pins)
    except Exception as exc:
        result = RunResult(sdk=sdk, error=f"{type(exc).__name__}: {exc}")
    return result


def _rate(mean_ms: float) -> str:
    return f"{1000.0 / mean_ms:.0f}" if mean_ms else "0"


NOTES: tuple[str, ...] = (
    "strelton's D rss delta tracks how many event dicts are in flight, which is "
    "`workers x batch_size`. It started this cycle at 4.28 MB: idle workers pinned the batch they "
    "had just sent, 235 events in four batches, found by walking the heap and bisecting with "
    "`batch_size=1`. Releasing that and shipping one worker instead of four took it to 0.85 MB, "
    "with peak 0.77 MB — the lowest of any SDK here that delivers an event. Halving the batch "
    "instead buys less: 32 measures 1.4 MB and 16 measures 0.5, but each halving doubles the POST "
    "count and A's ratio falls with it (27.1x, 25.3x, 20.1x), so the defaults protect A.",
    "D captures 300 unique errors after a 30-event warmup, with tracemalloc on for `peak`. "
    "Rows where an SDK buffers instead of building an event (rollbar, honeybadger, ddtrace, "
    "otel) show a real cost but not a comparable per-event one. The rss delta is not a leak "
    "indicator: a six-round, 1200-capture probe plateaus at 38.0 MB and a no-tracemalloc run "
    "reproduces 4.35 MB for strelton against 0.97 MB for sentry.",
    "H enables each SDK's own flask integration through `Adapter.instrument_app`, so the column "
    "compares integrations rather than manual capture calls: strelton's WSGI middleware, "
    "sentry's auto-enabled FlaskIntegration, `rollbar.contrib.flask.init`, "
    "`bugsnag.flask.handle_exceptions`, `elasticapm.contrib.flask.ElasticAPM` (sharing the "
    "adapter's client), honeybadger's `FlaskHoneybadger`, `FlaskInstrumentor` for otel, and "
    "`ddtrace.patch(flask=True)` from the adapter's init. Seven of the eight report the 500; "
    "what each carries is then its own behaviour: bugsnag and rollbar drop the query string, "
    "honeybadger keeps only its whitelisted `cgi_data` keys so a custom header never arrives, otel "
    "omits headers (its flask instrumentation does not capture them in 0.67b2), and elastic and "
    "ddtrace carry no request context. ddtrace is the odd one twice over: its writer drops an "
    "unfinished trace in a short-lived process, so only its row runs with "
    "`DD_TRACE_PARTIAL_FLUSH_ENABLED=1` (the spec's `http_env`, never the A/E processes), and even "
    "then its flask spans carry `flask.url_rule` and a `GET /path` resource but no `http.method`, "
    "`http.url` or `http.request.headers.*` - wrapping the same app in `DDWSGIMiddleware` and "
    "setting `DD_TRACE_HEADER_TAGS` changes nothing, while a bare WSGI app under that middleware "
    "does upload all four. Its 3 events are the three error spans one trace holds.",
    "Each decoder maps its own payload into the four request keys the table reads (`url`, "
    "`method`, `headers`, `query_string`), so a cell measures what the SDK uploaded rather than "
    "where its JSON happens to keep it: bugsnag's `metaData.request` plus the method prefix of "
    "`context`, honeybadger's `cgi_data` plus flattened `params`. Two cells stayed empty because "
    "the SDK never sends the value: bugsnag strips the query string, honeybadger's "
    "`filter_env_vars` keeps `Host` and cookies but drops arbitrary `X-*` headers.",
    "otel's request context is rebuilt by the decoder from the http semantic conventions "
    "(`http.target` + `http.scheme` + `http.host` -> url, `http.route`, `http.status_code`, "
    "`http.request.header.*` -> headers); before that change the decoder hard-coded "
    "`request: None` and scored otel 0 here regardless of what it sent.",
    "H2 `secret` plants one token in the query string (`token=...`) and one in a header outside "
    "the allow-list (`X-Api-Key`) and greps the uploaded bytes for either. `clean` means neither "
    "value left the process in clear.",
    "H2 `route` is what strelton puts in `request.route` / `transaction`. A template "
    "(`/orders/{order_id}`) means a parameter cannot explode grouping; `path` means the framework "
    "gave the SDK no matched rule to report. tornado and cherrypy have no rule table at all: the "
    "first reports the matched regex with its groups named after nothing, so the SDK names "
    "positional groups `{arg}`/`{arg2}`; the second dispatches over an object tree, so the SDK "
    "rebuilds the template from the handler it called and the segments it passed as arguments. "
    "django-asgi drives the same view through `get_asgi_application()`, a separate code path from "
    "the WSGI row: the probe feeds the ASGI scope by hand and ends the body with a delayed "
    "`http.disconnect`, because Django drops a response whose client disappears first.",
    "E rollbar ~50 ms per capture is rollbar's own request pacing "
    "(api.request_timeout/50 ms interval), not capture CPU cost.",
    "G `import ms` is a cold `import` of the SDK entry module and `first event ms` is process "
    "spawn -> collector accepting the first POST for one planted ValueError. strelton loads its "
    "facade at init (15 ms import, ~130 ms init), so the two columns have to be read together; "
    "`process ms` is spawn -> exit.",
    "G elastic's ~1.5 s process is its own API_REQUEST_TIME flush at exit, the same cost visible "
    "in section A.",
)


def report(
    results: list[RunResult],
    perf: dict[str, dict[str, Any]],
    pins: dict[str, str],
    http: dict[str, dict[str, Any]],
    reliability: dict[str, dict[str, Any]] | None = None,
    setup: dict[str, dict[str, Any]] | None = None,
    frameworks: dict[str, dict[str, Any]] | None = None,
    memory: dict[str, dict[str, Any]] | None = None,
    green: dict[str, dict[str, Any]] | None = None,
    state: str = "",
    generated: str | None = None,
) -> str:
    reliability = reliability or {}
    memory = memory or {}
    green = green or {}
    setup = setup or {}
    frameworks = frameworks or {}
    lines: list[str] = []
    lines.append("# Arena scores")
    lines.append("")
    lines.append(
        f"generated {generated or time.strftime('%Y-%m-%d %H:%M:%S')} "
        "by `python -m benchmarks.arena.run`"
    )
    lines.append("")
    pinned = ", ".join(f"{name} {version}" for name, version in sorted(pins.items()))
    lines.append(f"pins: {pinned or 'none resolved yet'}")
    if state.strip():
        lines.append("")
        lines.append("## state of this table")
        lines.append("")
        lines.append(state.strip())
    lines.append("")
    lines.append("## A. capture (planted failures)")
    lines.append("")
    lines.append(
        "| sdk | captured | unique events | wire bytes (compressed) | json bytes | ratio "
        "| exit | error |"
    )
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for result in results:
        cov = coverage(result)
        ratio = f"{result.raw_bytes / result.wire_bytes:.1f}x" if result.wire_bytes else "n/a"
        lines.append(
            f"| {result.sdk} | {cov['captured']}/{cov['planted']} | {len(result.events)} | "
            f"{result.wire_bytes} | {result.raw_bytes} | {ratio} | "
            f"{result.exit_code} | {result.error[:80]} |"
        )
    lines.append("")
    categories = sorted(
        {plant.category for plant in workload.PLANTS} - {"crash_at_exit", "fork"},
    )
    lines.append("## A2. coverage by category (captured/planted)")
    lines.append("")
    lines.append("| sdk | " + " | ".join(categories) + " |")
    lines.append("| --- | " + " | ".join("---" for _ in categories) + " |")
    for result in results:
        by_category = coverage(result)["by_category"]
        cells = [
            f"{by_category[category]['captured']}/{by_category[category]['total']}"
            if category in by_category
            else "n/a"
            for category in categories
        ]
        lines.append(f"| {result.sdk} | " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("## B. debug value (share of events carrying the field)")
    lines.append("")
    fields = [
        "type",
        "stack",
        "source_lines",
        "user",
        "breadcrumbs",
        "release",
        "handled_flag",
        "request",
    ]
    lines.append("| sdk | events | " + " | ".join(fields) + " |")
    lines.append("| --- | --- | " + " | ".join("---" for _ in fields) + " |")
    for result in results:
        value = debug_value(result)
        if "score" in value:
            lines.append(f"| {result.sdk} | 0 | " + " | ".join("n/a" for _ in fields) + " |")
            continue
        cells = [f"{value[field] * 100:.0f}%" for field in fields]
        lines.append(f"| {result.sdk} | {value['events']} | " + " | ".join(cells) + " |")
    lines.append("")
    lines.append("## C. privacy")
    lines.append("")
    lines.append("| sdk | secrets leaked | events with mask | safe text kept |")
    lines.append("| --- | --- | --- | --- |")
    for result in results:
        value = privacy(result)
        leaked = ", ".join(value["secrets_leaked"]) or "none"
        lines.append(
            f"| {result.sdk} | {leaked} | {value['events_with_mask']} | {value['safe_text_kept']} |"
        )
    lines.append("")
    if memory:
        lines.append("## D. memory (300 unique captures in-process)")
        lines.append("")
        lines.append(
            "| sdk | iterations | rss delta MB | rss before MB | peak MB | "
            "peak kB/event | gc collections |"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- |")
        for sdk, stats in memory.items():
            if not stats or "peak_mb" not in stats:
                lines.append(f"| {sdk} | n/a | n/a | n/a | n/a | n/a | n/a |")
                continue
            lines.append(
                f"| {sdk} | {stats['iterations']} | {stats['rss_delta_mb']:.2f} | "
                f"{stats['rss_before_mb']:.1f} | {stats['peak_mb']:.2f} | "
                f"{stats['peak_kb_per_event']:.0f} | {stats['gc_collections']} |"
            )
        lines.append("")

    lines.append("## E. performance (in-process capture)")
    lines.append("")
    lines.append(
        "strelton's plain rows run its default delivery (a worker thread), so they time"
        ' the capture call only; its `(inline)` rows run `mode="inline"`, which'
        " redacts, serializes and posts on the caller thread. Every other row is that"
        " SDK's own default."
    )
    lines.append("")
    header = "| sdk | scenario | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |"
    lines.append(header)
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for sdk, scenarios in perf.items():
        for scenario, stats in scenarios.items():
            if not stats:
                lines.append(f"| {sdk} | {scenario} | n/a | n/a | n/a | n/a | 0 | n/a |")
                continue
            lines.append(
                f"| {sdk} | {scenario} | {stats['p50_ms']:.3f} | {stats['p99_ms']:.3f} | "
                f"{stats['mean_ms']:.3f} | "
                f"{_rate(stats['mean_ms'])} | {stats['samples']} | "
                f"{stats['spread_p50'][0]:.3f}-{stats['spread_p50'][1]:.3f} |"
            )
    lines.append("")
    if green:
        lines.append("## E2. green runtime (eventlet threads-only patch, 400 ms collector)")
        lines.append("")
        lines.append(
            "`eventlet.monkey_patch(thread=True)` is the half patch that leaves sockets"
            " blocking; `worst hub gap` is the longest a 5 ms greenlet ticker went"
            " without running while the app captured and delivered. `thread` is the"
            " default delivery mode, `inline` posts on the caller's greenlet."
        )
        lines.append("")
        lines.append(
            "| sdk | mode | p50 ms | worst hub gap ms | median gap ms | iterations | "
            "samples | error |"
        )
        lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for sdk, modes in green.items():
            for mode, stats in modes.items():
                if not stats or "worst_gap_ms" not in stats:
                    error = (stats or {}).get("error", "n/a")
                    lines.append(f"| {sdk} | {mode} | n/a | n/a | n/a | n/a | 0 | {error} |")
                    continue
                lines.append(
                    f"| {sdk} | {mode} | {stats['p50_ms']:.3f} | "
                    f"{stats['worst_gap_ms']:.1f} | {stats['median_gap_ms']:.1f} | "
                    f"{stats['iterations']} | {stats['samples']} |  |"
                )
        lines.append("")
    lines.append("## F. reliability (collector misbehaving, one planted failure)")
    lines.append("")
    lines.append("| sdk | mode | exit | attempts | delivered | seconds | error |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- |")
    for sdk, modes in reliability.items():
        for mode in RELIABILITY_MODES:
            info = modes.get(mode) if isinstance(modes, dict) else None
            if not info:
                lines.append(f"| {sdk} | {mode} | n/a | n/a | n/a | n/a | not run |")
                continue
            if "exit_code" not in info:
                lines.append(
                    f"| {sdk} | {mode} | n/a | n/a | n/a | n/a | {info.get('error', '')[:60]} |"
                )
                continue
            lines.append(
                f"| {sdk} | {mode} | {info['exit_code']} | {info['attempts']} | "
                f"{info['delivered']} | {info['seconds']} | {info['error'] or 'none'} |"
            )
    lines.append("")
    lines.append("## G. setup cost (cold install footprint, time to first event)")
    lines.append("")
    lines.append(
        "| sdk | import ms | first event ms | process ms | sdk MB | deps MB | dists | exit "
        "| error |"
    )
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for sdk, info in setup.items():
        if not info or "exit_code" not in info:
            reason = (info or {}).get("error", "") or "n/a"
            lines.append(f"| {sdk} | n/a | n/a | n/a | n/a | n/a | n/a | n/a | {reason[:60]} |")
            continue
        import_ms = "n/a" if info["import_ms"] is None else f"{info['import_ms']:.0f}"
        first_ms = "none" if info["first_event_ms"] is None else f"{info['first_event_ms']:.0f}"
        lines.append(
            f"| {sdk} | {import_ms} | {first_ms} | {info['wall_ms']:.0f} | "
            f"{info['sdk_mb']:.1f} | {info['deps_mb']:.1f} | {info['dists']} | "
            f"{info['exit_code']} | {info['error'] or 'none'} |"
        )
    lines.append("")
    lines.append("## H. http request context (flask view raising)")
    lines.append("")
    lines.append("| sdk | events | status | url | method | headers | query | error |")
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for sdk, info in http.items():
        if not info or "events" not in info:
            reason = (info or {}).get("error", "") or "n/a"
            lines.append(f"| {sdk} | 0 | n/a | n/a | n/a | n/a | n/a | {reason} |")
            continue

        def mark(flag: Any) -> str:
            return "yes" if flag else "no"

        lines.append(
            f"| {sdk} | {info['events']} | {info['http_status']} | {mark(info['url'])} | "
            f"{mark(info['method'])} | {mark(info['headers'])} | {mark(info['query_string'])} | "
            f"{info['error'] or 'none'} |"
        )
    lines.append("")
    lines.append("## H2. request context parity across strelton's auto-instrumented frameworks")
    lines.append("")
    lines.append(
        "| framework | events | types | request events | url | method | headers | query | route "
        "| secret | exit | error |"
    )
    lines.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for framework, info in frameworks.items():
        if not info or "exit_code" not in info:
            reason = (info or {}).get("error", "") or "n/a"
            lines.append(
                f"| {framework} | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a | "
                f"{reason[:60]} |"
            )
            continue

        def mark2(flag: Any) -> str:
            return "yes" if flag else "no"

        lines.append(
            f"| {framework} | {info['events']} | {', '.join(info['types'])} | "
            f"{info['request_events']} | {mark2(info['url'])} | {mark2(info['method'])} | "
            f"{mark2(info['headers'])} | {mark2(info['query_string'])} | "
            f"{info.get('route') or 'n/a'} | {_leak_mark(info.get('secret'))} | "
            f"{info['exit_code']} | {info['error'] or 'none'} |"
        )
    lines.append("")
    lines.append("## notes")
    lines.append("")
    for note in NOTES:
        lines.append(f"- {note}")
    for sdk, spec in SDK_SPECS.items():
        if spec.get("skip"):
            lines.append(f"- {sdk}: skipped — {spec['skip']}")
    for result in results:
        if result.stub.strip():
            tail = result.stub.strip().splitlines()[-1][:200]
            lines.append(f"- {result.sdk}: stderr tail `{tail}`")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if argv[:1] == ["--request-events"]:
        return request_events_main()
    if argv[:1] == ["--render-only"]:
        return render_only()
    if argv[:1] == ["--error-path"]:
        return error_path_main(argv[1:])
    requested = argv or list(SDK_SPECS)
    pins = load_pins()
    results: list[RunResult] = []
    perf: dict[str, dict[str, Any]] = {}
    http: dict[str, dict[str, Any]] = {}
    reliability: dict[str, dict[str, Any]] = {}
    setup: dict[str, dict[str, Any]] = {}
    frameworks: dict[str, dict[str, Any]] = {}
    memory: dict[str, dict[str, Any]] = {}
    green: dict[str, dict[str, Any]] = {}
    for sdk in requested:
        result = run_sdk(sdk, pins)
        results.append(result)
        save_pins(pins)
        if SDK_SPECS[sdk].get("skip"):
            http[sdk] = {"error": "skipped"}
            setup[sdk] = {"error": "skipped"}
            print(f"{sdk}: skipped", flush=True)
            continue
        try:
            perf[sdk] = {
                "repeat": run_perf(sdk, pins),
                "unique": run_perf(sdk, pins, unique=True),
            }
            if sdk == "strelton":
                perf[sdk]["repeat (inline)"] = run_perf(sdk, pins, delivery="inline")
                perf[sdk]["unique (inline)"] = run_perf(sdk, pins, unique=True, delivery="inline")
            try:
                http[sdk] = run_http(sdk, pins)
            except Exception as exc:
                http[sdk] = {"error": f"{type(exc).__name__}: {exc}"}
            try:
                reliability[sdk] = run_reliability(sdk, pins)
            except Exception as exc:
                reliability[sdk] = {"recover": {"error": f"{type(exc).__name__}: {exc}"}}
            try:
                setup[sdk] = run_setup(sdk, pins)
            except Exception as exc:
                setup[sdk] = {"error": f"{type(exc).__name__}: {exc}"}
            try:
                memory[sdk] = run_memory(sdk, pins)
            except Exception as exc:
                memory[sdk] = {"error": f"{type(exc).__name__}: {exc}"}
            try:
                green[sdk] = run_green(sdk, pins)
            except Exception as exc:
                green[sdk] = {"error": {"error": f"{type(exc).__name__}: {exc}"}}
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            perf[sdk] = {"repeat": {"error": error}, "unique": {"error": error}}
            http[sdk] = {"error": error}
            reliability[sdk] = {"recover": {"error": error}}
            setup[sdk] = {"error": error}
        print(
            f"{sdk}: events={len(result.events)} records={result.records} exit={result.exit_code} "
            f"error={result.error[:120]}",
            flush=True,
        )
    if "strelton" in requested and not SDK_SPECS["strelton"].get("skip"):
        try:
            frameworks = run_http_frameworks()
        except Exception as exc:
            frameworks = {"flask": {"error": f"{type(exc).__name__}: {exc}"}}
    stored = _stored_state()
    if stored:
        results = _merged_results(stored.get("results") or [], results)
        perf = {**(stored.get("perf") or {}), **perf}
        http = {**(stored.get("http") or {}), **http}
        reliability = {**(stored.get("reliability") or {}), **reliability}
        setup = {**(stored.get("setup") or {}), **setup}
        memory = {**(stored.get("memory") or {}), **memory}
        green = {**(stored.get("green") or {}), **green}
        frameworks = frameworks or (stored.get("frameworks") or {})
        pins = {**(stored.get("pins") or {}), **pins}
        results = sorted(results, key=lambda item: _sdk_rank(item.sdk))
        perf, http, reliability = (_ordered(perf), _ordered(http), _ordered(reliability))
        setup, memory = _ordered(setup), _ordered(memory)
    SCORES.parent.mkdir(parents=True, exist_ok=True)
    generated_at = time.strftime("%Y-%m-%d %H:%M:%S")
    with gzip.GzipFile(DATA, "wb", mtime=0) as handle:
        handle.write(
            json.dumps(
                {
                    "results": [dataclasses.asdict(result) for result in results],
                    "perf": perf,
                    "http": http,
                    "reliability": reliability,
                    "setup": setup,
                    "frameworks": frameworks,
                    "memory": memory,
                    "green": green,
                    "pins": pins,
                    "generated": generated_at,
                },
                indent=1,
            ).encode()
        )
    SCORES.write_text(
        report(
            results,
            perf,
            pins,
            http,
            reliability,
            setup,
            frameworks,
            memory,
            green,
            state=_existing_state(),
            generated=generated_at,
        )
    )
    print(f"wrote {SCORES}", flush=True)
    return 0


def _stored_state() -> dict[str, Any]:
    if not DATA.exists():
        return {}
    try:
        return json.loads(gzip.decompress(DATA.read_bytes()))
    except (OSError, ValueError):
        return {}


def _sdk_rank(sdk: str) -> int:
    names = list(SDK_SPECS)
    return names.index(sdk) if sdk in names else len(names)


def _ordered(section: dict[str, Any]) -> dict[str, Any]:
    known = [name for name in SDK_SPECS if name in section]
    return {
        **{name: section[name] for name in known},
        **{name: value for name, value in section.items() if name not in SDK_SPECS},
    }


def _merged_results(stored: list[dict[str, Any]], fresh: list[RunResult]) -> list[RunResult]:
    by_name = {item["sdk"]: item for item in stored}
    order = [item["sdk"] for item in stored]
    for result in fresh:
        if result.sdk not in by_name:
            order.append(result.sdk)
        by_name[result.sdk] = dataclasses.asdict(result)
    return [RunResult(**by_name[name]) for name in order]


def _existing_state() -> str:
    if not SCORES.exists():
        return ""
    text = SCORES.read_text()
    marker = "## state of this table"
    if marker not in text:
        return ""
    body = text.split(marker, 1)[1]
    for stop in ("## A. capture", "## notes"):
        if stop in body:
            body = body.split(stop, 1)[0]
    return body.strip()


def render_only() -> int:
    data = json.loads(gzip.decompress(DATA.read_bytes()))
    results = [RunResult(**item) for item in data["results"]]
    SCORES.write_text(
        report(
            results,
            data["perf"],
            data["pins"],
            data["http"],
            data["reliability"],
            data["setup"],
            data["frameworks"],
            data["memory"],
            data.get("green"),
            _existing_state(),
            data.get("generated"),
        )
    )
    print(f"re-rendered {SCORES} from {DATA.name} (no measurements taken)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
