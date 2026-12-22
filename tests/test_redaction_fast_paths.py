from strelton.core.redaction import RedactionPolicy, Redactor


def test_allow_keys_preserve_values_and_do_not_leak_into_sensitive_scan():
    redactor = Redactor(RedactionPolicy(allow_keys=frozenset({"token"})))
    result = redactor.redact({"token": "public-value", "password": "hunter2"})
    assert result == {"token": "public-value", "password": "[Filtered]"}


def test_session_identifiers_survive_redaction_but_session_secrets_do_not():
    redactor = Redactor(RedactionPolicy(entropy=False))
    result = redactor.redact(
        {
            "session_id": "session-abc",
            "sid": "session-abc",
            "session": "cookie-value",
            "sessionid": "cookie-value",
        }
    )
    assert result["session_id"] == "session-abc"
    assert result["sid"] == "session-abc"
    assert result["session"] == "[Filtered]"
    assert result["sessionid"] == "[Filtered]"


def test_structural_event_keys_are_not_treated_as_denied_keys():
    redactor = Redactor(RedactionPolicy(entropy=False))
    result = redactor.redact(
        {
            "event_id": "abc123",
            "event_type": "exception",
            "transaction_source": "url",
        }
    )
    assert result == {
        "event_id": "abc123",
        "event_type": "exception",
        "transaction_source": "url",
    }


def test_telemetry_identifiers_survive_redaction_even_when_numeric():
    redactor = Redactor(RedactionPolicy())
    payload = {
        "event_id": "12345678901234567890123456789012",
        "span_id": "5792619244176275",
        "parent_span_id": "1234567890123456",
        "trace_id": "12345678901234567890123456789012",
        "request_id": "12345678901234567890123456789012",
    }
    assert redactor.redact(payload) == payload


def test_ifsc_with_single_digit_is_redacted():
    redactor = Redactor(RedactionPolicy(entropy=False))
    assert redactor.redact("HDFC0ABCDEF") == "[Filtered]"


def test_aadhaar_and_upi_are_redacted():
    redactor = Redactor(RedactionPolicy(entropy=False))
    assert redactor.redact("aadhaar 1234 5678 9012") == "aadhaar [Filtered]"
    assert redactor.redact("pay user@okhdfcbank") == "pay [Filtered]"


def test_ipv4_is_truncated():
    redactor = Redactor(RedactionPolicy(entropy=False))
    assert redactor.redact("host 192.168.1.1") == "host 192.168.1.0"


def test_build_ids_are_preserved():
    redactor = Redactor(RedactionPolicy())
    assert redactor.redact("commit deadbeef12345678") == "commit deadbeef12345678"


def test_zero_budget_fails_closed():
    redactor = Redactor(RedactionPolicy(budget_seconds=0.0))
    assert redactor.redact({"message": "hello"}) == "[Filtered]"
    assert redactor.redact(7) == 7


def test_repeated_long_string_uses_same_redacted_value():
    redactor = Redactor(RedactionPolicy())
    text = "card 4111 1111 1111 1111 " + "x" * 128
    result = redactor.redact({"message": text, "exception": {"values": [{"value": text}]}})
    assert result["message"] == result["exception"]["values"][0]["value"]
    assert "4111 1111 1111 1111" not in result["message"]


def test_plain_hyphenated_text_and_paths_are_preserved():
    redactor = Redactor(RedactionPolicy())
    assert redactor.redact("strelton-parity-exception") == "strelton-parity-exception"
    path = "/workspace/strelton-stage1/<stdin>"
    assert redactor.redact(path) == path


def test_deadline_retry_preserves_top_level_event_mapping() -> None:
    from strelton.core.redaction import RedactionPolicy, redact_with_stats

    result, stats = redact_with_stats(
        {"message": "soak-1-11286 x", "password": "secret-value"},
        RedactionPolicy(budget_seconds=1e-12),
    )
    assert isinstance(result, dict)
    assert result["message"] == "soak-1-11286 x"
    assert result["password"] == "[Filtered]"
    assert stats["deadline"] >= 1


def test_str_and_sequence_subclasses_stay_redacted() -> None:
    class Tagged(str):
        pass

    class Items(list):
        pass

    redactor = Redactor(RedactionPolicy(entropy=False))
    text = redactor.redact(Tagged("token=super-secret-value"))
    assert "super-secret-value" not in text
    items = redactor.redact({"items": Items(["token=super-secret-value"])})
    assert "super-secret-value" not in items["items"][0]


def test_custom_mapping_and_safe_structural_containers_stay_redacted() -> None:
    from collections import UserDict

    redactor = Redactor(RedactionPolicy(entropy=False))
    payload = redactor.redact(UserDict({"token": "super-secret-value", "message": "ok"}))
    assert payload["token"] == "[Filtered]"
    nested = redactor.redact({"sdk": {"token": "super-secret-value"}})
    assert nested["sdk"]["token"] == "[Filtered]"


def test_int_subclass_is_preserved() -> None:
    class Count(int):
        pass

    redactor = Redactor(RedactionPolicy(entropy=False))
    assert redactor.redact(Count(7)) == 7


def test_structural_ids_survive_nested_payloads_and_mixed_casing():
    redactor = Redactor(RedactionPolicy())
    payload = {
        "contexts": {
            "trace": {
                "trace_id": "12345678901234567890123456789012",
                "TraceId": "12345678901234567890123456789012",
                "span_id": "5792619244176275",
                "replay_id": "9876543210987654",
            }
        },
        "span_id": ["5792619244176275", "1234567890123456"],
    }
    assert redactor.redact(payload) == payload


def test_structural_key_does_not_bypass_nested_secret_redaction():
    redactor = Redactor(RedactionPolicy())
    token = "ghp_" + "A" * 36
    result = redactor.redact(
        {
            "request_id": {
                "token": token,
                "message": f"authorization token={token}",
            }
        }
    )
    assert result["request_id"]["token"] == "[Filtered]"
    assert token not in result["request_id"]["message"]


def test_invalid_structural_identifier_is_still_scanned():
    redactor = Redactor(RedactionPolicy())
    token = "ghp_" + "A" * 36
    for value in (
        f"token={token}",
        f"prefix{token}",
        "xAKIAIOSFODNN7EXAMPLE",
        "password=hunter2",
        "bearer:super-secret-value",
    ):
        result = redactor.redact({"request_id": value})
        assert token not in result["request_id"]
        assert "hunter2" not in result["request_id"]
        assert "super-secret-value" not in result["request_id"]


def test_structural_identifier_length_is_bounded():
    redactor = Redactor(RedactionPolicy())
    value = "a" * 5000
    result = redactor.redact({"trace_id": value})
    assert len(result["trace_id"]) < len(value)
    assert result["trace_id"].endswith("...[truncated]")


# --- BUG-1 regression: redaction must not mangle code identifiers -------------
IDENTIFIERS = [
    "full_dispatch_request",
    "very_long_function_name_here",
    "send_welcome_email_to_customer",
    "http_server_request_duration_seconds",
    "process_incoming_webhook_payload",
]


def test_long_snake_case_identifiers_are_not_redacted():
    redactor = Redactor()
    for name in IDENTIFIERS:
        assert redactor.redact(name) == name, name


def test_stack_frame_identifiers_survive_redaction():
    redactor = Redactor()
    frames = [
        {
            "function": "full_dispatch_request",
            "module": "app.views",
            "filename": "views.py",
            "abs_path": "/srv/app/views.py",
            "package": "app.views",
            "lineno": 12,
            "in_app": True,
        }
    ]
    result = redactor.redact({"stacktrace": {"frames": frames}})
    assert result["stacktrace"]["frames"][0]["function"] == "full_dispatch_request"
    assert result["stacktrace"]["frames"][0]["module"] == "app.views"


def test_celery_style_transaction_name_survives_redaction():
    redactor = Redactor()
    result = redactor.redact({"transaction": "send_welcome_email_to_customer"})
    assert result["transaction"] == "send_welcome_email_to_customer"


def test_identifiers_in_free_text_survive_but_real_secrets_do_not():
    redactor = Redactor()
    message = (
        "failed inside full_dispatch_request for user alice@example.com "
        "with key " + "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
    )
    out = redactor.redact(message)
    assert "full_dispatch_request" in out
    assert "alice@example.com" not in out
    assert "ghp_" not in out


def test_secret_shapes_are_still_redacted_after_identifier_fix():
    redactor = Redactor()
    secrets = [
        "AKIA" + "IOSFODNN7EXAMPLE",
        "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789",
        "xoxb-" + "123456789012-abcdefghijklmnop",
        "sk_" + "live_" + "abcdefghijklmnopqrstuvwx",
        "AIza" + "SyA1234567890abcdefghijklmnopqrstuv",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0In0.signature123",
        "4111 1111 1111 1111",
        "123-45-6789",
        "user@example.com",
        "Bearer " + "abcdefghijklmnopqrstuvwxyz123456",
    ]
    for secret in secrets:
        out = redactor.redact(secret)
        assert out != secret, f"leaked: {secret!r}"
