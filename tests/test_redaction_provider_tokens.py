from __future__ import annotations

import base64

import pytest

from strelton.core.redaction import RedactionPolicy, Redactor
from strelton.redaction import redact

# Synthetic, low-entropy tokens so each case can only pass via its prefix
# pattern rather than the generic entropy heuristic.
PROVIDER_TOKENS = {
    "anthropic": "sk-ant-" + "a" * 24,
    "aws_access_key": "AKIA" + "A" * 16,
    "azure_account_key": "AccountKey=" + "aB1cD2" * 14 + "aB1cD==",
    "bitbucket_app_password": "ATBB" + "a" * 32,
    "docker_pat": "dckr_pat_" + "a" * 24,
    "gcp_api_key": "AIza" + "a" * 35,
    "github_fine_grained": "github_pat_11" + "a" * 30,
    "github_pat": "ghp_" + "a" * 36,
    "gitlab_pat": "glpat-" + "a" * 20,
    "grafana_token": "glsa_" + "a" * 32,
    "heroku_token": "HRKU-" + "a" * 24,
    "huggingface": "hf_" + "a" * 30,
    "jwt": "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0." + "a" * 20,
    "mailgun": "key-" + "a" * 32,
    "netlify": "nfp_" + "a" * 30,
    "notion": "secret_" + "a" * 43,
    "notion_ntn": "ntn_" + "a" * 40,
    "npm": "npm_" + "a" * 30,
    "openai": "sk-proj-" + "a" * 20,
    "private_key": (
        "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n"
        "-----END RSA " + "PRIVATE KEY-----"
    ),
    "pulumi": "pul-" + "a" * 40,
    "pypi": "pypi-AgEIcHlwaS5vcmcC" + "a" * 30,
    "sendgrid": "SG." + "a" * 16 + "." + "a" * 16,
    "slack": "xoxb-" + "a" * 20,
    "slack_app": "xapp-1-" + "a" * 20,
    "square": "sq0atp-" + "a" * 20,
    "stripe_secret": "sk_live_" + "a" * 16,
    "stripe_webhook": "whsec_" + "a" * 24,
    "supabase": "sbp_" + "a" * 40,
    "telegram": "123456789:" + "a" * 35,
    "terraform": "atlasv1." + "a" * 40,
    "twilio_api_key": "SK" + "a" * 32,
}


@pytest.mark.parametrize("provider", sorted(PROVIDER_TOKENS))
def test_provider_token_is_masked(provider: str) -> None:
    token = PROVIDER_TOKENS[provider]
    result = redact({"body": f"before {token} after"})
    body = result["body"]
    assert token not in body
    assert "[Filtered]" in body
    assert body.startswith("before ")
    assert body.endswith(" after")


@pytest.mark.parametrize("provider", sorted(PROVIDER_TOKENS))
def test_provider_token_is_masked_in_nested_structures(provider: str) -> None:
    token = PROVIDER_TOKENS[provider]
    result = redact({"body": {"items": [{"note": token}]}})
    assert token not in str(result["body"])


def test_identifiers_and_benign_text_survive() -> None:
    twilio_account_sid = "AC" + "a" * 32
    result = redact(
        {
            "body": (
                "secret_plan review; AC" + "a" * 32 + "; pypi-package; "
                "TASK_list; 123456789:short"
            )
        }
    )
    body = result["body"]
    assert twilio_account_sid in body
    assert "secret_plan" in body
    assert "pypi-package" in body
    assert "TASK_list" in body
    assert "123456789:short" in body


JSON_SECRET_PAYLOADS = {
    '{"password": "hunter2"}': '"password": "[Filtered]"',
    '{"secret":"abcdef1234567890"}': '"secret":"[Filtered]"',
    '{"api_key": "abcdef1234567890", "ok": 1}': '"api_key": "[Filtered]"',
    '{"credentials": "abcdef1234567890"}': '"credentials": "[Filtered]"',
    '{"session_id": "abcdef1234567890"}': '"session_id": "[Filtered]"',
    '{"auth": {"token": "abcdef1234567890"}}': '"token": "[Filtered]"',
}


@pytest.mark.parametrize("payload", sorted(JSON_SECRET_PAYLOADS))
def test_json_payload_secret_values_are_masked(payload: str) -> None:
    body = redact({"body": payload})["body"]
    assert "abcdef1234567890" not in body
    assert "hunter2" not in body
    assert JSON_SECRET_PAYLOADS[payload] in body


def test_json_benign_keys_survive() -> None:
    payload = '{"tokenizer": "bert-base", "model": "gpt-4o", "ok": 1}'
    body = redact({"body": payload})["body"]
    assert "bert-base" in body
    assert "gpt-4o" in body


PRESIGNED_URLS = {
    "azure_sas": "https://acct.blob.core.windows.net/c/b?sv=2021-06-08&sig=abcdef123456",
    "cdn": "https://cdn.example.com/f.zip?sig=abcdef123456&expires=1700000000",
    "gcs": "https://storage.googleapis.com/b/o?X-Goog-Signature=abcdef123456",
    "s3": (
        "https://b.s3.amazonaws.com/k.txt?X-Amz-Algorithm=AWS4-HMAC-SHA256"
        "&X-Amz-Credential=" + "AKIA" + "IOSFODNN7EXAMPLE%2F20240101%2Fus-east-1"
        "&X-Amz-Signature=abc123def456"
    ),
    "signed_url": "https://x.example.com/p?signature=abcdef123456",
}


@pytest.mark.parametrize("name", sorted(PRESIGNED_URLS))
def test_presigned_url_signatures_are_masked(name: str) -> None:
    url = PRESIGNED_URLS[name]
    body = redact({"body": url})["body"]
    assert "abcdef123456" not in body
    assert "abc123def456" not in body
    assert "[Filtered]" in body
    assert body.startswith("https://")


def test_base64_wrapped_secret_is_masked() -> None:
    blob = base64.b64encode(("user:ghp_" + "a" * 36).encode()).decode()
    body = redact({"body": f"payload {blob} end"})["body"]
    assert blob not in body
    assert "[Filtered]" in body


def test_base64_url_credentials_are_masked() -> None:
    inner = b"postgres://svc:hunter2@db:5432/app?sslmode=require"
    blob = base64.b64encode(inner).decode()
    body = redact({"body": f"dsn {blob} end"})["body"]
    assert blob not in body


def test_base64_wrapped_password_with_symbols_is_masked() -> None:
    inner = b"password=" + b"?" * 20
    blob = base64.b64encode(inner).decode()
    assert "/" in blob or "+" in blob
    body = redact({"body": f"payload {blob} end"})["body"]
    assert blob not in body


def test_base64url_wrapped_secret_is_masked() -> None:
    inner = b"password=" + b"?" * 20
    blob = base64.urlsafe_b64encode(inner).decode().rstrip("=")
    assert any(character in blob for character in "-_")
    body = redact({"body": f"payload {blob} end"})["body"]
    assert blob not in body


def test_patterns_add_applies_to_base64_decoded_content() -> None:
    redactor = Redactor(RedactionPolicy(patterns_add=(r"EMP-\d{6}",), entropy=False))
    blob = base64.b64encode(b"the employee id EMP-123456 ok").decode()
    body = redactor.redact({"body": f"payload {blob} end"})["body"]
    assert blob not in body


def test_custom_deny_key_applies_to_base64_decoded_content() -> None:
    redactor = Redactor(RedactionPolicy(deny_keys=frozenset({"employee_id"}), entropy=False))
    blob = base64.b64encode(b"employee_id=EMP-123456").decode()
    assert blob.endswith("==")
    body = redactor.redact({"body": f"payload {blob} end"})["body"]
    assert blob not in body


def test_secret_in_mapping_key_is_masked() -> None:
    token = "ghp_" + "a" * 36
    out = redact({token: "value"})
    assert token not in str(out)
    assert "[Filtered]" in out


def test_colliding_masked_keys_are_both_kept() -> None:
    out = redact({"ghp_" + "a" * 36: 1, "ghp_" + "b" * 36: 2})
    assert len(out) == 2
    assert all("ghp_" not in key for key in out)


def test_ordinary_mapping_keys_survive() -> None:
    payload = {"request_id": "abc123", "level": "error", "frames": [{"method": "GET"}]}
    assert redact(payload) == payload


def test_value_safe_keys_do_not_bypass_secret_scanning() -> None:
    from strelton.core.redaction import _VALUE_SAFE_KEYS

    token = "ghp_" + "a" * 36
    for key in sorted(_VALUE_SAFE_KEYS):
        assert token not in str(redact({key: token})), key
