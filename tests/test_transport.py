import json
import tempfile
import os

import strelton
from strelton import FileTransport, MemoryTransport, NullTransport


def test_memory_transport_ring():
    t = MemoryTransport(max_events=2)
    for i in range(5):
        t.capture({"event_id": str(i)})
    assert [e["event_id"] for e in t.events] == ["3", "4"]


def test_file_transport_jsonl():
    fd, path = tempfile.mkstemp()
    os.close(fd)
    try:
        t = FileTransport(path)
        client = strelton.init(transport=t)
        client.capture_message("hello file")
        with open(path) as fh:
            lines = [json.loads(line) for line in fh if line.strip()]
        assert len(lines) == 1 and lines[0]["message"]["formatted"] == "hello file"
    finally:
        os.remove(path)


def test_null_transport_noop():
    client = strelton.init(transport=NullTransport())
    assert client.capture_message("x") is not None  # event id returned, nothing stored
