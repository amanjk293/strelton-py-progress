from __future__ import annotations

import json

from strelton.core.redaction import redact

AWS_KEY = "AKIA" + "IOSFODNN7EXAMPLE"
GITHUB_TOKEN = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
SLACK_TOKEN = "xoxb-" + "123456789012-abcdefghijklmnop"
STRIPE_KEY = "sk_" + "live_" + "abcdefghijklmnopqrstuvwx"
GOOGLE_KEY = "AIza" + "SyA1234567890abcdefghijklmnopqrstuv"
GITLAB_TOKEN = "glpat-" + "a" * 20
NPM_TOKEN = "npm_" + "b" * 36
SENDGRID_KEY = "SG." + "c" * 16 + "." + "d" * 16
ANTHROPIC_KEY = "sk-ant-" + "e" * 24
HF_TOKEN = "hf_" + "f" * 34
OPENAI_KEY = "sk-proj-" + "a" * 30
TELEGRAM_TOKEN = "123456789:" + "A" * 35
DISCORD_WEBHOOK = "https://discord.com/api/webhooks/123456789012345678/" + "a" * 30
SLACK_WEBHOOK = "https://hooks.slack.com/services/T00000000/B00000000/" + "c" * 24
SHOPIFY_TOKEN = "shpat_" + "1" * 32
GITLAB_TRIGGER = "glptt-" + "x" * 24
LINEAR_KEY = "lin_api_" + "y" * 40
VAULT_TOKEN = "hvs." + "A" * 40
DOPPLER_TOKEN = "dp.st." + "b" * 43
POSTMAN_KEY = "PMAK-" + "c" * 24
PLANETSCALE_TOKEN = "pscale_tkn_" + "d" * 32
SUPABASE_KEY = "sbp_" + "e" * 40
DIGITALOCEAN_TOKEN = "dop_v1_" + "1" * 64
TERRAFORM_TOKEN = "atlasv1." + "z" * 60
PULUMI_TOKEN = "pul-" + "2" * 40
MAILGUN_KEY = "key-" + "3" * 32
TWILIO_KEY = "SK" + "4" * 32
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
    GITLAB_TOKEN,
    NPM_TOKEN,
    SENDGRID_KEY,
    ANTHROPIC_KEY,
    HF_TOKEN,
    OPENAI_KEY,
    TELEGRAM_TOKEN,
    DISCORD_WEBHOOK,
    SLACK_WEBHOOK,
    SHOPIFY_TOKEN,
    GITLAB_TRIGGER,
    LINEAR_KEY,
    VAULT_TOKEN,
    DOPPLER_TOKEN,
    POSTMAN_KEY,
    PLANETSCALE_TOKEN,
    SUPABASE_KEY,
    DIGITALOCEAN_TOKEN,
    TERRAFORM_TOKEN,
    PULUMI_TOKEN,
    MAILGUN_KEY,
    TWILIO_KEY,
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


def test_source_context_lines_are_redacted(tmp_path) -> None:
    import importlib.util
    import sys

    from strelton.core.redaction import redact
    from strelton.core.stack import capture_exception, configure_capture

    aws = "AKIA" + "IOSFODNN7EXAMPLE"
    jwt = "eyJhbGciOiJIUzI1NiJ9" + ".eyJzdWIiOiIxMjM0In0" + ".signature123"
    database = "postgres://admin:" + "hunter2" + "@db.internal:5432/app"
    client_secret = "nested-" + "client-secret-value"
    password = "plain-" + "password-value"
    module = tmp_path / "source_secrets.py"
    module.write_text(
        "\n".join(
            [
                f'AWS_KEY = "{aws}"',
                f'DB_URL = "{database}"',
                f"JWT = \"{jwt}\"",
                f'client_secret = "{client_secret}"',
                f'password = "{password}"',
                "def boom():",
                '    value = "still-secret"',
                '    raise RuntimeError("boom")',
                '    value = "after-secret"',
            ]
        ),
        encoding="utf-8",
    )
    configure_capture(source_context=True)
    try:
        spec = importlib.util.spec_from_file_location("source_secrets", module)
        loaded = importlib.util.module_from_spec(spec)
        sys.modules["source_secrets"] = loaded
        spec.loader.exec_module(loaded)
        try:
            loaded.boom()
        except Exception as exc:
            event = capture_exception(exc)
        frame = event["frames"][-1]
        assert "context_line" in frame
        cleaned = json.dumps(redact(event), default=str)
    finally:
        configure_capture(source_context=False)
        sys.modules.pop("source_secrets", None)
    for secret in (aws, jwt, database, client_secret, password):
        assert secret not in cleaned, f"leaked {secret!r}"
    assert "[Filtered]" in cleaned


def test_platform_tokens_redacted_in_text_and_nested() -> None:
    tokens = [
        GITLAB_TOKEN,
        NPM_TOKEN,
        SENDGRID_KEY,
        ANTHROPIC_KEY,
        HF_TOKEN,
        OPENAI_KEY,
        TELEGRAM_TOKEN,
        DISCORD_WEBHOOK,
        SLACK_WEBHOOK,
        SHOPIFY_TOKEN,
        GITLAB_TRIGGER,
        LINEAR_KEY,
        VAULT_TOKEN,
        DOPPLER_TOKEN,
        POSTMAN_KEY,
        PLANETSCALE_TOKEN,
        SUPABASE_KEY,
        DIGITALOCEAN_TOKEN,
        TERRAFORM_TOKEN,
        PULUMI_TOKEN,
        MAILGUN_KEY,
        TWILIO_KEY,
    ]
    event = {
        "message": "keys " + " ".join(tokens),
        "exception": {"values": [{"value": " ".join(tokens)}]},
        "extra": {"leaks": list(tokens)},
        "tags": {"note": tokens[0]},
    }
    cleaned = json.dumps(redact(event), default=str)
    for token in tokens:
        assert token not in cleaned, "leaked platform token"


def test_redaction_is_idempotent() -> None:
    payload = {
        "message": " ".join(SECRETS),
        "exception": {"values": [{"value": " ".join(SECRETS)}]},
        "extra": {"leaks": list(SECRETS)},
        "nested": [{"v": secret} for secret in SECRETS],
    }
    once = redact(payload)
    twice = redact(once)
    assert json.dumps(once, sort_keys=True, default=str) == json.dumps(
        twice, sort_keys=True, default=str
    )


def test_openai_prefix_spares_hyphenated_words() -> None:
    text = "risk-management task-runner long-hyphenated-word"
    cleaned = json.dumps(redact({"message": text}), default=str)
    assert "risk-management" in cleaned
    assert "task-runner" in cleaned


def test_telegram_rule_spares_timestamps() -> None:
    text = "at 12:34:56 and 2026-12-23T05:08:00Z all good"
    cleaned = json.dumps(redact({"message": text}), default=str)
    assert "12:34:56" in cleaned
    assert "2026-12-23T05:08:00Z" in cleaned


def test_webhook_rule_spares_lookalike_urls() -> None:
    text = (
        "see https://example.com/api/webhooks/1234 and "
        "https://api.slack.com/messaging/webhooks"
    )
    cleaned = json.dumps(redact({"message": text}), default=str)
    assert "https://example.com/api/webhooks/1234" in cleaned
    assert "https://api.slack.com/messaging/webhooks" in cleaned


def test_prefixed_families_spare_truncated_lookalikes() -> None:
    monkey = "monkey-" + "3" * 32
    text = (
        "keep hvs alone, PMAK alone, pscale_ alone, sbp_short, dp.st. short, "
        "shpat_ short, glptt- short, lin_api_ short, hvb. short, hvr. short, "
        "pul- short, key- short, SK alone, dop_v1_ short, atlasv1. short, "
        + monkey
    )
    cleaned = json.dumps(redact({"message": text}), default=str)
    for fragment in (
        "hvs alone",
        "PMAK alone",
        "pscale_ alone",
        "sbp_short",
        "dp.st. short",
        "shpat_ short",
        "glptt- short",
        "lin_api_ short",
        "hvb. short",
        "hvr. short",
        "pul- short",
        "key- short",
        "SK alone",
        "dop_v1_ short",
        "atlasv1. short",
        monkey,
    ):
        assert fragment in cleaned
