from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"
PACKAGE = ROOT / "packages" / "strelton" / "pyproject.toml"
HEADER = re.compile(
    r"^## (?:\[(?P<version>\d+\.\d+\.\d+)\] - (?P<date>\S+)|(?P<unreleased>Unreleased))\s*$"
)


def _semver(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split("."))


def sections(text: str) -> list[tuple[str, str | None]]:
    found: list[tuple[str, str | None]] = []
    for line in text.splitlines():
        match = HEADER.match(line)
        if match is None:
            continue
        if match.group("unreleased"):
            found.append(("Unreleased", None))
        else:
            found.append((match.group("version"), match.group("date")))
    return found


def package_version() -> str:
    return tomllib.loads(PACKAGE.read_text(encoding="utf-8"))["project"]["version"]


def problems(text: str, version: str | None = None) -> list[str]:
    found = sections(text)
    issues: list[str] = []
    if not found:
        return ["no release sections found"]
    if found[0][0] != "Unreleased":
        issues.append("first section is not Unreleased")
    releases = [(name, date) for name, date in found if name != "Unreleased"]
    for name, date in releases:
        if date is None or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            issues.append(f"{name}: date {date!r} is not YYYY-MM-DD")
    versions = [name for name, _ in releases]
    for earlier, later in zip(versions, versions[1:]):
        if _semver(earlier) <= _semver(later):
            issues.append(f"{earlier} is listed above {later} but is not newer")
    iso = re.compile(r"\d{4}-\d{2}-\d{2}")
    for (name, date), (next_name, next_date) in zip(releases, releases[1:]):
        both_iso = bool(date and next_date and iso.fullmatch(date) and iso.fullmatch(next_date))
        if both_iso and date and next_date and date < next_date:
            issues.append(f"{name} dated {date} sits above {next_name} dated {next_date}")
    newest = version or package_version()
    if versions and versions[0] != newest:
        issues.append(f"newest release {versions[0]} is not the package version {newest}")
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="strelton-changelog-audit",
        description=(
            "CHANGELOG.md keeps a shape a reader can trust: Unreleased first, versions "
            "strictly descending, dates never moving forward down the file, ISO dates, "
            "and the newest release equal to the package version."
        ),
    )
    parser.add_argument("--file", type=Path, default=CHANGELOG)
    args = parser.parse_args(argv)
    issues = problems(args.file.read_text(encoding="utf-8"))
    for issue in issues:
        print(f"changelog: {issue}")
    if issues:
        return 1
    print(f"changelog ok: {len(sections(args.file.read_text(encoding='utf-8')))} sections")
    return 0


if __name__ == "__main__":
    sys.exit(main())
