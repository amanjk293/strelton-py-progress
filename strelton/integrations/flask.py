"""Flask integration.

Unhandled view errors are captured with mechanism.handled = False, fixing a
common sentry-sdk problem where escaped Flask errors look handled.
"""
from __future__ import annotations

from typing import Optional

from . import _request


def init_app(app, client=None):
    import strelton
    from flask import got_request_exception, request

    client = client or strelton.get_client()

    def _on_exception(sender, exception, **extra):
        try:
            req = _request.from_flask()
            client.capture_exception(
                exception,
                handled=False,
                request=req,
                transaction=getattr(request, "endpoint", None),
                tags={"http.method": request.method, "http.path": request.path},
            )
        except Exception:
            pass

    got_request_exception.connect(_on_exception, app, weak=False)

    @app.before_request
    def _breadcrumb():
        try:
            if client is not None:
                client.scope.add_breadcrumb(
                    category="http", type="request", level="info",
                    message="%s %s" % (request.method, request.path),
                )
        except Exception:
            pass

    return client
