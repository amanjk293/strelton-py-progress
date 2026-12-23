"""Scope holds per-context state: user, tags, extra, contexts, breadcrumbs."""
from __future__ import annotations

import threading
from collections import deque
from typing import Any, Deque, Dict, List, Optional


class Scope:
    def __init__(self, max_breadcrumbs: int = 100):
        self._lock = threading.RLock()
        self.user: Optional[Dict[str, Any]] = None
        self.tags: Dict[str, Any] = {}
        self.extra: Dict[str, Any] = {}
        self.contexts: Dict[str, Dict[str, Any]] = {}
        self.breadcrumbs: Deque[Dict[str, Any]] = deque(maxlen=max_breadcrumbs)
        self.level: Optional[str] = None
        self.fingerprint: Optional[List[str]] = None
        self.transaction: Optional[str] = None
        self.request: Optional[Dict[str, Any]] = None

    def clone(self) -> "Scope":
        new = Scope(max_breadcrumbs=self.breadcrumbs.maxlen or 100)
        new.user = _copy(self.user)
        new.tags = dict(self.tags)
        new.extra = dict(self.extra)
        new.contexts = {k: dict(v) for k, v in self.contexts.items()}
        new.breadcrumbs = deque(self.breadcrumbs, maxlen=self.breadcrumbs.maxlen)
        new.level = self.level
        new.fingerprint = list(self.fingerprint) if self.fingerprint else None
        new.transaction = self.transaction
        new.request = _copy(self.request)
        return new

    def clear(self) -> None:
        with self._lock:
            self.user = None
            self.tags.clear()
            self.extra.clear()
            self.contexts.clear()
            self.breadcrumbs.clear()
            self.level = None
            self.fingerprint = None
            self.transaction = None
            self.request = None

    def set_user(self, user: Dict[str, Any]) -> None:
        with self._lock:
            self.user = dict(user)

    def set_tag(self, key: str, value: Any) -> None:
        with self._lock:
            self.tags[key] = value

    def set_extra(self, key: str, value: Any) -> None:
        with self._lock:
            self.extra[key] = value

    def set_context(self, key: str, value: Dict[str, Any]) -> None:
        with self._lock:
            self.contexts[key] = dict(value)

    def add_breadcrumb(self, **crumb: Any) -> None:
        with self._lock:
            self.breadcrumbs.append(crumb)


def _copy(value):
    if value is None:
        return None
    return dict(value) if isinstance(value, dict) else value
