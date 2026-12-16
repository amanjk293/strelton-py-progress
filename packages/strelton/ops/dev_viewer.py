
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class EventStore:
    def __init__(self, limit: int = 500) -> None:
        self._limit = limit
        self._events: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def add(self, event: dict[str, Any]) -> None:
        with self._lock:
            self._events.append(event)
            del self._events[: max(0, len(self._events) - self._limit)]

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._events)

    def clear(self) -> None:
        with self._lock:
            self._events.clear()


_INDEX = """<!doctype html><meta charset="utf-8"><title>Strelton dev</title>
<style>
body{font:14px system-ui;margin:2rem}
pre{background:#111;color:#eee;padding:1rem;overflow:auto}
</style>
<h1>Strelton dev viewer</h1><p id="count"></p><div id="events"></div>
<script>
async function tick(){const r=await fetch('/api/events');const events=await r.json();
document.getElementById('count').textContent=events.length+' events';
document.getElementById('events').innerHTML=events.slice().reverse().map(e=>'<pre>'+JSON.stringify(e,null,2).replace(/</g,'&lt;')+'</pre>').join('');}
tick();setInterval(tick,1000);
</script>"""


class _Handler(BaseHTTPRequestHandler):
    store: EventStore

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        if self.path.startswith("/api/events"):
            body = json.dumps(self.store.snapshot()).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = _INDEX.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        for event in _envelope_events(raw):
            self.store.add(event)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"id":"dev"}')

    def do_DELETE(self) -> None:
        self.store.clear()
        self.send_response(204)
        self.end_headers()


def _envelope_events(raw: bytes) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in raw.splitlines():
        text = line.strip()
        if not text.startswith(b"{"):
            continue
        try:
            value = json.loads(text)
        except ValueError:
            continue
        if isinstance(value, dict):
            events.append(value)
    return events


class DevServer:
    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self.store = EventStore()
        handler = type("DevHandler", (_Handler,), {"store": self.store})
        self.httpd = ThreadingHTTPServer((host, port), handler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def port(self) -> int:
        return int(self.httpd.server_address[1])

    @property
    def url(self) -> str:
        host, port = self.httpd.server_address[:2]
        host_text = host.decode() if isinstance(host, bytes) else str(host)
        return f"http://{host_text}:{port}/"

    @property
    def dsn(self) -> str:
        return f"http://bra_test_{'f' * 24}@127.0.0.1:{self.port}/1"

    def start(self) -> DevServer:
        self.thread.start()
        return self

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)


def run_dev_server(host: str = "127.0.0.1", port: int = 0) -> DevServer:
    return DevServer(host, port).start()

__all__ = ['DevServer', 'EventStore', 'run_dev_server']
