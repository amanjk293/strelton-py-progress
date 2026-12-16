
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

try:
    import tomllib as _toml
except ImportError:
    try:
        import tomli as _toml
    except ImportError:
        _toml = None


def find_config(root: Path) -> Optional[Path]:
    for name in ("strelton.toml", "strelton.json"):
        candidate = root / name
        if candidate.is_file():
            return candidate
    pyproject = root / "pyproject.toml"
    if pyproject.is_file() and _toml is not None:
        try:
            data = _toml.loads(pyproject.read_text(encoding="utf-8"))
        except Exception:
            return None
        if isinstance(data.get("tool"), dict) and "strelton" in data["tool"]:
            return pyproject
    return None


def load_config(
    path: Optional[Path] = None,
    *,
    root: Optional[Path] = None,
) -> dict[str, Any]:
    base = Path(root) if root is not None else Path.cwd()
    target = Path(path) if path is not None else find_config(base)
    if target is None:
        return {}
    try:
        raw = target.read_text(encoding="utf-8")
    except OSError:
        return {}
    data: Any
    if target.suffix == ".json":
        try:
            data = json.loads(raw)
        except ValueError:
            return {}
        if isinstance(data, dict) and isinstance(data.get("strelton"), dict):
            data = data["strelton"]
    else:
        if _toml is None:
            return {}
        try:
            parsed = _toml.loads(raw)
        except Exception:
            return {}
        if target.name == "pyproject.toml":
            data = parsed.get("tool", {}).get("strelton", {})
        else:
            data = parsed.get("strelton", parsed)
    if not isinstance(data, dict):
        return {}
    return {
        str(key).replace("-", "_"): value
        for key, value in data.items()
        if not str(key).startswith("_")
    }

__all__ = ['find_config', 'load_config']
