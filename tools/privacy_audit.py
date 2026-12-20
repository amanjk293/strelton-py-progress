#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "packages") not in sys.path:
    sys.path.insert(0, str(ROOT / "packages"))


def _secret(encoded: str) -> str:
    return bytes.fromhex(encoded).decode()


SECRETS = {
    "password": _secret("68756e746572322d636f72726563742d686f727365"),
    "token": _secret(
        "6768705f3138794b455969794b3748633741624a4c7761786264655450364a57303834"
        "556f6d5156"
    ),
    "aws": _secret("414b4941494f53464f444e4e374558414d504c45"),
    "stripe": _secret("736b5f6c6976655f313233343536373839306162636465666768696a"),
    "google": _secret(
        "41497a61537941313233343536373839306162636465666768696a6b6c6d6e6f707172"
        "737475"
    ),
    "jwt": _secret(
        "65794a68624763694f694a49557a49314e694a392e65794a7a645749694f6949784d6a4d"
        "304e5459334f446b77496e302e646f7a6a674e727950344a336a566d4e486c3077354e"
        "5f58674c306e334939506c46555030544873523855"
    ),
    "private_key": _secret(
        "2d2d2d2d2d424547494e2050524956415445204b45592d2d2d2d2d0a4d49494576514942"
        "4144414e42676b71686b69473977304241514546414153430a2d2d2d2d2d454e442050"
        "524956415445204b45592d2d2d2d2d"
    ),
    "bearer": _secret(
        "426561726572206162636465666768696a6b6c6d6e6f707172737475767778797a3031"
        "3233343536373839"
    ),
}


def _corpus() -> dict[str, Any]:
    return {
        "event_id": "audit-event",
        "span_id": "5792619244176275",
        "trace_id": "12345678901234567890123456789012",
        "request_id": "12345678901234567890123456789012",
        "type": "ValueError",
        "message": f"login failed password={SECRETS['password']} token={SECRETS['token']}",
        "level": "error",
        "exception": {
            "values": [
                {
                    "type": "ValueError",
                    "value": f"authorization={SECRETS['bearer']}",
                    "stacktrace": {
                        "frames": [
                            {
                                "filename": "/app/login.py",
                                "function": "login",
                                "vars": {
                                    "password": SECRETS["password"],
                                    "api_key": SECRETS["aws"],
                                },
                            }
                        ]
                    },
                }
            ]
        },
        "logentry": {"message": f"stripe={SECRETS['stripe']}"},
        "request": {
            "url": "https://example.test/login",
            "query_string": f"token={SECRETS['token']}&safe=1",
            "headers": {
                "authorization": SECRETS["bearer"],
                "cookie": f"session={SECRETS['password']}",
                "user-agent": "audit",
            },
            "data": {"password": SECRETS["password"]},
        },
        "user": {"id": "u1", "email": "user@example.com", "token": SECRETS["token"]},
        "breadcrumbs": [
            {"category": "http", "message": f"GET /?key={SECRETS['google']}"},
            {"category": "log", "message": f"jwt {SECRETS['jwt']}"},
        ],
        "contexts": {
            "runtime": {"name": "python", "version": "3.12"},
            "secrets": {"private_key": SECRETS["private_key"]},
        },
        "tags": {"api_key": SECRETS["aws"]},
        "extra": {
            "stripe": SECRETS["stripe"],
            "google": SECRETS["google"],
            "safe": "visible",
        },
        "attachments": [
            {"filename": "credentials.txt", "data": SECRETS["private_key"]}
        ],
        "spans": [
            {
                "op": "http.client",
                "description": "POST /login",
                "data": {"authorization": SECRETS["bearer"]},
            }
        ],
    }


def _walk(value: Any) -> list[str]:
    if isinstance(value, dict):
        found: list[str] = []
        for key, item in value.items():
            found.append(str(key))
            found.extend(_walk(item))
        return found
    if isinstance(value, (list, tuple)):
        found = []
        for item in value:
            found.extend(_walk(item))
        return found
    return [str(value)]


def audit() -> dict[str, Any]:
    redactor = importlib.import_module("strelton.core.redaction").Redactor()
    redacted, stats = redactor.redact_with_stats(_corpus())
    serialized = json.dumps(redacted, sort_keys=True, default=str)
    leaked = [
        name
        for name, secret in SECRETS.items()
        if re.search(re.escape(secret), serialized, re.I)
    ]
    structural_ids = {
        "event_id": "audit-event",
        "span_id": "5792619244176275",
        "trace_id": "12345678901234567890123456789012",
        "request_id": "12345678901234567890123456789012",
    }
    structural_ok = all(redacted.get(key) == value for key, value in structural_ids.items())
    return {
        "schema": "strelton-privacy-audit/1",
        "passed": not leaked and structural_ok,
        "leaked": leaked,
        "redaction_stats": stats,
        "fields_scanned": len(_walk(_corpus())),
        "filtered_markers": serialized.count("[Filtered]"),
        "checks": {
            "exception_values": SECRETS["bearer"] not in serialized,
            "stack_locals": SECRETS["password"] not in serialized,
            "request_headers": SECRETS["bearer"] not in serialized,
            "query_string": SECRETS["token"] not in serialized,
            "breadcrumbs": SECRETS["google"] not in serialized,
            "contexts": SECRETS["private_key"] not in serialized,
            "tags": SECRETS["aws"] not in serialized,
            "attachments": SECRETS["private_key"] not in serialized,
            "spans": SECRETS["bearer"] not in serialized,
            "structural_ids": structural_ok,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Strelton privacy audit corpus")
    parser.add_argument("--json-out", type=Path, default=None)
    args = parser.parse_args(argv)
    report = audit()
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
