"""Arena state merge: a partial run must not delete rows it did not measure."""

import gzip
import json

from benchmarks.arena import run as arena_run


def _result(sdk: str, events: int) -> dict:
    return {"sdk": sdk, "events": [{}] * events, "records": events, "exit_code": 0}


def test_partial_run_keeps_unrequested_sdks():
    stored = [_result("sentry", 2), _result("rollbar", 3)]
    fresh = [arena_run.RunResult(sdk="rollbar", events=[{}, {}], records=2)]

    merged = arena_run._merged_results(stored, fresh)

    assert [item.sdk for item in merged] == ["sentry", "rollbar"]
    assert merged[0].records == 2
    assert merged[1].records == 2


def test_new_sdk_is_appended_after_the_stored_order():
    stored = [_result("sentry", 1)]
    fresh = [arena_run.RunResult(sdk="otel", events=[], records=0)]

    merged = arena_run._merged_results(stored, fresh)

    assert [item.sdk for item in merged] == ["sentry", "otel"]


def test_stored_state_reads_the_gzip_and_survives_corruption(tmp_path, monkeypatch):
    data = tmp_path / "SCORES.json.gz"
    with gzip.GzipFile(data, "wb", mtime=0) as handle:
        handle.write(json.dumps({"perf": {"sentry": {"repeat": {}}}}).encode())
    monkeypatch.setattr(arena_run, "DATA", data)
    assert "sentry" in arena_run._stored_state()["perf"]

    data.write_bytes(b"not gzip")
    assert arena_run._stored_state() == {}
