#!/usr/bin/env python3

from __future__ import annotations

import json
import sys

import strelton


def main() -> int:
    events: list[dict] = []
    strelton.init(
        dsn="https://bra_test_" + "f" * 24 + "@localhost/1",
        dry_run=True,
        handler=events.append,
        environment="canary",
        release="canary",
    )
    strelton.capture_message("canary", level="info")
    strelton.flush(1.0)
    strelton.close(1.0)
    assert len(events) == 1, events
    event = events[0]
    required = {"event_id", "timestamp", "platform", "sdk", "environment", "release"}
    missing = required - set(event)
    assert not missing, missing
    print(json.dumps({"ok": True, "python": sys.version.split()[0], "event_id": event["event_id"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
