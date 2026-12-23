
from __future__ import annotations

import importlib
import socket
from collections.abc import Iterator
from typing import Any, Callable

_pytest: Any = importlib.import_module("pytest")

_DSN = "https://bra_test_" + "f" * 24 + "@localhost/1"


@_pytest.fixture
def strelton_events() -> Iterator[list[dict[str, Any]]]:
    import strelton

    events: list[dict[str, Any]] = []
    strelton.init(
        dsn=_DSN,
        dry_run=True,
        handler=events.append,
        tracing=True,
        traces_sample_rate=1.0,
        environment="pytest",
    )
    try:
        yield events
    finally:
        strelton.close(0.1)


@_pytest.fixture
def assert_error_captured() -> Callable[..., dict[str, Any]]:
    def check(
        events: list[dict[str, Any]],
        *,
        exception_type: str = "",
        message: str = "",
    ) -> dict[str, Any]:
        errors = [
            event
            for event in events
            if event.get("event_type") == "exception"
            or event.get("type") == "exception"
            or "frames" in event
        ]
        assert errors, f"no error event captured; got {len(events)} events"
        if exception_type:
            assert any(
                error.get("type") == exception_type
                or error.get("exception", {}).get("values", [{}])[-1].get("type")
                == exception_type
                for error in errors
            ), f"no {exception_type} event in {errors}"
        if message:
            assert any(
                message in str(error.get("message", ""))
                or message
                in str(error.get("exception", {}).get("values", [{}])[-1].get("value", ""))
                for error in errors
            ), f"no event containing {message!r}"
        return errors[0]

    return check


@_pytest.fixture
def no_network(monkeypatch: Any) -> None:
    original = socket.socket.connect

    def guarded(self: socket.socket, address: Any) -> Any:
        host = address[0] if isinstance(address, tuple) else str(address)
        if host in {"127.0.0.1", "::1", "localhost"}:
            return original(self, address)
        raise AssertionError(f"unexpected network connection to {host}")

    monkeypatch.setattr(socket.socket, "connect", guarded)

__all__ = ["assert_error_captured", "no_network", "strelton_events"]
