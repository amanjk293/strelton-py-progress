from __future__ import annotations

import zipfile
from pathlib import Path

from strelton.ops.source_context import create_source_bundle, verify_source_bundle


def test_source_bundle_has_verified_manifest(tmp_path: Path) -> None:
    source = tmp_path / "app"
    source.mkdir()
    (source / "main.py").write_text("print('hello')\n", encoding="utf-8")
    (source / "nested").mkdir()
    (source / "nested" / "worker.py").write_text("x = 1\n", encoding="utf-8")
    output = tmp_path / "bundle.zip"
    result = create_source_bundle([source], output)
    assert len(result.files) == 2
    with zipfile.ZipFile(output) as bundle:
        assert "MANIFEST.json" in bundle.namelist()
    assert verify_source_bundle(output) == {
        "ok": True,
        "files": 2,
        "missing": [],
        "mismatched": [],
        "extra": [],
    }


def test_source_bundle_verification_detects_tampering(tmp_path: Path) -> None:
    source = tmp_path / "app"
    source.mkdir()
    (source / "main.py").write_text("print('hello')\n", encoding="utf-8")
    output = tmp_path / "bundle.zip"
    create_source_bundle([source], output)
    with zipfile.ZipFile(output) as bundle:
        manifest = bundle.read("MANIFEST.json")
    with zipfile.ZipFile(output, "w") as bundle:
        bundle.writestr("MANIFEST.json", manifest)
        bundle.writestr("main.py", "tampered\n")
    report = verify_source_bundle(output)
    assert report["ok"] is False
    assert report["mismatched"] == ["main.py"]


def test_source_bundle_without_manifest_is_rejected(tmp_path: Path) -> None:
    output = tmp_path / "empty.zip"
    with zipfile.ZipFile(output, "w") as bundle:
        bundle.writestr("main.py", "x = 1\n")
    assert verify_source_bundle(output)["ok"] is False
