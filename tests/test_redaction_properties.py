from __future__ import annotations

import base64

import pytest
from test_redaction_provider_tokens import (
    JSON_SECRET_PAYLOADS,
    PRESIGNED_URLS,
    PROVIDER_TOKENS,
)

from strelton.redaction import redact

PLAIN_SAMPLES = [
    "",
    "plain text 200 ok",
    "user=alice password=hunter2",
    "<html>ok</html>",
    "postgres://appuser:hunter2@db:5432/app",
    "Authorization: Bearer abcdef1234567890",
    "card 4111 1111 1111 1111",
    "ssh deploy@10.0.0.5 port 22",
    "blob " + base64.b64encode(b"user:ghp_" + b"a" * 36).decode(),
]

ALL_SAMPLES = [
    *PROVIDER_TOKENS.values(),
    *PRESIGNED_URLS.values(),
    *JSON_SECRET_PAYLOADS,
    *PLAIN_SAMPLES,
]


@pytest.mark.parametrize("sample", ALL_SAMPLES)
def test_redaction_is_idempotent_for_text(sample: str) -> None:
    once = redact({"body": sample})["body"]
    twice = redact({"body": once})["body"]
    assert once == twice


def test_redaction_is_idempotent_for_structures() -> None:
    payload = {
        "body": {
            "note": next(iter(PROVIDER_TOKENS.values())),
            "items": [{"k": sample} for sample in PLAIN_SAMPLES if sample],
            "password": "hunter2",
        }
    }
    once = redact(payload)
    twice = redact(once)
    assert once == twice


def test_truncation_drops_complete_secrets() -> None:
    token = "ghp_" + "a" * 36
    body = redact({"body": "x" * 5000 + token + " tail"})["body"]
    assert token not in body
    assert "[truncated]" in body
    assert len(body) <= 4096 + 32


def test_repeated_token_bomb_is_masked() -> None:
    token = "sk_live_" + "a" * 30
    body = redact({"body": (token + " ") * 200})["body"]
    assert token not in body
    assert body.count("[Filtered]") >= 100
