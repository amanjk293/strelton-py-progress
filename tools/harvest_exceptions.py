#!/usr/bin/env python3

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path
from typing import Any


def harvest(root: Path) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Raise):
                continue
            exc = node.exc
            name = "re-raise"
            if isinstance(exc, ast.Call):
                exc = exc.func
            if isinstance(exc, ast.Name):
                name = exc.id
            elif isinstance(exc, ast.Attribute):
                name = exc.attr
            found.append(
                {
                    "file": str(path),
                    "line": node.lineno,
                    "exception": name,
                }
            )
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", nargs="?", default="packages")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    sites = harvest(Path(args.root))
    if args.json:
        print(json.dumps(sites, indent=2))
    else:
        for site in sites:
            print(f"{site['file']}:{site['line']}: {site['exception']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
