"""Capture ERROR-level log records as Strelton message events."""
from __future__ import annotations

import logging


class StreltonLoggingHandler(logging.Handler):
    def __init__(self, client=None, level=logging.ERROR):
        super().__init__(level=level)
        import strelton
        self.client = client or strelton.get_client()

    def emit(self, record: logging.LogRecord) -> None:
        if self.client is None:
            return
        try:
            if record.exc_info:
                exc = record.exc_info[1]
                if exc is not None:
                    self.client.capture_exception(exc, handled=True, level=record.levelname.lower())
                    return
            message = self.format(record)
            self.client.capture_message(
                message, level=record.levelname.lower(),
                extra={"logger": record.name},
            )
        except Exception:
            pass


def install(client=None, level=logging.ERROR, logger: str = ""):
    target = logging.getLogger(logger) if logger else logging.getLogger()
    handler = StreltonLoggingHandler(client=client, level=level)
    target.addHandler(handler)
    return handler
