from __future__ import annotations

import base64
import binascii
import hashlib
import ipaddress
import math
import re
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Any, Optional

_MARKER = "[Filtered]"
_VALUE_CACHE_LIMIT = 2048
_TRUNCATED = "...[truncated]"
_MAX_STRING = 4096
_MAX_SCAN = 32768
_MAX_DEPTH = 8
_MAX_ITEMS = 200
_BUDGET_SECONDS = 0.05

_URL_SECRET_PARAM = re.compile(
    r"(?<=[?&])(key|apikey|api_key|api-key|auth|authorization|authkey|auth_key|sig|signature|"
    r"token|access_token|id_token|refresh_token|secret|client_secret|password|passwd|pwd|pass|"
    r"subscription[-_]key|sharedaccesskey|sas)"
    r"\s*=\s*([^&\s#\"']+)",
    re.I,
)
_PARAM_KEYS = frozenset({"args", "bindings", "binds", "parameters", "params", "values"})
_VALUE_SAFE_KEYS = frozenset(
    {
        "arch",
        "build",
        "compiler",
        "correlationid",
        "eventid",
        "eventtype",
        "family",
        "implementation",
        "kernelversion",
        "mechanism",
        "messageid",
        "model",
        "parentspanid",
        "pid",
        "process",
        "processid",
        "processorcount",
        "replayid",
        "requestid",
        "sdk",
        "spanid",
        "timestamp",
        "traceid",
        "transactionsource",
        "version",
    }
)

_SAFE_STRUCTURAL_KEYS = frozenset(
    {
        "dist",
        "correlationid",
        "environment",
        "eventid",
        "eventtype",
        "frames",
        "level",
        "mechanism",
        "messageid",
        "parentspanid",
        "platform",
        "process",
        "release",
        "replayid",
        "requestid",
        "spanid",
        "traceid",
        "sdk",
        "servername",
        "sid",
        "stacktrace",
        "timestamp",
        "transaction",
        "transactionsource",
        "type",
    }
)

_DEFAULT_DENY_KEYS = frozenset(
    {
        "accountnumber",
        "accesstoken",
        "aadhaar",
        "apikey",
        "auth",
        "authorization",
        "bankaccount",
        "bearer",
        "cardnumber",
        "clientsecret",
        "connectionstring",
        "connstr",
        "cookie",
        "csrf",
        "creditcard",
        "cvc",
        "cvv",
        "dsn",
        "encryptionkey",
        "hmac",
        "idtoken",
        "jwt",
        "key",
        "mfa",
        "otp",
        "pan",
        "pass",
        "password",
        "passwd",
        "pin",
        "privatekey",
        "pwd",
        "refreshtoken",
        "routingnumber",
        "secret",
        "secretkey",
        "securitycode",
        "session",
        "signature",
        "sessionid",
        "setcookie",
        "ssn",
        "token",
        "totp",
        "upi",
        "iban",
        "xsrf",
    }
)

_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
    re.S,
)
_PRIVATE_KEY_PARTIAL = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[A-Za-z0-9+/=]*",
)
_JWT = re.compile(r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}")
_AUTH = re.compile(
    r"(bearer|basic)(?:\s*[:=]\s*|\s+)[A-Za-z0-9._~+/=-]{8,}", re.I
)
_GITHUB = re.compile(r"(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})")
_AWS = re.compile(r"(?:AKIA|ASIA)[A-Z0-9]{16}")
_SLACK = re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")
_STRIPE = re.compile(r"(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}")
_GOOGLE = re.compile(r"AIza[0-9A-Za-z_-]{35}")
_PLATFORM_TOKENS = re.compile(
    r"glpat-[A-Za-z0-9_-]{20,}"
    r"|npm_[A-Za-z0-9]{30,}"
    r"|SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}"
    r"|sk-ant-[A-Za-z0-9_-]{20,}"
    r"|hf_[A-Za-z0-9]{30,}"
    r"|(?<![A-Za-z0-9])sk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])shp(?:at|ss|ca|pa)_[0-9a-fA-F]{32}"
    r"|(?<![A-Za-z0-9])glptt-[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])lin_api_[A-Za-z0-9]{40}"
    r"|(?<![A-Za-z0-9])hv[bsr]\.[A-Za-z0-9_-]{24,}"
    r"|(?<![A-Za-z0-9])dp\.(?:st|pt|ct)\.[A-Za-z0-9_-]{40,}"
    r"|(?<![A-Za-z0-9])PMAK-[A-Za-z0-9]{20,}"
    r"|(?<![A-Za-z0-9])pscale_(?:tkn|pw|oauth)_[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])sbp_[0-9a-f]{40}"
    r"|(?<![A-Za-z0-9])dop_v1_[0-9a-fA-F]{64}"
    r"|(?<![A-Za-z0-9])atlasv1\.[A-Za-z0-9_-]{40,}"
    r"|(?<![A-Za-z0-9])pul-[0-9a-f]{40}"
    r"|(?<![A-Za-z0-9])key-[0-9a-f]{32}"
    r"|(?<![A-Za-z0-9])SK[0-9a-fA-F]{32}(?![A-Za-z0-9])"
    r"|(?<![A-Za-z0-9])whsec_[A-Za-z0-9]{24,}"
    r"|(?<![A-Za-z0-9])pypi-(?=[A-Za-z0-9_-]*[A-Z])[A-Za-z0-9_-]{40,}"
    r"|(?<![A-Za-z0-9])dckr_pat_[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])glsa_[A-Za-z0-9]{32}"
    r"|(?<![A-Za-z0-9])HRKU-[A-Za-z0-9-]{20,}"
    r"|(?<![A-Za-z0-9])ATBB[A-Za-z0-9]{28,}"
    r"|(?<![A-Za-z0-9])sq0atp-[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])nfp_[A-Za-z0-9]{30,}"
    r"|(?<![A-Za-z0-9])ntn_[A-Za-z0-9]{40,}"
    r"|(?<![A-Za-z0-9])secret_[A-Za-z0-9]{43}(?![A-Za-z0-9])"
    r"|(?<![A-Za-z0-9])xapp-\d+-[A-Za-z0-9-]{10,}"
)
_TELEGRAM = re.compile(r"(?<![0-9A-Za-z])\d{8,10}:[A-Za-z0-9_-]{35}(?![0-9A-Za-z])")
_WEBHOOKS = re.compile(
    r"https?://(?:[A-Za-z0-9-]+\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+"
    r"|https?://hooks\.slack\.com/(?:services|workflows)/[A-Za-z0-9/_-]+"
)
_KEY_NAME = (
    r"(?:password|passwd|pwd|pass|secret|token|api[_-]?key|apikey|"
    r"access[_-]?token|refresh[_-]?token|client[_-]?secret|"
    r"private[_-]?key|authorization|cookie|set-cookie|signature|sig)"
)
_KEY_VALUE = re.compile(
    rf"(?<![A-Za-z0-9])((?:[A-Za-z0-9]{{1,24}}[_.\-])*{_KEY_NAME})\b"
    r"\s*[:=]\s*[\"']?([^\s,;&\"']+)",
    re.I,
)
_COOKIE_PAIR = re.compile(
    r"(?i)((?:^|[;,]\s*)(?:[A-Za-z0-9_.\-]{0,20}"
    r"(?:sid|sess|session|token|auth|jwt|secret|key|login|user|pass|csrf|xsrf)"
    r"[A-Za-z0-9_.\-]{0,12})\s*=\s*)([^;,\s]+)"
)
_CLI_FLAG = re.compile(
    r"(?i)(?<![\w-])(--?[a-z0-9\-]*(?:token|secret|password|passwd|pwd|apikey|api-key"
    r"|sig|signature|auth|credential)[a-z0-9\-]*)(\s+|=)([^\s\"']+)"
)
_DIGEST_RESPONSE = re.compile(r'(?i)(\bresponse\s*=\s*")([0-9a-f]{32,64})(")')
_AZURE_ACCOUNT_KEY = re.compile(r"(?<=AccountKey=)[A-Za-z0-9+/]{40,}={0,2}")
_JSON_SECRET_VALUE = re.compile(
    r"(\"(?:[^\"]*?(?<![A-Za-z])(?:password|passwd|pwd|secret|token|api[_-]?key|"
    r"apikey|access[_-]?key|private[_-]?key|client[_-]?secret|credential|"
    r"authorization|cookie|session)s?(?![A-Za-z])[^\"]*)\"\s*:\s*)"
    r"\"(?:[^\"\\]|\\.)*\"",
    re.I,
)
_REPR_SECRET_VALUE = re.compile(
    r"('(?:[^']*?(?<![A-Za-z])(?:password|passwd|pwd|secret|token|api[_-]?key|"
    r"apikey|access[_-]?key|private[_-]?key|client[_-]?secret|credential|"
    r"authorization|cookie|session)s?(?![A-Za-z])[^']*)'\s*:\s*)"
    r"'(?:[^'\\]|\\.)*'",
    re.I,
)
_BASE64_BLOB = re.compile(
    r"(?<![A-Za-z0-9+/_-])[A-Za-z0-9+/_-]{30,8192}={0,2}(?![A-Za-z0-9+/=_-])"
)
_URLSAFE_TO_STD = str.maketrans("-_", "+/")
_SECRET_PATTERNS = (
    _PRIVATE_KEY,
    _JWT,
    _GITHUB,
    _AWS,
    _SLACK,
    _STRIPE,
    _GOOGLE,
    _PLATFORM_TOKENS,
    _TELEGRAM,
    _KEY_VALUE,
    _JSON_SECRET_VALUE,
)
_SENSITIVE_SOURCES = (
    "frames",
    "exception",
    "extra",
    "breadcrumbs",
    "request",
    "contexts",
    "tags",
    "user",
    "scope",
    "attachments",
)
_SENSITIVE_HINTS = (
    "pass",
    "pwd",
    "secret",
    "token",
    "apikey",
    "authorization",
    "cookie",
    "session",
    "privatekey",
    "card",
    "ssn",
    "pin",
    "otp",
    "credential",
    "bearer",
    "signature",
    "hmac",
)
_STRONG_SENSITIVE_HINTS = (
    "pass",
    "pwd",
    "secret",
    "token",
    "apikey",
    "authorization",
    "cookie",
    "session",
    "privatekey",
    "credential",
)
_CAMEL_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")
_KEY_SEPARATOR = re.compile(r"[^a-z0-9]+")
_STRUCTURAL_ID = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_STRUCTURAL_SECRET_SOURCE = (
    r"eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}"
    r"|(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,}"
    r"|(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"
    r"|AIza[0-9A-Za-z_-]{35}"
    r"|glpat-[A-Za-z0-9_-]{20,}"
    r"|npm_[A-Za-z0-9]{30,}"
    r"|SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,}"
    r"|sk-ant-[A-Za-z0-9_-]{20,}"
    r"|hf_[A-Za-z0-9]{30,}"
    r"|(?<![A-Za-z0-9])sk-(?:proj-|svcacct-|admin-)?[A-Za-z0-9_-]{20,}"
    r"|(?<![0-9A-Za-z])\d{8,10}:[A-Za-z0-9_-]{35}(?![0-9A-Za-z])"
    r"|https?://(?:[A-Za-z0-9-]+\.)?discord(?:app)?\.com/api/webhooks/\d+/[A-Za-z0-9_-]+"
    r"|https?://hooks\.slack\.com/(?:services|workflows)/[A-Za-z0-9/_-]+"
    r"|(?<![A-Za-z0-9])shp(?:at|ss|ca|pa)_[0-9a-fA-F]{32}"
    r"|(?<![A-Za-z0-9])glptt-[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])lin_api_[A-Za-z0-9]{40}"
    r"|(?<![A-Za-z0-9])hv[bsr]\.[A-Za-z0-9_-]{24,}"
    r"|(?<![A-Za-z0-9])dp\.(?:st|pt|ct)\.[A-Za-z0-9_-]{40,}"
    r"|(?<![A-Za-z0-9])PMAK-[A-Za-z0-9]{20,}"
    r"|(?<![A-Za-z0-9])pscale_(?:tkn|pw|oauth)_[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])sbp_[0-9a-f]{40}"
    r"|(?<![A-Za-z0-9])dop_v1_[0-9a-fA-F]{64}"
    r"|(?<![A-Za-z0-9])atlasv1\.[A-Za-z0-9_-]{40,}"
    r"|(?<![A-Za-z0-9])pul-[0-9a-f]{40}"
    r"|(?<![A-Za-z0-9])key-[0-9a-f]{32}"
    r"|(?<![A-Za-z0-9])SK[0-9a-fA-F]{32}(?![A-Za-z0-9])"
    r"|(?<![A-Za-z0-9])whsec_[A-Za-z0-9]{24,}"
    r"|(?<![A-Za-z0-9])pypi-(?=[A-Za-z0-9_-]*[A-Z])[A-Za-z0-9_-]{40,}"
    r"|(?<![A-Za-z0-9])dckr_pat_[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])glsa_[A-Za-z0-9]{32}"
    r"|(?<![A-Za-z0-9])HRKU-[A-Za-z0-9-]{20,}"
    r"|(?<![A-Za-z0-9])ATBB[A-Za-z0-9]{28,}"
    r"|(?<![A-Za-z0-9])sq0atp-[A-Za-z0-9_-]{20,}"
    r"|(?<![A-Za-z0-9])nfp_[A-Za-z0-9]{30,}"
    r"|(?<![A-Za-z0-9])ntn_[A-Za-z0-9]{40,}"
    r"|(?<![A-Za-z0-9])secret_[A-Za-z0-9]{43}(?![A-Za-z0-9])"
    r"|(?<![A-Za-z0-9])xapp-\d+-[A-Za-z0-9-]{10,}"
    r"|(?:bearer|basic)[:=][A-Za-z0-9._~+/=-]{8,}"
)
# Only consulted for values that already look like an ID under a sensitive key, so it is
# compiled on first use: this alternation alone is 12 ms of the module's import time.
_STRUCTURAL_SECRET: Optional[re.Pattern[str]] = None


_WARM_LOCK = threading.Lock()
_WARMED = False


def warm_structural_secret() -> None:
    """Compile the structural-secret pattern on a daemon thread.

    The compile costs a couple of milliseconds of GIL, which init used to pay up
    front. Deferring it pushed the cost into the first delivery, where it stalls
    whichever capture is running at the time, so init warms it instead and the
    compile overlaps with the rest of initialisation.
    """
    global _WARMED
    with _WARM_LOCK:
        if _WARMED:
            return
        _WARMED = True
    threading.Thread(
        target=_structural_secret,
        name="strelton-redaction-warm",
        daemon=True,
    ).start()


def _structural_secret() -> re.Pattern[str]:
    global _STRUCTURAL_SECRET
    pattern = _STRUCTURAL_SECRET
    if pattern is None:
        pattern = re.compile(_STRUCTURAL_SECRET_SOURCE, re.I)
        _STRUCTURAL_SECRET = pattern
    return pattern
_CARD = re.compile(r"(?<![0-9A-Za-z])(?:\d[ -]?){12,18}\d(?![0-9A-Za-z])")
_SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_AADHAAR = re.compile(r"(?<![0-9A-Za-z])\d{4}\s?\d{4}\s?\d{4}(?![0-9A-Za-z])")
_IFSC = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{11,30}\b")
_UPI = re.compile(
    r"\b[A-Za-z0-9._-]{2,}@(?:okhdfcbank|oksbi|okicici|okaxis|paytm|ybl|"
    r"ibl|axl|upi|apl|airtel|freecharge|jupiteraxis|naviaxis|sliceaxis|fam)\b",
    re.I,
)
_EMAIL = re.compile(
    r"\b[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+\b"
)
_PHONE = re.compile(
    r"(?<![0-9A-Za-z])(?:\+\d{1,3}[\s.-]?)?"
    r"(?:\d{2,4}[\s.-])?\d{3,5}[\s.-]\d{3,5}(?![0-9A-Za-z])"
)
_PHONE_PLAIN = re.compile(r"(?<![0-9A-Za-z])\+?\d{10,13}(?![0-9A-Za-z])")
_IPV4 = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_IPV6 = re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){2,7}[0-9a-fA-F]{1,4}\b")
_ENTROPY_TOKEN = re.compile(r"[A-Za-z0-9+/_=-]{20,}")
_DIGITS = re.compile(r"[0-9]")
_NINE_DIGITS = re.compile(r"\d{9}")
_NON_DIGIT_SEPARATORS = str.maketrans("", "", " .-")
_HEX_BUILD = re.compile(r"[0-9a-fA-F]{7,40}")
_UUID_BUILD = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
_TRAILING_RUN = re.compile(r"[A-Za-z0-9_+/=-]{8,}$")
_VERSION_BUILD = re.compile(r"v?\d+(?:\.\d+){1,3}(?:[-+][A-Za-z0-9.-]+)?")
_UNSAFE_PATTERN = re.compile(r"\([^)]*[+*][^)]*\)[+*{]|\\[1-9]|\([^)]*\|[^)]*\)[+*{]")

_BASE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (_PRIVATE_KEY, _MARKER),
    (_JWT, _MARKER),
    (_AUTH, r"\1 [Filtered]"),
    (_GITHUB, _MARKER),
    (_AWS, _MARKER),
    (_SLACK, _MARKER),
    (_STRIPE, _MARKER),
    (_GOOGLE, _MARKER),
    (_EMAIL, _MARKER),
    (_KEY_VALUE, r"\1=[Filtered]"),
)

_VERHOEFF_D = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 2, 3, 4, 0, 6, 7, 8, 9, 5),
    (2, 3, 4, 0, 1, 7, 8, 9, 5, 6),
    (3, 4, 0, 1, 2, 8, 9, 5, 6, 7),
    (4, 0, 1, 2, 3, 9, 5, 6, 7, 8),
    (5, 9, 8, 7, 6, 0, 4, 3, 2, 1),
    (6, 5, 9, 8, 7, 1, 0, 4, 3, 2),
    (7, 6, 5, 9, 8, 2, 1, 0, 4, 3),
    (8, 7, 6, 5, 9, 3, 2, 1, 0, 4),
    (9, 8, 7, 6, 5, 4, 3, 2, 1, 0),
)
_VERHOEFF_P = (
    (0, 1, 2, 3, 4, 5, 6, 7, 8, 9),
    (1, 5, 7, 6, 2, 8, 3, 0, 9, 4),
    (5, 8, 0, 3, 7, 9, 6, 1, 4, 2),
    (8, 9, 1, 6, 0, 4, 3, 5, 2, 7),
    (9, 4, 5, 3, 1, 2, 6, 8, 7, 0),
    (4, 2, 8, 6, 5, 7, 3, 9, 0, 1),
    (2, 7, 9, 3, 8, 0, 6, 4, 1, 5),
    (7, 0, 4, 6, 9, 1, 3, 2, 5, 8),
)


@dataclass(frozen=True)
class RedactionPolicy:
    deny_keys: frozenset[str] = field(default_factory=lambda: _DEFAULT_DENY_KEYS)
    allow_keys: frozenset[str] = field(default_factory=frozenset)
    patterns_add: tuple[str, ...] = ()
    entropy: bool = True
    ip: str = "truncate"
    max_string: int = _MAX_STRING
    max_scan: int = _MAX_SCAN
    max_depth: int = _MAX_DEPTH
    max_items: int = _MAX_ITEMS
    budget_seconds: float = _BUDGET_SECONDS
    enabled: bool = True


def _mask_trailing_run(text: str) -> str:
    match = _TRAILING_RUN.search(text)
    if match is None:
        return text
    run = match.group(0)
    token_shaped = any(character in "_+/=-" for character in run) or (
        any(character.isdigit() for character in run)
        and any(character.isalpha() for character in run)
    )
    return text[: match.start()] + _MARKER if token_shaped else text


class _Context:
    __slots__ = ("deadline", "ops", "seen", "sensitive", "stats", "strings")

    def __init__(self, budget: float) -> None:
        self.deadline = time.thread_time() + max(0.0, budget)
        self.ops = 0
        self.seen: set[int] = set()
        self.strings: dict[str, str] = {}
        self.sensitive: tuple[str, ...] = ()
        self.stats = {
            "deadline": 0,
            "entropy": 0,
            "errors": 0,
            "ip": 0,
            "keys": 0,
            "patterns": 0,
            "truncated": 0,
            "values": 0,
            "disabled": 0,
        }


class Redactor:
    def __init__(self, policy: Optional[RedactionPolicy] = None) -> None:
        self._policy = policy if isinstance(policy, RedactionPolicy) else RedactionPolicy()
        self._deny = frozenset(_normalize_key(key) for key in self._policy.deny_keys)
        self._allow = frozenset(_normalize_key(key) for key in self._policy.allow_keys)
        self._ip = (
            self._policy.ip if self._policy.ip in {"keep", "truncate", "remove"} else "truncate"
        )
        self._key_cache: dict[str, bool] = {}
        self._value_cache: dict[str, str] = {}
        patterns: list[tuple[re.Pattern[str], str]] = []
        for pattern in self._policy.patterns_add:
            if not _pattern_is_safe(pattern):
                continue
            try:
                patterns.append((re.compile(pattern), _MARKER))
            except re.error:
                continue
        self._patterns = tuple(patterns)
        decoded_patterns: list[re.Pattern[str]] = [*_SECRET_PATTERNS]
        decoded_patterns.extend(pattern for pattern, _ in self._patterns)
        alternation = _deny_key_alternation(self._policy.deny_keys)
        if alternation:
            decoded_patterns.append(
                re.compile(rf"(?<![A-Za-z0-9])(?:{alternation})(?![A-Za-z0-9])\s*[:=]", re.I)
            )
        self._decoded_patterns = tuple(decoded_patterns)

    @classmethod
    def from_config(cls, config: Any) -> Redactor:
        keys = tuple(getattr(config, "redaction_keys_add", ()) or ())
        patterns = tuple(getattr(config, "redaction_patterns_add", ()) or ())
        policy = RedactionPolicy(
            deny_keys=frozenset(_DEFAULT_DENY_KEYS | set(keys)),
            patterns_add=patterns,
            entropy=bool(getattr(config, "redaction_entropy", True)),
            ip=str(getattr(config, "redaction_ip", "truncate")),
            enabled=bool(getattr(config, "redaction_enabled", True)),
        )
        return cls(policy)

    def redact(self, value: Any) -> Any:
        return self.redact_with_stats(value)[0]

    def redact_with_stats(self, value: Any) -> tuple[Any, dict[str, int]]:
        context = _Context(self._policy.budget_seconds)
        if not self._policy.enabled:
            context.stats["disabled"] = 1
            return value, dict(context.stats)
        try:
            result = self._walk(value, context, 0)
            if context.stats["keys"]:
                sensitive: set[str] = set()
                if isinstance(value, Mapping):
                    self._collect_sensitive(value, sensitive, 0)
                    for key in _SENSITIVE_SOURCES:
                        item = value.get(key)
                        if item:
                            self._collect_sensitive(item, sensitive, 0)
                elif value:
                    self._collect_sensitive(value, sensitive, 0)
                context.sensitive = tuple(
                    sorted(
                        (item for item in sensitive if len(item) >= 4),
                        key=len,
                        reverse=True,
                    )
                )
                # the first pass cached values without knowing the sensitive
                # strings, so none of those entries can be served again
                self._value_cache.clear()
                context.stats["keys"] = 0
                context.ops = 0
                result = self._walk(value, context, 0)
            if (
                result is _MARKER
                and context.stats["deadline"]
                and isinstance(value, Mapping)
                and 0.0 < self._policy.budget_seconds < 1.0
            ):
                retry_policy = replace(
                    self._policy,
                    budget_seconds=max(1.0, self._policy.budget_seconds * 4),
                )
                result, retry_stats = Redactor(retry_policy).redact_with_stats(value)
                for key, count in retry_stats.items():
                    context.stats[key] += count
        except Exception:
            context.stats["errors"] += 1
            result = _MARKER
        return result, dict(context.stats)

    def _key_is_sensitive(self, raw_key: str, normalized: str) -> bool:
        cached = self._key_cache.get(raw_key)
        if cached is not None:
            return cached
        if normalized in self._allow or _is_safe_structural_key(raw_key, normalized):
            result = False
        elif normalized in self._deny:
            result = True
        else:
            tokens = {
                token
                for token in _KEY_SEPARATOR.split(_CAMEL_BOUNDARY.sub("_", raw_key).lower())
                if token
            }
            result = any(token in _SENSITIVE_HINTS for token in tokens) or any(
                hint in normalized for hint in _STRONG_SENSITIVE_HINTS
            )
        if len(self._key_cache) < 4096:
            self._key_cache[raw_key] = result
        return result

    def _redact_sensitive(self, value: Any, context: _Context, depth: int) -> Any:
        if depth > self._policy.max_depth:
            context.stats["truncated"] += 1
            return _MARKER
        if isinstance(value, str):
            context.stats["values"] += 1
            return _MARKER
        if isinstance(value, Mapping):
            result: dict[str, Any] = {}
            for index, (key, item) in enumerate(value.items()):
                if index >= self._policy.max_items:
                    result["__truncated__"] = "items"
                    context.stats["truncated"] += 1
                    break
                result[_key_text(key)] = self._redact_sensitive(item, context, depth + 1)
            return result
        if isinstance(value, (list, tuple, set, frozenset)):
            items: list[Any] = []
            for index, item in enumerate(value):
                if index >= self._policy.max_items:
                    items.append({"__truncated__": "items"})
                    context.stats["truncated"] += 1
                    break
                items.append(self._redact_sensitive(item, context, depth + 1))
            return items
        if isinstance(value, (bytes, bytearray)):
            context.stats["values"] += 1
            return _MARKER
        if value is None or isinstance(value, (bool, int, float)):
            return value
        return _MARKER

    def _collect_strings(self, value: Any, found: set[str], depth: int) -> None:
        if depth > self._policy.max_depth:
            return
        if isinstance(value, str):
            if value and value not in {_MARKER, _TRUNCATED}:
                found.add(value)
            return
        if isinstance(value, Mapping):
            for item in value.values():
                self._collect_strings(item, found, depth + 1)
            return
        if isinstance(value, (list, tuple, set, frozenset)):
            for item in value:
                self._collect_strings(item, found, depth + 1)

    def _collect_sensitive(
        self,
        value: Any,
        found: set[str],
        depth: int,
    ) -> set[str]:
        if depth > self._policy.max_depth:
            return found
        if type(value) is dict or isinstance(value, Mapping):
            for index, (key, item) in enumerate(value.items()):
                if index >= self._policy.max_items:
                    break
                raw = key if type(key) is str else _key_text(key)
                normalized = _normalize_key(raw)
                if self._key_is_sensitive(raw, normalized):
                    self._collect_strings(item, found, depth + 1)
                if isinstance(item, (Mapping, list, tuple, set, frozenset)):
                    self._collect_sensitive(item, found, depth + 1)
        elif isinstance(value, (list, tuple, set, frozenset)):
            for index, item in enumerate(value):
                if index >= self._policy.max_items:
                    break
                self._collect_sensitive(item, found, depth + 1)
        return found

    def _walk(
        self,
        value: Any,
        context: _Context,
        depth: int,
        safe: bool = False,
    ) -> Any:
        context.ops += 1
        if value is None:
            return value
        value_type = type(value)
        if value_type is bool or value_type is int or value_type is float:
            return value
        if isinstance(value, (bool, int, float)):
            return value
        if (context.ops == 1 or context.ops & 63 == 0) and _expired(context):
            return _MARKER
        if value_type is str:
            if safe and _structural_value_is_safe(value):
                return _truncate_string(value, self._policy.max_string, context)
            return self._string(value, context)
        if value_type is bytes or value_type is bytearray:
            return {"__type__": value_type.__name__, "length": len(value)}
        if isinstance(value, str):
            if safe:
                return _truncate_string(value, self._policy.max_string, context)
            return self._string(value, context)
        if isinstance(value, (bytes, bytearray)):
            return {"__type__": type(value).__name__, "length": len(value)}
        if isinstance(value, memoryview):
            return {"__type__": "memoryview", "length": value.nbytes}
        if depth > self._policy.max_depth:
            context.stats["truncated"] += 1
            return _MARKER
        mapping = value if value_type is dict or isinstance(value, Mapping) else None
        if mapping is not None:
            marker = id(value)
            if marker in context.seen:
                return _MARKER
            context.seen.add(marker)
            result: dict[str, Any] = {}
            try:
                for index, (key, item) in enumerate(mapping.items()):
                    if index >= self._policy.max_items:
                        result["__truncated__"] = "items"
                        context.stats["truncated"] += 1
                        break
                    text_key = key if type(key) is str else _key_text(key)
                    normalized = _normalize_key(text_key)
                    if len(text_key) <= 15 and text_key.replace(".", "_").isidentifier():
                        output_key = text_key
                    else:
                        output_key = self._string(text_key, context)
                    if output_key in result:
                        suffix = 2
                        while f"{output_key}#{suffix}" in result:
                            suffix += 1
                        output_key = f"{output_key}#{suffix}"
                    if self._key_is_sensitive(text_key, normalized):
                        result[output_key] = self._redact_sensitive(item, context, depth + 1)
                        context.stats["keys"] += 1
                    else:
                        result[output_key] = self._walk(
                            item,
                            context,
                            depth + 1,
                            normalized in _VALUE_SAFE_KEYS,
                        )
                param_keys = [
                    name for name in result if _normalize_key(name) in _PARAM_KEYS
                    or _normalize_key(name).endswith("params")
                ]
                if param_keys and any(
                    _holds_marker(item) for name, item in result.items() if name not in param_keys
                ):
                    # The bind parameters of a statement whose text was just masked.
                    for name in param_keys:
                        result[name] = self._redact_sensitive(
                            result[name], context, depth + 1
                        )
                        context.stats["keys"] += 1
            finally:
                context.seen.discard(marker)
            return result
        sequence = (
            value
            if value_type is list
            or value_type is tuple
            or value_type is set
            or value_type is frozenset
            or isinstance(value, (list, tuple, set, frozenset))
            else None
        )
        if sequence is not None:
            marker = id(value)
            if marker in context.seen:
                return _MARKER
            context.seen.add(marker)
            items: list[Any] = []
            try:
                for index, item in enumerate(sequence):
                    if index >= self._policy.max_items:
                        items.append({"__truncated__": "items"})
                        context.stats["truncated"] += 1
                        break
                    items.append(self._walk(item, context, depth + 1, safe))
            finally:
                context.seen.discard(marker)
            return items
        return {"__type__": type(value).__name__}

    def _string(self, text: str, context: _Context) -> str:
        if len(text) >= 16 and not context.sensitive and not self._patterns:
            cached = self._value_cache.get(text)
            if cached is not None:
                return cached
            result = self._string_value(text, context)
            if result is not None and len(self._value_cache) < _VALUE_CACHE_LIMIT:
                self._value_cache[text] = result
            return result
        if len(text) >= 64:
            cached = context.strings.get(text)
            if cached is not None:
                return cached
            result = self._string_value(text, context)
            if len(context.strings) < 64:
                context.strings[text] = result
            return result
        return self._string_value(text, context)

    def _string_value(self, text: str, context: _Context) -> str:
        if not text or text in {_MARKER, _TRUNCATED}:
            return text
        if context.sensitive:
            for secret in context.sensitive:
                if secret in text:
                    text = text.replace(secret, _MARKER)
                    context.stats["values"] += 1
            if text in {_MARKER, _TRUNCATED}:
                return text
        scan = text
        if len(scan) > self._policy.max_scan:
            scan = _mask_trailing_run(scan[: self._policy.max_scan])
            context.stats["truncated"] += 1
        if len(scan) < 7:
            return _truncate_string(scan, self._policy.max_string, context)
        if (
            not self._patterns
            and 7 <= len(scan) <= 40
            and (
                _UUID_BUILD.fullmatch(scan)
                or (
                    _HEX_BUILD.fullmatch(scan)
                    and any(character in "abcdefABCDEF" for character in scan)
                )
            )
        ):
            return _truncate_string(scan, self._policy.max_string, context)
        if not self._patterns and _VERSION_BUILD.fullmatch(scan) and not _IPV4.fullmatch(scan):
            return _truncate_string(scan, self._policy.max_string, context)
        digit_count = len(_DIGITS.findall(scan))
        lower = None
        if "PRIVATE KEY" in scan:
            scan = _replace(scan, _PRIVATE_KEY, _MARKER, context)
            if "PRIVATE KEY" in scan:
                scan = _replace(scan, _PRIVATE_KEY_PARTIAL, _MARKER, context)
        if "eyJ" in scan:
            scan = _replace(scan, _JWT, _MARKER, context)
        if "bearer" in scan or "basic" in scan or "Bearer" in scan or "Basic" in scan:
            lower = scan.lower()
            scan = _replace(scan, _AUTH, r"\1 [Filtered]", context)
        if (
            "ghp_" in scan
            or "gho_" in scan
            or "ghu_" in scan
            or "ghs_" in scan
            or "ghr_" in scan
            or "github_pat_" in scan
        ):
            scan = _replace(scan, _GITHUB, _MARKER, context)
        if "AKIA" in scan or "ASIA" in scan:
            scan = _replace(scan, _AWS, _MARKER, context)
        if "xox" in scan:
            scan = _replace(scan, _SLACK, _MARKER, context)
        if ("sk_" in scan or "rk_" in scan or "pk_" in scan) and (
            "_live_" in scan or "_test_" in scan
        ):
            scan = _replace(scan, _STRIPE, _MARKER, context)
        if "AIza" in scan:
            scan = _replace(scan, _GOOGLE, _MARKER, context)
        if _PLATFORM_HINTS.search(scan):
            scan = _replace(scan, _PLATFORM_TOKENS, _MARKER, context)
        if "AccountKey=" in scan:
            scan = _replace(scan, _AZURE_ACCOUNT_KEY, _MARKER, context)
        if ":" in scan:
            scan = _replace(scan, _TELEGRAM, _MARKER, context)
        if (
            "discord.com/api/webhooks" in scan
            or "discordapp.com/api/webhooks" in scan
            or "hooks.slack.com/" in scan
        ):
            scan = _replace(scan, _WEBHOOKS, _MARKER, context)
        if lower is None and (
            "select " in scan
            or "SELECT " in scan
            or "insert " in scan
            or "INSERT " in scan
        ):
            lower = scan.lower()
        if ("://" in scan or scan[:1] in "?/") and "=" in scan:
            # A query parameter name like `?key=` is a credential, while a bare `key=` in prose is
            # an ordinary word, so this rule is scoped to URLs.
            scan = _replace(scan, _URL_SECRET_PARAM, r"\1=[Filtered]", context)
        if "=" in scan or ":" in scan:
            if lower is None:
                lower = scan.lower()
            if _KEY_VALUE_HINTS.search(lower):
                scan = _replace(scan, _KEY_VALUE, r"\1=[Filtered]", context)
                scan = _replace(
                    scan, _JSON_SECRET_VALUE, r'\1"[Filtered]"', context
                )
                if "'" in scan:
                    scan = _replace(
                        scan, _REPR_SECRET_VALUE, r"\1'[Filtered]'", context
                    )
            if "cookie" in lower and ";" in scan:
                scan = _replace(scan, _COOKIE_PAIR, r"\1[Filtered]", context)
            if "digest" in lower and "response" in lower:
                scan = _replace(scan, _DIGEST_RESPONSE, r'\1[Filtered]\3', context)
        if "'" in scan and _SQL_HINTS.search(scan):
            scan = _redact_sql(scan, context)
        if "--" in scan and ("=" in scan or " " in scan):
            if lower is None:
                lower = scan.lower()
            if _CLI_FLAG_HINTS.search(lower):
                scan = _replace(scan, _CLI_FLAG, r"\1\2[Filtered]", context)
        for pattern, replacement in self._patterns:
            scan = _replace(scan, pattern, replacement, context)
        if "://" in scan and "@" in scan:
            scan = _redact_userinfo(scan, context)
        if len(scan) >= 32:
            scan = _redact_base64_wrapped(scan, context, self._decoded_patterns)
        if (
            digit_count >= 9
            and _NINE_DIGITS.search(scan.translate(_NON_DIGIT_SEPARATORS)) is not None
        ):
            if digit_count >= 13:
                scan = _replace_validated(scan, _CARD, _MARKER, _valid_card, context, "patterns")
            if "-" in scan:
                scan = _replace_validated(scan, _SSN, _MARKER, _valid_ssn, context, "patterns")
            if digit_count >= 12:
                scan = _replace_validated(
                    scan, _AADHAAR, _MARKER, _valid_aadhaar, context, "patterns"
                )
            if digit_count >= 10:
                scan = _replace_validated(scan, _PHONE, _MARKER, _valid_phone, context, "patterns")
                scan = _replace_validated(
                    scan, _PHONE_PLAIN, _MARKER, _valid_phone, context, "patterns"
                )
        if digit_count >= 1:
            has_upper = scan.lower() != scan
            if digit_count >= 4 and has_upper:
                scan = _replace_validated(scan, _PAN, _MARKER, _valid_pan, context, "patterns")
            if digit_count >= 2 and has_upper:
                scan = _replace_validated(scan, _IBAN, _MARKER, _valid_iban, context, "patterns")
            if has_upper:
                scan = _replace_validated(scan, _IFSC, _MARKER, _valid_ifsc, context, "patterns")
        if "@" in scan:
            scan = _replace(scan, _EMAIL, _MARKER, context)
            scan = _replace_validated(scan, _UPI, _MARKER, _valid_upi, context, "patterns")
        if digit_count and ("." in scan or ":" in scan):
            scan = self._redact_ips(scan, context)
        if (
            self._policy.entropy
            and len(scan) >= 20
            and (digit_count or any(character in scan for character in "+/_=-"))
        ):
            scan = self._redact_entropy(scan, context)
        return _truncate_string(scan, self._policy.max_string, context)

    def _redact_ips(self, text: str, context: _Context) -> str:
        if self._ip == "keep" or not _DIGITS.search(text):
            return text
        if text.count(".") >= 3:
            text = _replace_validated(
                text,
                _IPV4,
                _ip_replacement(self._ip),
                _valid_ip,
                context,
                "ip",
            )
        if text.count(":") >= 2:
            text = _replace_validated(
                text,
                _IPV6,
                _ip_replacement(self._ip),
                _valid_ip,
                context,
                "ip",
            )
        return text

    def _redact_entropy(self, text: str, context: _Context) -> str:
        if len(set(text)) < 12:
            return text
        pieces: list[str] = []
        last = 0
        for match in _ENTROPY_TOKEN.finditer(text):
            token = match.group(0)
            if len(set(token)) < 12:
                continue
            if _is_build_id(token) or _entropy(token) < 3.5:
                continue
            if _looks_like_plain_text(token):
                continue
            if not any(character.isdigit() for character in token) and not any(
                character in "+/_=-" for character in token
            ):
                continue
            pieces.append(text[last : match.start()])
            pieces.append(_MARKER)
            last = match.end()
            context.stats["entropy"] += 1
        if not pieces:
            return text
        pieces.append(text[last:])
        return "".join(pieces)


def redact(value: Any, policy: Optional[RedactionPolicy] = None) -> Any:
    return Redactor(policy).redact(value)


def redact_with_stats(
    value: Any,
    policy: Optional[RedactionPolicy] = None,
) -> tuple[Any, dict[str, int]]:
    return Redactor(policy).redact_with_stats(value)


_PLATFORM_HINTS = re.compile(
    r"glpat-|npm_|SG\.|sk-|hf_|glptt-|lin_api_|shpat_|shpss_|shpca_|shppa_|hvs\.|hvb\."
    r"|hvr\.|dp\.st\.|dp\.pt\.|dp\.ct\.|PMAK-|pscale_|sbp_|dop_v1_|atlasv1\.|pul-"
    r"|key-|SK|whsec_|pypi-|dckr_pat_|glsa_|HRKU-|ATBB|sq0atp-|nfp_|ntn_|secret_|xapp-"
)

_KEY_VALUE_HINTS = re.compile(
    r"pass|password|passwd|pwd|secret|token|api|authorization|cookie|private|access|refresh"
    r"|client|session|credential|sig=|signature"
)

_SQL_HINTS = re.compile(
    r"\b(?:insert\s+into|update\s+\S+\s+set|delete\s+from|select\s.+\sfrom|execute\s*\(|values\s*\()",
    re.I,
)
_CLI_FLAG_HINTS = re.compile(
    r"token|secret|password|passwd|pwd|apikey|api-key|sig|signature|auth|credential"
)


def _expired(context: _Context) -> bool:
    if time.thread_time() >= context.deadline:
        context.stats["deadline"] += 1
        return True
    return False


def _replace(
    text: str,
    pattern: re.Pattern[str],
    replacement: str,
    context: _Context,
) -> str:
    pieces: list[str] = []
    last = 0
    changed = 0
    for match in pattern.finditer(text):
        pieces.append(text[last : match.start()])
        pieces.append(match.expand(replacement))
        last = match.end()
        changed += 1
    if not changed:
        return text
    pieces.append(text[last:])
    context.stats["patterns"] += changed
    return "".join(pieces)


def _replace_validated(
    text: str,
    pattern: re.Pattern[str],
    replacement: str | Callable[[str], str],
    validator: Callable[[str], bool],
    context: _Context,
    stat: str,
) -> str:
    pieces: list[str] = []
    last = 0
    changed = 0
    for match in pattern.finditer(text):
        candidate = match.group(0)
        if not validator(candidate):
            continue
        pieces.append(text[last : match.start()])
        pieces.append(replacement(candidate) if callable(replacement) else replacement)
        last = match.end()
        changed += 1
    if not changed:
        return text
    pieces.append(text[last:])
    context.stats[stat] += changed
    return "".join(pieces)


def _redact_userinfo(text: str, context: _Context) -> str:
    pieces: list[str] = []
    last = 0
    cursor = 0
    changed = 0
    while True:
        marker = text.find("://", cursor)
        if marker < 0:
            break
        start = marker
        while start > 0 and (text[start - 1].isalnum() or text[start - 1] in "+.-"):
            start -= 1
        if start == marker or not text[start].isalpha():
            cursor = marker + 3
            continue
        at = text.find("@", marker + 3)
        if at < 0:
            break
        authority = text[marker + 3 : at]
        if not authority or "/" in authority or any(character.isspace() for character in authority):
            cursor = marker + 3
            continue
        pieces.append(text[last:start])
        pieces.append(text[start : marker + 3])
        pieces.append(_MARKER)
        pieces.append("@")
        last = at + 1
        cursor = last
        changed += 1
    if not changed:
        return text
    pieces.append(text[last:])
    context.stats["patterns"] += changed
    return "".join(pieces)


def _decode_blob(blob: str) -> str | None:
    padded = blob + "=" * (-len(blob) % 4)
    for candidate in (padded, padded.translate(_URLSAFE_TO_STD)):
        try:
            return base64.b64decode(candidate, validate=True).decode("utf-8")
        except (binascii.Error, ValueError):
            continue
    return None


def _deny_key_alternation(keys: Iterable[str]) -> str:
    parts: list[str] = []
    for key in sorted({str(key).strip().lower() for key in keys if str(key).strip()}):
        segments = [re.escape(segment) for segment in re.split(r"[-_\s]+", key)]
        parts.append(r"[-_\s]?".join(segments))
    return "|".join(parts)


_SQL_INSERT = re.compile(
    r"(?is)\binsert\s+into\s+(?:[\w.\"\[\]`]+|\([^)]*\))\s*\(([^()]*)\)\s*values\s*\("
)
_SQL_VALUE_LITERAL = re.compile(r"([=,(\[]\s*)'([^']{2,})'")
_SQL_STATEMENT = re.compile(
    r"(?i)\b(?:select|insert|update|delete)\b.{0,60}\b(?:from|into|set|where)\b"
)


def _split_top_level(text: str, separator: str = ",") -> list[str]:
    parts: list[str] = []
    depth = 0
    quote: str | None = None
    current: list[str] = []
    for character in text:
        if quote is not None:
            current.append(character)
            if character == quote:
                quote = None
            continue
        if character in "'\"":
            quote = character
            current.append(character)
            continue
        if character in "([{":
            depth += 1
        elif character in ")]}":
            depth = max(0, depth - 1)
        elif character == separator and depth == 0:
            parts.append("".join(current))
            current = []
            continue
        current.append(character)
    parts.append("".join(current))
    return parts


def _redact_sql(text: str, context: _Context) -> str:
    """Mask the values of a statement whose column names say they are sensitive.

    `INSERT ... (columns) VALUES (...)` has no `key=value` shape, so the column list is matched to
    the literals positionally. Once any part of the statement is known to be sensitive, the remaining
    value-position literals are masked too: they are the bind parameters of that same statement.
    """
    if "values" in text.lower():
        for match in list(_SQL_INSERT.finditer(text))[:4]:
            columns = [column.strip().strip('"`[]') for column in _split_top_level(match.group(1))]
            values_start = match.end()
            values_end = text.find(")", values_start)
            if values_end == -1:
                continue
            values = _split_top_level(text[values_start:values_end])
            for index, column in enumerate(columns):
                if index >= len(values) or not _sensitive_name(column):
                    continue
                literal = values[index].strip()
                if len(literal) < 4 or literal[0] not in "'\"":
                    continue
                content = literal[1:-1] if literal[-1] == literal[0] else literal[1:]
                if len(content) < 2 or _MARKER in content:
                    continue
                values[index] = values[index].replace(content, _MARKER)
            text = text[:values_start] + ",".join(values) + text[values_end:]
    if _MARKER not in text:
        return text
    pieces: list[str] = []
    last = 0
    changed = 0
    for match in _SQL_VALUE_LITERAL.finditer(text):
        content = match.group(2)
        if _MARKER in content or _SQL_STATEMENT.search(content):
            continue
        pieces.append(text[last : match.start()])
        pieces.append(f"{match.group(1)}'{_MARKER}'")
        last = match.end()
        changed += 1
    if not changed:
        return text
    pieces.append(text[last:])
    context.stats["patterns"] += changed
    return "".join(pieces)


def _sensitive_name(name: str) -> bool:
    normalized = _normalize_key(name)
    if normalized in _DEFAULT_DENY_KEYS:
        return True
    tokens = {token for token in _KEY_SEPARATOR.split(name.lower()) if token}
    return any(token in _SENSITIVE_HINTS for token in tokens) or any(
        hint in normalized for hint in _STRONG_SENSITIVE_HINTS
    )


def _redact_base64_wrapped(
    text: str, context: _Context, patterns: tuple[re.Pattern[str], ...]
) -> str:
    attempts = 0

    def swap(match: re.Match[str]) -> str:
        nonlocal attempts
        if attempts >= 8:
            return match.group(0)
        attempts += 1
        blob = match.group(0)
        decoded = _decode_blob(blob)
        if decoded is None or not decoded.isprintable():
            return blob
        if any(pattern.search(decoded) for pattern in patterns):
            context.stats["patterns"] += 1
            return _MARKER
        return blob

    return _BASE64_BLOB.sub(swap, text)


def _ip_replacement(mode: str) -> Callable[[str], str]:
    def replace(text: str) -> str:
        if mode == "remove":
            return _MARKER
        if mode == "hash":
            return _hash_ip(text)
        return _truncate_ip(text)

    return replace


def _hash_ip(text: str) -> str:
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return text
    digest = hashlib.sha256(str(address).encode("utf-8")).hexdigest()[:16]
    return f"ip-{digest}"


def _truncate_ip(text: str) -> str:
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return text
    prefix = 24 if address.version == 4 else 64
    return str(ipaddress.ip_network(f"{address}/{prefix}", strict=False).network_address)


def _valid_ip(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return True


def _valid_card(text: str) -> bool:
    digits = [int(character) for character in text if character.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _valid_ssn(text: str) -> bool:
    digits = re.sub(r"\D", "", text)
    if len(digits) != 9:
        return False
    area = int(digits[:3])
    group = int(digits[3:5])
    serial = int(digits[5:])
    return area not in {0, 666} and area < 900 and group != 0 and serial != 0


def _valid_pan(text: str) -> bool:
    return (
        len(text) == 10
        and text[:5].isalpha()
        and text[5:9].isdigit()
        and text[9].isalpha()
        and text[3] in "PCHFATBLJG"
    )


def _valid_aadhaar(text: str) -> bool:
    digits = re.sub(r"\D", "", text)
    if len(digits) != 12 or digits[0] not in "23456789":
        return False
    return _verhoeff(digits)


def _verhoeff(number: str) -> bool:
    checksum = 0
    for index, character in enumerate(reversed(number)):
        checksum = _VERHOEFF_D[checksum][_VERHOEFF_P[index % 8][int(character)]]
    return checksum == 0


def _valid_iban(text: str) -> bool:
    compact = text.replace(" ", "").upper()
    if not 15 <= len(compact) <= 34:
        return False
    rearranged = compact[4:] + compact[:4]
    digits = "".join(
        str(ord(character) - 55) if character.isalpha() else character for character in rearranged
    )
    return digits.isdigit() and int(digits) % 97 == 1


def _valid_ifsc(text: str) -> bool:
    return len(text) == 11 and text[4] == "0" and text[:4].isalpha()


def _valid_upi(text: str) -> bool:
    return "@" in text and len(text.split("@", 1)[0]) >= 2


def _valid_phone(text: str) -> bool:
    digits = re.sub(r"\D", "", text)
    if not 10 <= len(digits) <= 15:
        return False
    if len(set(digits)) == 1:
        return False
    if any(character in text for character in "+()- ."):
        return True
    return len(digits) in {10, 11, 12, 13}


def _looks_like_plain_text(token: str) -> bool:
    if token.startswith(("/", "./", "../")):
        return True
    parts = [part for part in re.split(r"[^A-Za-z0-9]+", token) if part]
    if len(parts) >= 2 and all(_segment_is_word(part) for part in parts):
        return any(len(part) >= 3 for part in parts)
    if "/" in token and not any(character.isupper() for character in token):
        return True
    return not any(character.isdigit() for character in token) and "-" in token


def _segment_is_word(part: str) -> bool:
    if part.isdigit():
        return True
    if not part.isalpha():
        return False
    transitions = sum(
        1 for left, right in zip(part, part[1:]) if left.islower() != right.islower()
    )
    return transitions / len(part) <= 0.35


def _is_build_id(token: str) -> bool:
    if token.isdigit():
        return True
    if _HEX_BUILD.fullmatch(token):
        return True
    if _UUID_BUILD.fullmatch(token):
        return True
    return bool(_VERSION_BUILD.fullmatch(token))


def _entropy(token: str) -> float:
    counts: dict[str, int] = {}
    for character in token:
        counts[character] = counts.get(character, 0) + 1
    length = len(token)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def _pattern_is_safe(pattern: str) -> bool:
    if len(pattern) > 512:
        return False
    return _UNSAFE_PATTERN.search(pattern) is None


@lru_cache(maxsize=1024)
def _normalize_key(key: str) -> str:
    return "".join(character for character in key.lower() if character.isalnum())


def _is_safe_structural_key(raw: str, normalized: str) -> bool:
    return normalized in _SAFE_STRUCTURAL_KEYS or raw.lower() in {"session_id", "sid"}


def _structural_value_is_safe(value: str) -> bool:
    if not _STRUCTURAL_ID.fullmatch(value):
        return False
    return _structural_secret().search(value) is None


def _truncate_string(text: str, limit: int, context: _Context) -> str:
    if len(text) > limit:
        context.stats["truncated"] += 1
        return text[:limit] + _TRUNCATED
    return text


def _holds_marker(value: Any, depth: int = 0) -> bool:
    if depth > 6:
        return False
    if isinstance(value, str):
        return _MARKER in value
    if isinstance(value, Mapping):
        return any(_holds_marker(item, depth + 1) for item in value.values())
    if isinstance(value, (list, tuple, set, frozenset)):
        return any(_holds_marker(item, depth + 1) for item in value)
    return False


def _key_text(key: Any) -> str:
    if isinstance(key, str):
        return key
    if key is None:
        return "null"
    if isinstance(key, bool):
        return "true" if key else "false"
    if isinstance(key, (int, float)):
        return str(key)
    return type(key).__name__


__all__ = [
    "RedactionPolicy",
    "Redactor",
    "redact",
    "redact_with_stats",
]
