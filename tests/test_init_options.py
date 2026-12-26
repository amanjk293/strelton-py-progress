from __future__ import annotations

import logging

import pytest

import strelton

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def test_strict_unknown_option_has_did_you_mean():
    with pytest.raises(TypeError, match="did you mean 'traces_sample_rate'"):
        strelton.init(dsn=DSN, dry_run=True, traces_sample_rat=0.5, strict=True)


def test_strict_rejects_wrong_option_type():
    with pytest.raises(TypeError, match="sample_rate"):
        strelton.init(dsn=DSN, dry_run=True, sample_rate="high", strict=True)


def test_strict_rejects_out_of_range_option():
    with pytest.raises(ValueError, match=r"between 0\.0 and 1\.0"):
        strelton.init(dsn=DSN, dry_run=True, traces_sample_rate=1.5, strict=True)


def test_strict_rejects_negative_integer_option():
    with pytest.raises(ValueError, match="zero or more"):
        strelton.init(dsn=DSN, dry_run=True, max_retries=-1, strict=True)


def test_non_strict_invalid_option_warns(caplog):
    with caplog.at_level(logging.WARNING, logger="strelton"), pytest.raises(ValueError):
        strelton.init(dsn=DSN, dry_run=True, sample_rate=2.0)
    assert any("invalid option" in record.message for record in caplog.records)


def test_option_env_parity_table():
    sources = strelton.init_option_sources()
    assert sources["dsn"]["env"] == "STRELTON_DSN"
    assert sources["sample_rate"]["env"] == "STRELTON_SAMPLE_RATE"
    assert all(entry["env"].startswith("STRELTON_") for entry in sources.values())


def test_doctor_reports_option_sources():
    from strelton.ops.doctor import run_doctor

    report = run_doctor(
        env={
            "STRELTON_DSN": DSN,
            "STRELTON_SAMPLE_RATE": "0.25",
        }
    )
    sources = report["checks"]["option_sources"]
    assert sources["dsn"] == {"env": "STRELTON_DSN", "set": True}
    assert sources["sample_rate"] == {
        "env": "STRELTON_SAMPLE_RATE",
        "set": True,
    }
    assert sources["release"]["set"] is False


def test_diagnostics_include_option_sources(monkeypatch):
    monkeypatch.setenv("STRELTON_TRACES_SAMPLE_RATE", "0.5")
    diagnostics = strelton.get_init_diagnostics()
    assert diagnostics["option_sources"]["traces_sample_rate"]["set"] is True


Http404 = type("Http404", (Exception,), {"__module__": __name__})
_ENV_ONLY = frozenset(
    {
        "connection",
        "environment_source",
        "host_agent_socket",
        "importtime_path",
        "perf",
        "process_model",
        "release_source",
        "tunnel",
    }
)


def _capture(options):
    seen = []
    try:
        assert strelton.init(
            dsn=DSN,
            dry_run=True,
            handler=seen.append,
            integrations=[],
            default_integrations=False,
            **options,
        )
        strelton.capture_exception(Http404("nope"))
        strelton.capture_exception(ValueError("real"))
    finally:
        strelton.close(0.2)
    return [event["type"].split(".")[-1] for event in seen]


def test_every_config_field_is_accepted_by_init():
    import dataclasses

    from strelton import _facade
    from strelton.core.config import Config

    fields = {field.name for field in dataclasses.fields(Config)}
    assert fields - _ENV_ONLY - _facade._KNOWN_INIT_OPTIONS == set()


def test_control_flow_capture_sends_a_framework_exception():
    assert _capture({}) == ["ValueError"]
    assert _capture({"control_flow": "capture"}) == ["Http404", "ValueError"]


def test_ignore_errors_takes_a_tuple():
    assert _capture({"ignore_errors": ("Http404",)}) == ["ValueError"]
    assert _capture({"ignore_errors": ("ValueError", "Http404")}) == []


def test_unknown_option_warns_without_strict(caplog):
    with caplog.at_level(logging.WARNING, logger="strelton"):
        _capture({"nonsense_option": 1})
    assert any("unknown option" in record.message for record in caplog.records)
