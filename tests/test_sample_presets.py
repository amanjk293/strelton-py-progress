from __future__ import annotations

import pytest

import strelton
import strelton._facade as facade

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


@pytest.mark.parametrize(
    ("preset", "traces", "breadcrumbs", "debug"),
    [
        ("errors-only", 0.0, 0, False),
        ("balanced", 0.1, 50, False),
        ("debug", 1.0, 100, True),
    ],
)
def test_sample_presets(preset, traces, breadcrumbs, debug):
    assert strelton.init(dsn=DSN, dry_run=True, sample_preset=preset)
    try:
        config = facade._state.config
        assert config.sample_rate == 1.0
        assert config.traces_sample_rate == traces
        assert config.max_breadcrumbs == breadcrumbs
        assert config.debug is debug
    finally:
        strelton.close(0.1)


def test_explicit_rates_override_preset():
    assert strelton.init(
        dsn=DSN,
        dry_run=True,
        sample_preset="errors-only",
        traces_sample_rate=0.5,
        max_breadcrumbs=7,
    )
    try:
        assert facade._state.config.traces_sample_rate == 0.5
        assert facade._state.config.max_breadcrumbs == 7
    finally:
        strelton.close(0.1)


def test_invalid_preset_is_rejected():
    with pytest.raises(ValueError, match="sample_preset"):
        strelton.init(dsn=DSN, dry_run=True, sample_preset="everything")
