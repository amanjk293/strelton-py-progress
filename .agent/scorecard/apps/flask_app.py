from __future__ import annotations

from flask import Flask, request

SECRET = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"


def build():
    app = Flask("scorecard_flask")
    app.config["TESTING"] = False

    @app.route("/value")
    def value():
        raise ValueError("flask value failure")

    @app.route("/key")
    def key():
        return {}["absent"]

    @app.route("/secret")
    def secret():
        raise RuntimeError("leaked token " + SECRET)

    @app.route("/query")
    def query():
        token = request.args.get("token", "")
        raise RuntimeError("query token was " + token)

    @app.route("/header")
    def header():
        raise RuntimeError("auth header was " + request.headers.get("authorization", ""))

    @app.route("/user")
    def user():
        raise PermissionError("user cannot access account 42")

    @app.route("/nested")
    def nested():
        def inner():
            raise LookupError("nested flask failure")

        return inner()

    @app.route("/zero")
    def zero():
        return 1 / 0

    return app


def run(name: str) -> None:
    app = build()
    client = app.test_client()
    query = "token=" + SECRET + "&page=2" if name == "flask_query" else "page=2"
    headers = {"authorization": "Bearer " + SECRET}
    client.get("/" + name.split("_", 1)[1] + "?" + query, headers=headers)


FAILURES = {
    "flask_value": {
        "run": run,
        "expect_type": "ValueError",
        "expect_function": "value",
        "expect_request": True,
    },
    "flask_key": {
        "run": run,
        "expect_type": "KeyError",
        "expect_function": "key",
        "expect_request": True,
    },
    "flask_secret": {
        "run": run,
        "expect_type": "RuntimeError",
        "expect_function": "secret",
        "expect_request": True,
    },
    "flask_query": {
        "run": run,
        "expect_type": "RuntimeError",
        "expect_function": "query",
        "expect_request": True,
    },
    "flask_header": {
        "run": run,
        "expect_type": "RuntimeError",
        "expect_function": "header",
        "expect_request": True,
    },
    "flask_user": {
        "run": run,
        "expect_type": "PermissionError",
        "expect_function": "user",
        "expect_request": True,
    },
    "flask_nested": {
        "run": run,
        "expect_type": "LookupError",
        "expect_function": "inner",
        "expect_request": True,
    },
    "flask_zero": {
        "run": run,
        "expect_type": "ZeroDivisionError",
        "expect_function": "zero",
        "expect_request": True,
    },
}
