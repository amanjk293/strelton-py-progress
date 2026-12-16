from __future__ import annotations

import json

from strelton.core.redaction import redact

AWS_KEY = "AKIA" + "IOSFODNN7EXAMPLE"
GITHUB_TOKEN = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
SLACK_TOKEN = "xoxb-" + "123456789012-abcdefghijklmnop"
STRIPE_KEY = "sk_" + "live_" + "abcdefghijklmnopqrstuvwx"
GOOGLE_KEY = "AIza" + "SyA1234567890abcdefghijklmnopqrstuv"
PRIVATE_KEY = (
    "-----BEGIN " + "RSA PRIVATE KEY-----\n"
    "MIIEowIBAAKCAQEA\n"
    "-----END RSA PRIVATE KEY-----"
)

SECRETS = [
    "alice@example.com",
    "4111 1111 1111 1111",
    "123-45-6789",
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.signature123",
    AWS_KEY,
    GITHUB_TOKEN,
    SLACK_TOKEN,
    STRIPE_KEY,
    GOOGLE_KEY,
    "Bearer abcdefghijklmnopqrstuvwxyz123456",
    PRIVATE_KEY,
    "postgres://user:hunter2@db.internal:5432/app",
    "GB82WEST12345698765432",
    "+1 415 555 2671",
    "203.0.113.42",
]


def test_corpus_is_removed_from_nested_structures():
    event = {
        "message": " ".join(SECRETS),
        "exception": {"values": [{"value": " ".join(SECRETS)}]},
        "tags": {"email": SECRETS[0], "token": SECRETS[3]},
        "contexts": {"request": {"headers": {"Authorization": SECRETS[9]}}},
        "breadcrumbs": [{"message": SECRETS[1], "data": {"card": SECRETS[1]}}],
        "extra": {"nested": [{"deep": SECRETS[0]}, {"deep": SECRETS[4]}]},
        "spans": [{"description": SECRETS[11], "attributes": {"ip": SECRETS[14]}}],
    }
    cleaned = json.dumps(redact(event), default=str)
    for secret in SECRETS:
        assert secret not in cleaned, f"leaked {secret!r}"
