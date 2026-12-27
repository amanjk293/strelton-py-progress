import dataclasses
import logging
from pathlib import Path

import pytest

import strelton
from strelton import _facade
from strelton.core.config import Config

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DOC = ROOT / "docs" / "reference" / "CONFIG.md"
DSN = "http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


def rows() -> dict[str, dict[str, str]]:
    documented = {}
    for line in CONFIG_DOC.read_text(encoding="utf-8").splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        documented[cells[0].strip("`")] = {
            "type": cells[1].strip("`"),
            "default": cells[2].strip("`"),
            "environment": cells[3],
            "keyword": cells[4].strip("`"),
        }
    return documented


def keyword_of(name: str) -> str | None:
    cell = rows()[name]["keyword"]
    return None if cell == "environment only" else cell


def test_the_reference_lists_every_config_field_and_nothing_else() -> None:
    fields = {field.name for field in dataclasses.fields(Config)}
    documented = set(rows())
    assert documented == fields


def test_documented_defaults_match_the_live_config() -> None:
    defaults = Config()
    wrong = [
        (name, row["default"], repr(getattr(defaults, name)))
        for name, row in rows().items()
        if repr(getattr(defaults, name)) != row["default"]
    ]
    assert wrong == []


def test_a_documented_keyword_never_warns_and_an_environment_only_field_always_does(caplog) -> None:
    documented = rows()
    defaults = Config()
    problems = []
    for name in documented:
        keyword = keyword_of(name)
        option = keyword or name
        _facade._WARNED_OPTIONS.clear()
        options = {option: getattr(defaults, name)}
        options.setdefault("dry_run", True)
        options.setdefault("dsn", DSN)
        with caplog.at_level(logging.WARNING, logger="strelton"):
            caplog.clear()
            strelton.init(
                handler=lambda event: None,
                integrations=[],
                default_integrations=False,
                **options,
            )
            warned = any("unknown option" in record.message for record in caplog.records)
        strelton.close(0.05)
        if keyword is not None and warned:
            problems.append((name, keyword, "documented keyword warns"))
        if keyword is None and not warned:
            problems.append((name, option, "environment-only field silently accepted"))
    assert problems == []


@pytest.mark.parametrize(
    ("variable", "field", "value"),
    [
        ("STRELTON_TRACING", "tracing_enabled", True),
        ("STRELTON_TRACING_ENABLED", "tracing_enabled", True),
        ("STRELTON_QUEUE_DIR", "queue_dir", "/tmp/strelton-queue-a"),
        ("STRELTON_SPOOL", "queue_dir", "/tmp/strelton-queue-b"),
        ("STRELTON_PERF", "perf", "observe"),
        ("STRELTON_IMPORTTIME_PATH", "importtime_path", "/tmp/importtime.json"),
        ("STRELTON_TUNNEL", "tunnel", "tun-1"),
        ("STRELTON_HOST_AGENT_SOCKET", "host_agent_socket", "/tmp/agent.sock"),
        ("STRELTON_DSN", "connection", DSN),
        (
            "STRELTON_KEY",
            "connection",
            "http://127.0.0.1:9/1",
        ),
    ],
)
def test_documented_environment_variables_are_read(variable, field, value) -> None:
    env = {variable: str(value)}
    if variable == "STRELTON_KEY":
        env = {
            "STRELTON_KEY": "bra_test_" + "f" * 24,
            "STRELTON_ENDPOINT": "http://127.0.0.1:9",
            "STRELTON_PROJECT": "1",
        }
    config = Config.from_environment(env)
    read = getattr(config, field)
    if field == "connection":
        assert read is not None and read.project is not None
    else:
        assert read == value
