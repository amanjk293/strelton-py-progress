"""Report how many captured events an idle SDK still holds.

Runs in a fresh interpreter (the test starts it with `subprocess`) because capture state is
process-global and other tests leave integrations configured.
"""

from __future__ import annotations

import gc
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import strelton

RECORDED: list[object] = []


class Recorder(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        try:
            RECORDED.append(json.loads(body))
        except Exception:
            RECORDED.append({})
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args: object) -> None:
        pass


def ids_in(value: object) -> set[int]:
    seen: set[int] = set()
    stack = [value]
    while stack:
        current = stack.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        if isinstance(current, dict):
            stack.extend(current.values())
        elif isinstance(current, (list, tuple)):
            stack.extend(current)
    return seen


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Recorder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    dsn = "http://bra_test_%s@127.0.0.1:%d/1" % ("f" * 24, server.server_address[1])
    strelton.init(dsn=dsn, environment="retention", release="retention@1.0", mode="thread")
    for index in range(300):
        try:
            raise ValueError("retention probe %d" % index)
        except ValueError as exc:
            strelton.capture_exception(exc)
    flushed = strelton.flush(10.0)
    gc.collect()
    delivered = ids_in(RECORDED)
    retained = sum(
        1
        for obj in gc.get_objects()
        if id(obj) not in delivered
        and isinstance(obj, dict)
        and isinstance(obj.get("event_id"), str)
        and len(obj["event_id"]) == 32
        and "retention probe" in str(obj.get("message", ""))
    )
    strelton.close(1.0)
    server.shutdown()
    print(json.dumps({"retained": retained, "flushed": flushed, "delivered": len(RECORDED)}))


if __name__ == "__main__":
    main()
