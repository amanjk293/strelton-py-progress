from __future__ import annotations

import contextlib
import os
import random
import string
from collections.abc import Mapping, Sequence
from typing import Any

import strelton
from strelton.core.connection import parse_connection
from strelton.core.safe_value import sanitize
from strelton.ops.remote_config import RemoteConfig

_ALPHABET = string.printable + "\x00\xff"
_DSN = "https://bra_fuzz_test_" + "f" * 24 + "@localhost/1"


class RaisingStr(str):
    def __hash__(self) -> int:
        raise RuntimeError("unhashable")

    def __eq__(self, other: object) -> bool:
        raise RuntimeError("incomparable")

    def __str__(self) -> str:
        raise RuntimeError("unprintable")

    def __bool__(self) -> bool:
        raise RuntimeError("untruthy")


class RaisingMapping(Mapping[str, Any]):
    def __getitem__(self, key: str) -> Any:
        raise RuntimeError("unreadable")

    def __iter__(self):
        raise RuntimeError("uniterable")

    def __len__(self) -> int:
        raise RuntimeError("unsized")

    def items(self):
        return [(RaisingStr("key"), 1)]


class Unusable:
    def __bool__(self) -> bool:
        raise RuntimeError("untruthy")

    def __str__(self) -> str:
        raise RuntimeError("unprintable")

    def __hash__(self) -> int:
        raise RuntimeError("unhashable")

    def __iter__(self):
        raise RuntimeError("uniterable")

    def __len__(self) -> int:
        raise RuntimeError("unsized")


class Unreadable:
    def __getattr__(self, name: str) -> Any:
        raise RuntimeError(f"unreadable:{name}")

    def __bool__(self) -> bool:
        raise RuntimeError("untruthy")

    def __str__(self) -> str:
        raise RuntimeError("unprintable")

    def __hash__(self) -> int:
        raise RuntimeError("unhashable")

    def __eq__(self, other: object) -> bool:
        raise RuntimeError("incomparable")

    def __iter__(self):
        raise RuntimeError("uniterable")

    def __len__(self) -> int:
        raise RuntimeError("unsized")

    def __getitem__(self, key: Any) -> Any:
        raise RuntimeError("unreadable")


class UnusableSequence(Sequence):
    def __getitem__(self, index: int) -> Any:
        raise RuntimeError("unindexable")

    def __len__(self) -> int:
        raise RuntimeError("unsized")

    def __iter__(self):
        raise RuntimeError("uniterable")


class UnusableCallable:
    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("uncallable")


class UnusableError(Exception):
    @property
    def args(self):
        raise RuntimeError("unreadable")

    def __str__(self) -> str:
        raise RuntimeError("unprintable")

    def __repr__(self) -> str:
        raise RuntimeError("unprintable")


def test_random_dsn_strings_never_crash_unexpectedly():
    rng = random.Random(int(os.environ.get("STRELTON_FUZZ_SEED", "20261213")))
    for _ in range(2000):
        candidate = "".join(rng.choice(_ALPHABET) for _ in range(rng.randrange(0, 80)))
        with contextlib.suppress(ValueError, TypeError):
            parse_connection(candidate)


def test_random_nested_values_are_sanitised():
    rng = random.Random(7)

    def value(depth: int):
        if depth <= 0:
            return rng.choice(
                [None, True, False, rng.randrange(-10**6, 10**6), "x" * rng.randrange(50)]
            )
        kind = rng.randrange(4)
        if kind == 0:
            return [value(depth - 1) for _ in range(rng.randrange(5))]
        if kind == 1:
            return {f"k{index}": value(depth - 1) for index in range(rng.randrange(5))}
        if kind == 2:
            return ("tuple", value(depth - 1))
        return value(0)

    for _ in range(500):
        sanitized = sanitize(value(3))
        assert isinstance(sanitized, (dict, list, str, int, float, bool, type(None)))


def test_hostile_mapping_keys_are_contained():
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=_DSN,
        dry_run=True,
        handler=events.append,
        environment="test",
        release="tests",
    )
    try:
        mapping = RaisingMapping()
        assert strelton.capture_event(
            {"event_type": "message", "tags": mapping, "message": "m"}
        )
        assert strelton.capture_log("m", attributes=mapping)
        from strelton import metrics
        from strelton.observability.logs import json_logger_adapter, structlog_processor

        assert metrics.count("n", 1, tags=mapping) is not None
        assert json_logger_adapter(mapping)
        assert structlog_processor(None, "info", mapping) is mapping
    finally:
        strelton.close(0.1)


def test_replay_rejects_non_mapping_payloads():
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=_DSN,
        dry_run=True,
        handler=events.append,
        environment="test",
        release="tests",
    )
    try:
        assert strelton.capture_replay(Unusable()) is None
        assert strelton.capture_replay_event(Unusable()) is False
    finally:
        strelton.close(0.1)


def test_init_with_unusable_dsn_returns_false():
    assert strelton.init(dsn=Unusable()) is False


def _use_context(manager: Any) -> None:
    with manager:
        pass


def test_public_boundaries_contain_hostile_values():
    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=_DSN,
        dry_run=True,
        handler=events.append,
        environment="test",
        release="tests",
    )
    hostile = Unreadable()
    string = RaisingStr("hostile")
    sequence = UnusableSequence()
    exception = UnusableError()

    def scope_methods() -> None:
        scope = strelton.Scope({})
        scope.set_tag(hostile, hostile)
        scope.set_tags(hostile)
        scope.set_context(hostile, hostile)
        scope.set_extra(hostile, hostile)
        scope.set_user(hostile)
        scope.set_level(hostile)
        scope.set_attribute(hostile, hostile)
        scope.set_attributes(hostile)
        scope.remove_attribute(hostile)
        scope.set_transaction_name(hostile, hostile)
        scope.add_attachment(hostile)
        scope.set_fingerprint(hostile)
        scope.apply_to_event({})

    def span_methods() -> None:
        span = strelton.Span(string, string, string, string, string, False)
        span.set_attribute(hostile, hostile)
        span.set_attributes(hostile)
        span.set_status(hostile, hostile)
        span.add_link(hostile, hostile, hostile)
        span.finish(hostile)
        span.to_dict()

    calls = {
        "configure_scope": lambda: strelton.configure_scope(
            lambda scope: scope.set_tag(hostile, hostile)
        ),
        "consent_scope": lambda: _use_context(strelton.consent_scope(hostile)),
        "new_scope": lambda: _use_context(strelton.new_scope(tags=hostile)),
        "capture_session": lambda: strelton.capture_session(
            hostile,
            hostile,
            duration=hostile,
            errors=hostile,
            attributes=hostile,
        ),
        "capture_check_in": lambda: strelton.capture_check_in(
            hostile,
            hostile,
            monitor_slug=hostile,
            monitor_config=hostile,
            duration=hostile,
            schedule=hostile,
            environment=hostile,
            data=hostile,
            error=exception,
        ),
        "capture_exception": lambda: strelton.capture_exception(exception),
        "capture_log_sampler": lambda: strelton.capture_log("m", sampler=hostile),
        "capture_log_values": lambda: strelton.capture_log(
            "m", attributes={"key": hostile}
        ),
        "metrics_counter": lambda: strelton.metrics.counter(
            hostile, hostile, unit=hostile, tags=hostile, guard=hostile
        ),
        "metrics_timer": lambda: strelton.metrics.timer(
            hostile, unit=hostile, tags=hostile, guard=hostile
        ).record(hostile),
        "start_span": lambda: strelton.start_span(
            hostile,
            hostile,
            attributes=hostile,
            links=sequence,
            sampled=hostile,
            start_timestamp=hostile,
            parent_span=hostile,
            trace_context=hostile,
        ),
        "start_transaction": lambda: strelton.start_transaction(
            hostile,
            hostile,
            attributes=hostile,
            links=sequence,
            sampled=hostile,
            start_timestamp=hostile,
            parent_span=hostile,
            trace_context=hostile,
        ),
        "continue_trace": lambda: strelton.continue_trace(
            {"traceparent": hostile, "tracestate": hostile, "baggage": hostile}
        ),
        "capture_replay": lambda: strelton.capture_replay(
            {"event": hostile}, replay_id=hostile, segment_id=hostile, scope=hostile
        ),
        "add_attachment": lambda: strelton.add_attachment(
            b"data", filename=hostile, path=hostile, content_type=hostile
        ),
        "redact_value": lambda: strelton.redact(hostile),
        "redact_policy": lambda: strelton.redact("value", hostile),
        "redactor_policy": lambda: strelton.Redactor(hostile).redact("value"),
        "apply_remote_config": lambda: strelton.apply_remote_config(hostile),
        "scope_methods": scope_methods,
        "span_methods": span_methods,
    }
    try:
        for name, call in calls.items():
            try:
                call()
            except Exception as exc:
                raise AssertionError(f"{name} leaked {type(exc).__name__}: {exc}") from exc
    finally:
        strelton.close(0.1)


def test_random_public_calls_contain_hostile_values():
    rng = random.Random(int(os.environ.get("STRELTON_FUZZ_SEED", "20261213")))

    def value(depth: int) -> Any:
        if depth <= 0:
            return rng.choice(
                [
                    None,
                    True,
                    False,
                    rng.randrange(-10**6, 10**6),
                    rng.random(),
                    "",
                    "x" * rng.randrange(30),
                    RaisingStr("hostile"),
                    Unreadable(),
                    UnusableCallable(),
                    UnusableError(),
                ]
            )
        kind = rng.randrange(4)
        if kind == 0:
            return [value(depth - 1) for _ in range(rng.randrange(4))]
        if kind == 1:
            return {f"k{index}": value(depth - 1) for index in range(rng.randrange(4))}
        if kind == 2:
            return (value(depth - 1),)
        return value(0)

    events: list[dict[str, Any]] = []
    assert strelton.init(
        dsn=_DSN,
        dry_run=True,
        handler=events.append,
        environment="test",
        release="tests",
    )
    try:
        for _ in range(300):
            item = value(2)
            calls = {
                "set_tag": lambda item=item: strelton.set_tag(item, item),
                "set_context": lambda item=item: strelton.set_context(
                    item, {"key": item}
                ),
                "set_user": lambda item=item: strelton.set_user({"key": item}),
                "breadcrumb": lambda item=item: strelton.add_breadcrumb(
                    item,
                    item,
                    level=item,
                    data={"key": item},
                    timestamp=item,
                    type=item,
                ),
                "message": lambda item=item: strelton.capture_message(item, level=item),
                "log": lambda item=item: strelton.capture_log(
                    item,
                    item,
                    logger=item,
                    attributes={"key": item},
                    template=item,
                ),
                "event": lambda item=item: strelton.capture_event(
                    {
                        "event_type": item,
                        "message": item,
                        "tags": {"key": item},
                        "level": item,
                    }
                ),
                "feedback": lambda item=item: strelton.capture_feedback(
                    item, email=item, name=item, contact_email=item, event_id=item
                ),
                "session": lambda item=item: strelton.capture_session(
                    item, item, duration=item, errors=item, attributes={"key": item}
                ),
                "check_in": lambda item=item: strelton.capture_check_in(
                    item,
                    item,
                    monitor_slug=item,
                    monitor_config={"key": item},
                    duration=item,
                    schedule=item,
                    environment=item,
                    data={"key": item},
                ),
                "metric": lambda item=item: strelton.metrics.count(
                    item, item, tags={"key": item}, unit=item
                ),
                "span": lambda item=item: strelton.start_span(
                    item,
                    item,
                    attributes={"key": item},
                    links=[{"key": item}],
                    sampled=item,
                    start_timestamp=item,
                ).set_attribute(item, item),
                "redact": lambda item=item: strelton.redact(item),
            }
            for name, call in calls.items():
                try:
                    call()
                except Exception as exc:
                    raise AssertionError(
                        f"{name} leaked {type(exc).__name__}: {exc}"
                    ) from exc
    finally:
        strelton.close(0.1)


def test_hostile_strict_flag_does_not_raise():
    try:
        assert strelton.init(
            dsn=_DSN,
            dry_run=True,
            handler=lambda event: None,
            environment="test",
            release="tests",
            strict=Unreadable(),
        )
    finally:
        strelton.close(0.1)


def test_remote_config_with_hostile_fields_is_contained():
    remote = RemoteConfig(
        version=1,
        issued_at=0.0,
        expires_at=4_000_000_000.0,
        settings=Unusable(),
        sampling=Unusable(),
    )
    events: list[dict[str, Any]] = []
    try:
        assert strelton.init(
            dsn=_DSN,
            dry_run=True,
            handler=events.append,
            environment="test",
            release="tests",
            remote_config=remote,
        )
        assert strelton.apply_remote_config(remote) is False
        assert strelton.get_remote_config()["enabled"] is False
    finally:
        strelton.close(0.1)
