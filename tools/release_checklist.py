#!/usr/bin/env python3
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_release_gate():
    spec = importlib.util.spec_from_file_location(
        "release_gate", ROOT / "tools" / "release_gate.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("cannot load release_gate")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


release_gate = _load_release_gate()

VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:(?:a|b|rc)\d+)?(?:\.post\d+)?$")
PRERELEASE_RE = re.compile(r"^\d+\.\d+\.\d+(?:a|b|rc)\d+$")


def problems(version: str, *, allow_final: bool, require_clean: bool) -> list[str]:
    found: list[str] = []
    if not VERSION_RE.match(version):
        return [f"invalid PEP 440 release version: {version!r}"]
    if not allow_final and not PRERELEASE_RE.match(version):
        found.append(
            "release candidates must use a PEP 440 pre-release such as 1.6.2rc1"
        )
    versions = {
        "init": release_gate.version_from_init(),
        "pyproject": release_gate.version_from_pyproject(),
        "uv.lock": release_gate.version_from_lock(),
        "drillkit": release_gate.version_from_drills(),
    }
    for label, value in versions.items():
        if value != version:
            found.append(f"version mismatch in {label}: {value!r}")
    if not release_gate.changelog_has(version):
        found.append(f"CHANGELOG.md has no section for {version}")
    if require_clean and release_gate.git("status", "--porcelain"):
        found.append("working tree is dirty")
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="strelton-release-checklist")
    parser.add_argument("--version", required=True)
    parser.add_argument("--allow-final", action="store_true")
    parser.add_argument("--require-clean", action="store_true")
    args = parser.parse_args(argv)
    found = problems(
        args.version,
        allow_final=args.allow_final,
        require_clean=args.require_clean,
    )
    if found:
        for problem in found:
            print(f"FAIL: {problem}", file=sys.stderr)
        return 1
    print(f"release checklist prerequisites pass for {args.version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
