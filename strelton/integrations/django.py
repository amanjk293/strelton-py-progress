"""Django middleware. Escaped exceptions are captured handled=False and then
re-raised so Django's own error handling still runs."""
from __future__ import annotations

from . import _request


class StreltonMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        import strelton
        self.client = strelton.get_client()

    def __call__(self, request):
        try:
            response = self.get_response(request)
        except Exception as exc:
            if self.client is not None:
                try:
                    self.client.capture_exception(
                        exc, handled=False, request=_request.from_django(request),
                        tags={"http.method": request.method, "http.path": getattr(request, "path", "")},
                    )
                except Exception:
                    pass
            raise
        return response
