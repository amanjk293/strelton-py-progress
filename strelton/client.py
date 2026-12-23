"""The Client owns configuration, the current Scope stack and capture logic."""
from __future__ import annotations

import contextlib
import threading
from typing import Any, Callable, Dict, Iterator, List, Optional

from . import event as event_mod
from . import scrubbing
from .scope import Scope
from .transport import MemoryTransport, NullTransport, Transport
from .utils import trim_string


class Client:
    def __init__(self, transport: Optional[Transport] = None, *,
                 environment: str = "production", release: Optional[str] = None,
                 server_name: Optional[str] = None, project_root: Optional[str] = None,
                 with_source: bool = True, with_vars: bool = False,
                 scrub: bool = True, sample_rate: float = 1.0,
                 max_breadcrumbs: int = 100,
                 before_send: Optional[Callable[[Dict[str, Any]], Optional[Dict[str, Any]]]] = None,
                 debug: bool = False):
        self.transport = transport if transport is not None else NullTransport()
        self.environment = environment
        self.release = release
        self.server_name = server_name
        self.project_root = project_root or ""
        self.with_source = with_source
        self.with_vars = with_vars
        self._scrub = scrub
        self.sample_rate = sample_rate
        self.max_breadcrumbs = max_breadcrumbs
        self.before_send = before_send
        self.debug = debug
        self._scope = Scope(max_breadcrumbs=max_breadcrumbs)
        self._scope_stack: List[Scope] = []
        self._lock = threading.RLock()

    # -- scope -----------------------------------------------------------
    def scope_snapshot(self) -> Scope:
        with self._lock:
            return self._scope.clone()

    @property
    def scope(self) -> Scope:
        return self._scope

    @contextlib.contextmanager
    def push_scope(self) -> Iterator[Scope]:
        with self._lock:
            self._scope_stack.append(self._scope)
            self._scope = self._scope.clone()
        try:
            yield self._scope
        finally:
            with self._lock:
                self._scope = self._scope_stack.pop()

    def scrub_value(self, value: Any) -> Any:
        return scrubbing.scrub(value) if self._scrub else value

    # -- capture ---------------------------------------------------------
    def capture_event(self, event: Dict[str, Any]) -> Optional[str]:
        if event is None:
            return None
        if self.before_send is not None:
            event = self.before_send(event)
            if event is None:
                return None
        try:
            self.transport.capture(event)
        except Exception:
            if self.debug:
                raise
            return event.get("event_id")
        return event.get("event_id")

    def capture_exception(self, exc: BaseException, *, handled: bool = True,
                          level: str = "error", **kwargs: Any) -> Optional[str]:
        event = event_mod.build_exception_event(self, exc, handled=handled, level=level, **kwargs)
        return self.capture_event(event)

    def capture_message(self, message: str, *, level: str = "info", **kwargs: Any) -> Optional[str]:
        event = event_mod.build_message_event(self, message, level=level, **kwargs)
        return self.capture_event(event)

    # -- lifecycle -------------------------------------------------------
    def flush(self, timeout: Optional[float] = None) -> None:
        self.transport.flush(timeout)

    def close(self, timeout: Optional[float] = None) -> None:
        self.transport.close(timeout)
