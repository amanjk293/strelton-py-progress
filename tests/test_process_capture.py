"""Forked child process crashes must not vanish.

CPython's ``multiprocessing.BaseProcess._bootstrap`` swallows the exception
with a bare ``except:`` and only prints the traceback, so ``sys.excepthook``
never runs in the child.  Before ``runtime.process_capture`` every crash in a
forked worker (gunicorn/celery prefork, ``mp.Process``) was lost.
"""

from __future__ import annotations

import json
import multiprocessing
import os
import subprocess
import sys
import textwrap

DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


def _run_child_script(tmp_path, body: str) -> tuple[list[dict], int]:
    out = tmp_path / "events.jsonl"
    out.write_text("")
    script = tmp_path / "child.py"
    script.write_text(
        textwrap.dedent(
            f"""
            import json, multiprocessing, os, sys
            import strelton

            OUT = {str(out)!r}

            def handler(event):
                with open(OUT, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(event, default=str) + "\\n")

            strelton.init(
                dsn={DSN!r},
                dry_run=True,
                handler=handler,
                environment="test",
                release="test",
                tracing=False,
            )
            """
        )
        + textwrap.dedent(body)
    )
    env = dict(os.environ)
    env["PYTHONPATH"] = os.path.join(os.path.dirname(os.path.dirname(__file__)), "packages")
    proc = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    events = [json.loads(line) for line in out.read_text().splitlines() if line.strip()]
    return events, proc.returncode


BODY_RAISES = """
def boom():
    raise ValueError("child process died")

if __name__ == "__main__":
    process = multiprocessing.Process(target=boom)
    process.start()
    process.join()
    strelton.close(2.0)
    sys.exit(0 if process.exitcode == 1 else 3)
"""

BODY_CLEAN = """
def fine():
    return 1

if __name__ == "__main__":
    process = multiprocessing.Process(target=fine)
    process.start()
    process.join()
    strelton.close(2.0)
    sys.exit(0)
"""


def test_forked_child_crash_is_captured(tmp_path):
    events, code = _run_child_script(tmp_path, BODY_RAISES)
    assert code == 0, "the child must still exit 1 and the parent must report it"
    values = [
        (event.get("exception") or {}).get("values") or [{}]
        for event in events
        if event.get("exception")
    ]
    assert len(values) == 1, f"expected exactly one captured child crash, got {len(events)}"
    first = values[0][0]
    assert first.get("type") == "ValueError"
    frames = (first.get("stacktrace") or {}).get("frames") or []
    assert any(frame.get("function") == "boom" for frame in frames)


def test_forked_child_crash_is_unhandled_and_labelled(tmp_path):
    events, _ = _run_child_script(tmp_path, BODY_RAISES)
    event = next(event for event in events if event.get("exception"))
    assert event["mechanism"]["type"] == "multiprocessing"
    assert event["mechanism"]["handled"] is False
    assert event["child_process"]["target"] == "boom"
    assert event["child_process"]["pid"] != os.getpid()


def test_clean_child_emits_nothing(tmp_path):
    events, code = _run_child_script(tmp_path, BODY_CLEAN)
    assert code == 0
    assert events == []


def test_install_is_idempotent_and_reversible():
    from strelton.runtime.process_capture import (
        install_process_capture,
        process_capture_installed,
        uninstall_process_capture,
    )

    uninstall_process_capture()
    base = multiprocessing.process.BaseProcess
    original = base.run
    try:
        assert install_process_capture(handler=lambda event: None) is True
        wrapped = base.run
        assert wrapped is not original
        assert install_process_capture(handler=lambda event: None) is False
        assert base.run is wrapped
        assert process_capture_installed() is True
    finally:
        uninstall_process_capture()
    assert base.run is original
    assert process_capture_installed() is False


def test_capture_failure_never_breaks_the_child():
    from strelton.runtime import process_capture

    process_capture.uninstall_process_capture()
    base = multiprocessing.process.BaseProcess
    original = base.run

    def exploding(event):
        raise RuntimeError("handler blew up")

    try:
        process_capture.install_process_capture(handler=exploding)
        process = multiprocessing.Process(target=_raiser)
        process.start()
        process.join()
        assert process.exitcode == 1
    finally:
        process_capture.uninstall_process_capture()
    assert base.run is original


def _raiser():
    raise ValueError("must still propagate")
