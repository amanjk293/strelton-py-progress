
from __future__ import annotations

import hashlib
import hmac
import json
import os
from typing import Any

_SECRETS = {
    "password": "hunter2-correct-horse",
    "token": "sk_" + "live_0123456789abcdef0123456789abcdef",
    "email": "alice@example.com",
    "authorization": "Bearer abcdef0123456789abcdef0123456789",
    "cookie": "session=abcdef0123456789abcdef0123456789",
    "card": "4111 1111 1111 1111",
}
_DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def run_privacy_test(*, key: str = "") -> dict[str, Any]:
    import strelton

    events: list[dict[str, Any]] = []
    strelton.init(dsn=_DSN, dry_run=True, handler=events.append)
    try:
        strelton.capture_message(
            "privacy corpus",
            extra={
                "password": _SECRETS["password"],
                "token": _SECRETS["token"],
                "email": _SECRETS["email"],
            },
        )
        try:
            _SECRETS["password"]
            raise RuntimeError(f"failed for {_SECRETS['email']}")
        except RuntimeError as exc:
            strelton.capture_exception(
                exc,
                extra={
                    "authorization": _SECRETS["authorization"],
                    "cookie": _SECRETS["cookie"],
                    "card": _SECRETS["card"],
                },
            )
        strelton.flush(1.0)
    finally:
        strelton.close(0.1)

    payload = json.dumps(events, sort_keys=True, default=str).encode("utf-8")
    text = payload.decode("utf-8", errors="replace")
    findings = [
        name for name, secret in _SECRETS.items() if secret in text
    ]
    digest = hashlib.sha256(payload).hexdigest()
    signing_key = (key or os.environ.get("STRELTON_PRIVACY_KEY") or "strelton-privacy").encode()
    signature = hmac.new(signing_key, digest.encode(), hashlib.sha256).hexdigest()
    return {
        "ok": not findings,
        "events": len(events),
        "bytes": len(payload),
        "sha256": digest,
        "signature": signature,
        "findings": findings,
        "secrets_checked": sorted(_SECRETS),
    }

__all__ = ['run_privacy_test']
