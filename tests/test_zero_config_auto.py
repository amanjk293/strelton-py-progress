from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

PROBE = """
import json
import sys

import strelton

events = []
strelton.init(
    dsn="https://bra_test_ffffffffffffffffffffffff@localhost/1",
    dry_run=True,
    handler=events.append,
)
import {module}
{body}
strelton.flush(5.0)
from strelton.integrations import frameworks_auto

errors = [event for event in events if event.get("type") == "ValueError"]
print(json.dumps({{
    "status": status,
    "errors": len(errors),
    "url": (errors[0].get("request") or {{}}).get("url") if errors else None,
    "failed": frameworks_auto.failed_installers(),
}}))
"""

BODIES = {
    "flask": """
import flask

app = flask.Flask("zero")


@app.route("/boom")
def boom():
    raise ValueError("zero-config boom")


status = app.test_client().get("/boom?x=1").status_code
""",
    "fastapi": """
import fastapi
from fastapi.testclient import TestClient

app = fastapi.FastAPI()


@app.get("/boom")
def boom():
    raise ValueError("zero-config boom")


status = TestClient(app, raise_server_exceptions=False).get("/boom?x=1").status_code
""",
    "starlette": """
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient


async def boom(request):
    raise ValueError("zero-config boom")


app = Starlette(routes=[Route("/boom", boom)])
status = TestClient(app, raise_server_exceptions=False).get("/boom?x=1").status_code
""",
    "quart": """
import asyncio

from quart import Quart

app = Quart("zero")


@app.route("/boom")
async def boom():
    raise ValueError("zero-config boom")


async def run():
    client = app.test_client()
    return (await client.get("/boom?x=1")).status_code


status = asyncio.run(run())
""",
    "litestar": """
from litestar import Litestar, get
from litestar.testing import TestClient


@get("/boom")
def boom() -> str:
    raise ValueError("zero-config boom")


app = Litestar(route_handlers=[boom])
status = TestClient(app, raise_server_exceptions=False).get("/boom?x=1").status_code
""",
    "falcon": """
import falcon
import falcon.testing


class Boom:
    def on_get(self, req, resp):
        raise ValueError("zero-config boom")


app = falcon.App()
app.add_route("/boom", Boom())
status = falcon.testing.TestClient(app).simulate_get("/boom?x=1").status_code
""",
    "blacksheep": """
import asyncio

from blacksheep import Application, get
from blacksheep.testing import TestClient

app = Application()


@get("/boom")
async def boom():
    raise ValueError("zero-config boom")


async def run():
    await app.start()
    return (await TestClient(app).get("/boom?x=1")).status


status = asyncio.run(run())
""",
    "sanic": """
import sanic

app = sanic.Sanic("zero")


@app.get("/boom")
async def boom(request):
    raise ValueError("zero-config boom")


_, response = app.test_client.get("/boom?x=1")
status = response.status
""",
}


@pytest.mark.parametrize("framework", sorted(BODIES))
def test_init_before_import_instruments_a_request(framework: str) -> None:
    pytest.importorskip(framework)
    script = PROBE.format(module=framework, body=BODIES[framework])
    env = dict(os.environ, PYTHONPATH=f"{ROOT / 'packages'}{os.pathsep}{ROOT}")
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        cwd=str(ROOT),
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout.strip().splitlines()[-1])
    assert report["status"] == 500
    assert report["errors"] == 1
    assert "/boom" in (report["url"] or "")
    assert report["failed"] == {}
