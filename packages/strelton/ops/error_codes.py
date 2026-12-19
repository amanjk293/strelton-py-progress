
from __future__ import annotations

from typing import Any

DOCS = "https://docs.strelton.invalid/errors/"

CODES: dict[str, dict[str, str]] = {
    "STR-1001": {
        "title": "Invalid or missing DSN",
        "fix": "Pass a DSN like https://bra_test_<key>@host/1 or set STRELTON_DSN.",
    },
    "STR-1002": {
        "title": "Invalid sampling option",
        "fix": "Use a number between 0.0 and 1.0 for sample_rate and traces_sample_rate.",
    },
    "STR-1003": {
        "title": "Unknown profile",
        "fix": "Use profile='strict', 'recommended', 'minimal', 'latency' or 'throughput'.",
    },
    "STR-1004": {
        "title": "Ingest host unreachable",
        "fix": "Check DNS, TLS and firewall rules; run `strelton doctor`.",
    },
    "STR-1005": {
        "title": "Queue overflow",
        "fix": "Enable spool_on_overflow or raise max_queue.",
    },
    "STR-1006": {
        "title": "Unexpected network connection",
        "fix": "Only the configured DSN host may be contacted; remove the other client.",
    },
}


def explain_code(code: str) -> dict[str, Any]:
    key = str(code).strip().upper()
    entry = CODES.get(key)
    if entry is None:
        raise KeyError(f"unknown diagnostic code: {code}")
    return {
        "code": key,
        "title": entry["title"],
        "fix": entry["fix"],
        "docs": DOCS + key.lower(),
    }

__all__ = ['CODES', 'DOCS', 'explain_code']
