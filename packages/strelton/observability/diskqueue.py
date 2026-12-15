import contextlib
import json
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

_SUFFIX = ".item"
_TEMP = ".tmp"


class DiskQueueError(ValueError):
    pass


@dataclass(frozen=True)
class QueueItem:
    id: str
    payload: dict[str, Any]


@dataclass
class DiskQueue:
    root: str
    max_events: int = 1000
    max_bytes: int = 10 * 1024 * 1024
    fsync: bool = True
    cipher: Optional[tuple[Callable[[bytes], bytes], Callable[[bytes], bytes]]] = None
    _lock: threading.Lock = field(
        default_factory=threading.Lock,
        init=False,
        repr=False,
    )
    _count: int = field(default=0, init=False, repr=False)
    _bytes: int = field(default=0, init=False, repr=False)
    _names: list[str] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.max_events < 1:
            raise DiskQueueError("max_events must be at least one")
        if self.max_bytes < 1:
            raise DiskQueueError("max_bytes must be at least one")
        self.path.mkdir(parents=True, exist_ok=True)
        self.recover()

    @property
    def path(self) -> Path:
        return Path(self.root)

    def enqueue(self, event: dict[str, Any]) -> str:
        if not isinstance(event, dict):
            raise DiskQueueError("event must be an object")
        try:
            raw = json.dumps(
                event,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise DiskQueueError("event is not JSON serialisable") from exc
        if self.cipher is not None:
            raw = self.cipher[0](raw)
        with self._lock:
            if self._count >= self.max_events:
                raise DiskQueueError("disk queue is full")
            if self._bytes + len(raw) > self.max_bytes:
                raise DiskQueueError("disk queue byte limit reached")
            identifier = f"{time.time_ns():020d}-{uuid.uuid4().hex[:12]}"
            target = self.path / f"{identifier}{_SUFFIX}"
            temporary = self.path / f"{identifier}{_TEMP}"
            temporary.write_bytes(raw)
            if self.fsync:
                _sync_file(temporary)
            os.replace(temporary, target)
            self._count += 1
            self._bytes += len(raw)
            self._names.append(identifier)
            if self.fsync:
                _sync_dir(self.path)
        return identifier

    def peek(self, limit: int = 10) -> list[QueueItem]:
        bound = max(1, int(limit))
        with self._lock:
            names = self._names[:bound]
        items: list[QueueItem] = []
        for identifier in names:
            path = self.path / f"{identifier}{_SUFFIX}"
            try:
                raw = path.read_bytes()
                if self.cipher is not None:
                    raw = self.cipher[1](raw)
                payload = json.loads(raw)
            except Exception as exc:
                raise DiskQueueError(f"queue item {path.name} is invalid") from exc
            if not isinstance(payload, dict):
                raise DiskQueueError(f"queue item {path.name} is not an object")
            items.append(QueueItem(identifier, payload))
        return items

    def ack(self, item: Any) -> bool:
        identifier = item.id if isinstance(item, QueueItem) else str(item)
        path = self.path / f"{identifier}{_SUFFIX}"
        with self._lock:
            try:
                size = path.stat().st_size
                path.unlink()
            except FileNotFoundError:
                return False
            self._count = max(0, self._count - 1)
            self._bytes = max(0, self._bytes - size)
            with contextlib.suppress(ValueError):
                self._names.remove(identifier)
            if self.fsync:
                _sync_dir(self.path)
        return True

    def recover(self) -> int:
        removed = 0
        for path in self.path.glob(f"*{_TEMP}"):
            try:
                path.unlink()
            except OSError:
                continue
            removed += 1
        with self._lock:
            self._rebuild_stats()
        return removed

    def purge(self) -> int:
        removed = 0
        with self._lock:
            for identifier in list(self._names):
                path = self.path / f"{identifier}{_SUFFIX}"
                try:
                    size = path.stat().st_size
                    path.unlink()
                except OSError:
                    continue
                removed += 1
                self._count = max(0, self._count - 1)
                self._bytes = max(0, self._bytes - size)
                with contextlib.suppress(ValueError):
                    self._names.remove(identifier)
            if self.fsync:
                _sync_dir(self.path)
        return removed

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"events": self._count, "bytes": self._bytes}

    def close(self) -> None:
        return None

    def _rebuild_stats(self) -> None:
        files = self._files()
        self._names = [path.stem for path in files]
        self._count = len(files)
        self._bytes = 0
        for path in files:
            try:
                self._bytes += path.stat().st_size
            except OSError:
                continue

    def _files(self) -> list[Path]:
        return sorted(
            path
            for path in self.path.glob(f"*{_SUFFIX}")
            if path.is_file()
        )


def _sync_file(path: Path) -> None:
    with path.open("rb") as handle:
        os.fsync(handle.fileno())


def _sync_dir(path: Path) -> None:
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


__all__ = ["DiskQueue", "DiskQueueError", "QueueItem"]
