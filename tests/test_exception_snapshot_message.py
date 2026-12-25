from typing import Any

from strelton.core.safe_value import DEFAULT_POLICY, sanitize
from strelton.core.stack import _safe_type_and_message, _type_name, normalize_message


def _reference(exc: BaseException) -> tuple[str, str]:
    snapshot = sanitize(exc, DEFAULT_POLICY)
    message = snapshot.get("message", "") if isinstance(snapshot, dict) else ""
    return (
        _type_name(type(exc)),
        normalize_message(message, DEFAULT_POLICY.max_string),
    )


def test_the_message_matches_the_object_walk_for_common_exceptions() -> None:
    cases: list[BaseException] = [
        ValueError("plain"),
        ValueError(""),
        ValueError("with 'quotes' and \n newlines"),
        ValueError("x" * 5000),
        KeyError("missing"),
        OSError(2, "No such file"),
        ValueError("a", "b"),
        ValueError(42),
        ValueError(None),
        RuntimeError(),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"),
        Exception("emoji 🎉 ok"),
    ]
    for exc in cases:
        assert _safe_type_and_message(exc, DEFAULT_POLICY) == _reference(exc)


def test_an_exception_with_a_hostile_args_property_still_reports() -> None:
    class HostileError(Exception):
        @property
        def args(self) -> Any:
            raise RuntimeError("unreadable")

    assert _safe_type_and_message(HostileError(), DEFAULT_POLICY) == _reference(HostileError())
