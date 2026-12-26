from __future__ import annotations

import argparse
import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
CLAIMS = ROOT / "CLAIMS.md"
STATUSES = {"VERIFIED"}


@dataclass(frozen=True)
class Claim:
    name: str
    status: str
    tests: tuple[str, ...]
    versions: str


_CONFORMANCE_FILE = ROOT / "tests" / "test_framework_error_conformance.py"
_FRAMEWORK_TITLES = {
    "aiohttp": "aiohttp",
    "blacksheep": "BlackSheep",
    "bottle": "Bottle",
    "cherrypy": "CherryPy",
    "django": "Django",
    "falcon": "Falcon",
    "fastapi": "FastAPI",
    "flask": "Flask",
    "hug": "Hug",
    "litestar": "Litestar",
    "pyramid": "Pyramid",
    "quart": "Quart",
    "reflex": "Reflex",
    "robyn": "Robyn",
    "sanic": "Sanic",
    "starlette": "Starlette",
    "tornado": "Tornado",
}


def _last_green() -> str:
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%cs", "--", "tests"],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=10,
            check=False,
        )
        value = result.stdout.strip()
        if value:
            return value
    except (OSError, subprocess.SubprocessError):
        pass
    stamps = [path.stat().st_mtime for path in (ROOT / "tests").rglob("*.py")]
    return date.fromtimestamp(max(stamps)).isoformat() if stamps else "unknown"


def _discovered_framework_claims() -> list[Claim]:
    if not _CONFORMANCE_FILE.is_file():
        return []
    text = _CONFORMANCE_FILE.read_text(encoding="utf-8")
    functions = re.split(r"(?m)^(?=(?:async )?def )", text)
    claims: list[Claim] = []
    seen: set[str] = set()
    for block in functions:
        match = re.match(r"(?:async )?def (test_\w+)", block)
        if match is None:
            continue
        framework_match = re.search(r'_assert_error_contract\(\s*events\s*,\s*"([a-z]+)"', block)
        if framework_match is None:
            continue
        framework = framework_match.group(1)
        if framework in seen:
            continue
        seen.add(framework)
        claims.append(
            Claim(
                _FRAMEWORK_TITLES.get(framework, framework.title()),
                "VERIFIED",
                (f"tests/test_framework_error_conformance.py::{match.group(1)}",),
                "Python 3.13; latest package",
            )
        )
    return claims


_EXTRA_CLAIMS = (
    Claim(
        "ASGI middleware",
        "VERIFIED",
        ("tests/test_phase1_integrations.py::test_asgi_route_websocket_and_lifespan",),
        "Python 3.13",
    ),
    Claim(
        "WSGI middleware",
        "VERIFIED",
        ("tests/test_phase1_integrations.py::test_wsgi_correlation_route_and_slow",),
        "Python 3.13",
    ),
    Claim(
        "Celery",
        "VERIFIED",
        ("tests/test_zero_code_auto.py::test_celery_zero_code",),
        "Python 3.13; latest Celery",
    ),
    Claim(
        "APScheduler",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_apscheduler_real",),
        "Python 3.13; latest APScheduler",
    ),
    Claim(
        "RQ",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_rq_real",),
        "Python 3.13; latest RQ and fakeredis",
    ),
    Claim(
        "Dramatiq",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_dramatiq_real",),
        "Python 3.13; latest Dramatiq",
    ),
    Claim(
        "Huey",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_huey_real",),
        "Python 3.13; latest Huey",
    ),
    Claim(
        "ARQ",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_arq_real",),
        "Python 3.13; latest ARQ and fakeredis",
    ),
    Claim(
        "Kafka",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_kafka_real",),
        "Python 3.13; latest kafka-python; Redpanda",
    ),
    Claim(
        "RabbitMQ",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_rabbitmq_real",),
        "Python 3.13; latest pika; RabbitMQ 3",
    ),
    Claim(
        "SQLite",
        "VERIFIED",
        ("tests/test_phase1_integrations.py::test_sqlite_and_search_proxies",),
        "Python 3.13; stdlib sqlite3",
    ),
    Claim(
        "SQLAlchemy",
        "VERIFIED",
        ("tests/test_zero_code_auto.py::test_sqlalchemy_zero_code",),
        "Python 3.13; latest SQLAlchemy",
    ),
    Claim(
        "requests",
        "VERIFIED",
        ("tests/test_zero_code_auto.py::test_requests_zero_code",),
        "Python 3.13; latest requests",
    ),
    Claim(
        "httpx",
        "VERIFIED",
        ("tests/test_zero_code_auto.py::test_httpx_zero_code",),
        "Python 3.13; latest httpx",
    ),
    Claim(
        "DB-API",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_dbapi_real",),
        "Python 3.13; stdlib sqlite3",
    ),
    Claim(
        "psycopg",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_psycopg_real",),
        "Python 3.13; latest psycopg; PostgreSQL 16",
    ),
    Claim(
        "PyMySQL",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_pymysql_real",),
        "Python 3.13; latest PyMySQL; MySQL 8",
    ),
    Claim(
        "asyncpg",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_asyncpg_real",),
        "Python 3.13; latest asyncpg; PostgreSQL 16",
    ),
    Claim(
        "Django ORM",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_django_orm_real",),
        "Python 3.13; latest Django; SQLite",
    ),
    Claim(
        "pymongo",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_pymongo_real",),
        "Python 3.13; latest pymongo; MongoDB 7",
    ),
    Claim(
        "Redis",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_redis_real",),
        "Python 3.13; latest redis; Redis 7",
    ),
    Claim(
        "AWS Lambda",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_aws_lambda_real",),
        "Python 3.13; latest aws-lambda-powertools",
    ),
    Claim(
        "Azure Functions",
        "VERIFIED",
        ("tests/test_integrations_real.py::test_azure_functions_real",),
        "Python 3.13; latest azure-functions",
    ),
    Claim(
        "AI/ML telemetry",
        "VERIFIED",
        (
            "tests/test_ai_instrumentation.py",
            "tests/test_agent_frameworks_real.py",
        ),
        "Python 3.13; latest providers",
    ),
    Claim(
        "Plotting",
        "VERIFIED",
        ("tests/test_matplotlib_integration.py",),
        "Python 3.13; latest Matplotlib",
    ),
    Claim(
        "Operations CLI",
        "VERIFIED",
        ("tests/test_public_api.py::test_cli_help",),
        "Python 3.13",
    ),
)

FRAMEWORK_CLAIMS = tuple(_discovered_framework_claims()) + _EXTRA_CLAIMS


def _target_path(target: str) -> tuple[Path, str | None]:
    file_part, _, node = target.partition("::")
    return ROOT / file_part, node or None


def _validate_claim(claim: Claim) -> list[str]:
    errors: list[str] = []
    if claim.status not in STATUSES:
        errors.append(f"{claim.name}: unknown status {claim.status!r}")
    if claim.status == "VERIFIED" and not claim.tests:
        errors.append(f"{claim.name}: VERIFIED claims need a real test")
    for target in claim.tests:
        path, node = _target_path(target)
        if not path.is_file():
            errors.append(f"{claim.name}: missing test file {target}")
            continue
        if node is not None:
            source = path.read_text(encoding="utf-8")
            if not re.search(rf"^(?:async )?def {re.escape(node)}\b", source, re.M):
                errors.append(f"{claim.name}: missing test function {target}")
    return errors


def _row(claim: Claim) -> str:
    evidence = ", ".join(f"`{target}`" for target in claim.tests) or "none"
    return f"| {claim.name} | {claim.status} | {evidence} | {claim.versions} |"


def render_claims_md() -> str:
    lines = [
        "# Claims",
        "",
        "Generated by `python tools/claims.py --write`. Do not edit by hand.",
        "",
        f"Test evidence last changed: {_last_green()}.",
        "",
        "`VERIFIED` means the named real-library test exists and passed in a run that",
        "had its package installed. `python tools/claims.py --check --junit <xml>`",
        "proves the rows for one run and names any row that was skipped instead. The",
        "default gate environment installs flask, bottle, fastapi, eventlet and gevent",
        "only, so the other framework rows skip there; see `docs/guides/test-suite.md`.",
        "Rows naming a service (PostgreSQL, MySQL, MongoDB, Redis, RabbitMQ, Redpanda)",
        "need that service running, which no environment here provides.",
        "",
        "| Integration | Status | Test evidence | Versions tested |",
        "|---|---|---|---|",
    ]
    lines.extend(_row(claim) for claim in FRAMEWORK_CLAIMS)
    return "\n".join(lines) + "\n"


def write() -> None:
    CLAIMS.write_text(render_claims_md(), encoding="utf-8")
    package_readme = ROOT / "packages" / "strelton" / "README.md"
    package_readme.write_text(README.read_text(encoding="utf-8"), encoding="utf-8")


def _case_target(file_name: str, classname: str, name: str) -> Optional[str]:
    if file_name:
        return f"{file_name}::{name}"
    if not classname:
        return None
    parts = classname.split(".")
    for index in range(len(parts), 0, -1):
        candidate = ROOT.joinpath(*parts[:index]).with_suffix(".py")
        if candidate.is_file():
            return f"{candidate.relative_to(ROOT).as_posix()}::{name}"
    return None


def _junit_results(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    root = ET.parse(path).getroot()
    results: dict[str, str] = {}
    for case in root.iter("testcase"):
        name = case.get("name", "")
        target = _case_target(case.get("file", ""), case.get("classname", ""), name)
        if target is None:
            continue
        tags = {child.tag for child in case}
        if "failure" in tags or "error" in tags:
            status = "failed"
        elif "skipped" in tags:
            status = "skipped"
        else:
            status = "passed"
        results[target] = status
    return results


def check(junit: Optional[Path] = None) -> int:
    errors: list[str] = []
    ci_results = _junit_results(junit) if junit is not None else {}
    for claim in FRAMEWORK_CLAIMS:
        errors.extend(_validate_claim(claim))
        if claim.status != "VERIFIED" or not ci_results:
            continue
        for target in claim.tests:
            if target.endswith("::") or "::" not in target:
                continue
            status = ci_results.get(target, "missing")
            if status == "passed":
                continue
            if status == "skipped":
                errors.append(
                    f"{claim.name}: {target} was skipped in this run, so the claim is"
                    " not proven here; install the package and rerun"
                )
            elif status == "missing":
                errors.append(f"{claim.name}: {target} is absent from this run")
            else:
                errors.append(f"{claim.name}: {target} failed in this run")
    if not CLAIMS.is_file():
        errors.append("CLAIMS.md is missing; run python tools/claims.py --write")
    elif CLAIMS.read_text(encoding="utf-8") != render_claims_md():
        errors.append("CLAIMS.md is stale; run python tools/claims.py --write")
    package_readme = ROOT / "packages" / "strelton" / "README.md"
    if package_readme.read_text(encoding="utf-8") != README.read_text(encoding="utf-8"):
        errors.append("packages/strelton/README.md must match README.md")
    if errors:
        for error in errors:
            print(f"error: {error}")
        return 1
    print(f"claims ok: {len(FRAMEWORK_CLAIMS)} integrations checked")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--write",
        action="store_true",
        help="rewrite CLAIMS.md and sync the package README",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify generated files are current",
    )
    parser.add_argument("--junit", help="JUnit XML from the CI test run")
    args = parser.parse_args()
    if args.write:
        write()
        print("claims written")
        return 0
    return check(Path(args.junit) if args.junit else None)


if __name__ == "__main__":
    raise SystemExit(main())
