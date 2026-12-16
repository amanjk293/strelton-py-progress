from __future__ import annotations

from strelton.ops.config_lint import lint_config


def test_valid_config_has_no_errors():
    result = lint_config({"sample_rate": 1.0, "traces_sample_rate": 0.1})
    assert result["ok"] is True
    assert result["errors"] == []


def test_invalid_type_is_an_error():
    result = lint_config({"sample_rate": "high"})
    assert result["ok"] is False
    assert result["errors"]


def test_dangerous_combinations_warn():
    result = lint_config(
        {"sample_rate": 0, "traces_sample_rate": 0.1, "tracing": False, "debug": True},
        env={"STRELTON_ENVIRONMENT": "production"},
    )
    assert result["ok"] is True
    assert any("sample_rate=0" in item for item in result["warnings"])
    assert any("tracing is disabled" in item for item in result["warnings"])
    assert any("debug" in item for item in result["warnings"])


def test_unknown_option_warns():
    result = lint_config({"totally_unknown": 1})
    assert any("unknown option" in item for item in result["warnings"])
