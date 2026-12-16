from __future__ import annotations

from strelton.integrations.registry import INTEGRATIONS


def test_scientific_libraries_are_registered():
    names = {item.name for item in INTEGRATIONS}
    assert {"numpy", "pandas", "scipy", "sklearn", "polars", "xarray"} <= names
