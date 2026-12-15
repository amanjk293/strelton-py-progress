#!/usr/bin/env python3
import argparse
import gzip
import hashlib
import io
import json
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    return result.stdout.strip()


def curated_files() -> list[Path]:
    return [
        ROOT / "README.md",
        ROOT / "CHANGELOG.md",
        ROOT / "CODE_OF_CONDUCT.md",
        ROOT / "CONTRIBUTING.md",
        ROOT / "SECURITY.md",
        ROOT / "LICENSE",
        ROOT / "pyproject.toml",
    ]


def add_bytes(tar: tarfile.TarFile, name: str, data: bytes, mode: int = 0o644) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = mode
    info.mtime = 0
    info.uid = 0
    info.gid = 0
    info.uname = ""
    info.gname = ""
    tar.addfile(info, io.BytesIO(data))


def build_bundle(
    version: str,
    artifacts: list[Path],
    files: list[Path],
) -> tuple[dict[str, Any], list[tuple[str, bytes]]]:
    entries: list[tuple[str, bytes]] = []
    root = f"strelton-{version}"
    for path in files:
        entries.append((f"{root}/{path.name}", path.read_bytes()))
    for path in artifacts:
        entries.append((f"{root}/artifacts/{path.name}", path.read_bytes()))
    artifact_data = [
        {
            "name": path.name,
            "size": path.stat().st_size,
            "sha256": sha256(path),
        }
        for path in artifacts
    ]
    release = {
        "version": version,
        "tag": f"v{version}",
        "commit": git("rev-parse", "HEAD"),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "artifacts": artifact_data,
        "files": len(entries) + 2,
    }
    payload = json.dumps(release, indent=2, sort_keys=True).encode() + b"\n"
    entries.append((f"{root}/RELEASE.json", payload))
    sums = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name.removeprefix(root + '/')}\n"
        for name, data in sorted(entries)
    )
    entries.append((f"{root}/SHA256SUMS", sums.encode()))
    return release, entries


def write_tar(path: Path, entries: list[tuple[str, bytes]]) -> None:
    with path.open("wb") as raw, gzip.GzipFile(
        filename="", mode="wb", fileobj=raw, mtime=0
    ) as gz, tarfile.open(fileobj=gz, mode="w") as tar:
        for name, data in sorted(entries):
            add_bytes(tar, name, data)


def write_zip(path: Path, entries: list[tuple[str, bytes]]) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            archive.writestr(info, data)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Pack a Strelton release bundle")
    parser.add_argument("--version", required=True)
    parser.add_argument("--artifacts-dir", default="dist")
    parser.add_argument("--output-dir", default="dist")
    args = parser.parse_args(argv)
    artifacts_dir = (ROOT / args.artifacts_dir).resolve()
    artifacts = sorted(
        path
        for path in artifacts_dir.iterdir()
        if path.is_file()
        and path.name.startswith(f"strelton-{args.version}")
        and "release" not in path.name
        and (path.suffix == ".whl" or path.name.endswith(".tar.gz"))
    )
    if not artifacts:
        print(f"no wheel or sdist in {artifacts_dir}", file=sys.stderr)
        return 1
    files = curated_files()
    release, entries = build_bundle(args.version, artifacts, files)
    output_dir = (ROOT / args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    tar_path = output_dir / f"strelton-{args.version}-release.tar.gz"
    zip_path = output_dir / f"strelton-{args.version}-release.zip"
    write_tar(tar_path, entries)
    write_zip(zip_path, entries)
    release["bundles"] = [
        {"name": tar_path.name, "size": tar_path.stat().st_size, "sha256": sha256(tar_path)},
        {"name": zip_path.name, "size": zip_path.stat().st_size, "sha256": sha256(zip_path)},
    ]
    print(json.dumps(release, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
