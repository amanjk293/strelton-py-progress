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


VALUE_SHAPES = (
    f"export DB_PASSWORD={VALUE}",
    f"MYSQL_PWD={VALUE} ./run.sh",
    f"export OAUTH_CLIENT_SECRET={VALUE}",
    f"tool --token {VALUE}",
    f"tool --api-key={VALUE}",
    f"tool --signature {VALUE}",
    f"Cookie: theme=dark; sid={VALUE}",
    f"Cookie: lang=en; sessionid={VALUE}; theme=dark",
    f"Set-Cookie: lang=en; csrftoken={VALUE}; Path=/",
    'Digest username="u", response="d41d8cd98f00b204e9800998ecf8427e", qop=auth',
)


@pytest.mark.parametrize("text", VALUE_SHAPES)
def test_value_shapes_are_masked(text):
    cleaned = str(redact(text, RedactionPolicy()))
    assert VALUE not in cleaned
    assert "d41d8cd98f00b204e9800998ecf8427e" not in cleaned or "response" not in text


SHAPE_SURVIVORS = (
    "tool --verbose --keys a,b",
    'Digest username="u", nonce="abc123", qop=auth',
    "GET /console?response=ok&page=2",
    "Cookie: theme=dark; lang=en",
)


@pytest.mark.parametrize("text", SHAPE_SURVIVORS)
def test_harmless_value_shapes_survive(text):
    cleaned = str(redact(text, RedactionPolicy()))
    assert VALUE not in cleaned
    if text.startswith("Cookie:"):
        assert "lang=en" in cleaned
    else:
        assert cleaned == text


SQL_SECRET = (
    f"INSERT INTO users (email, password_hash) VALUES ('ann@b.co', '{VALUE}')",
    f"INSERT INTO users (name, api_token) VALUES ('ann', '{VALUE}')",
    f"SELECT * FROM t WHERE api_token = '{VALUE}'",
    f"SELECT * FROM t WHERE api_token = 'aa' AND name = '{VALUE}'",
    f"SELECT * FROM t WHERE token = $1 -- params: ['{VALUE}']",
    f"cur.execute('SELECT * FROM t WHERE secret = %s', ('{VALUE}',))",
)


@pytest.mark.parametrize("sql", SQL_SECRET)
def test_sql_bind_values_are_masked(sql):
    cleaned = str(redact(sql, RedactionPolicy()))
    assert VALUE not in cleaned
    if sql.startswith("cur.execute"):
        assert "cur.execute('SELECT * FROM t WHERE secret" in cleaned


@pytest.mark.parametrize(
    "sql",
    (
        "INSERT INTO orders (sku, qty) VALUES ('A-1', 3)",
        "SELECT id, name FROM users WHERE id = 7",
        "SELECT id FROM t WHERE kind = 'signup' ORDER BY id",
        "UPDATE accounts SET last_login = '2024-01-01' WHERE id = 7",
    ),
)
def test_harmless_sql_survives(sql):
    assert str(redact(sql, RedactionPolicy())) == sql


def test_log_record_repr_dict_is_masked():
    import logging

    record = logging.LogRecord("n", 20, "f", 1, "payload %r", ({"password": VALUE},), None)
    cleaned = str(redact(record.getMessage(), RedactionPolicy()))
    assert VALUE not in cleaned
    assert cleaned == "payload {'password': '[Filtered]'}"


def test_log_record_percent_args_are_masked():
    import logging

    record = logging.LogRecord("n", 20, "f", 1, "user=%s pass=%s", ("ann", VALUE), None)
    cleaned = str(redact(record.getMessage(), RedactionPolicy()))
    assert VALUE not in cleaned
    assert "user=ann" in cleaned


@pytest.mark.parametrize(
    "text",
    (
        "{'username': 'ann', 'nickname': 'annie'}",
        "bypass the cache",
        "compass=calibrated",
        "pass rate = 0.9",
    ),
)
def test_innocuous_log_text_survives(text):
    assert str(redact(text, RedactionPolicy())) == text


URL_SECRET = (
    f"https://api.example/?key={VALUE}",
    f"https://api.example/p?x=1&key={VALUE}&y=2",
    f"/orders?subscription-key={VALUE}",
    f"https://api.example/?apikey={VALUE}",
)


@pytest.mark.parametrize("url", URL_SECRET)
def test_url_query_secret_parameters_are_masked(url):
    assert VALUE not in str(redact(url, RedactionPolicy()))


@pytest.mark.parametrize(
    "url",
    (
        "https://api.example/?status_code=200",
        "https://api.example/?page=2&sort=asc",
        "https://api.example/?q=red+shoes&lang=en",
        "the map key=abc is set",
    ),
)
def test_ordinary_query_parameters_survive(url):
    assert str(redact(url, RedactionPolicy())) == url
