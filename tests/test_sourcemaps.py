from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar

from strelton.ops.sourcemaps import upload_sourcemaps


class _Handler(BaseHTTPRequestHandler):
    requests: ClassVar[list[dict]] = []

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        type(self).requests.append(
            {
                "path": self.path,
                "auth": self.headers.get("Authorization", ""),
                "name": self.headers.get("X-Source-Map-Name", ""),
                "body": body,
            }
        )
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *args):
        pass


def test_upload_sourcemaps_posts_every_map(tmp_path: Path):
    (tmp_path / "app.js.map").write_text(json.dumps({"version": 3}))
    (tmp_path / "vendor.js.map").write_text(json.dumps({"version": 3}))
    _Handler.requests = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = upload_sourcemaps(
            tmp_path,
            f"http://127.0.0.1:{server.server_address[1]}",
            "bra_pat_test",
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    assert result["ok"] is True
    assert result["files"] == 2
    assert len(_Handler.requests) == 2
    assert all(item["path"] == "/source-maps" for item in _Handler.requests)
    assert all(item["auth"] == "Bearer bra_pat_test" for item in _Handler.requests)
