from __future__ import annotations

from pathlib import Path

import strelton
from strelton.core.breadcrumbs import clear_breadcrumbs
from strelton.runtime.crashfiles import deliver_crash_files, parse_faulthandler


def test_parse_faulthandler_extracts_fatal_reason_and_threads() -> None:
    text = (
        "Fatal Python error: Segmentation fault\n"
        "\n"
        "Current thread 0x00007f00 (most recent call first):\n"
        '  File "/app/main.py", line 12 in run\n'
        '  File "/app/main.py", line 20 in <module>\n'
        "Thread 0x00007f01 (most recent call first):\n"
        '  File "/app/worker.py", line 7 in loop\n'
    )
    parsed = parse_faulthandler(text)
    assert parsed["fatal"] == "Segmentation fault"
    assert len(parsed["threads"]) == 2
    assert parsed["threads"][0]["current"] is True
    assert parsed["threads"][0]["frames"][0]["function"] == "run"
    assert parsed["threads"][1]["frames"][0]["file"] == "/app/worker.py"


def test_deliver_crash_files_includes_recent_breadcrumbs(tmp_path: Path) -> None:
    events: list[dict] = []
    strelton.init(
        dsn="https://bra_test_ffffffffffffffffffffffff@localhost/1",
        dry_run=True,
        handler=events.append,
    )
    clear_breadcrumbs()
    strelton.add_breadcrumb(message="last action")
    crash = tmp_path / "faulthandler-test.txt"
    crash.write_text(
        "Fatal Python error: Aborted\n\n"
        "Current thread 0x0001 (most recent call first):\n"
        '  File "/app/main.py", line 1 in boom\n',
        encoding="utf-8",
    )
    try:
        assert deliver_crash_files(tmp_path) == 1
    finally:
        strelton.close(0.1)
    assert events[0]["event_type"] == "crash"
    assert events[0]["fatal"] == "Aborted"
    assert events[0]["breadcrumbs"][0]["message"] == "last action"
    assert not crash.exists()
