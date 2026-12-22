from __future__ import annotations

import importlib.util
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packages" / "strelton"
AUDIT = ROOT / "tools" / "wheel_audit.py"

METADATA = {"LICENSE", "README.md", "pyproject.toml", "__pycache__"}


def _wheel_section() -> str:
    text = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    block = text.split("[tool.hatch.build.targets.wheel]", 1)[1]
    return block.split("\n[", 1)[0]


def _wheel_include() -> set[str]:
    block = _wheel_section()
    match = re.search(r"^include = \[(.*?)\]", block, re.MULTILINE | re.DOTALL)
    assert match is not None, "the wheel target declares no include list"
    return set(re.findall(r'"([^"]+)"', match.group(1)))


def _wheel_sources() -> dict[str, str]:
    block = _wheel_section()
    match = re.search(r"^sources = \{(.*?)\}", block, re.MULTILINE | re.DOTALL)
    assert match is not None, "the wheel target declares no sources mapping"
    return dict(re.findall(r'"([^"]*)"\s*=\s*"([^"]*)"', match.group(1)))


def _entry_point() -> tuple[str, str]:
    text = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    block = text.split("[project.entry-points.pytest11]", 1)[1]
    block = block.split("\n[", 1)[0]
    match = re.search(r'^"?([^"=\s]+)"?\s*=\s*"([^"]+)"', block, re.MULTILINE)
    assert match is not None, "the package declares no pytest11 entry point"
    return match.group(1), match.group(2)


def test_every_package_entry_is_included_in_the_wheel():
    include = _wheel_include()
    assert "**/*.py" in include
    entries = {
        path.name
        for path in PACKAGE.iterdir()
        if path.is_dir() or path.suffix in {".py", ".typed"}
    }
    dropped = sorted(
        entry
        for entry in entries - METADATA
        if entry not in include
        and not (PACKAGE / entry).is_dir()
        and not entry.endswith(".py")
    )
    assert not dropped, f"the wheel include list would drop {dropped}"
    empty_dirs = sorted(
        entry for entry in entries - METADATA
        if (PACKAGE / entry).is_dir() and not any((PACKAGE / entry).rglob("*.py"))
    )
    assert not empty_dirs, f"directories with no python module cannot ship: {empty_dirs}"


def test_wheel_places_the_package_under_its_import_name():
    assert _wheel_sources() == {"": "strelton"}


def test_editable_install_points_at_the_source_tree():
    block = _wheel_section()
    assert 'dev-mode-dirs = [".."]' in block, "editable installs must resolve to the source tree"
    assert "force-include" not in block, (
        "hatchling copies force-included files into editable builds, shadowing the pth"
    )


def test_pytest_entry_point_is_named_after_its_module():
    name, value = _entry_point()
    assert name == value == "strelton.qa_plugin"


def test_conftest_pytest_plugins_declaration_does_not_double_register():
    from _pytest.config import PytestPluginManager

    name, value = _entry_point()
    manager = PytestPluginManager()
    manager.register(importlib.import_module(value), name)
    manager.import_plugin(value)
    assert manager.get_plugin(value) is not None


def _audit_module():
    spec = importlib.util.spec_from_file_location("wheel_audit", AUDIT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_audit_flags_a_source_file_missing_from_the_wheel(tmp_path):
    audit = _audit_module()
    wheel = tmp_path / "partial.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr("strelton/__init__.py", "")
        archive.writestr("strelton/py.typed", "")
    assert audit.inspect(wheel) == 1


def test_audit_accepts_a_complete_wheel(tmp_path):
    audit = _audit_module()
    wheel = tmp_path / "complete.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name in sorted(audit.source_names()):
            archive.writestr(name, "")
    assert audit.inspect(wheel) == 0
