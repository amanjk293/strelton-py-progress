"""Small standalone helpers used across Strelton."""
from __future__ import annotations

import os
import re
import sys
import sysconfig
import uuid
from datetime import datetime, timezone
from typing import Any, Iterator, Tuple

_UUID_HEX = re.compile(r"^[0-9a-f]{32}$")


def uuid_hex() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def utcnow_iso() -> str:
    return utcnow().strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def safe_repr(value: Any, max_len: int = 1024) -> str:
    try:
        text = repr(value)
    except Exception:
        return "<unreprable %s>" % type(value).__name__
    if len(text) > max_len:
        text = text[: max_len - 3] + "..."
    return text


def trim_string(value: str, max_len: int) -> str:
    if value is None:
        return value
    if len(value) <= max_len:
        return value
    return value[: max_len - 3] + "..."


def _collect_paths() -> Tuple[str, str]:
    try:
        stdlib = sysconfig.get_paths().get("stdlib", "") or ""
    except Exception:
        stdlib = ""
    try:
        site = sysconfig.get_paths().get("purelib", "") or ""
    except Exception:
        site = ""
    return stdlib, site


_STDLIB, _SITE = _collect_paths()
_SITE_DIRS = ("site-packages", "dist-packages")


def is_system_path(path: str) -> bool:
    if not path:
        return True
    path = os.path.abspath(path)
    if _STDLIB and path.startswith(_STDLIB) and "site-packages" not in path and "dist-packages" not in path:
        return True
    for part in _SITE_DIRS:
        if os.sep + part + os.sep in path:
            return True
    return False


def is_in_app(path: str, module: str, project_root: str) -> bool:
    """A frame is 'in app' when it lives in the user's code, not the stdlib,
    a virtualenv site-packages, or Strelton itself."""
    if not path:
        return False
    abspath = os.path.abspath(path)
    strelton_dir = os.path.dirname(os.path.abspath(__file__))
    if abspath.startswith(strelton_dir + os.sep):
        return False
    if is_system_path(path):
        return False
    if project_root and os.path.abspath(path).startswith(os.path.abspath(project_root) + os.sep):
        return True
    # non-system path outside project root still counts as app code
    return True


def iterate_frames(tb) -> Iterator[Any]:
    """Yield traceback frames oldest-first."""
    frames = []
    while tb is not None:
        frames.append(tb)
        tb = tb.tb_next
    return iter(frames)


def get_module_name(filename: str) -> str:
    base = os.path.basename(filename)
    return os.path.splitext(base)[0]
