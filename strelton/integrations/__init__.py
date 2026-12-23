"""Framework integrations. Each is import-safe: the framework is only
imported when its init function is called."""
from __future__ import annotations

from .flask import init_app as init_flask
from .fastapi import init_app as init_fastapi
from .django import StreltonMiddleware
from .celery import init_app as init_celery
from .logging import install as init_logging

__all__ = [
    "init_flask", "init_fastapi", "StreltonMiddleware", "init_celery", "init_logging",
]
