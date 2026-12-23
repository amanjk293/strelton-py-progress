"""Scorecard: run identical planted failures through Strelton and sentry-sdk and
compare what actually reaches the transport. No network is used: sentry events
are intercepted with before_send and a no-op transport.

Never make a check easier: each metric is computed from the serialized event.
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
import tracemalloc
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import strelton
from strelton import MemoryTransport

PLANTED_SECRETS = ["PLANTED_SECRET", "tok_live_PLANTED", "Bearer PLANTEDTOKEN"]
# Keep planted literals far from the raising functions so the leak metric measures
# runtime scrubbing, not the harness's own source context.
_RUNTIME_SECRET = "tok_live_" + "PLANTED"
_AUTH_HEADER = "Bearer " + "PLANTEDTOKEN"
os.environ["_PLANTED"] = _RUNTIME_SECRET


# --------------------------------------------------------------------------- #
# Probe objects wrap each SDK behind the same tiny interface.
# --------------------------------------------------------------------------- #
class StreltonProbe:
    name = "strelton"

    def __init__(self):
        self.transport = MemoryTransport()
        self.client = strelton.init(transport=self.transport, environment="scorecard",
                                    release="scorecard-1", project_root="")
        strelton.set_client(self.client)

    def events(self) -> List[Dict[str, Any]]:
        return list(self.transport.events)

    def reset(self):
        self.transport.clear()
        self.client.scope.clear()


class SentryProbe:
    name = "sentry-sdk"

    def __init__(self):
        import sentry_sdk
        from sentry_sdk.transport import Transport

        self.captured: List[Dict[str, Any]] = []

        class _NoopTransport(Transport):
            def capture_envelope(self, envelope):
                return None

            def is_healthy(self):
                return True

        def _before(event, hint):
            try:
                self.captured.append(json.loads(json.dumps(event, default=str)))
            except Exception:
                self.captured.append(event)
            return None  # drop, no network

        sentry_sdk.init(
            dsn="https://public@example.com/1",
            transport=_NoopTransport(),
            before_send=_before,
            environment="scorecard",
            release="scorecard-1",
            traces_sample_rate=0.0,
            auto_enabling_integrations=True,
        )
        self.sdk = sentry_sdk

    def events(self) -> List[Dict[str, Any]]:
        return list(self.captured)

    def reset(self):
        self.captured.clear()


# --------------------------------------------------------------------------- #
# Planted failure scenarios. Each takes a probe and returns expected hints.
# --------------------------------------------------------------------------- #
def _nested_raise(secret_value):
    def inner():
        raise ValueError("payment failed for user 'alice' password=%s" % secret_value)

    def middle():
        inner()

    try:
        middle()
    except Exception:
        return sys.exc_info()[1]


def run_script(probe):
    probe.reset()
    exc = _nested_raise("PLANTED_SECRET")
    # A caught-and-reported exception: both SDKs should mark it handled=True.
    if probe.name == "strelton":
        probe.client.capture_exception(exc)
    else:
        probe.sdk.capture_exception(exc)
    return {"expect_function": "inner", "expect_handled": True, "request_expected": False}


def run_flask(probe):
    from flask import Flask

    probe.reset()
    app = Flask("sc_" + probe.name)
    app.config["PROPAGATE_EXCEPTIONS"] = False

    @app.route("/pay")
    def pay():
        raise RuntimeError("charge failed token=%s" % os.environ["_PLANTED"])

    if probe.name == "strelton":
        strelton.integrations.init_flask(app, probe.client)
    # For sentry-sdk the Flask integration was auto-enabled at init; no re-init.
    probe_resp = app.test_client().get("/pay?token=" + _RUNTIME_SECRET,
                                       headers={"Authorization": _AUTH_HEADER})
    return {"expect_function": "pay", "expect_handled": False, "request_expected": True,
            "status": probe_resp.status_code}


def run_fastapi(probe):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    probe.reset()
    app = FastAPI()

    @app.get("/pay")
    async def pay():
        raise RuntimeError("charge failed token=%s" % os.environ["_PLANTED"])

    if probe.name == "strelton":
        strelton.integrations.init_fastapi(app, probe.client)
    tc = TestClient(app, raise_server_exceptions=False)
    resp = tc.get("/pay?token=" + _RUNTIME_SECRET, headers={"Authorization": _AUTH_HEADER})
    return {"expect_function": "pay", "expect_handled": False, "request_expected": True,
            "status": resp.status_code}


# --------------------------------------------------------------------------- #
# Metric extraction from a serialized event.
# --------------------------------------------------------------------------- #
def _exception_values(event):
    return (event.get("exception") or {}).get("values") or []


def _frames(event):
    values = _exception_values(event)
    if not values:
        return []
    return ((values[-1].get("stacktrace") or {}).get("frames")) or []


def _handled(event) -> Optional[bool]:
    values = _exception_values(event)
    if not values:
        return None
    mech = (values[-1].get("mechanism") or {})
    return mech.get("handled")


def _header_keys(request) -> List[str]:
    headers = (request or {}).get("headers")
    if isinstance(headers, dict):
        return list(headers.keys())
    if isinstance(headers, list):
        return [str(pair[0]) for pair in headers if isinstance(pair, (list, tuple))]
    return []


def _request(event):
    return event.get("request") or {}


def measure(probe, hints):
    events = probe.events()
    result = {"captured": len(events) > 0}
    if not events:
        return result
    ev = events[0]
    frames = _frames(ev)
    funcs = [f.get("function") for f in frames]
    in_app = [f for f in frames if f.get("in_app")]
    result["function_names_ok"] = (hints["expect_function"] in funcs) and not any(
        f and "[Filtered]" in str(f) for f in funcs)
    result["observed_functions"] = funcs[-3:]
    if in_app:
        result["source_coverage"] = round(
            sum(1 for f in in_app if f.get("context_line")) / len(in_app), 2)
    else:
        result["source_coverage"] = 0.0
    result["handled_flag"] = _handled(ev)
    result["handled_ok"] = (_handled(ev) == hints["expect_handled"])
    req = _request(ev)
    if hints["request_expected"]:
        result["request_present"] = bool(req)
        hk = [k.lower() for k in _header_keys(req)]
        result["dup_request_fields"] = len(hk) - len(set(hk))
    blob = json.dumps(ev)
    result["secret_leaks"] = sum(1 for s in PLANTED_SECRETS if s in blob)
    return result


# --------------------------------------------------------------------------- #
# Overhead + memory.
# --------------------------------------------------------------------------- #
def _simple_exc():
    try:
        raise ValueError("overhead probe")
    except Exception as exc:
        return exc


def overhead(probe, n=200):
    exc = _simple_exc()
    if probe.name == "strelton":
        from strelton import Client, NullTransport
        sink = Client(transport=NullTransport(), environment="scorecard")
        capture = lambda: sink.capture_exception(exc, handled=False)
    else:
        capture = lambda: probe.sdk.capture_exception(exc)
    tracemalloc.start()
    t0 = time.perf_counter()
    for _ in range(n):
        capture()
    elapsed = time.perf_counter() - t0
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "per_capture_us": round(elapsed / n * 1e6, 1),
        "peak_kb": round(peak / 1024, 1),
    }


def grouping_consistency(probe):
    if probe.name != "strelton":
        return None
    probe.reset()
    fps = set()
    for i in range(10):
        exc = _nested_raise("num-%d" % i)
        ev = strelton.event.build_exception_event(probe.client, exc, handled=False)
        fps.add(tuple(ev["fingerprint"]))
    return len(fps)  # 1 == perfect grouping of the same bug


def main():
    scenarios = {
        "script": (run_script, None),
        "flask": (run_flask, None),
        "fastapi": (run_fastapi, None),
    }
    probes = [StreltonProbe(), SentryProbe()]
    rows = []
    for probe in probes:
        for sc_name, (fn, _) in scenarios.items():
            try:
                hints = fn(probe)
                res = measure(probe, hints)
            except Exception as e:
                res = {"error": "%s: %s" % (type(e).__name__, e)}
            rows.append((probe.name, sc_name, res))
        try:
            ov = overhead(probe)
        except Exception as e:
            ov = {"error": str(e)}
        rows.append((probe.name, "overhead", ov))
        rows.append((probe.name, "grouping", {"distinct_groups_for_same_bug": grouping_consistency(probe)}))

    print("\n=== SCORECARD ===")
    for sdk, sc, res in rows:
        print(f"[{sdk}] {sc}: {json.dumps(res)}")

    with open(os.path.join(os.path.dirname(__file__), "last_run.json"), "w") as fh:
        json.dump({"rows": rows}, fh, indent=2)
    print("\nwrote scorecard/last_run.json")
    return rows


if __name__ == "__main__":
    main()
