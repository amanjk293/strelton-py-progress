"""The collector must not add latency of its own: section E measures against it."""

import base64
import http.client
import time

from benchmarks.arena import collector as arena_collector

BODY = b"x" * 900


def _post_times(port: int, count: int = 5) -> list[float]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    times: list[float] = []
    try:
        for _ in range(count):
            started = time.perf_counter()
            conn.request(
                "POST",
                "/api/1/envelope/",
                body=BODY,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            response = conn.getresponse()
            response.read()
            times.append((time.perf_counter() - started) * 1000.0)
    finally:
        conn.close()
    return times


def test_keep_alive_post_is_not_delayed_by_nagle():
    with arena_collector.collect() as collector:
        times = _post_times(collector.port)
    times.sort()
    p50 = times[len(times) // 2]
    # The response is written as headers then body. With Nagle enabled on the accepted
    # socket that costs a delayed ACK, i.e. 40 ms per keep-alive request.
    assert p50 < 10.0, f"keep-alive POST p50 {p50:.2f} ms suggests Nagle is still on"


def test_keep_alive_post_records_the_body():
    with arena_collector.collect() as collector:
        _post_times(collector.port, count=1)
        records = collector.records()
    assert len(records) == 1
    assert base64.b64decode(records[0]["body_b64"]) == BODY
