from __future__ import annotations

SECRET = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"

_configured = False


def configure() -> None:
    global _configured
    if _configured:
        return
    import django
    from django.conf import settings

    if not settings.configured:
        settings.configure(
            DEBUG=False,
            SECRET_KEY="scorecard-not-a-real-key",
            ALLOWED_HOSTS=["*"],
            ROOT_URLCONF=__name__,
            DATABASES={},
            MIDDLEWARE=[],
            INSTALLED_APPS=[],
        )
    django.setup()
    _configured = True


def value(request):
    raise ValueError("django value failure")


def key(request):
    return {}["absent"]


def secret(request):
    raise RuntimeError("leaked token " + SECRET)


def zero(request):
    return 1 / 0


def nested(request):
    def inner():
        raise LookupError("nested django failure")

    return inner()


def build_urlpatterns():
    from django.urls import path

    return [
        path("value", value),
        path("key", key),
        path("secret", secret),
        path("zero", zero),
        path("nested", nested),
    ]


urlpatterns = build_urlpatterns()


def run(name: str) -> None:
    configure()
    from django.test import Client

    client = Client(raise_request_exception=False)
    client.get("/" + name.split("_", 1)[1])


FAILURES = {
    "django_value": {
        "run": run,
        "expect_type": "ValueError",
        "expect_function": "value",
        "expect_request": True,
    },
    "django_key": {
        "run": run,
        "expect_type": "KeyError",
        "expect_function": "key",
        "expect_request": True,
    },
    "django_secret": {
        "run": run,
        "expect_type": "RuntimeError",
        "expect_function": "secret",
        "expect_request": True,
    },
    "django_zero": {
        "run": run,
        "expect_type": "ZeroDivisionError",
        "expect_function": "zero",
        "expect_request": True,
    },
    "django_nested": {
        "run": run,
        "expect_type": "LookupError",
        "expect_function": "inner",
        "expect_request": True,
    },
}
