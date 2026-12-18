from __future__ import annotations

import builtins
import sys
from pathlib import Path

from strelton.ops.inventory import ImportTimer


def test_import_timer_never_patches_builtins(tmp_path: Path) -> None:
    module = tmp_path / "zz_timed_module.py"
    module.write_text("value = 42\n", encoding="utf-8")
    original = builtins.__import__
    sys.path.insert(0, str(tmp_path))
    try:
        with ImportTimer() as timer:
            assert builtins.__import__ is original
            import zz_timed_module

            assert zz_timed_module.value == 42
        assert builtins.__import__ is original
    finally:
        sys.path.remove(str(tmp_path))
        sys.modules.pop("zz_timed_module", None)
    assert any(record.module == "zz_timed_module" for record in timer.records)
    assert timer.slowest(1)[0]["module"] == "zz_timed_module"


def test_import_timer_removes_finder_on_exit() -> None:
    before = list(sys.meta_path)
    with ImportTimer():
        assert len(sys.meta_path) == len(before) + 1
    assert sys.meta_path == before
