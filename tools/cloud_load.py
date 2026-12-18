from __future__ import annotations

import argparse
import json
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Optional

from strelton.cloud import CloudControlPlane


def run(events: int, workers: int, storage: Optional[Path] = None) -> dict[str, Any]:
    if events < 1:
        raise ValueError("events must be positive")
    if workers < 1:
        raise ValueError("workers must be positive")
    temporary: Optional[tempfile.TemporaryDirectory[str]] = None
    if storage is None:
        temporary = tempfile.TemporaryDirectory(prefix="strelton-cloud-load-")
        path = Path(temporary.name) / "cloud.db"
    else:
        path = storage
        path.parent.mkdir(parents=True, exist_ok=True)
    plane = CloudControlPlane(
        storage_path=path,
        metadata_path=path,
        admin_token="load-admin",
    )
    started = time.perf_counter()
    try:
        created = plane.create_tenant("load-admin", "Load", "us", "team")
        tenant_id = str(created["tenant"]["id"])
        tenant_token = str(created["admin_token"])
        project = plane.create_project(tenant_token, tenant_id, "load")
        project_key = str(project["api_key"])

        def send(index: int) -> bool:
            result = plane.ingest(
                project_key,
                {
                    "event_id": f"load-{index}",
                    "type": "transaction",
                    "value": index,
                },
            )
            return bool(result["accepted"])

        with ThreadPoolExecutor(max_workers=workers) as pool:
            accepted = sum(1 for item in pool.map(send, range(events)) if item)
        before_count = plane.tenant_snapshot(tenant_token, tenant_id)["event_count"]
    finally:
        plane.close()

    reopened = CloudControlPlane(
        storage_path=path,
        metadata_path=path,
        admin_token="load-admin",
    )
    try:
        after_count = reopened.tenant_snapshot(tenant_token, tenant_id)["event_count"]
        replay = reopened.ingest(
            project_key, {"event_id": "load-0", "type": "transaction", "value": 0}
        )
    finally:
        reopened.close()
        if temporary is not None:
            temporary.cleanup()

    elapsed = time.perf_counter() - started
    ok = (
        accepted == events
        and before_count == events
        and after_count == events
        and replay["duplicate"] is True
    )
    return {
        "ok": ok,
        "events": events,
        "workers": workers,
        "accepted": accepted,
        "before_count": before_count,
        "after_count": after_count,
        "duplicate_replay": replay["duplicate"],
        "elapsed_seconds": round(elapsed, 3),
        "events_per_second": round(events / elapsed, 1) if elapsed else 0.0,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--events", type=int, default=5000)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--storage", default="")
    parser.add_argument("--json-out", default="")
    args = parser.parse_args(argv)
    storage = Path(args.storage) if args.storage else None
    try:
        result = run(args.events, args.workers, storage)
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, sort_keys=True))
        return 2
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
        )
    print(json.dumps(result, sort_keys=True))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
