from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("matplotlib")

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from strelton.integrations.plotting import (
    MatplotlibInstrumentation,
    MatplotlibNotInstalledError,
    instrument_matplotlib,
)


def test_instrument_matplotlib_emits_save_and_show_events(
    tmp_path: Path,
) -> None:
    events: list[dict[str, Any]] = []
    integration = instrument_matplotlib(events.append)
    try:
        figure, axis = plt.subplots()
        axis.plot([1, 2, 3], [1, 4, 9])
        png = tmp_path / "plot.png"
        svg = tmp_path / "plot.svg"
        figure.savefig(png)
        plt.savefig(svg)
        plt.show()
    finally:
        integration.uninstall()
        plt.close("all")

    assert png.is_file()
    assert svg.is_file()
    assert [event["operation"] for event in events] == [
        "figure.savefig",
        "pyplot.savefig",
        "pyplot.show",
    ]
    assert [event["status"] for event in events] == ["ok", "ok", "ok"]
    assert [event["format"] for event in events] == ["png", "svg", None]
    assert all(event["type"] == "plot" for event in events)
    assert all(event["library"] == "matplotlib" for event in events)


def test_instrument_matplotlib_records_save_errors(tmp_path: Path) -> None:
    events: list[dict[str, Any]] = []
    integration = instrument_matplotlib(events.append)
    try:
        with pytest.raises(FileNotFoundError):
            plt.savefig(tmp_path / "missing" / "plot.png")
    finally:
        integration.uninstall()
        plt.close("all")

    assert events[-1]["status"] == "error"
    assert events[-1]["error_type"] == "FileNotFoundError"
    assert events[-1]["format"] == "png"


def test_matplotlib_context_manager_restores_pyplot() -> None:
    original = plt.savefig
    with MatplotlibInstrumentation() as integration:
        assert plt.savefig is not original
        assert integration.install() == []
    assert plt.savefig is original


def test_matplotlib_not_installed_error_is_import_error() -> None:
    assert issubclass(MatplotlibNotInstalledError, ImportError)
