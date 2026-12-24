from __future__ import annotations

import json

import pytest

from strelton.core.redaction import RedactionPolicy, redact

VALUE = "zzz-plain-value-9931"

SENSITIVE_KEYS = (
    "x-api-key",
    "X-Api-Key",
    "api-key",
    "api_key",
    "apikey",
    "authorization",
    "Authorization",
    "proxy-authorization",
    "auth-token",
    "x-auth-token",
    "bearer",
    "Bearer",
    "access-token",
    "access_token",
    "refresh-token",
    "refresh_token",
    "id-token",
    "client-secret",
    "client_secret",
    "password",
    "passwd",
    "pwd",
    "pass",
    "private-key",
    "private_key",
    "secret-key",
    "secretkey",
    "session",
    "session-id",
    "sessionid",
    "cookie",
    "set-cookie",
    "Set-Cookie",
    "signature",
    "Signature",
    "X-Signature",
    "X-Hub-Signature-256",
    "x-amz-signature",
    "hmac",
    "HMAC",
    "otp",
    "mfa",
    "totp",
    "dsn",
    "connection-string",
    "conn_str",
    "aws-secret-access-key",
    "aws_secret_access_key",
    "aws-session-token",
    "webhook-secret",
    "github-token",
    "db-password",
    "encryption-key",
    "encryption_key",
    "encryptionkey",
    "csrf",
    "xsrf",
    "csrf-token",
    "jwt",
    "cardnumber",
    "cvv",
    "ssn",
    "iban",
)

INNOCUOUS_KEYS = (
    "id",
    "name",
    "count",
    "status",
    "file",
    "designature",
    "signal",
    "signatures_verified",
    "user",
    "environment",
    "release",
)


@pytest.mark.parametrize("key", SENSITIVE_KEYS)
def test_key_names_are_masked(key):
    cleaned = json.dumps(redact({key: VALUE}, RedactionPolicy()))
    assert VALUE not in cleaned


@pytest.mark.parametrize("key", INNOCUOUS_KEYS)
def test_innocuous_key_names_survive(key):
    cleaned = json.dumps(redact({key: VALUE}, RedactionPolicy()))
    assert VALUE in cleaned


def test_headers_and_cookies_are_masked_wherever_they_nest():
    event = {
        "request": {
            "headers": {"X-Api-Key": VALUE, "X-Hub-Signature-256": VALUE},
            "cookies": {"sessionid": VALUE},
            "query_string": f"access_token={VALUE}&state=1",
        },
        "breadcrumbs": [{"data": {"response": {"headers": {"Set-Cookie": VALUE}}}}],
        "extra": {"payload": [{"bearer": VALUE}, {"encryption_key": VALUE}]},
    }
    assert VALUE not in json.dumps(redact(event, RedactionPolicy()))
