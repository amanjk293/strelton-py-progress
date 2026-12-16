from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_license_files_are_mit() -> None:
    root = (ROOT / "LICENSE").read_text(encoding="utf-8")
    package = (ROOT / "packages" / "strelton" / "LICENSE").read_text(encoding="utf-8")
    assert root == package
    assert root.startswith("MIT License\n")
    assert "Permission is hereby granted, free of charge" in root


def test_package_metadata_declares_mit() -> None:
    text = (ROOT / "packages" / "strelton" / "pyproject.toml").read_text(
        encoding="utf-8"
    )
    assert 'license = { text = "MIT" }' in text
    assert '"License :: OSI Approved :: MIT License"' in text
