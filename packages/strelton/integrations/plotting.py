from __future__ import annotations

import functools
import importlib
import threading
import time
from pathlib import Path
from typing import Any, Callable, Optional

from strelton.observability.tracing import start_span

_HANDLER = Callable[[dict[str, Any]], Any]
_state = threading.local()


class MatplotlibNotInstalledError(ImportError):
    pass


class MatplotlibInstrumentation:
    def __init__(self, handler: Optional[_HANDLER] = None) -> None:
        self.handler = handler
        self._lock = threading.Lock()
        self._installed = False
        self._patches: list[tuple[Any, str, Any, Any]] = []

    def install(self) -> list[str]:
        with self._lock:
            if self._installed:
                return []
            try:
                pyplot = importlib.import_module("matplotlib.pyplot")
                figure_module = importlib.import_module("matplotlib.figure")
            except ImportError as exc:
                raise MatplotlibNotInstalledError(
                    "matplotlib is not installed"
                ) from exc
            figure_type = figure_module.Figure
            targets = (
                (figure_type, "savefig", "figure.savefig"),
                (figure_type, "show", "figure.show"),
                (pyplot, "savefig", "pyplot.savefig"),
                (pyplot, "show", "pyplot.show"),
            )
            installed: list[str] = []
            for owner, name, operation in targets:
                original = getattr(owner, name)
                wrapper = self._wrap(original, operation)
                self._patches.append((owner, name, original, wrapper))
                setattr(owner, name, wrapper)
                installed.append(operation)
            self._installed = True
            return installed

    def uninstall(self) -> None:
        with self._lock:
            if not self._installed:
                return
            for owner, name, original, wrapper in reversed(self._patches):
                if getattr(owner, name, None) is wrapper:
                    setattr(owner, name, original)
            self._patches.clear()
            self._installed = False

    def __enter__(self) -> MatplotlibInstrumentation:
        self.install()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.uninstall()

    def _wrap(
        self, original: Callable[..., Any], operation: str
    ) -> Callable[..., Any]:
        @functools.wraps(original)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            if getattr(_state, "depth", 0):
                return original(*args, **kwargs)
            _state.depth = 1
            started = time.perf_counter()
            span = start_span(f"matplotlib {operation}", op="plot")
            span.set_attribute("plot.library", "matplotlib")
            span.set_attribute("plot.operation", operation)
            output_format = _output_format(args, kwargs)
            if output_format is not None:
                span.set_attribute("plot.format", output_format)
            try:
                with span:
                    try:
                        result = original(*args, **kwargs)
                    except Exception as exc:
                        span.set_status("error", type(exc).__name__)
                        self._emit(
                            operation,
                            started,
                            "error",
                            type(exc).__name__,
                            output_format,
                        )
                        raise
                    self._emit(operation, started, "ok", None, output_format)
                    return result
            finally:
                _state.depth = 0

        return wrapper

    def _emit(
        self,
        operation: str,
        started: float,
        status: str,
        error_type: Optional[str],
        output_format: Optional[str],
    ) -> None:
        if self.handler is None:
            return
        event = {
            "type": "plot",
            "library": "matplotlib",
            "operation": operation,
            "format": output_format,
            "duration_ms": round((time.perf_counter() - started) * 1000.0, 3),
            "status": status,
            "error_type": error_type,
        }
        try:
            self.handler(event)
        except Exception:
            return


def instrument_matplotlib(
    handler: Optional[_HANDLER] = None,
) -> MatplotlibInstrumentation:
    integration = MatplotlibInstrumentation(handler)
    integration.install()
    return integration


def _output_format(args: tuple[Any, ...], kwargs: dict[str, Any]) -> Optional[str]:
    values = list(args[:2])
    values.append(kwargs.get("format"))
    for value in values:
        if not isinstance(value, (str, Path)):
            continue
        suffix = Path(value).suffix.lstrip(".").lower()
        if suffix:
            return suffix[:16]
    return None


__all__ = [
    "MatplotlibInstrumentation",
    "MatplotlibNotInstalledError",
    "instrument_matplotlib",
]
