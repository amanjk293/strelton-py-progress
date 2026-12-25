"""Run a django app under a real uvicorn server and report what strelton delivered.

`python tests/_asgi_deploy_probe.py <init-before|init-after>` - prints one JSON line. The project is
the usual django layout: settings loaded through `DJANGO_SETTINGS_MODULE`, an ASGI module that calls
`get_asgi_application()` at import, and a view that raises.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

PROJECT = """\
import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "deployproj.settings")

import django
import strelton

MODE = os.environ["PROBE_MODE"]
EVENTS = []
DSN = "http://bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


def _init() -> None:
    strelton.init(dsn=DSN, handler=EVENTS.append, request_events=True)


if MODE == "init-after":
    from django.core.asgi import get_asgi_application

    application = get_asgi_application()
    _init()
elif MODE == "init-before":
    _init()
    application = django.core.asgi.get_asgi_application()
else:
    from django.core.wsgi import get_wsgi_application

    application = get_wsgi_application()
    _init()
"""

SETTINGS = """\
SECRET_KEY = "deploy"
DEBUG = False
ALLOWED_HOSTS = ["*"]
ROOT_URLCONF = "deployproj.urls"
MIDDLEWARE = ["django.middleware.common.CommonMiddleware"]
DATABASES = {}
INSTALLED_APPS = []
"""

URLS = """\
from django.urls import path


def view(request, order_id):
    raise ValueError("deployed failure")


urlpatterns = [path("orders/<str:order_id>", view)]
"""


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _drain(sdk: object, events: list, minimum: int, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        sdk.flush(1.0)
        if len(events) >= minimum:
            break
        time.sleep(0.05)
    sdk.flush(5.0)


def main(mode: str) -> int:
    workdir = Path(tempfile.mkdtemp(prefix="strelton-deploy-"))
    package = workdir / "deployproj"
    package.mkdir()
    (package / "__init__.py").write_text("")
    (package / "settings.py").write_text(SETTINGS)
    (package / "urls.py").write_text(URLS)
    (package / "asgi.py").write_text(PROJECT)

    os.environ["PROBE_MODE"] = mode
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "deployproj.settings")
    sys.path.insert(0, str(workdir))

    import uvicorn
    from deployproj import asgi

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    interface = "wsgi" if mode == "wsgi-prebuilt" else "asgi"
    server = uvicorn.Server(
        uvicorn.Config(
            asgi.application,
            host="127.0.0.1",
            port=port,
            log_level="error",
            **({"interface": "wsgi"} if interface == "wsgi" else {}),
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        time.sleep(0.05)

    url = f"http://127.0.0.1:{port}/orders/42?token=planted-secret-token"
    try:
        urllib.request.urlopen(url, timeout=10)
        status = 200
    except urllib.error.HTTPError as exc:
        status = exc.code

    import strelton

    _drain(strelton, asgi.EVENTS, 3 if mode == "init-before" else 2)
    kinds: dict[str, int] = {}
    for event in asgi.EVENTS:
        kinds[event.get("type")] = kinds.get(event.get("type"), 0) + 1
    request_event = next(
        (event for event in asgi.EVENTS if isinstance(event.get("request"), dict)), {}
    )
    print(
        json.dumps(
            {
                "mode": mode,
                "app_type": type(asgi.application).__name__,
                "status": status,
                "events": len(asgi.EVENTS),
                "kinds": kinds,
                "route": (request_event.get("request") or {}).get("route"),
                "exception_type": next(
                    (
                        event["exception"]["values"][0]["type"]
                        for event in asgi.EVENTS
                        if event.get("exception")
                    ),
                    None,
                ),
                "leaked": "planted-secret-token" in json.dumps(asgi.EVENTS),
                "initialized": bool(strelton.stats().get("initialized", True)),
            }
        )
    )
    server.should_exit = True
    thread.join(timeout=10)
    strelton.close(0.3)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "init-before"))
