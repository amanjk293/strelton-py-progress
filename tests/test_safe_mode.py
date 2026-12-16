from __future__ import annotations

import logging

import pytest

import strelton


def test_bad_dsn_disables_sdk_with_one_warning(caplog):
    with caplog.at_level(logging.WARNING, logger="strelton"):
        assert strelton.init("not-a-dsn") is False
    warnings = [
        record for record in caplog.records if "strelton disabled" in record.message
    ]
    assert len(warnings) == 1
    assert "not-a-dsn" not in caplog.text


def test_bad_dsn_never_logs_secret(caplog):
    dsn = "https://0123456789abcdef0123456789abcdef@example.invalid/1"
    with caplog.at_level(logging.WARNING, logger="strelton"):
        assert strelton.init(dsn) is False
    assert "0123456789abcdef0123456789abcdef" not in caplog.text
    assert "<redacted>" in caplog.text or "not allowlisted" in caplog.text


def test_strict_mode_still_raises():
    with pytest.raises(ValueError):
        strelton.init("not-a-dsn", strict=True)


def test_safe_mode_false_still_raises():
    with pytest.raises(ValueError):
        strelton.init("not-a-dsn", safe_mode=False)
