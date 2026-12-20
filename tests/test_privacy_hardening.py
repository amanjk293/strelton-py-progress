from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

import strelton
from strelton.core.redaction import RedactionPolicy, Redactor

TOKEN = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
PASSWORD = "hunter2"
CARD = "4111 1111 1111 1111"


class _WireHandler(BaseHTTPRequestHandler):
    bodies: ClassVar[list[bytes]] = []

    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = self.rfile.read(length)
        type(self).bodies.append(body)
        payload = b"{}"
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class _WireSink:
    def __init__(self) -> None:
        _WireHandler.bodies = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _WireHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def endpoint(self) -> str:
        return (
            f"http://bra_test_{'a' * 24}@127.0.0.1:"
            f"{self.httpd.server_address[1]}/api/1/envelope/"
        )

    def __enter__(self) -> _WireSink:
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=5)

    @property
    def bodies(self) -> list[bytes]:
        return _WireHandler.bodies


def test_nested_exception_and_custom_attributes_are_redacted() -> None:
    event: dict[str, Any] = {
        "message": f"login {PASSWORD} {TOKEN}",
        "exception": {
            "values": [
                {
                    "type": "RuntimeError",
                    "value": f"outer token={TOKEN}",
                    "stacktrace": {
                        "frames": [
                            {
                                "context_line": f'password = "{PASSWORD}"',
                                "vars": {
                                    "password": PASSWORD,
                                    "nested": {"api_key": TOKEN},
                                },
                            }
                        ]
                    },
                }
            ]
        },
        "chained": {
            "type": "ValueError",
            "message": f"inner password={PASSWORD}",
            "frames": [{"context_line": f'secret = "{PASSWORD}"'}],
        },
        "request": {
            "headers": {
                "Authorization": f"Bearer {TOKEN}",
                "Cookie": "session=abc123",
                "X-Card": CARD,
            }
        },
        "breadcrumbs": [
            {"message": f"login {PASSWORD}", "data": {"token": TOKEN}},
            {"message": "nested", "data": {"items": [{"password": PASSWORD}]}},
        ],
        "extra": {"custom": {"nested": [{"secret": PASSWORD}, {"card": CARD}]}},
    }
    cleaned = json.dumps(Redactor().redact(event), default=str)
    for secret in (PASSWORD, TOKEN, CARD, "abc123"):
        assert secret not in cleaned, f"leaked {secret!r}"


def test_structural_fields_still_scan_for_secrets() -> None:
    event = {
        "transaction": f"/reset?token={TOKEN}",
        "environment": f"prod-{TOKEN}",
        "release": f"rel-{TOKEN}",
        "server_name": f"host-{TOKEN}",
        "type": f"Error-{TOKEN}",
    }
    cleaned = Redactor().redact(event)
    assert TOKEN not in json.dumps(cleaned)
    assert cleaned["transaction"].startswith("/reset?token=")


def test_arbitrary_objects_under_sensitive_keys_are_removed() -> None:
    class SecretObject:
        def __str__(self) -> str:
            return PASSWORD

    cleaned = Redactor().redact(
        {
            "password": SecretObject(),
            "extra": {"nested": [{"api_key": SecretObject()}]},
        }
    )
    assert cleaned["password"] == "[Filtered]"
    assert cleaned["extra"]["nested"][0]["api_key"] == "[Filtered]"
    assert PASSWORD not in json.dumps(cleaned, default=str)


def test_redaction_can_be_disabled_for_explicit_self_scrubbing() -> None:
    payload = {"password": PASSWORD, "message": f"token={TOKEN}"}
    assert Redactor(RedactionPolicy(enabled=False)).redact(payload) == payload
    assert Redactor().redact(payload) != payload


def _capture_to_wire(redaction_enabled: bool) -> bytes:
    with _WireSink() as sink:
        assert strelton.init(
            dsn=sink.endpoint,
            mode="inline",
            compress=False,
            batch_size=1,
            redaction_enabled=redaction_enabled,
            strict=True,
        )
        try:
            strelton.add_breadcrumb(message=f"login password={PASSWORD}")
            strelton.set_extra("custom", {"nested": [{"token": TOKEN}]})
            strelton.capture_exception(
                RuntimeError(f"bad password={PASSWORD}"),
                headers={"Authorization": f"Bearer {TOKEN}"},
            )
            strelton.flush(2.0)
        finally:
            strelton.close(0.5)
        bodies = sink.bodies
    assert bodies, "the sink received no wire payload"
    return b"".join(bodies)


def test_wire_payload_is_redacted_by_default() -> None:
    raw = _capture_to_wire(redaction_enabled=True)
    assert PASSWORD.encode() not in raw
    assert TOKEN.encode() not in raw
    assert b"[Filtered]" in raw


def test_wire_payload_shows_secrets_when_redaction_is_disabled() -> None:
    raw = _capture_to_wire(redaction_enabled=False)
    assert PASSWORD.encode() in raw
    assert TOKEN.encode() in raw


def test_locals_environment_snapshot_is_redacted() -> None:
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=f"https://bra_test_{'f' * 24}@localhost/1",
        dry_run=True,
        handler=events.append,
        profile="recommended",
        strict=True,
    )
    try:
        def boom() -> None:
            env = {
                "STRELTON_TEST_PASSWORD": PASSWORD,
                "STRELTON_TEST_TOKEN": TOKEN,
                "nested": {"cards": [CARD]},
            }
            raise RuntimeError(f"failed with {env['STRELTON_TEST_TOKEN']}")

        try:
            boom()
        except Exception as exc:
            strelton.capture_exception(exc)
        strelton.flush(1.0)
    finally:
        strelton.close(0.2)
    frame = next(frame for frame in events[0]["frames"] if frame["function"] == "boom")
    local = frame["locals"]["env"]
    assert local["STRELTON_TEST_PASSWORD"] == "[Filtered]"
    assert local["STRELTON_TEST_TOKEN"] == "[Filtered]"
    assert local["nested"]["cards"] == ["[Filtered]"]
    payload = json.dumps(events[0])
    for secret in (PASSWORD, TOKEN, CARD):
        assert secret not in payload


def test_real_chained_exception_is_redacted() -> None:
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=f"https://bra_test_{'f' * 24}@localhost/1",
        dry_run=True,
        handler=events.append,
        strict=True,
    )
    try:
        def inner() -> None:
            raise ValueError(f"inner password={PASSWORD}")

        try:
            inner()
        except Exception as cause:
            raise RuntimeError(f"outer token={TOKEN}") from cause
    except Exception as exc:
        strelton.capture_exception(exc)
    strelton.flush(1.0)
    strelton.close(0.2)
    payload = json.dumps(events[0])
    assert PASSWORD not in payload
    assert TOKEN not in payload
    assert events[0]["type"] == "RuntimeError"


def test_spooled_payloads_are_redacted(tmp_path) -> None:
    assert strelton.init(
        dsn=f"https://bra_test_{'f' * 24}@127.0.0.1:1/1",
        mode="thread",
        workers=1,
        queue_dir=str(tmp_path),
        max_queue=1,
        batch_size=1,
        timeout=0.05,
        max_retries=0,
        strict=True,
    )
    try:
        for index in range(40):
            strelton.capture_message(f"spooled {index} password={PASSWORD} token={TOKEN}")
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if any(tmp_path.glob("*.item")):
                break
            time.sleep(0.01)
    finally:
        strelton.close(0.5)
    files = list(tmp_path.glob("*.item"))
    assert files, "no redacted payload reached the disk spool"
    raw = b"".join(path.read_bytes() for path in files)
    assert PASSWORD.encode() not in raw
    assert TOKEN.encode() not in raw
    assert b"[Filtered]" in raw


def _capture_structural_ids_to_wire() -> bytes:
    with _WireSink() as sink:
        assert strelton.init(
            dsn=sink.endpoint,
            mode="inline",
            compress=False,
            batch_size=1,
            strict=True,
        )
        try:
            strelton.set_extra("span_id", "5792619244176275")
            strelton.set_extra("trace_id", "12345678901234567890123456789012")
            strelton.set_extra("request_id", f"token={TOKEN}")
            strelton.capture_message("structural ids")
            strelton.flush(2.0)
        finally:
            strelton.close(0.5)
        bodies = sink.bodies
    assert bodies, "the sink received no wire payload"
    return b"".join(bodies)


def test_wire_payload_keeps_valid_structural_ids_and_redacts_invalid_values() -> None:
    raw = _capture_structural_ids_to_wire()
    assert b"5792619244176275" in raw
    assert b"12345678901234567890123456789012" in raw
    assert TOKEN.encode() not in raw
    assert b"[Filtered]" in raw


def test_secret_under_value_safe_key_is_collected_for_whole_payload_scan() -> None:
    secret = "supersecretvalue123"
    cleaned = Redactor(RedactionPolicy(entropy=False)).redact(
        {"sdk": {"token": secret}, "message": f"value {secret}"}
    )
    assert cleaned["sdk"]["token"] == "[Filtered]"
    assert secret not in cleaned["message"]
