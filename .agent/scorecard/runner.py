from __future__ import annotations

import contextlib
import importlib
import json
import os
import statistics
import sys
import time
import tracemalloc

HERE = os.path.dirname(os.path.abspath(__file__))
SECRET = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
STRELTON_DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"
SENTRY_DSN = "https://public@" + "example.invalid" + "/1"


def _init(sdk: str, events: list, collect: list, options: dict | None = None) -> None:
    options = options or {}
    sink_path = options.get("sink_path")

    def record(event):
        if sink_path:
            with open(sink_path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, default=str) + "\n")
        if collect[0]:
            events.append(event)

    if sdk == "strelton":
        import strelton

        strelton.init(
            dsn=STRELTON_DSN,
            dry_run=True,
            handler=record,
            environment="scorecard",
            release="1.0.0",
            tracing=False,
            capture_locals=bool(options.get("capture_locals")),
            locals_allowlist=options.get("allowlist") or [],
        )
    else:
        import sentry_sdk

        def before_send(event, hint):
            record(event)
            return None

        sentry_sdk.init(
            dsn=SENTRY_DSN,
            before_send=before_send,
            environment="scorecard",
            release="1.0.0",
            traces_sample_rate=0.0,
            default_integrations=True,
            auto_enabling_integrations=True,
        )


def _close(sdk: str) -> None:
    if sdk == "strelton":
        import strelton

        strelton.close(5.0)
    else:
        import sentry_sdk

        sentry_sdk.flush(5.0)


def _capture(sdk: str, exc: BaseException) -> None:
    if sdk == "strelton":
        import strelton

        strelton.capture_exception(exc)
    else:
        import sentry_sdk

        sentry_sdk.capture_exception(exc)


def _overhead(sdk: str) -> float:
    samples = []
    if sdk == "strelton":
        import strelton

        for _ in range(120):
            try:
                raise RuntimeError("overhead probe")
            except RuntimeError as exc:
                start = time.perf_counter()
                strelton.capture_exception(exc)
                samples.append((time.perf_counter() - start) * 1_000_000)
    else:
        import sentry_sdk

        for _ in range(120):
            try:
                raise RuntimeError("overhead probe")
            except RuntimeError as exc:
                start = time.perf_counter()
                sentry_sdk.capture_exception(exc)
                samples.append((time.perf_counter() - start) * 1_000_000)
    return statistics.median(samples[20:])


def _memory(sdk: str) -> int:
    tracemalloc.start()
    try:
        if sdk == "strelton":
            import strelton

            try:
                raise RuntimeError("memory probe")
            except RuntimeError as exc:
                strelton.capture_exception(exc)
        else:
            import sentry_sdk

            try:
                raise RuntimeError("memory probe")
            except RuntimeError as exc:
                sentry_sdk.capture_exception(exc)
        _, peak = tracemalloc.get_traced_memory()
        return int(peak)
    finally:
        tracemalloc.stop()


def main() -> None:
    sdk, app_name, failure_name = sys.argv[1], sys.argv[2], sys.argv[3]
    os.environ["SCORECARD_SDK"] = sdk
    sys.path.insert(0, os.path.join(HERE, "apps"))
    events: list = []
    collect = [True]
    result = {
        "sdk": sdk,
        "app": app_name,
        "failure": failure_name,
        "events": events,
        "error": None,
        "overhead_us": None,
        "peak_bytes": None,
        "capture_ms": None,
        "deliver_ms": None,
    }
    try:
        module = importlib.import_module(app_name)
        if hasattr(module, "configure"):
            module.configure()
        spec = module.FAILURES[failure_name]
        sink_path = None
        init_options = dict(spec.get("init") or {})
        if spec.get("cross_process"):
            sink_path = os.path.join(
                os.environ.get("TMPDIR", "/tmp"),
                f"scorecard-{sdk}-{app_name}-{failure_name}-{os.getpid()}.jsonl",
            )
            with open(sink_path, "w", encoding="utf-8"):
                pass
            init_options["sink_path"] = sink_path
        _init(sdk, events, collect, init_options)
        runner_fn = spec.get("run")
        if runner_fn:
            runner_fn(failure_name)
            events.extend(getattr(module, "EVENTS", None) or [])
        elif spec.get("max_capture_ms"):
            samples = []
            for attempt in range(5):
                try:
                    spec["call"]()
                except BaseException:
                    exc = sys.exc_info()[1]
                    start = time.perf_counter()
                    _capture(sdk, exc)
                    samples.append((time.perf_counter() - start) * 1000.0)
                if attempt == 0:
                    collect[0] = False
            result["capture_ms"] = statistics.median(samples) if samples else None
        else:
            try:
                spec["call"]()
            except BaseException:
                sys.excepthook(*sys.exc_info())
        start = time.perf_counter()
        _close(sdk)
        if spec.get("max_deliver_ms"):
            result["deliver_ms"] = (time.perf_counter() - start) * 1000.0
        collect[0] = False
        if sink_path:
            with contextlib.suppress(OSError), open(sink_path, encoding="utf-8") as handle:
                for line in handle:
                    line = line.strip()
                    if line:
                        events.append(json.loads(line))
            with contextlib.suppress(OSError):
                os.unlink(sink_path)
        result["overhead_us"] = _overhead(sdk)
        result["peak_bytes"] = _memory(sdk)
        _close(sdk)
    except BaseException as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        with contextlib.suppress(Exception):
            _close(sdk)
    sys.stdout.write("__SCORECARD__" + json.dumps(result, default=str) + "\n")


if __name__ == "__main__":
    main()
