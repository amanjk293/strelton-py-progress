from __future__ import annotations

import json
from pathlib import Path

import strelton
import strelton._facade as facade
from strelton.ops.config_file import load_config

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def test_load_json_config(tmp_path: Path, monkeypatch):
    (tmp_path / "strelton.json").write_text(
        json.dumps({"dsn": DSN, "environment": "staging", "sample_rate": 0.5})
    )
    monkeypatch.chdir(tmp_path)
    values = load_config()
    assert values["dsn"] == DSN
    assert values["environment"] == "staging"


def test_init_uses_local_config_file(tmp_path: Path, monkeypatch):
    (tmp_path / "strelton.json").write_text(
        json.dumps(
            {
                "dsn": DSN,
                "environment": "config-file",
                "traces_sample_rate": 0.25,
                "max_breadcrumbs": 11,
            }
        )
    )
    monkeypatch.chdir(tmp_path)
    assert strelton.init(dry_run=True) is True
    try:
        config = facade._state.config
        assert config.environment == "config-file"
        assert config.traces_sample_rate == 0.25
        assert config.max_breadcrumbs == 11
    finally:
        strelton.close(0.1)


def test_explicit_options_override_config_file(tmp_path: Path, monkeypatch):
    (tmp_path / "strelton.json").write_text(
        json.dumps({"dsn": DSN, "traces_sample_rate": 0.25})
    )
    monkeypatch.chdir(tmp_path)
    assert strelton.init(dry_run=True, traces_sample_rate=0.75) is True
    try:
        assert facade._state.config.traces_sample_rate == 0.75
    finally:
        strelton.close(0.1)
