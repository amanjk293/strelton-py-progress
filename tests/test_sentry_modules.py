from __future__ import annotations

import strelton.compat.sentry_sdk as sentry_sdk


def test_common_sentry_submodules_import() -> None:
    from strelton.compat.sentry_sdk.api import capture_exception
    from strelton.compat.sentry_sdk.client import Client
    from strelton.compat.sentry_sdk.envelope import Envelope
    from strelton.compat.sentry_sdk.hub import Hub, get_current_hub
    from strelton.compat.sentry_sdk.monitor import monitor
    from strelton.compat.sentry_sdk.scope import Scope, ScopeType
    from strelton.compat.sentry_sdk.serializer import Serializer
    from strelton.compat.sentry_sdk.spotlight import setup_spotlight
    from strelton.compat.sentry_sdk.tracing import NoOpSpan, Transaction, start_transaction
    from strelton.compat.sentry_sdk.utils import capture_internal_exceptions, safe_repr

    assert capture_exception is sentry_sdk.capture_exception
    assert Hub is sentry_sdk.Hub
    assert Scope is sentry_sdk.Scope
    assert ScopeType is Scope
    assert get_current_hub().scope is not None
    assert Client().options == {}
    assert Envelope({"event_id": "x"}).serialize().startswith(b"{")
    assert Serializer().deserialize('{"a": 1}') == {"a": 1}
    assert setup_spotlight() is False
    assert NoOpSpan is sentry_sdk.Span
    assert Transaction is sentry_sdk.Span
    assert start_transaction is sentry_sdk.start_transaction
    assert callable(monitor)
    with capture_internal_exceptions():
        raise RuntimeError("ignored")
    assert "1" in safe_repr(1)
