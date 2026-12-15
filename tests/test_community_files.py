from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_community_files_exist() -> None:
    for name in (
        "README.md",
        "CONTRIBUTING.md",
        "CODE_OF_CONDUCT.md",
        "SECURITY.md",
        "LICENSE",
    ):
        assert (ROOT / name).is_file(), name


def test_readme_links_community_files() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for name in ("CONTRIBUTING.md", "CODE_OF_CONDUCT.md", "SECURITY.md", "LICENSE"):
        assert f"/blob/HEAD/{name}" in text


def test_conduct_and_security_content() -> None:
    conduct = (ROOT / "CODE_OF_CONDUCT.md").read_text(encoding="utf-8")
    security = (ROOT / "SECURITY.md").read_text(encoding="utf-8")
    assert "Contributor Covenant" in conduct
    assert "harassment-free" in conduct
    assert "security/advisories/new" in security
    assert "Do not open a public issue" in security
