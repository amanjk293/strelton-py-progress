from __future__ import annotations

import types
from typing import Any


class Integration:
    def setup_once(self) -> None:
        return None

    def setup(self) -> None:
        self.setup_once()


class _NamedIntegration(Integration):
    identifier = ""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args = args
        self.options = dict(kwargs)


def _integration(name: str) -> type[_NamedIntegration]:
    return type(name, (_NamedIntegration,), {"identifier": name})


DjangoIntegration = _integration("django")
FlaskIntegration = _integration("flask")
FastApiIntegration = _integration("fastapi")
FastapiIntegration = FastApiIntegration
StarletteIntegration = _integration("starlette")
CeleryIntegration = _integration("celery")
SqlalchemyIntegration = _integration("sqlalchemy")
SQLAlchemyIntegration = SqlalchemyIntegration
RequestsIntegration = _integration("requests")
HttpxIntegration = _integration("httpx")
HTTPXIntegration = HttpxIntegration
AiohttpIntegration = _integration("aiohttp")
SanicIntegration = _integration("sanic")
TornadoIntegration = _integration("tornado")
LitestarIntegration = _integration("litestar")
BottleIntegration = _integration("bottle")
FalconIntegration = _integration("falcon")
QuartIntegration = _integration("quart")
PyramidIntegration = _integration("pyramid")
RedisIntegration = _integration("redis")
MongoIntegration = _integration("mongo")
LoggingIntegration = _integration("logging")
AsgiIntegration = _integration("asgi")
ASGIIntegration = AsgiIntegration
WsgiIntegration = _integration("wsgi")
WSGIIntegration = WsgiIntegration
ThreadingIntegration = _integration("threading")
ModulesIntegration = _integration("modules")
StdlibIntegration = _integration("stdlib")
ExcepthookIntegration = _integration("excepthook")
DedupeIntegration = _integration("dedupe")
AtexitIntegration = _integration("atexit")
ArgvIntegration = _integration("argv")

_NAMES = {name: value for name, value in globals().items() if name.endswith("Integration")}


def __getattr__(name: str) -> Any:
    if name in _NAMES:
        return _NAMES[name]
    module = types.ModuleType(f"{__name__}.{name}")
    module.__dict__.update(_NAMES)
    module.__dict__["__all__"] = sorted(_NAMES)
    globals()[name] = module
    return module


__all__ = [
    "ASGIIntegration",
    "AiohttpIntegration",
    "ArgvIntegration",
    "AsgiIntegration",
    "AtexitIntegration",
    "BottleIntegration",
    "CeleryIntegration",
    "DedupeIntegration",
    "DjangoIntegration",
    "ExcepthookIntegration",
    "FalconIntegration",
    "FastApiIntegration",
    "FastapiIntegration",
    "FlaskIntegration",
    "HTTPXIntegration",
    "HttpxIntegration",
    "Integration",
    "LitestarIntegration",
    "LoggingIntegration",
    "ModulesIntegration",
    "MongoIntegration",
    "PyramidIntegration",
    "QuartIntegration",
    "RedisIntegration",
    "RequestsIntegration",
    "SQLAlchemyIntegration",
    "SanicIntegration",
    "SqlalchemyIntegration",
    "StarletteIntegration",
    "StdlibIntegration",
    "ThreadingIntegration",
    "TornadoIntegration",
    "WSGIIntegration",
    "WsgiIntegration",
]
