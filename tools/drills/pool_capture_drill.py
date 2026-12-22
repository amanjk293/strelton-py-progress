import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from ingest.simulator import IngestServer

KEY = "bra_test_" + "p" * 24

CHILD = """
import multiprocessing, sys

def boom(value):
    helper(value)

def helper(value):
    raise ValueError("pool task died")

def double(value):
    return value * 2

if __name__ == "__main__":
    mode = sys.argv[1]
    ctx = multiprocessing.get_context("fork")
    pool = ctx.Pool(1)
    if mode == "apply_async":
        pool.apply_async(boom, (1,))
    elif mode == "map":
        try:
            pool.map(boom, [1])
        except ValueError:
            pass
    elif mode == "clean":
        assert pool.map(double, [1, 2]) == [2, 4]
    pool.close()
    pool.join()
    sys.exit(0)
"""

DRIVER = (
    "import runpy, sys, strelton\n"
    "strelton.init(dsn={dsn}, mode='inline', environment='drill',"
    " release='drill', tracing=False)\n"
    "sys.argv = [{script}, {mode}]\n"
    "runpy.run_path({script}, run_name='__main__')\n"
    "strelton.close(2.0)\n"
)


def main() -> int:
    server = IngestServer().start()
    dsn = f"http://{KEY}@127.0.0.1:{server.port}/demo"
    checks: dict[str, bool] = {}
    with tempfile.TemporaryDirectory() as directory:
        script = Path(directory) / "pool_app.py"
        script.write_text(CHILD, encoding="utf-8")
        try:
            events = _run(script, "apply_async", dsn, server)
            captured = _exceptions(events)
            checks["apply_async_captured"] = len(captured) == 1
            event = captured[0] if captured else {}
            functions = _functions(event)
            checks["child_frames"] = "boom" in functions and "helper" in functions
            checks["unhandled"] = event.get("mechanism") == {
                "type": "multiprocessing.pool",
                "handled": False,
            }

            mapped = _exceptions(_run(script, "map", dsn, server))
            checks["map_single_event"] = len(mapped) == 1
            checks["map_child_frames"] = "helper" in _functions(
                mapped[0] if mapped else {}
            )

            checks["clean_pool_silent"] = (
                _exceptions(_run(script, "clean", dsn, server)) == []
            )
        finally:
            server.stop()
    print(json.dumps(checks, sort_keys=True))
    return 0 if all(checks.values()) else 1


def _run(
    script: Path,
    mode: str,
    dsn: str,
    server: IngestServer,
) -> list[dict[str, object]]:
    before = len(server.requests())
    env = dict(os.environ)
    packages = str(Path(__file__).resolve().parents[2] / "packages")
    env["PYTHONPATH"] = os.pathsep.join(
        [packages, env.get("PYTHONPATH", "")]
    ).strip(os.pathsep)
    driver = DRIVER.format(dsn=repr(dsn), script=repr(str(script)), mode=repr(mode))
    completed = subprocess.run(
        [sys.executable, "-c", driver],
        capture_output=True,
        text=True,
        env=env,
        timeout=180,
    )
    if completed.returncode != 0:
        raise SystemExit(completed.stderr[-2000:])
    events: list[dict[str, object]] = []
    for request in server.requests()[before:]:
        payload = request.get("payload", {})
        if isinstance(payload, dict):
            events.append(payload)
    return events


def _exceptions(events: list[dict[str, object]]) -> list[dict[str, object]]:
    return [event for event in events if event.get("exception")]


def _functions(event: dict[str, object]) -> list[str]:
    values = (event.get("exception") or {}).get("values") or [{}]
    frames = (values[0].get("stacktrace") or {}).get("frames") or []
    return [frame.get("function") for frame in frames]


if __name__ == "__main__":
    raise SystemExit(main())
