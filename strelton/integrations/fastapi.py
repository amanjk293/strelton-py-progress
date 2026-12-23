"""FastAPI / Starlette integration via middleware. Exceptions that escape the
app are captured with handled=False and then re-raised so the server still
reports its own error."""
from __future__ import annotations

from . import _request


def init_app(app, client=None):
    import strelton
    from starlette.middleware.base import BaseHTTPMiddleware

    client = client or strelton.get_client()

    class StreltonMiddleware(BaseHTTPMiddleware):
        async def dispatch(self, request, call_next):
            try:
                response = await call_next(request)
            except Exception as exc:
                try:
                    client.capture_exception(
                        exc,
                        handled=False,
                        request=_request.from_starlette(request),
                        transaction=request.url.path,
                        tags={"http.method": request.method, "http.path": request.url.path},
                    )
                except Exception:
                    pass
                raise
            return response

    app.add_middleware(StreltonMiddleware)
    return client
