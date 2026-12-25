import time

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


def test_adversarial_prefix_runs_stay_fast_and_do_not_leak():
    redactor = Redactor(RedactionPolicy(budget_seconds=30.0))
    prefix_runs = "hvs atlasv1. key- sk- dop_v1_ pul- pscale_tkn_ dp.st. "
    secret = "key-" + "3" * 32

    # Under the 4096-char string cap, so the regexes really scan adversarial runs.
    scanned = secret + " " + prefix_runs * 60
    assert len(scanned) < 4096
    start = time.perf_counter()
    result = redactor.redact({"message": scanned})
    elapsed = time.perf_counter() - start
    assert secret not in result["message"]
    assert "[truncated]" not in result["message"]
    assert elapsed < 2.0

    # Over the cap, the huge string must truncate fast and still drop the secret.
    huge = secret + " " + "x" * 200_000
    start = time.perf_counter()
    result = redactor.redact({"message": huge})
    elapsed = time.perf_counter() - start
    assert secret not in result["message"]
    assert "[truncated]" in result["message"]
    assert elapsed < 2.0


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


def test_a_sensitive_value_is_still_scrubbed_from_other_strings():
    redactor = Redactor()
    secret = "hunter2-correct-horse-battery"
    result = redactor.redact({"password": secret, "message": f"login failed with {secret}"})
    assert result["password"] == "[Filtered]"
    assert secret not in result["message"]


def test_a_value_cached_before_a_secret_appeared_is_not_reused():
    redactor = Redactor()
    secret = "the quick brown fox jumps over"
    assert redactor.redact({"message": secret})["message"] == secret
    result = redactor.redact({"token": secret, "message": f"leaked {secret}"})
    assert result["token"] == "[Filtered]"
    assert secret not in result["message"]


def test_short_values_are_cached_across_events():
    redactor = Redactor()
    assert redactor.redact({"kind": "ValueError"}) == {"kind": "ValueError"}
    assert "ValueError" in redactor._value_cache


def test_a_short_value_cached_before_a_secret_appeared_is_not_reused():
    redactor = Redactor()
    secret = "s3cr3t-9f2a"
    assert redactor.redact({"message": secret})["message"] == secret
    result = redactor.redact({"token": secret, "message": f"leaked {secret}"})
    assert result["token"] == "[Filtered]"
    assert secret not in result["message"]
