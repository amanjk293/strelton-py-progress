
from __future__ import annotations

import difflib
import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

_SKIP_DIRS = {
    ".git",
    ".hg",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}
_IMPORT = re.compile(
    r"^(?P<indent>\s*)import\s+sentry_sdk(?:\.[\w.]+)?\s*$", re.MULTILINE
)
_FROM_IMPORT = re.compile(
    r"^(?P<indent>\s*)from\s+sentry_sdk(?P<module>\.[\w.]*)?\s+import\s+(?P<names>[^\n]+)$",
    re.MULTILINE,
)
_INIT = re.compile(r"sentry_sdk\.init\s*\(")
_OPTION = re.compile(r"(?<![\w.])(?P<key>[a-z_][a-z0-9_]*)\s*=")


@dataclass
class FileMigration:
    path: Path
    original: str
    updated: str
    imports: int
    init_calls: int
    unsupported: tuple[str, ...]

    @property
    def changed(self) -> bool:
        return self.original != self.updated

    def diff(self) -> str:
        return "".join(
            difflib.unified_diff(
                self.original.splitlines(keepends=True),
                self.updated.splitlines(keepends=True),
                fromfile=str(self.path),
                tofile=str(self.path),
            )
        )


def _unsupported_options() -> set[str]:
    from strelton.compat.sentry_sdk import _UNSUPPORTED_OPTIONS

    return set(_UNSUPPORTED_OPTIONS)


def _rewrite(text: str) -> tuple[str, int, int, tuple[str, ...]]:
    imports = 0
    unsupported: set[str] = set()
    known_unsupported = _unsupported_options()

    def replace_import(match: re.Match[str]) -> str:
        nonlocal imports
        imports += 1
        return f"{match.group('indent')}from strelton.compat import sentry_sdk"

    def replace_from(match: re.Match[str]) -> str:
        nonlocal imports
        imports += 1
        module = match.group("module") or ""
        names = match.group("names")
        if module.startswith(".integrations"):
            return (
                f"{match.group('indent')}from strelton.compat.sentry_sdk "
                f"import {names}"
            )
        return (
            f"{match.group('indent')}from strelton.compat.sentry_sdk{module} "
            f"import {names}"
        )

    updated = _IMPORT.sub(replace_import, text)
    updated = _FROM_IMPORT.sub(replace_from, updated)
    init_calls = len(_INIT.findall(updated))
    for match in _INIT.finditer(updated):
        start = match.end()
        depth = 1
        position = start
        while position < len(updated) and depth:
            character = updated[position]
            if character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
            position += 1
        call = updated[start : position - 1]
        for option in _OPTION.finditer(call):
            key = option.group("key")
            if key in known_unsupported:
                unsupported.add(key)
    return updated, imports, init_calls, tuple(sorted(unsupported))


def migrate_from_sentry(
    root: Path,
    *,
    write: bool = False,
    include: Optional[Iterable[Path]] = None,
) -> dict[str, Any]:
    files = list(include) if include is not None else _python_files(root)
    migrations: list[FileMigration] = []
    for path in files:
        try:
            original = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if "sentry_sdk" not in original:
            continue
        updated, imports, init_calls, unsupported = _rewrite(original)
        migration = FileMigration(
            path=path,
            original=original,
            updated=updated,
            imports=imports,
            init_calls=init_calls,
            unsupported=unsupported,
        )
        migrations.append(migration)
        if write and migration.changed:
            path.write_text(updated, encoding="utf-8")
    return {
        "ok": True,
        "root": str(root),
        "write": write,
        "files": [
            {
                "path": str(migration.path),
                "changed": migration.changed,
                "imports": migration.imports,
                "init_calls": migration.init_calls,
                "unsupported_options": list(migration.unsupported),
                "diff": migration.diff(),
            }
            for migration in migrations
        ],
        "files_changed": sum(1 for migration in migrations if migration.changed),
        "unsupported_options": sorted(
            {option for migration in migrations for option in migration.unsupported}
        ),
    }


def _python_files(root: Path) -> list[Path]:
    result: list[Path] = []
    for path in root.rglob("*.py"):
        if any(part in _SKIP_DIRS for part in path.parts):
            continue
        result.append(path)
    return sorted(result)

__all__ = ['FileMigration', 'migrate_from_sentry']
