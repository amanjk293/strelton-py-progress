from strelton.core.redaction import RedactionPolicy, Redactor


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
