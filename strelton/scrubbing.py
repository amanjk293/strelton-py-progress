"""Secret scrubbing for event payloads.

The default policy is deliberately aggressive: anything that looks like a
credential is replaced with [Filtered] before an event leaves the process.
"""
from __future__ import annotations

import re
from typing import Any, List, Tuple

MASK = "[Filtered]"

# key-based redaction (substring match on the dict key, case-insensitive)
SENSITIVE_KEYS = [
    "password", "passwd", "pwd", "secret", "token", "api_key", "apikey",
    "access_key", "secret_key", "private_key", "authorization", "auth",
    "session", "cookie", "csrf", "credit_card", "card_number", "cvv",
    "ssn", "social_security", "bearer",
]

# value-based redaction: (name, compiled regex). group(0) is replaced.
DEFAULT_VALUE_PATTERNS: List[Tuple[str, "re.Pattern[str]"]] = [
    ("bearer", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9\-._~+/]+=*")),
    ("basic_auth", re.compile(r"(?i)\bBasic\s+[A-Za-z0-9+/]{8,}=*")),
    ("aws_access_key", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("slack_token", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("stripe_key", re.compile(r"\b(sk|pk|rk)_(live|test)_[A-Za-z0-9]{16,}\b")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("kv_secret", re.compile(
        r"(?i)\b(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|auth)\b"
        r"\s*[=:]\s*([^\s&,;'\"]+)")),
    ("url_password", re.compile(r"(?i)(://[^:/@\s]+:)([^@/\s]+)(@)")),
]


def _short(value: str, max_len: int = 256) -> str:
    return value if len(value) <= max_len else value[: max_len - 3] + "..."


def _key_is_sensitive(key: str) -> bool:
    low = str(key).lower()
    return any(marker in low for marker in SENSITIVE_KEYS)


def scrub_text(text: str, patterns=DEFAULT_VALUE_PATTERNS) -> str:
    if not isinstance(text, str):
        return text
    for name, rx in patterns:
        if name == "url_password":
            text = rx.sub(lambda m: m.group(1) + MASK + m.group(3), text)
        elif name == "kv_secret":
            text = rx.sub(lambda m: m.group(1) + "=" + MASK, text)
        else:
            text = rx.sub(MASK, text)
    return text


def scrub(value: Any, patterns=DEFAULT_VALUE_PATTERNS, _depth: int = 0) -> Any:
    """Recursively scrub a JSON-ish structure in place-safe fashion."""
    if _depth > 8:
        return value
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if _key_is_sensitive(k) and not isinstance(v, (dict, list)):
                out[k] = MASK
            else:
                out[k] = scrub(v, patterns, _depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [scrub(v, patterns, _depth + 1) for v in value]
    if isinstance(value, str):
        return scrub_text(value, patterns)
    return value


# High-signal literal credentials only. Used when scrubbing source context lines
# so we redact real token literals without mangling ordinary code assignments.
STRONG_PATTERNS = [p for p in DEFAULT_VALUE_PATTERNS if p[0] not in ("kv_secret", "url_password")]


def scrub_source_line(line: str) -> str:
    return scrub_text(line, STRONG_PATTERNS)
