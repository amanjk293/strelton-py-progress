import os
import subprocess
import sys
import time
from pathlib import Path

from strelton.observability.transport import Transport, TransportConfig

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from ingest.simulator import IngestServer


def test_transport_sends_event_id_header_for_retry_safe_delivery():
    server = IngestServer().start()
    try:
        transport = Transport(
            TransportConfig(endpoint=server.base_url, mode="inline", max_retries=0)
        )
        try:
            assert transport.send({"event_id": "abc123", "message": "hello"})
        finally:
            transport.close()
        requests = server.requests()
        assert len(requests) == 1
        assert requests[0]["headers"]["X-Strelton-Event-Id"] == "abc123"
    finally:
        server.stop()


def test_thread_transport_flushes_at_interpreter_exit(tmp_path: Path) -> None:
    server = IngestServer(record_path=tmp_path / "ingest.jsonl").start()
    try:
        code = f"""
from strelton.observability.transport import Transport, TransportConfig

transport = Transport(
    TransportConfig(
        endpoint={server.base_url!r},
        mode="thread",
        timeout=1.0,
        max_retries=0,
    )
)
assert transport.send({{"event_id": "exit1", "message": "shutdown"}})
"""
        env = dict(os.environ)
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "packages")
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=Path(__file__).resolve().parents[1],
            env=env,
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        assert result.returncode == 0, result.stderr
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and not server.requests():
            time.sleep(0.02)
        requests = server.requests()
        assert len(requests) == 1
        assert requests[0]["payload"]["event_id"] == "exit1"
    finally:
        server.stop()


def test_transport_sends_ingest_key_header():
    server = IngestServer().start()
    try:
        transport = Transport(
            TransportConfig(
                endpoint=server.base_url,
                key="bra_test_example_key",
                mode="inline",
                max_retries=0,
            )
        )
        try:
            assert transport.send({"event_id": "key1", "message": "hello"})
        finally:
            transport.close()
        requests = server.requests()
        assert len(requests) == 1
        assert requests[0]["headers"]["X-Strelton-Key"] == "[Filtered]"
    finally:
        server.stop()


def test_facade_sends_configured_ingest_key():
    import strelton

    server = IngestServer().start()
    dsn = f"http://bra_test_{'c' * 24}@127.0.0.1:{server.port}/project"
    try:
        assert strelton.init(
            dsn=dsn,
            mode="inline",
            max_retries=0,
            timeout=1.0,
        )
        strelton.capture_message("key header")
        assert strelton.flush(2.0)
        requests = server.requests()
        assert len(requests) == 1
        assert requests[0]["headers"]["X-Strelton-Key"] == "[Filtered]"
    finally:
        strelton.close(0.5)
        server.stop()


def test_transport_config_repr_hides_ingest_key():
    config = TransportConfig(endpoint="http://127.0.0.1:1/e", key="bra_test_secret")
    assert "bra_test_secret" not in repr(config)
