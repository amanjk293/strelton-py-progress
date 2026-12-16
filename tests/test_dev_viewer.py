from __future__ import annotations

import json
import urllib.request

from strelton.ops.dev_viewer import run_dev_server


def test_dev_viewer_accepts_envelopes_and_lists_events():
    server = run_dev_server(port=0)
    try:
        envelope = (
            b'{"event_id":"abc","dsn":"http://key@localhost/1"}\n'
            b'{"type":"event"}\n'
            b'{"event_id":"abc","message":"hello","type":"message"}\n'
        )
        request = urllib.request.Request(
            server.url + "api/1/envelope/",
            data=envelope,
            headers={"Content-Type": "application/x-strelton-envelope"},
            method="POST",
        )
        urllib.request.urlopen(request, timeout=5).read()
        events = json.loads(
            urllib.request.urlopen(server.url + "api/events", timeout=5).read()
        )
        assert any(event.get("message") == "hello" for event in events)
    finally:
        server.close()
