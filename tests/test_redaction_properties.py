from __future__ import annotations

import base64
import random
import string

import pytest
from test_redaction_provider_tokens import (
    JSON_SECRET_PAYLOADS,
    PRESIGNED_URLS,
    PROVIDER_TOKENS,
)

from strelton.redaction import redact

PLAIN_SAMPLES = [
    "",
    "plain text 200 ok",
    "user=alice password=hunter2",
    "<html>ok</html>",
    "postgres://appuser:hunter2@db:5432/app",
    "Authorization: Bearer abcdef1234567890",
    "card 4111 1111 1111 1111",
    "ssh deploy@10.0.0.5 port 22",
    "blob " + base64.b64encode(b"user:ghp_" + b"a" * 36).decode(),
]

ALL_SAMPLES = [
    *PROVIDER_TOKENS.values(),
    *PRESIGNED_URLS.values(),
    *JSON_SECRET_PAYLOADS,
    *PLAIN_SAMPLES,
]


@pytest.mark.parametrize("sample", ALL_SAMPLES)
def test_redaction_is_idempotent_for_text(sample: str) -> None:
    once = redact({"body": sample})["body"]
    twice = redact({"body": once})["body"]
    assert once == twice


def test_redaction_is_idempotent_for_structures() -> None:
    payload = {
        "body": {
            "note": next(iter(PROVIDER_TOKENS.values())),
            "items": [{"k": sample} for sample in PLAIN_SAMPLES if sample],
            "password": "hunter2",
        }
    }
    once = redact(payload)
    twice = redact(once)
    assert once == twice


def test_truncation_drops_complete_secrets() -> None:
    token = "ghp_" + "a" * 36
    body = redact({"body": "x" * 5000 + token + " tail"})["body"]
    assert token not in body
    assert "[truncated]" in body
    assert len(body) <= 4096 + 32


def test_repeated_token_bomb_is_masked() -> None:
    token = "sk_live_" + "a" * 30
    body = redact({"body": (token + " ") * 200})["body"]
    assert token not in body
    assert body.count("[Filtered]") >= 100


HOSTILE_ALPHABET = string.printable + "\u00ff\u4e2d\U0001f511"


def test_hostile_text_does_not_crash_and_is_idempotent() -> None:
    rng = random.Random(20261223)
    for _ in range(200):
        kind = rng.randrange(3)
        if kind == 0:
            text = "".join(rng.choice(HOSTILE_ALPHABET) for _ in range(rng.randrange(200)))
        elif kind == 1:
            raw = bytes(rng.randrange(256) for _ in range(rng.randrange(40, 160)))
            text = base64.b64encode(raw).decode()
        else:
            text = "".join(rng.choice("abcdef-_+/=") for _ in range(rng.randrange(30, 300)))
        once = redact({"body": text})["body"]
        assert isinstance(once, str)
        assert redact({"body": once})["body"] == once


def test_exotic_containers_are_masked() -> None:
    token = "ghp_" + "a" * 36
    for value in (
        {token},
        frozenset({token}),
        (token, "plain"),
        [{"nested": token}],
        {(token,): 1},
        {b"k": token},
    ):
        assert token not in str(redact({"body": value}))


def test_shared_redactor_is_thread_safe() -> None:
    import threading

    from strelton.core.redaction import Redactor

    token = "ghp_" + "a" * 36
    shared = Redactor()
    leaks: list[tuple[int, int]] = []

    def worker(worker_id: int) -> None:
        for index in range(100):
            out = shared.redact({"body": f"w{worker_id} i{index}", "extra": {token: index}})
            if token in str(out):
                leaks.append((worker_id, index))

    threads = [threading.Thread(target=worker, args=(number,)) for number in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not leaks


def test_expired_budget_never_emits_raw_secrets() -> None:
    from strelton.core.redaction import RedactionPolicy, Redactor

    token = "ghp_" + "a" * 36
    for budget in (0.0, 1e-9):
        redactor = Redactor(RedactionPolicy(budget_seconds=budget))
        out = redactor.redact({"body": ["x" * 500, {"password": "hunter2"}, token]})
        text = str(out)
        assert "hunter2" not in text
        assert token not in text


def test_scan_boundary_does_not_emit_token_prefix() -> None:
    from strelton.core.redaction import RedactionPolicy, Redactor

    token = "ghp_" + "a" * 36
    policy = RedactionPolicy(max_scan=48, max_string=4096)
    for offset in (30, 36, 40):
        out = Redactor(policy).redact({"body": "x" * offset + token + "TAIL"})["body"]
        assert token[:12] not in out


def test_long_benign_string_is_not_over_masked() -> None:
    out = redact({"body": "w" * 40000})["body"]
    assert out.startswith("w" * 100)


def test_buffer_inputs_never_expose_secret_contents() -> None:
    token = b"ghp_" + b"a" * 36
    for value in (token, bytearray(token), memoryview(token)):
        out = redact({"body": value})
        assert "ghp_" not in str(out)
        assert out["body"]["length"] == len(token)


def test_finalize_redacts_before_hooks_and_transport() -> None:
    from types import SimpleNamespace

    import strelton._facade as facade
    from strelton.core.redaction import Redactor

    seen: list[dict[str, object]] = []

    def hook(event, hint=None):
        seen.append(event)
        return None

    state = SimpleNamespace(
        redactor=Redactor(),
        event_scrubber=None,
        event_processors=(),
        hook_timeout=1.0,
        before_send=hook,
        before_send_transaction=None,
        transport=SimpleNamespace(send=lambda event, priority=None: True),
        options=SimpleNamespace(attach_stacktrace=False),
        config=SimpleNamespace(dist=None, environment=None, release=None, server_name=None),
        dist=None,
    )
    token = "ghp_" + "a" * 36
    event = {
        "event_id": "abc",
        "tags": {token: "v", "env": f"token={token}"},
        "contexts": {"chain": {"cause": token}},
        "exception": {"values": [{"type": "RuntimeError", "value": f"inner {token}"}]},
    }
    out = facade._finalize_event(state, event)
    assert token not in str(out)
    assert len(seen) == 1
    assert token not in str(seen)


def test_transport_finalizes_events_before_persisting() -> None:
    import threading

    from strelton.observability import transport as transport_module

    finalizer = transport_module.Transport.__new__(transport_module.Transport)
    calls: list[dict[str, object]] = []
    finalizer._finalize = lambda event: (calls.append(event), {**event, "redacted": True})[1]
    finalizer._finalize_lock = threading.Lock()

    first = finalizer._finalize_one({"token": "raw"})
    assert first is not None and first["redacted"] is True
    assert len(calls) == 1
    second = finalizer._finalize_one(first)
    assert second == first
    assert len(calls) == 1


def test_breadcrumb_hook_sees_redacted_records() -> None:
    from strelton.core import breadcrumbs

    token = "ghp_" + "a" * 36
    seen: list[dict[str, object]] = []

    def hook(record, hint):
        seen.append(record)
        return record

    breadcrumbs.set_before_breadcrumb(hook)
    try:
        assert breadcrumbs.add_breadcrumb("nav", f"open {token}", data={"url": token})
        assert len(seen) == 1
        assert token not in str(seen)
        assert token not in str(breadcrumbs.get_breadcrumbs())
    finally:
        breadcrumbs.clear_breadcrumbs()
        breadcrumbs.set_before_breadcrumb(None)


def test_hook_injected_breadcrumb_secret_is_masked_at_event_finalize() -> None:
    from strelton.core import breadcrumbs

    token = "ghp_" + "a" * 36

    def hook(record, hint):
        return {**record, "message": f"injected {token}"}

    breadcrumbs.set_before_breadcrumb(hook)
    try:
        assert breadcrumbs.add_breadcrumb("nav", "harmless")
        crumbs = breadcrumbs.get_breadcrumbs()
        assert token in str(crumbs)
        event = redact({"event_id": "abc", "breadcrumbs": {"values": list(crumbs)}})
        assert token not in str(event)
    finally:
        breadcrumbs.clear_breadcrumbs()
        breadcrumbs.set_before_breadcrumb(None)


def test_identifier_paths_are_not_masked() -> None:
    from strelton.core.redaction import Redactor

    redactor = Redactor()
    for value in (
        "unhandled/ConnectionError",
        "myproject/ConnectionError",
        "thread/thread_worker/ZeroDivisionError",
        "app.services/BillingService",
        "api/v1/organizations/48213/orders",
        "transaction/GET_orders/checkout",
    ):
        assert redactor.redact(value) == value


def test_high_entropy_tokens_still_masked_after_plain_text_guard() -> None:
    from strelton.core.redaction import Redactor

    redactor = Redactor()
    for value in (
        "XkQmZvRtWnLsBdFgHjKmNpQrStUvWxYz0123",
        "aBcDeFgHiJkLmNoPqRsTuVwXyZ/ABCDEFGHIJKLMNOP",
        "Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk0Lm/nBv7Cx6Za",
    ):
        assert redactor.redact(value) == "[Filtered]"


def test_truncated_private_key_blocks_are_masked() -> None:
    from strelton.core.redaction import Redactor

    redactor = Redactor()
    fence = "-" * 5
    kind = "PRIVATE" + " KEY"
    header = f"{fence}BEGIN {kind}{fence}"
    for value in (
        header.replace("BEGIN ", "BEGIN RSA ") + "MIIEowIBAAKCAQEA",
        header,
        f"signing failed: {fence}BEGIN OPENSSH {kind}{fence}b3BlbnNzaC1rZXktdjE",
    ):
        assert "[Filtered]" in redactor.redact(value)
    plain = "dash-separated words stay readable"
    assert redactor.redact(plain) == plain
