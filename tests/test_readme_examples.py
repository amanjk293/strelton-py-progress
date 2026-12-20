from __future__ import annotations

from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
PACKAGE_README = ROOT / "packages" / "strelton" / "README.md"


def test_readme_positioning_and_sections() -> None:
    text = README.read_text(encoding="utf-8")
    assert "**Pure Python, zero runtime deps**" in text
    assert "Placeholder release" not in text
    assert "Error tracking and application monitoring" not in text
    for heading in (
        "## Installation",
        "## Quick Start",
        "## Delivery Guarantees",
        "## Resources",
    ):
        assert heading in text
    assert "CLAIMS.md" in text
    assert "CHANGELOG.md" in text
    assert "LICENSE" in text


def test_readme_quick_start_executes() -> None:
    text = README.read_text(encoding="utf-8")
    section = text.split("## Quick Start", 1)[1]
    block = section.split("```python", 1)[1].split("```", 1)[0]
    namespace: dict[str, Any] = {"__name__": "__readme_quickstart__"}
    exec(compile(block, str(README), "exec"), namespace)
    events = namespace["events"]
    assert events
    assert events[0]["event_type"] == "exception"


def test_readme_python_blocks_compile() -> None:
    text = README.read_text(encoding="utf-8")
    blocks = text.split("```python")[1:]
    assert blocks
    for index, block in enumerate(blocks):
        code = block.split("```", 1)[0]
        compile(code, f"{README}#python-block-{index}", "exec")


def test_package_readme_matches_root() -> None:
    assert PACKAGE_README.read_text(encoding="utf-8") == README.read_text(
        encoding="utf-8"
    )


def test_readme_images_use_repository_assets() -> None:
    text = README.read_text(encoding="utf-8")
    assert "data:image/svg+xml;base64," not in text
    for name in ("logo-dark.svg", "logo-light.svg", "hero.svg"):
        assert (ROOT / "docs" / "assets" / name).is_file()
        assert f"/docs/assets/{name}" in text
