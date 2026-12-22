from __future__ import annotations

SECRET = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"

_app = None


def build():
    global _app
    if _app is not None:
        return _app
    from celery import Celery

    app = Celery("scorecard", broker="memory://")
    app.conf.task_always_eager = True
    app.conf.task_eager_propagates = False
    app.conf.task_store_eager_result = True

    @app.task(name="scorecard.value")
    def value_task():
        raise ValueError("celery value failure")

    @app.task(name="scorecard.secret")
    def secret_task():
        raise RuntimeError("leaked token " + SECRET)

    @app.task(name="scorecard.zero")
    def zero_task():
        return 1 / 0

    @app.task(name="scorecard.nested")
    def nested_task():
        def inner():
            raise LookupError("nested celery failure")

        return inner()

    app.value_task = value_task
    app.secret_task = secret_task
    app.zero_task = zero_task
    app.nested_task = nested_task
    _app = app
    return app


def run(name: str) -> None:
    app = build()
    getattr(app, name.split("_", 1)[1] + "_task").delay()


FAILURES = {
    "celery_value": {
        "run": run,
        "expect_type": "ValueError",
        "expect_function": "value_task",
        "expect_request": False,
    },
    "celery_secret": {
        "run": run,
        "expect_type": "RuntimeError",
        "expect_function": "secret_task",
        "expect_request": False,
    },
    "celery_zero": {
        "run": run,
        "expect_type": "ZeroDivisionError",
        "expect_function": "zero_task",
        "expect_request": False,
    },
    "celery_nested": {
        "run": run,
        "expect_type": "LookupError",
        "expect_function": "inner",
        "expect_request": False,
    },
}
