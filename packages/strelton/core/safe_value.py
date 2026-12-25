import datetime
import decimal
import enum
import time
import uuid
from collections.abc import Callable
from typing import Any, Optional

_KEY_STRING_LIMIT = 256
_REPRESENTER_BUDGET_SECONDS = 0.05
_CONTAINER_TYPES: tuple[Any, ...] = (list, tuple, dict, set, frozenset, str, bytes, bytearray)


class SafeValuePolicy:
    max_depth: int
    max_items: int
    max_total: int
    max_string: int
    denylist: frozenset[str]

    def __init__(
        self,
        max_depth: int = 6,
        max_items: int = 100,
        max_total: int = 1000,
        max_string: int = 1024,
        denylist: Optional[frozenset[str]] = None,
    ) -> None:
        self.max_depth = max(0, max_depth)
        self.max_items = max(1, max_items)
        self.max_total = max(1, max_total)
        self.max_string = max(1, max_string)
        self.denylist = (
            frozenset(item.lower() for item in denylist)
            if denylist is not None
            else frozenset()
        )


DEFAULT_POLICY = SafeValuePolicy()

_REPRESENTERS: dict[type[Any], Callable[[Any], Any]] = {}


class _Budget:
    remaining: int
    seen: set[int]

    def __init__(self, max_total: int) -> None:
        self.remaining = max_total
        self.seen = set()


def register_representer(tp: type[Any], func: Callable[[Any], Any]) -> None:
    _REPRESENTERS[tp] = func
    _REPRESENTER_CACHE.clear()
    _KIND_CACHE.clear()


def sanitize(value: Any, policy: Optional[SafeValuePolicy] = None) -> Any:
    active = policy if policy is not None else DEFAULT_POLICY
    budget = _Budget(active.max_total)
    try:
        return _sanitize(value, active, budget, 0)
    except Exception:
        return {"__type__": "unavailable"}


def _sanitize(value: Any, policy: SafeValuePolicy, budget: _Budget, depth: int) -> Any:
    budget.remaining -= 1
    if budget.remaining < 0:
        return {"__truncated__": "total"}
    if depth > policy.max_depth:
        return {"__truncated__": "depth"}
    tp = type(value)
    if value is None or tp is bool or tp is int:
        return value
    if tp is float:
        return _safe_float(value)
    if tp is complex:
        return {
            "__type__": "complex",
            "real": _safe_float(value.real),
            "imag": _safe_float(value.imag),
        }
    if tp is str:
        return _truncate(value, policy.max_string)
    if tp is bytes or tp is bytearray:
        return {"__type__": tp.__name__, "length": len(value)}
    if tp is dict:
        return _sanitize_dict(value, policy, budget, depth)
    if tp is list or tp is tuple:
        return _sanitize_sequence(value, tp, policy, budget, depth)
    if tp is set or tp is frozenset:
        return _sanitize_set(value, tp, policy, budget, depth)
    kind, payload = _classify(tp)
    if kind == "datetime":
        return {"__type__": "datetime", "iso": datetime.datetime.isoformat(value)}
    if kind == "date":
        return {"__type__": "date", "iso": datetime.date.isoformat(value)}
    if kind == "time":
        return {"__type__": "time", "iso": datetime.time.isoformat(value)}
    if kind == "timedelta":
        seconds = datetime.timedelta.total_seconds(value)
        return {"__type__": "timedelta", "seconds": seconds}
    if kind == "decimal":
        return {"__type__": "decimal", "value": decimal.Decimal.__str__(value)}
    if kind == "uuid":
        return {"__type__": "uuid", "value": uuid.UUID.__str__(value)}
    if kind == "enum":
        return {"__type__": _type_name(tp), "name": _enum_name(value)}
    if kind == "exception":
        return _sanitize_exception(value, policy, budget, depth)
    if kind == "representer":
        return _run_representer(payload, value, policy, budget, depth)
    if kind == "dict":
        return _sanitize_dict(value, policy, budget, depth)
    if kind == "sequence":
        return _sanitize_sequence(value, tp, policy, budget, depth)
    if kind == "set":
        return _sanitize_set(value, tp, policy, budget, depth)
    return _describe(value, tp)


_KIND_CACHE: dict[type, tuple[str, Any]] = {}


def _classify(tp: type) -> tuple[str, Any]:
    cached = _KIND_CACHE.get(tp)
    if cached is not None:
        return cached
    kind: tuple[str, Any] = ("describe", None)
    if _is_subclass(tp, datetime.datetime):
        kind = ("datetime", None)
    elif _is_subclass(tp, datetime.date):
        kind = ("date", None)
    elif _is_subclass(tp, datetime.time):
        kind = ("time", None)
    elif _is_subclass(tp, datetime.timedelta):
        kind = ("timedelta", None)
    elif _is_subclass(tp, decimal.Decimal):
        kind = ("decimal", None)
    elif _is_subclass(tp, uuid.UUID):
        kind = ("uuid", None)
    elif _is_subclass(tp, enum.Enum):
        kind = ("enum", None)
    elif _is_subclass(tp, BaseException):
        kind = ("exception", None)
    else:
        representer = _lookup_representer(tp)
        if representer is not None:
            kind = ("representer", representer)
        elif _is_subclass(tp, dict):
            kind = ("dict", None)
        elif _is_subclass(tp, (list, tuple)):
            kind = ("sequence", None)
        elif _is_subclass(tp, (set, frozenset)):
            kind = ("set", None)
    if len(_KIND_CACHE) < 4096:
        _KIND_CACHE[tp] = kind
    return kind


def _safe_float(value: float) -> Any:
    if value != value or value == float("inf") or value == float("-inf"):
        return {"__type__": "float", "value": str(value)}
    return value


def _sanitize_dict(value: Any, policy: SafeValuePolicy, budget: _Budget, depth: int) -> Any:
    if id(value) in budget.seen:
        return {"__truncated__": "cycle"}
    budget.seen.add(id(value))
    result: dict[str, Any] = {}
    try:
        for index, (key, item) in enumerate(dict.items(value)):
            if index >= policy.max_items:
                result["__truncated__"] = "items"
                break
            safe_key = _sanitize_key(key)
            if safe_key.lower() in policy.denylist:
                result[safe_key] = "[Filtered]"
            else:
                result[safe_key] = _sanitize(item, policy, budget, depth + 1)
    finally:
        budget.seen.discard(id(value))
    return result


def _sanitize_sequence(
    value: Any,
    tp: type,
    policy: SafeValuePolicy,
    budget: _Budget,
    depth: int,
) -> list[Any]:
    if id(value) in budget.seen:
        return [{"__truncated__": "cycle"}]
    budget.seen.add(id(value))
    result: list[Any] = []
    try:
        iterator = list.__iter__(value) if _is_subclass(tp, list) else tuple.__iter__(value)
        for index, item in enumerate(iterator):
            if index >= policy.max_items:
                result.append({"__truncated__": "items"})
                break
            result.append(_sanitize(item, policy, budget, depth + 1))
    finally:
        budget.seen.discard(id(value))
    return result


def _sanitize_set(
    value: Any,
    tp: type,
    policy: SafeValuePolicy,
    budget: _Budget,
    depth: int,
) -> list[Any]:
    if id(value) in budget.seen:
        return [{"__truncated__": "cycle"}]
    budget.seen.add(id(value))
    result: list[Any] = []
    try:
        iterator = set.__iter__(value) if _is_subclass(tp, set) else frozenset.__iter__(value)
        for index, item in enumerate(iterator):
            if index >= policy.max_items:
                result.append({"__truncated__": "items"})
                break
            result.append(_sanitize(item, policy, budget, depth + 1))
    finally:
        budget.seen.discard(id(value))
    return result


def _sanitize_key(key: Any) -> str:
    tp = type(key)
    if tp is str:
        text = key
    elif key is None:
        text = "null"
    elif tp is bool:
        text = "true" if key else "false"
    elif tp is int or tp is float:
        text = str(key)
    else:
        text = f"<{_type_name(tp)}>"
    return _truncate(text, _KEY_STRING_LIMIT)


def _sanitize_exception(
    value: BaseException,
    policy: SafeValuePolicy,
    budget: _Budget,
    depth: int,
) -> dict[str, Any]:
    tp = type(value)
    message = ""
    try:
        raw_args = value.args
    except Exception:
        raw_args = ()
    safe_args = [_sanitize(argument, policy, budget, depth + 1) for argument in raw_args]
    if all(_is_plain(argument) for argument in safe_args):
        message = " ".join(str(argument) for argument in safe_args)
    return {
        "__type__": _type_name(tp),
        "message": _truncate(message, policy.max_string),
    }


def _is_plain(value: Any) -> bool:
    tp = type(value)
    return value is None or tp is bool or tp is int or tp is float or tp is str


def _describe(value: Any, tp: type) -> dict[str, Any]:
    result: dict[str, Any] = {"__type__": _type_name(tp)}
    length = _safe_len(value, tp)
    if length is not None:
        result["length"] = length
    return result


_LEN_BASE_CACHE: dict[type, Any] = {}


def _safe_len(value: Any, tp: type) -> Optional[int]:
    try:
        base = _LEN_BASE_CACHE[tp]
    except KeyError:
        base = None
        for candidate in _CONTAINER_TYPES:
            if _is_subclass(tp, candidate):
                base = candidate
                break
        if len(_LEN_BASE_CACHE) < 4096:
            _LEN_BASE_CACHE[tp] = base
    if base is None:
        return None
    try:
        return int(base.__len__(value))
    except Exception:
        return None


def _run_representer(
    func: Callable[[Any], Any],
    value: Any,
    policy: SafeValuePolicy,
    budget: _Budget,
    depth: int,
) -> Any:
    start = time.perf_counter()
    try:
        produced = func(value)
    except Exception:
        return {"__type__": _type_name(type(value)), "__representer__": "error"}
    elapsed = time.perf_counter() - start
    if elapsed > _REPRESENTER_BUDGET_SECONDS:
        return {"__type__": _type_name(type(value)), "__representer__": "budget"}
    return _sanitize(produced, policy, budget, depth + 1)


_REPRESENTER_CACHE: dict[type, Optional[Callable[[Any], Any]]] = {}


def _lookup_representer(tp: type) -> Optional[Callable[[Any], Any]]:
    try:
        return _REPRESENTER_CACHE[tp]
    except KeyError:
        pass
    found: Optional[Callable[[Any], Any]] = None
    try:
        mro = type.__getattribute__(tp, "__mro__")
    except Exception:
        mro = ()
    for base in mro:
        representer = _REPRESENTERS.get(base)
        if representer is not None:
            found = representer
            break
    if len(_REPRESENTER_CACHE) < 4096:
        _REPRESENTER_CACHE[tp] = found
    return found


def _enum_name(value: Any) -> str:
    try:
        name = value.name
    except Exception:
        return ""
    if type(name) is str:
        return str(name)
    return ""


_TYPE_NAMES: dict[Any, str] = {}


def _type_name(tp: Any) -> str:
    cached = _TYPE_NAMES.get(tp)
    if cached is not None:
        return cached
    try:
        module = type.__getattribute__(tp, "__module__")
    except Exception:
        module = ""
    try:
        qualname = type.__getattribute__(tp, "__qualname__")
    except Exception:
        qualname = "object"
    if not isinstance(module, str):
        module = ""
    if not isinstance(qualname, str):
        qualname = "object"
    name = f"{module}.{qualname}" if module and module != "builtins" else qualname
    if len(_TYPE_NAMES) >= 2048:
        _TYPE_NAMES.clear()
    _TYPE_NAMES[tp] = name
    return name


def _truncate(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + "...[truncated]"


def _is_subclass(tp: type, base: Any) -> bool:
    try:
        return issubclass(tp, base)
    except Exception:
        return False


def safe_text(value: Any, default: str = "", limit: Optional[int] = None) -> str:
    if value is None:
        return default
    try:
        if type(value) is str:
            text = value
        elif isinstance(value, str):
            text = str.__str__(value)
        elif isinstance(value, (bytes, bytearray)):
            text = bytes(value).decode("utf-8", "replace")
        else:
            text = str(value)
    except Exception:
        return default
    if limit is not None and len(text) > limit:
        return text[:limit]
    return text


def safe_bool(value: Any, default: bool = False) -> bool:
    try:
        return bool(value)
    except Exception:
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except Exception:
        return default


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except Exception:
        return default


def safe_mapping(value: Any) -> dict[Any, Any]:
    try:
        if isinstance(value, dict):
            return dict(dict.items(value))
        return dict(value)
    except Exception:
        return {}


def safe_items(value: Any) -> list[tuple[Any, Any]]:
    try:
        if isinstance(value, dict):
            return list(dict.items(value))
        return list(value.items())
    except Exception:
        return []


def safe_iter(value: Any) -> list[Any]:
    try:
        return list(value)
    except Exception:
        return []


__all__ = [
    "DEFAULT_POLICY",
    "SafeValuePolicy",
    "register_representer",
    "safe_bool",
    "safe_float",
    "safe_int",
    "safe_items",
    "safe_iter",
    "safe_mapping",
    "safe_text",
    "sanitize",
]
