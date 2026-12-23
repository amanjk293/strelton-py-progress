from __future__ import annotations

import base64
import random
import string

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


HOSTILE_ALPHABET = string.printable + "\u00ff\u4e2d\U0001f511"


def test_hostile_text_does_not_crash_and_is_idempotent() -> None:
    rng = random.Random(20261223)
    for _ in range(200):
        kind = rng.randrange(3)
        if kind == 0:
            text = "".join(rng.choice(HOSTILE_ALPHABET) for _ in range(rng.randrange(200)))
        elif kind == 1:
            raw = bytes(rng.randrange(256) for _ in range(rng.randrange(40, 160)))
            text = base64.b64encode(raw).decode()
        else:
            text = "".join(rng.choice("abcdef-_+/=") for _ in range(rng.randrange(30, 300)))
        once = redact({"body": text})["body"]
        assert isinstance(once, str)
        assert redact({"body": once})["body"] == once


def test_exotic_containers_are_masked() -> None:
    token = "ghp_" + "a" * 36
    for value in (
        {token},
        frozenset({token}),
        (token, "plain"),
        [{"nested": token}],
        {(token,): 1},
        {b"k": token},
    ):
        assert token not in str(redact({"body": value}))
