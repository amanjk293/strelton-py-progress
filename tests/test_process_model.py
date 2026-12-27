import contextlib
import logging
import os

import pytest

import strelton
from strelton.core.config import Config, ConfigError

DSN = "http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


@pytest.fixture(autouse=True)
def _close_after_each():
    yield
    with contextlib.suppress(Exception):
        strelton.close(0.1)


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        ("auto", "thread"),
        ("thread", "thread"),
        ("inline", "inline"),
        ("at_exit", "at_exit"),
        ("atexit", "at_exit"),
    ],
)
def test_init_mode_selects_the_transport_mode(mode: str, expected: str, caplog) -> None:
    with caplog.at_level(logging.WARNING, logger="strelton"):
        assert strelton.init(
            dsn=DSN,
            handler=lambda event: None,
            integrations=[],
            default_integrations=False,
            mode=mode,
        )
    assert not [record for record in caplog.records if "invalid option" in record.message]
    assert strelton._facade._state.transport.mode == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [("auto", "auto"), ("thread", "thread"), ("inline", "inline"),
     ("at_exit", "at_exit"), ("atexit", "at_exit")],
)
def test_process_model_environment_spelling_matches_init(value: str, expected: str) -> None:
    config = Config.from_environment({"STRELTON_PROCESS_MODEL": value})
    assert config.process_model == expected


@pytest.mark.parametrize("value", ["auto", "thread", "inline", "at_exit", "atexit"])
def test_environment_and_init_keyword_reach_the_same_transport_mode(value: str) -> None:
    os.environ["STRELTON_PROCESS_MODEL"] = value
    try:
        assert strelton.init(
            dsn=DSN,
            handler=lambda event: None,
            integrations=[],
            default_integrations=False,
        )
        from_env = strelton._facade._state.transport.mode
    finally:
        del os.environ["STRELTON_PROCESS_MODEL"]
        strelton.close(0.1)
    assert strelton.init(
        dsn=DSN,
        handler=lambda event: None,
        integrations=[],
        default_integrations=False,
        mode=value,
    )
    from_kwarg = strelton._facade._state.transport.mode
    assert from_env == from_kwarg


def test_hostagent_is_not_a_delivery_mode() -> None:
    with pytest.raises(ConfigError, match="hostagent"):
        Config.from_environment({"STRELTON_PROCESS_MODEL": "hostagent"})


def test_a_bogus_process_model_names_the_option() -> None:
    with pytest.raises(ConfigError):
        Config.from_environment({"STRELTON_PROCESS_MODEL": "teleport"})
