#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
import tarfile
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

SKIP_DIRS = {
    ".git",
    ".hg",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    ".venv-stage1",
    "build",
    "dist",
    "node_modules",
    "venv",
    "__pycache__",
    "site-packages",
}
TEXT_SUFFIXES = {
    ".cfg",
    ".csv",
    ".ini",
    ".json",
    ".md",
    ".py",
    ".rst",
    ".sh",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}
TOKEN_PATTERNS = {
    "github-token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b"),
    "aws-access-key": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "aws-arn": re.compile(r"\barn:aws:[a-z0-9-]+:[a-z0-9-]*:[0-9]{12}:"),
    "aws-instance-id": re.compile(r"\bi-[0-9a-f]{8,17}\b"),
    "private-key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
}
IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str
    preview: str


def _public_ipv4(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    return not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    )


def _redact(value: str) -> str:
    if len(value) <= 8:
        return "<redacted>"
    return value[:4] + "..." + value[-2:]


def scan_text(path: str, text: str) -> list[Finding]:
    findings: list[Finding] = []
    for number, line in enumerate(text.splitlines(), 1):
        if "secret-scan: ignore" in line:
            continue
        for kind, pattern in TOKEN_PATTERNS.items():
            match = pattern.search(line)
            if match:
                findings.append(Finding(path, number, kind, _redact(match.group(0))))
        for match in IPV4.finditer(line):
            if _public_ipv4(match.group(0)):
                findings.append(Finding(path, number, "public-ipv4", match.group(0)))
    return findings


def _iter_paths(base: Path) -> Iterator[Path]:
    if base.is_file():
        yield base
        return
    for path in sorted(base.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(base)
        if any(part in SKIP_DIRS for part in relative.parts):
            continue
        yield path


def _read_text(path: Path) -> str | None:
    if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {"LICENSE", "Makefile"}:
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def _scan_archive(path: Path) -> list[Finding]:
    findings: list[Finding] = []
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                for name in archive.namelist():
                    if name.endswith("/"):
                        continue
                    try:
                        text = archive.read(name).decode("utf-8")
                    except (UnicodeDecodeError, KeyError):
                        continue
                    findings.extend(scan_text(f"{path}!{name}", text))
        elif tarfile.is_tarfile(path):
            with tarfile.open(path) as archive:
                for member in archive.getmembers():
                    if not member.isfile():
                        continue
                    handle = archive.extractfile(member)
                    if handle is None:
                        continue
                    try:
                        text = handle.read().decode("utf-8")
                    except UnicodeDecodeError:
                        continue
                    findings.extend(scan_text(f"{path}!{member.name}", text))
    except (OSError, tarfile.TarError, zipfile.BadZipFile):
        return []
    return findings


def scan(paths: Iterable[Path]) -> list[Finding]:
    findings: list[Finding] = []
    for base in paths:
        for path in _iter_paths(base):
            if path.suffix in {".whl", ".tar", ".gz", ".zip"}:
                findings.extend(_scan_archive(path))
                continue
            text = _read_text(path)
            if text is not None:
                findings.extend(scan_text(str(path), text))
    return findings


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="secret-scan")
    parser.add_argument("paths", nargs="*", default=["."])
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    findings = scan([Path(path) for path in args.paths])
    if args.json:
        print(json.dumps([asdict(finding) for finding in findings], indent=2))
    else:
        for finding in findings:
            print(f"{finding.path}:{finding.line}: {finding.kind}: {finding.preview}")
        print(f"secret-scan: {len(findings)} finding(s)")
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
