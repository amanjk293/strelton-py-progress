from __future__ import annotations

SECRET = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"


def build():
    from fastapi import FastAPI

    app = FastAPI()

    @app.get("/value")
    def value():
        raise ValueError("fastapi value failure")

    @app.get("/key")
    def key():
        return {}["absent"]

    @app.get("/secret")
    def secret():
        raise RuntimeError("leaked token " + SECRET)

    @app.get("/async-failure")
    async def async_failure():
        raise TimeoutError("async fastapi failure")

    @app.get("/nested")
    def nested():
        def inner():
            raise LookupError("nested fastapi failure")

        return inner()

    @app.get("/zero")
    def zero():
        return 1 / 0

    return app


def run(name: str) -> None:
    from fastapi.testclient import TestClient

    client = TestClient(build(), raise_server_exceptions=False)
    client.get("/" + name.split("_", 1)[1])


FAILURES = {
    "fastapi_value": {
        "run": run,
        "expect_type": "ValueError",
        "expect_function": "value",
        "expect_request": True,
    },
    "fastapi_key": {
        "run": run,
        "expect_type": "KeyError",
        "expect_function": "key",
        "expect_request": True,
    },
    "fastapi_secret": {
        "run": run,
        "expect_type": "RuntimeError",
        "expect_function": "secret",
        "expect_request": True,
    },
    "fastapi_async-failure": {
        "run": run,
        "expect_type": "TimeoutError",
        "expect_function": "async_failure",
        "expect_request": True,
    },
    "fastapi_nested": {
        "run": run,
        "expect_type": "LookupError",
        "expect_function": "inner",
        "expect_request": True,
    },
    "fastapi_zero": {
        "run": run,
        "expect_type": "ZeroDivisionError",
        "expect_function": "zero",
        "expect_request": True,
    },
}
