"""Drive one django-ninja failure scenario in a fresh interpreter.

Run as `python tests/_ninja_probe.py <scenario>`; prints one JSON line describing what strelton
captured. Separate process because django settings are one-shot and ninja reads them at import.
"""

from __future__ import annotations

import json
import sys
import types


def _drive_asgi() -> int:
    import asyncio

    from django.core.asgi import get_asgi_application

    app = get_asgi_application()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/orders/42",
        "raw_path": b"/api/orders/42",
        "query_string": b"token=planted-secret-token",
        "root_path": "",
        "headers": [(b"host", b"probe.local"), (b"x-request-id", b"req-77")],
        "client": ("127.0.0.1", 5555),
        "server": ("probe.local", 80),
    }
    sent: dict = {}
    body_sent = False

    async def receive() -> dict:
        nonlocal body_sent
        if not body_sent:
            body_sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
        await asyncio.sleep(0.05)
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        sent.setdefault("status", message.get("status"))

    async def run() -> None:
        await app(scope, receive, send)

    asyncio.run(run())
    return int(sent.get("status") or 0)


def main(scenario: str) -> int:
    import strelton

    events: list[dict] = []
    if scenario == "late_import":
        strelton.init(
            dsn="http://bra_test_" + "f" * 24 + "@127.0.0.1:9/1",
            handler=events.append,
        )

    from django.conf import settings

    settings.configure(
        DEBUG=False,
        SECRET_KEY="probe",
        ALLOWED_HOSTS=["*"],
        ROOT_URLCONF="ninja_probe_urls",
        MIDDLEWARE=[],
        DATABASES={},
        INSTALLED_APPS=[],
    )
    import django

    django.setup()
    from django.urls import path
    from ninja import NinjaAPI
    from ninja.errors import HttpError

    if scenario != "late_import":
        strelton.init(
            dsn="http://bra_test_" + "f" * 24 + "@127.0.0.1:9/1",
            handler=events.append,
        )

    api = NinjaAPI()

    if scenario in {"handled", "handled_asgi"}:

        @api.exception_handler(ValueError)
        def handle(request, exc):
            return api.create_response(request, {"detail": str(exc)}, status=500)

    @api.get("/orders/{order_id}")
    def order(request, order_id: str):
        if scenario == "http_error":
            raise HttpError(404, "not here")
        if scenario == "ok_response":
            return {"id": order_id}
        raise ValueError("planted ninja failure")

    urlconf = types.ModuleType("ninja_probe_urls")
    urlconf.urlpatterns = [path("api/", api.urls)]
    sys.modules["ninja_probe_urls"] = urlconf

    if scenario == "handled_asgi":
        status = _drive_asgi()
        response = type("Response", (), {"status_code": status})()
    else:
        from django.test import Client

        client = Client(raise_request_exception=False)
        response = client.get("/api/orders/42?token=planted-secret-token")
    strelton.flush(5.0)
    captured = events[0] if events else {}
    request = captured.get("request") or {}
    values = ((captured.get("exception") or {}).get("values") or [{}])[0]
    print(
        json.dumps(
            {
                "status": response.status_code,
                "events": len(events),
                "types": [event.get("type") for event in events],
                "exception_type": values.get("type"),
                "mechanism": captured.get("mechanism"),
                "framework": captured.get("framework")
                or (captured.get("tags") or {}).get("framework"),
                "has_request": bool(request),
                "route": request.get("route"),
                "method": request.get("method"),
                "query_string": request.get("query_string"),
                "leaked": "planted-secret-token" in json.dumps(captured),
            }
        )
    )
    strelton.close(0.3)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "handled"))
