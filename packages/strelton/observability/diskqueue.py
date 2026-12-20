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
_CORRUPT_DIR = "corrupt"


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
    lock: bool = False
    _lock: threading.Lock = field(
        default_factory=threading.Lock,
        init=False,
        repr=False,
    )
    _count: int = field(default=0, init=False, repr=False)
    _bytes: int = field(default=0, init=False, repr=False)
    _files_cache: Optional[list[Path]] = field(
        default=None,
        init=False,
        repr=False,
    )
    _corrupt: int = field(default=0, init=False, repr=False)
    _lock_fd: Optional[int] = field(default=None, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.max_events < 1:
            raise DiskQueueError("max_events must be at least one")
        if self.max_bytes < 1:
            raise DiskQueueError("max_bytes must be at least one")
        self.path.mkdir(parents=True, exist_ok=True)
        if self.lock:
            self._lock_fd = _acquire_process_lock(self.path / ".lock")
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
            if self.fsync:
                _sync_dir(self.path)
            self._count += 1
            self._bytes += len(raw)
            if self._files_cache is not None:
                self._files_cache.append(target)
        return identifier

    def peek(self, limit: int = 10) -> list[QueueItem]:
        bound = max(1, int(limit))
        with self._lock:
            paths = self._files()[:bound]
        items: list[QueueItem] = []
        for path in paths:
            try:
                payload = self._read_payload(path)
            except Exception as exc:
                if not self._quarantine(path):
                    raise DiskQueueError(f"queue item {path.name} is invalid") from exc
                continue
            items.append(QueueItem(path.stem, payload))
        return items

    def _read_payload(self, path: Path) -> dict[str, Any]:
        raw = path.read_bytes()
        if self.cipher is not None:
            raw = self.cipher[1](raw)
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise ValueError("queue item is not an object")
        return payload

    def _quarantine(self, path: Path) -> bool:
        try:
            size = path.stat().st_size
        except OSError:
            return False
        target_dir = self.path / _CORRUPT_DIR
        try:
            target_dir.mkdir(parents=True, exist_ok=True)
            os.replace(path, target_dir / path.name)
            if self.fsync:
                _sync_dir(target_dir)
                _sync_dir(self.path)
        except OSError:
            return False
        with self._lock:
            self._count = max(0, self._count - 1)
            self._bytes = max(0, self._bytes - size)
            if self._files_cache is not None:
                with contextlib.suppress(ValueError):
                    self._files_cache.remove(path)
            self._corrupt += 1
        return True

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
            if self._files_cache is not None:
                with contextlib.suppress(ValueError):
                    self._files_cache.remove(path)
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
        for path in sorted(self.path.glob(f"*{_SUFFIX}")):
            try:
                self._read_payload(path)
            except Exception as exc:
                if not self._quarantine(path):
                    raise DiskQueueError(f"queue item {path.name} is invalid") from exc
                removed += 1
        self._refresh()
        return removed

    def purge(self) -> int:
        removed = 0
        with self._lock:
            paths = list(self._files())
            corrupt_dir = self.path / _CORRUPT_DIR
            if corrupt_dir.exists():
                paths.extend(corrupt_dir.glob(f"*{_SUFFIX}"))
            for path in paths:
                try:
                    path.unlink()
                except OSError:
                    continue
                removed += 1
            self._count = 0
            self._bytes = 0
            self._corrupt = 0
            self._files_cache = []
            if self.fsync:
                _sync_dir(self.path)
        return removed

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "events": self._count,
                "bytes": self._bytes,
                "corrupt": self._corrupt,
            }

    def close(self) -> None:
        if self._lock_fd is None:
            return
        _release_process_lock(self._lock_fd)
        self._lock_fd = None

    def _refresh(self) -> None:
        files = sorted(
            path
            for path in self.path.glob(f"*{_SUFFIX}")
            if path.is_file()
        )
        self._files_cache = files
        self._count = len(files)
        self._bytes = sum(path.stat().st_size for path in files)
        corrupt_dir = self.path / _CORRUPT_DIR
        self._corrupt = (
            sum(1 for path in corrupt_dir.glob(f"*{_SUFFIX}") if path.is_file())
            if corrupt_dir.exists()
            else 0
        )

    def _files(self) -> list[Path]:
        if self._files_cache is None:
            self._refresh()
        assert self._files_cache is not None
        return self._files_cache


def _acquire_process_lock(path: Path) -> Optional[int]:
    try:
        import fcntl
    except ImportError:
        return None
    descriptor = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        os.close(descriptor)
        raise DiskQueueError("disk queue is already in use by another process") from exc
    return descriptor


def _release_process_lock(descriptor: int) -> None:
    try:
        import fcntl
    except ImportError:
        os.close(descriptor)
        return
    try:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
    finally:
        os.close(descriptor)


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
