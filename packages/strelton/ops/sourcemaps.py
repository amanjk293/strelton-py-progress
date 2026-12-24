
from __future__ import annotations

import urllib.error
from pathlib import Path
from typing import Any


def upload_sourcemaps(
    path: Path,
    url: str,
    token: str,
    *,
    timeout: float = 30.0,
) -> dict[str, Any]:
    import urllib.request
    if not token:
        raise ValueError("source map upload requires a token")
    if not url:
        raise ValueError("source map upload requires a URL")
    files = sorted(path.rglob("*.map")) if path.is_dir() else [path]
    uploaded: list[str] = []
    failed: list[dict[str, str]] = []
    for file in files:
        request = urllib.request.Request(
            url.rstrip("/") + "/source-maps",
            data=file.read_bytes(),
            method="POST",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "X-Source-Map-Name": file.name,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                status = int(response.status)
        except (urllib.error.URLError, OSError) as exc:
            failed.append({"file": str(file), "error": str(exc)})
            continue
        if status >= 400:
            failed.append({"file": str(file), "error": f"HTTP {status}"})
        else:
            uploaded.append(str(file))
    return {
        "ok": not failed,
        "files": len(files),
        "uploaded": uploaded,
        "failed": failed,
    }

__all__ = ['upload_sourcemaps']
