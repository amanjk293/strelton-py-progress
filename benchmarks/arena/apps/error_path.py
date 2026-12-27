from __future__ import annotations

import json
import os
import sys
import time


def _init(sdk: str, dsn: str) -> None:
    if sdk == "strelton":
        import strelton

        strelton.init(dsn=dsn, traces_sample_rate=0.0)
    elif sdk == "sentry":
        import sentry_sdk

        sentry_sdk.init(dsn=dsn, traces_sample_rate=0.0, shutdown_timeout=10.0)
    elif sdk != "none":
        raise SystemExit(f"error_path: unsupported sdk {sdk!r}")


def _flush(sdk: str, timeout: float) -> None:
    if sdk == "strelton":
        import strelton

        strelton.flush(timeout)
    elif sdk == "sentry":
        import sentry_sdk

        sentry_sdk.flush(timeout)


def _caller(framework: str):
    import logging

    if framework != "flask":
        raise SystemExit(f"error_path: unsupported framework {framework!r}")
    import flask

    logging.getLogger("werkzeug").disabled = True
    app = flask.Flask("arena-error-path")
    app.testing = False
    app.logger.disabled = True

    @app.route("/boom")
    def boom():
        raise RuntimeError("arena error path")

    client = app.test_client()
    return lambda: client.get("/boom")


def main() -> int:
    sdk = os.environ.get("ARENA_SDK", "none")
    dsn = os.environ.get("ARENA_DSN", "")
    requests = int(os.environ.get("ARENA_REQUESTS", "300"))
    framework = os.environ.get("ARENA_FRAMEWORK", "flask")
    _init(sdk, dsn)
    call = _caller(framework)
    call()
    _flush(sdk, 10.0)
    latencies = []
    for _ in range(requests):
        started = time.perf_counter()
        call()
        latencies.append((time.perf_counter() - started) * 1000.0)
    _flush(sdk, 20.0)
    latencies.sort()
    print(
        "ARENA "
        + json.dumps(
            {
                "framework": framework,
                "sdk": sdk,
                "requests": requests,
                "expected": requests + 1,
                "p50_ms": round(latencies[len(latencies) // 2], 3),
                "p95_ms": round(latencies[int(len(latencies) * 0.95)], 3),
                "p99_ms": round(latencies[int(len(latencies) * 0.99)], 3),
                "max_ms": round(latencies[-1], 3),
            }
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
