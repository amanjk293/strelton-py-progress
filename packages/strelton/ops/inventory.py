import atexit
import contextlib
import importlib.abc
import importlib.metadata
import json
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional


@dataclass(frozen=True)
class ImportRecord:
    module: str
    duration: float


class _TimingLoader(importlib.abc.Loader):
    def __init__(self, loader: Any, timer: "ImportTimer") -> None:
        self.loader = loader
        self.timer = timer

    def create_module(self, spec: Any) -> Any:
        create = getattr(self.loader, "create_module", None)
        return create(spec) if create is not None else None

    def exec_module(self, module: Any) -> None:
        started = time.perf_counter()
        exec_module = getattr(self.loader, "exec_module", None)
        if exec_module is not None:
            exec_module(module)
        else:
            loaded = self.loader.load_module(module.__name__)
            if loaded is not module:
                module.__dict__.update(loaded.__dict__)
        self.timer.record(module.__name__, time.perf_counter() - started)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.loader, name)


_FINDING = threading.local()


class _TimingFinder(importlib.abc.MetaPathFinder):
    def __init__(self, timer: "ImportTimer") -> None:
        self.timer = timer

    def find_spec(
        self,
        fullname: str,
        path: Any = None,
        target: Any = None,
    ) -> Any:
        if getattr(_FINDING, "active", False):
            return None
        _FINDING.active = True
        try:
            return self._find_spec(fullname, path, target)
        finally:
            _FINDING.active = False

    def _find_spec(
        self,
        fullname: str,
        path: Any = None,
        target: Any = None,
    ) -> Any:
        for finder in tuple(sys.meta_path):
            if finder is self:
                continue
            find_spec = getattr(finder, "find_spec", None)
            if find_spec is None:
                continue
            spec = find_spec(fullname, path, target)
            if spec is None:
                continue
            if spec.loader is not None and not isinstance(spec.loader, _TimingLoader):
                spec.loader = _TimingLoader(spec.loader, self.timer)
            return spec
        return None


class ImportTimer:
    def __init__(self, *, limit: int = 1000) -> None:
        self.limit = max(1, int(limit))
        self.records: list[ImportRecord] = []
        self._finder: Optional[_TimingFinder] = None

    def __enter__(self) -> "ImportTimer":
        self._finder = _TimingFinder(self)
        sys.meta_path.insert(0, self._finder)
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        finder = self._finder
        if finder is not None:
            with contextlib.suppress(ValueError):
                sys.meta_path.remove(finder)
            self._finder = None

    def record(self, module: str, duration: float) -> None:
        if len(self.records) < self.limit:
            self.records.append(ImportRecord(module=str(module), duration=duration))

    def slowest(self, limit: int = 20) -> list[dict[str, Any]]:
        ordered = sorted(
            self.records,
            key=lambda record: record.duration,
            reverse=True,
        )
        return [
            {
                "module": record.module,
                "duration_ms": round(record.duration * 1000.0, 3),
            }
            for record in ordered[: max(1, int(limit))]
        ]


@dataclass
class ImportSnapshot:
    baseline: frozenset[str] = field(
        default_factory=lambda: frozenset(sys.modules),
    )

    def new_modules(self) -> list[str]:
        return sorted(set(sys.modules) - self.baseline)

    def report(self, timer: Optional[ImportTimer] = None) -> dict[str, Any]:
        data = import_inventory(timer)
        data["new_modules"] = self.new_modules()
        return data


def install_exit_hook(path: str) -> ImportSnapshot:
    snapshot = ImportSnapshot()

    def write() -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(snapshot.report(), sort_keys=True),
            encoding="utf-8",
        )
        target.chmod(0o600)

    atexit.register(write)
    return snapshot


def import_inventory(timer: Optional[ImportTimer] = None) -> dict[str, Any]:
    distributions, available = _loaded_distributions()
    return {
        "slow_imports": timer.slowest() if timer is not None else [],
        "loaded_distributions": distributions,
        "metadata_available": available,
        "module_count": len(sys.modules),
    }


def _loaded_distributions() -> tuple[list[dict[str, Any]], bool]:
    try:
        packages = importlib.metadata.packages_distributions()
    except Exception:
        return [], False
    seen: dict[str, set[str]] = {}
    for module in sys.modules:
        top = module.split(".", 1)[0]
        for name in packages.get(top, ()):
            seen.setdefault(name, set()).add(top)
    result = []
    for name in sorted(seen):
        try:
            version = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            version = "unknown"
        result.append(
            {
                "name": name,
                "version": version,
                "modules": sorted(seen[name]),
            }
        )
    return result, True


__all__ = [
    "ImportRecord",
    "ImportSnapshot",
    "ImportTimer",
    "import_inventory",
    "install_exit_hook",
]
