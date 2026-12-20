from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import strelton

_SERVER = r"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import strelton

output = sys.argv[1]
events = []


def sink(event):
    events.append(event)


assert strelton.init(
    dsn="https://bra_pub_example@localhost/1",
    dry_run=True,
    handler=sink,
    tracing=True,
    traces_sample_rate=1.0,
    default_integrations=False,
)
record = {}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        headers = {key.lower(): value for key, value in self.headers.items()}
        context = strelton.continue_trace(headers)
        record["headers"] = headers
        record["context"] = None
        record["span"] = None
        if context is not None:
            record["context"] = {
                "trace_id": context.trace_id,
                "parent_span_id": context.parent_span_id,
                "sampled": context.sampled,
                "tracestate": context.tracestate,
                "baggage": dict(context.baggage),
            }
            with strelton.start_span(
                "server-handler",
                op="http.server",
                trace_context=context,
            ) as span:
                record["span"] = span.to_dict()
                record["current_is_span"] = strelton.get_current_span() is span
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        return None


server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
print(server.server_address[1], flush=True)
server.handle_request()
strelton.flush(5.0)
record["events"] = events
with open(output, "w", encoding="utf-8") as handle:
    json.dump(record, handle)
strelton.close(1.0)
server.server_close()
"""


def _start_server(output: Path) -> tuple[subprocess.Popen[str], int]:
    env = dict(os.environ)
    packages = str(Path(__file__).resolve().parents[1] / "packages")
    env["PYTHONPATH"] = packages + os.pathsep + env.get("PYTHONPATH", "")
    process = subprocess.Popen(
        [sys.executable, "-c", _SERVER, str(output)],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdout is not None
    line = process.stdout.readline().strip()
    if not line:
        stderr = process.stderr.read() if process.stderr is not None else ""
        process.kill()
        raise AssertionError(f"trace server failed to start: {stderr}")
    return process, int(line)


def _request(port: int, headers: dict[str, str]) -> None:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", "/", headers=headers)
        response = connection.getresponse()
        response.read()
        assert response.status == 204
    finally:
        connection.close()


def test_trace_context_survives_a_real_cross_process_http_request(tmp_path: Path) -> None:
    output = tmp_path / "server-trace.json"
    process, port = _start_server(output)
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
        default_integrations=False,
    )
    try:
        with strelton.start_transaction("client-root", op="http.client") as root:
            root.tracestate = "vendor=value"
            root.baggage = {"tenant": "acme", "user": "42"}
            context = strelton.capture_trace_context()
            assert context is not None
            _request(port, context.to_headers())
        process.wait(timeout=30)
        assert process.returncode == 0, process.stderr.read() if process.stderr else ""
        assert strelton.flush(5.0) is True
    finally:
        if process.poll() is None:
            process.kill()
        strelton.close(5.0)

    record = json.loads(output.read_text(encoding="utf-8"))
    traceparent = record["headers"]["traceparent"]
    _, header_trace_id, header_parent_span_id, _ = traceparent.split("-")
    assert header_trace_id == root.trace_id
    assert record["context"] == {
        "trace_id": root.trace_id,
        "parent_span_id": header_parent_span_id,
        "sampled": True,
        "tracestate": "vendor=value",
        "baggage": {"tenant": "acme", "user": "42"},
    }
    assert record["span"]["trace_id"] == root.trace_id
    assert record["span"]["parent_span_id"] == header_parent_span_id
    assert record["span"]["sampled"] is True
    assert record["current_is_span"] is True
    assert [event["name"] for event in record["events"]] == ["server-handler"]

    client_spans = [
        event
        for event in events
        if event.get("event_type") == "span"
        and event.get("trace_id") == root.trace_id
        and event.get("parent_span_id") == root.span_id
    ]
    assert len(client_spans) == 1
    assert client_spans[0]["span_id"] == header_parent_span_id


def test_unsampled_trace_context_survives_a_real_cross_process_http_request(
    tmp_path: Path,
) -> None:
    output = tmp_path / "server-unsampled.json"
    process, port = _start_server(output)
    remote = strelton.TraceContext(
        trace_id="4bf92f3577b34da6a3ce929d0e0e4736",
        parent_span_id="00f067aa0ba902b7",
        sampled=False,
        tracestate="vendor=value",
        baggage={"tenant": "acme"},
    )
    try:
        _request(port, remote.to_headers())
        process.wait(timeout=30)
        assert process.returncode == 0, process.stderr.read() if process.stderr else ""
    finally:
        if process.poll() is None:
            process.kill()

    record = json.loads(output.read_text(encoding="utf-8"))
    assert record["context"] == {
        "trace_id": remote.trace_id,
        "parent_span_id": remote.parent_span_id,
        "sampled": False,
        "tracestate": "vendor=value",
        "baggage": {"tenant": "acme"},
    }
    assert record["span"]["trace_id"] == remote.trace_id
    assert record["span"]["parent_span_id"] == remote.parent_span_id
    assert record["span"]["sampled"] is False
    assert record["events"] == []


def _process_worker(context: strelton.TraceContext, output: str) -> None:
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
        default_integrations=False,
    )
    try:
        with strelton.start_span("process-child", op="process", trace_context=context) as span:
            assert span.trace_id == context.trace_id
            assert span.parent_span_id == context.parent_span_id
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(1.0)
    Path(output).write_text(json.dumps(events), encoding="utf-8")


def test_trace_context_survives_a_spawned_process(tmp_path: Path) -> None:
    import multiprocessing

    output = tmp_path / "process-events.json"
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn="https://bra_pub_example@localhost/1",
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
        default_integrations=False,
    )
    try:
        with strelton.start_transaction("process-root", op="test") as root:
            context = strelton.capture_trace_context()
            assert context is not None
            process = multiprocessing.get_context("spawn").Process(
                target=_process_worker,
                args=(context, str(output)),
            )
            process.start()
            process.join(timeout=30)
            assert process.exitcode == 0
        assert strelton.flush(5.0) is True
    finally:
        strelton.close(1.0)

    child_events = json.loads(output.read_text(encoding="utf-8"))
    assert len(child_events) == 1
    child = child_events[0]
    assert child["name"] == "process-child"
    assert child["trace_id"] == root.trace_id
    assert child["parent_span_id"] == root.span_id
    assert child["sampled"] is True
