#!/usr/bin/env python3


from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BOUNDARY_TEST = "tests/test_fuzz_robustness.py"
CLAIMS_TEST = "tests/test_claims.py"
PUBLIC_TEST = "tests/test_public_api.py"
INTEGRATION_TEST = "tests/test_integrations_real.py"
_COVERAGE_JSON = ROOT / ".ultimate-loop-coverage.json"
_SURFACE_SKIP = {
    "add_attachment",
    "add_breadcrumb",
    "azure_function_handler",
    "capture_check_in",
    "capture_checkin",
    "capture_exception",
    "clear_breadcrumbs",
    "clear_dedupe",
    "close",
    "configure_scope",
    "end_session",
    "flush",
    "flush_async",
    "init",
    "isolation",
    "isolation_scope",
    "lambda_handler",
    "new_scope",
    "new_trace",
    "scope",
    "start_replay",
    "start_session",
    "start_span",
    "start_transaction",
    "stop_replay",
}


@dataclass
class Station:
    name: str
    ok: bool
    seconds: float
    summary: str
    data: dict[str, Any] = field(default_factory=dict)


def _env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, ("packages", ".", env.get("PYTHONPATH", "")))
    )
    return env


def _run(
    command: list[str],
    *,
    timeout: float = 600.0,
    env: dict[str, str] | None = None,
) -> tuple[subprocess.CompletedProcess[str], float]:
    started = time.monotonic()
    result = subprocess.run(
        command,
        cwd=ROOT,
        env=env or _env(),
        text=True,
        capture_output=True,
        check=False,
        timeout=timeout,
    )
    return result, time.monotonic() - started


def _tail(text: str, limit: int = 1600) -> str:
    value = text.strip()
    return value[-limit:]


def _has_module(name: str, env: dict[str, str]) -> bool:
    result, _ = _run(
        [sys.executable, "-c", f"import {name}"],
        timeout=30,
        env=env,
    )
    return result.returncode == 0


def _coverage_payload() -> dict[str, Any]:
    if not _COVERAGE_JSON.is_file():
        return {}
    try:
        return json.loads(_COVERAGE_JSON.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _coverage_summary(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = payload if payload is not None else _coverage_payload()
    if not payload:
        return {}
    statements = covered = missing = 0
    files: list[dict[str, Any]] = []
    for name, info in payload.get("files", {}).items():
        if "/packages/strelton/" not in name and not name.startswith(
            "packages/strelton/"
        ):
            continue
        summary = info.get("summary", {})
        statements += int(summary.get("num_statements", 0))
        covered += int(summary.get("covered_lines", 0))
        missing += int(summary.get("missing_lines", 0))
        files.append(
            {
                "file": name,
                "missing": int(summary.get("missing_lines", 0)),
                "percent": round(float(summary.get("percent_covered", 0.0)), 2),
            }
        )
    files.sort(key=lambda item: (-item["missing"], item["file"]))
    percent = round((covered / statements) * 100.0, 2) if statements else 0.0
    return {
        "statements": statements,
        "covered": covered,
        "missing": missing,
        "percent": percent,
        "worst_files": files[:10],
    }


def _test_station(
    seed: int,
    *,
    include_integrations: bool,
    coverage: bool,
) -> Station:
    tests = [BOUNDARY_TEST, CLAIMS_TEST, PUBLIC_TEST]
    if include_integrations:
        tests.append(INTEGRATION_TEST)
    env = _env()
    env["STRELTON_FUZZ_SEED"] = str(seed)
    use_coverage = coverage and _has_module("coverage", env)
    if use_coverage:
        _COVERAGE_JSON.unlink(missing_ok=True)
        command = [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--branch",
            "--source=strelton",
            "-m",
            "pytest",
            "-q",
            *tests,
        ]
    else:
        command = [sys.executable, "-m", "pytest", "-q", *tests]
    result, seconds = _run(command, env=env)
    data: dict[str, Any] = {
        "seed": seed,
        "tests": tests,
        "coverage_enabled": use_coverage,
        "stdout_tail": _tail(result.stdout),
    }
    if use_coverage and result.returncode == 0:
        json_result, json_seconds = _run(
            [sys.executable, "-m", "coverage", "json", "-o", str(_COVERAGE_JSON)],
            env=env,
        )
        seconds += json_seconds
        if json_result.returncode != 0:
            data["coverage_error"] = _tail(json_result.stderr)
        else:
            data["coverage"] = _coverage_summary()
    summary = (
        f"{len(tests)} test file(s), seed {seed}, "
        f"coverage {data.get('coverage', {}).get('percent', 'n/a')}%"
    )
    return Station(
        "test",
        result.returncode == 0,
        round(seconds, 3),
        summary,
        data,
    )


def _public_surface(env: dict[str, str]) -> list[dict[str, Any]]:
    code = r"""
import inspect
import json
import strelton

items = []
for name in getattr(strelton, "__all__", []):
    value = getattr(strelton, name, None)
    if not inspect.isfunction(value):
        continue
    try:
        signature = inspect.signature(value)
    except (TypeError, ValueError):
        continue
    required = [
        parameter.name
        for parameter in signature.parameters.values()
        if parameter.default is parameter.empty
        and parameter.kind
        in (
            parameter.POSITIONAL_ONLY,
            parameter.POSITIONAL_OR_KEYWORD,
            parameter.KEYWORD_ONLY,
        )
    ]
    try:
        target = inspect.unwrap(value)
        source_file = inspect.getsourcefile(target)
        source_line = inspect.getsourcelines(target)[1]
    except (OSError, TypeError):
        source_file = None
        source_line = None
    items.append(
        {
            "name": name,
            "required": required,
            "file": source_file,
            "line": source_line,
        }
    )
print(json.dumps(items))
"""
    result, _ = _run([sys.executable, "-c", code], timeout=60, env=env)
    if result.returncode != 0:
        return []
    try:
        return json.loads(result.stdout)
    except ValueError:
        return []


def _surface_probe(env: dict[str, str]) -> list[dict[str, str]]:
    code = r"""
import json
import strelton

strelton.init(
    dsn="https://bra_surface_" + "f" * 24 + "@localhost/1",
    dry_run=True,
    handler=lambda event: None,
    environment="test",
    release="surface-probe",
)
skip = __SKIP__
failures = []
for name in getattr(strelton, "__all__", []):
    value = getattr(strelton, name, None)
    if not callable(value) or name in skip:
        continue
    try:
        import inspect

        signature = inspect.signature(value)
    except (TypeError, ValueError):
        continue
    required = [
        parameter.name
        for parameter in signature.parameters.values()
        if parameter.default is parameter.empty
        and parameter.kind
        in (
            parameter.POSITIONAL_ONLY,
            parameter.POSITIONAL_OR_KEYWORD,
            parameter.KEYWORD_ONLY,
        )
    ]
    if required:
        continue
    try:
        value()
    except BaseException as exc:
        failures.append(
            {"name": name, "error": type(exc).__name__, "message": str(exc)[:200]}
        )
strelton.close(0.1)
print(json.dumps(failures))
"""
    code = code.replace("__SKIP__", repr(sorted(_SURFACE_SKIP)))
    result, _ = _run([sys.executable, "-c", code], timeout=120, env=env)
    if result.returncode != 0:
        return [
            {
                "name": "<surface-probe>",
                "error": "ProcessError",
                "message": _tail(result.stderr),
            }
        ]
    try:
        return json.loads(result.stdout)
    except ValueError:
        return []


def _inspect_station() -> Station:
    started = time.monotonic()
    env = _env()
    entries = _public_surface(env)
    tests_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted((ROOT / "tests").glob("*.py"))
    )
    payload = _coverage_payload()
    executed: dict[str, set[int]] = {}
    for name, info in payload.get("files", {}).items():
        executed[str(Path(name).resolve())] = set(info.get("executed_lines", []))
    untested = []
    for entry in entries:
        source_file = entry.get("file")
        source_line = entry.get("line")
        if executed and source_file and source_line is not None:
            covered = source_line in executed.get(str(Path(source_file).resolve()), set())
        else:
            covered = entry["name"] in tests_text
        if not covered:
            untested.append(entry["name"])
    failures = _surface_probe(env)
    coverage = _coverage_summary(payload)
    seconds = time.monotonic() - started
    data = {
        "public_callables": len(entries),
        "untested_public": untested,
        "surface_failures": failures,
        "coverage": coverage,
    }
    summary = (
        f"{len(entries)} public callables, {len(untested)} untested, "
        f"{len(failures)} surface failure(s), "
        f"coverage {coverage.get('percent', 'n/a')}%"
    )
    return Station("inspect", not failures, round(seconds, 3), summary, data)


def _improve_station() -> Station:
    started = time.monotonic()
    env = _env()
    actions: list[str] = []
    errors: list[str] = []

    if shutil.which("ruff") or _has_module("ruff", env):
        command = (
            [sys.executable, "-m", "ruff", "check", "--fix", "."]
            if _has_module("ruff", env)
            else ["ruff", "check", "--fix", "."]
        )
        result, _ = _run(command, timeout=180, env=env)
        actions.append(f"ruff --fix exit {result.returncode}")
        if result.returncode not in (0, 1):
            errors.append(_tail(result.stderr or result.stdout))

    claims, _ = _run(
        [sys.executable, "tools/claims.py", "--write"],
        timeout=120,
        env=env,
    )
    actions.append(f"claims refresh exit {claims.returncode}")
    if claims.returncode:
        errors.append(_tail(claims.stderr or claims.stdout))

    conformance, _ = _run(
        [sys.executable, "tools/conformance.py"],
        timeout=120,
        env=env,
    )
    actions.append(f"conformance exit {conformance.returncode}")
    if conformance.returncode:
        errors.append(_tail(conformance.stderr or conformance.stdout))

    return Station(
        "improve",
        not errors,
        round(time.monotonic() - started, 3),
        "; ".join(actions),
        {"errors": errors},
    )


def _verify_station(*, run_mypy: bool) -> Station:
    started = time.monotonic()
    env = _env()
    errors: list[str] = []
    checks: list[str] = []

    claims, _ = _run(
        [sys.executable, "tools/claims.py", "--check"],
        timeout=120,
        env=env,
    )
    checks.append(f"claims {claims.returncode}")
    if claims.returncode:
        errors.append(_tail(claims.stdout or claims.stderr))

    if _has_module("ruff", env):
        ruff, _ = _run(
            [sys.executable, "-m", "ruff", "check", "."],
            timeout=180,
            env=env,
        )
        checks.append(f"ruff {ruff.returncode}")
        if ruff.returncode:
            errors.append(_tail(ruff.stdout or ruff.stderr))

    if run_mypy and _has_module("mypy", env):
        mypy, _ = _run(
            [sys.executable, "-m", "mypy", "packages/strelton"],
            timeout=300,
            env=env,
        )
        checks.append(f"mypy {mypy.returncode}")
        if mypy.returncode:
            errors.append(_tail(mypy.stdout or mypy.stderr))

    return Station(
        "verify",
        not errors,
        round(time.monotonic() - started, 3),
        "; ".join(checks),
        {"errors": errors},
    )


def _regressions(
    previous: dict[str, Any] | None,
    current: dict[str, Any],
) -> list[str]:
    if not previous:
        return []
    problems: list[str] = []
    old_coverage = previous.get("coverage", {})
    new_coverage = current.get("coverage", {})
    old_percent = float(old_coverage.get("percent", 0.0))
    new_percent = float(new_coverage.get("percent", 0.0))
    if new_percent + 0.25 < old_percent:
        problems.append(f"coverage fell {old_percent:.2f}% -> {new_percent:.2f}%")
    old_untested = len(previous.get("untested_public", []))
    new_untested = len(current.get("untested_public", []))
    if new_untested > old_untested:
        problems.append(f"untested public callables grew {old_untested} -> {new_untested}")
    return problems


def _write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="strelton-ultimate-loop",
        description="Run test, inspect, improve and verify cycles for the SDK boundaries.",
    )
    parser.add_argument("--cycles", type=int, default=3)
    parser.add_argument("--seed", type=int, default=20261213)
    parser.add_argument("--include-integrations", action="store_true")
    parser.add_argument("--no-coverage", action="store_true")
    parser.add_argument("--mypy", action="store_true")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args(argv)
    if args.cycles < 1:
        parser.error("--cycles must be at least 1")

    report: dict[str, Any] = {
        "seed": args.seed,
        "cycles_requested": args.cycles,
        "cycles": [],
        "ok": True,
    }
    previous_inspect: dict[str, Any] | None = None
    for cycle in range(1, args.cycles + 1):
        seed = args.seed + cycle - 1
        print(f"ultimate loop {cycle}/{args.cycles}: seed={seed}", flush=True)
        test = _test_station(
            seed,
            include_integrations=args.include_integrations,
            coverage=not args.no_coverage,
        )
        print(f"  test: {test.summary} ({test.seconds:.2f}s)", flush=True)
        if not test.ok:
            print(_tail(test.data.get("stdout_tail", "")), file=sys.stderr)
            report["ok"] = False
            report["cycles"].append(
                {"cycle": cycle, "seed": seed, "stations": [asdict(test)]}
            )
            break

        inspect = _inspect_station()
        print(f"  inspect: {inspect.summary} ({inspect.seconds:.2f}s)", flush=True)
        problems = _regressions(previous_inspect, inspect.data)
        if problems:
            print("  regression: " + "; ".join(problems), file=sys.stderr)
            if args.strict:
                report["ok"] = False
                report["cycles"].append(
                    {
                        "cycle": cycle,
                        "seed": seed,
                        "stations": [asdict(test), asdict(inspect)],
                        "regressions": problems,
                    }
                )
                break
        previous_inspect = inspect.data

        improve = _improve_station()
        print(f"  improve: {improve.summary} ({improve.seconds:.2f}s)", flush=True)
        verify = _verify_station(run_mypy=args.mypy)
        print(f"  verify: {verify.summary} ({verify.seconds:.2f}s)", flush=True)
        cycle_report = {
            "cycle": cycle,
            "seed": seed,
            "stations": [
                asdict(test),
                asdict(inspect),
                asdict(improve),
                asdict(verify),
            ],
            "regressions": problems,
        }
        report["cycles"].append(cycle_report)
        if not improve.ok or not verify.ok:
            report["ok"] = False
            break

    if args.json_out is not None:
        _write_report(args.json_out, report)
        print(f"report: {args.json_out}")
    _COVERAGE_JSON.unlink(missing_ok=True)
    if report["ok"]:
        print(f"ultimate loop passed {len(report['cycles'])} cycle(s)")
        return 0
    print("ultimate loop failed", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
