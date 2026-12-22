from __future__ import annotations

import importlib.util
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "packages" / "strelton"
AUDIT = ROOT / "tools" / "wheel_audit.py"

METADATA = {"LICENSE", "README.md", "pyproject.toml", "__pycache__"}


def _force_include_keys() -> set[str]:
    text = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    block = text.split("[tool.hatch.build.targets.wheel.force-include]", 1)[1]
    block = block.split("[tool.", 1)[0]
    return set(re.findall(r'^"([^"]+)"\s*=', block, re.MULTILINE))


def _audit_module():
    spec = importlib.util.spec_from_file_location("wheel_audit", AUDIT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_every_package_entry_is_force_included():
    keys = _force_include_keys()
    entries = {
        path.name
        for path in PACKAGE.iterdir()
        if path.is_dir() or path.suffix in {".py", ".typed"}
    }
    missing = sorted(entries - keys - METADATA)
    assert not missing, f"hatch force-include would drop {missing} from the wheel"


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
