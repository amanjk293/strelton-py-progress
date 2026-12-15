#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
DISCLOSURE = (
    "This release was prepared by an AI agent (OpenHands) on behalf of the "
    "repository owner."
)
_HEADING = re.compile(
    r"^## \[(?P<version>[^\]]+)\](?: - (?P<date>\d{4}-\d{2}-\d{2}))?\s*$",
    re.MULTILINE,
)


def sections(text: str) -> list[tuple[str, str]]:
    matches = list(_HEADING.finditer(text))
    result = []
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        result.append((match.group("version"), text[match.end() : end].strip()))
    return result


def build_body(version: str, changelog: Path = CHANGELOG) -> str:
    version = version.removeprefix("v")
    entries = sections(changelog.read_text())
    for index, (entry_version, entry_body) in enumerate(entries):
        if entry_version != version:
            continue
        previous = entries[index + 1][0] if index + 1 < len(entries) else None
        lines = [
            DISCLOSURE,
            "",
            "## What changed",
            "",
            entry_body,
            "",
            "## Install",
            "",
            "```bash",
            f"python -m pip install --upgrade strelton=={version}",
            "```",
            "",
            f"PyPI: https://pypi.org/project/strelton/{version}/",
        ]
        if previous:
            lines.extend(
                [
                    "",
                    f"**Full diff**: https://github.com/strelton/py/compare/"
                    f"v{previous}...v{version}",
                ]
            )
        return "\n".join(lines) + "\n"
    raise SystemExit(f"no changelog section for {version}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render GitHub release notes")
    parser.add_argument("version", help="version or tag, for example 1.4.6 or v1.4.6")
    parser.add_argument("--changelog", type=Path, default=CHANGELOG)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    body = build_body(args.version, args.changelog)
    if args.output:
        args.output.write_text(body)
    else:
        sys.stdout.write(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
