from __future__ import annotations

import socket

import strelton

DSN = "https://bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


def test_import_and_dry_run_make_no_network_connections(monkeypatch):
    attempts: list[tuple] = []

    def guarded_connect(self, address):
        attempts.append(address)
        raise AssertionError(f"unexpected connection to {address}")

    def guarded_create(address, *args, **kwargs):
        attempts.append(address)
        raise AssertionError(f"unexpected connection to {address}")

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "create_connection", guarded_create)
    events: list[dict] = []
    assert strelton.init(dsn=DSN, dry_run=True, handler=events.append) is True
    strelton.capture_message("offline")
    strelton.flush(0.5)
    strelton.close(0.1)
    assert attempts == []
    assert events


def test_only_configured_dsn_host_is_contacted():
    from tests.test_transport_reliability import _EnvelopeServer

    with _EnvelopeServer() as server:
        events: list[dict] = []
        host, port = server.httpd.server_address[:2]
        dsn = f"http://bra_test_{'f' * 24}@{host}:{port}/1"
        assert (
            strelton.init(
                dsn=dsn,
                handler=events.append,
                mode="inline",
                max_retries=0,
                timeout=1.0,
            )
            is True
        )
        strelton.capture_message("online")
        strelton.flush(1.0)
        strelton.close(0.1)
        hosts = {request.get("path") for request in server.requests}
        assert hosts
        assert all("/1/" in path or path.endswith("/1") for path in hosts)
