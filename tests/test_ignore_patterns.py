from __future__ import annotations

import pytest

import strelton
from strelton.core.filters import ErrorFilter

DSN = "http://" + "bra_test_" + "f" * 24 + "@127.0.0.1:9/1"


@pytest.fixture(autouse=True)
def _clean() -> None:
    strelton.close(0.2)
    yield
    strelton.close(0.2)


def _delivered(patterns: tuple[str, ...]) -> list[str]:
    seen: list[dict[str, object]] = []
    assert strelton.init(
        dsn=DSN,
        dry_run=True,
        handler=seen.append,
        ignore_errors=patterns,
        integrations=[],
        default_integrations=False,
    )

    payment_declined = type("PaymentDeclined", (Exception,), {"__module__": __name__})
    strelton.capture_exception(ValueError("bad value"))
    strelton.capture_exception(payment_declined("card says no"))
    return [str(event["type"]).split(".")[-1] for event in seen]


def test_a_bare_glob_matches_the_type_name_case_insensitively() -> None:
    assert _delivered(("payment*",)) == ["ValueError"]
    assert _delivered(("Payment*",)) == ["ValueError"]
    assert _delivered(("payment.*",)) == ["ValueError", "PaymentDeclined"]


def test_an_exact_type_name_drops_only_that_type() -> None:
    assert _delivered(("ValueError",)) == ["PaymentDeclined"]
    assert _delivered(("type:ValueError",)) == ["PaymentDeclined"]


def test_a_glob_matches_a_module_qualified_type() -> None:
    filter_ = ErrorFilter(("payments.*",))
    assert filter_.classify({"type": "payments.Declined", "message": ""}).drop is True
    assert filter_.classify({"type": "builtins.ValueError", "message": ""}).drop is False


def test_module_patterns_need_a_traceback() -> None:
    event = {
        "type": "builtins.ValueError",
        "message": "bad",
        "frames": [{"module": "app.payments.charge", "in_app": True}],
    }
    assert ErrorFilter(("module:app.payments",)).classify(event).drop is True
    assert ErrorFilter(("module:app.orders",)).classify(event).drop is False
    assert ErrorFilter(("module:app",)).classify(event).drop is True
    assert ErrorFilter(("module:app.pay*",)).classify(event).drop is True
    no_frames = {"type": "builtins.ValueError", "message": "bad"}
    assert ErrorFilter(("module:app.payments",)).classify(no_frames).drop is False


def test_message_patterns_match_case_insensitively() -> None:
    event = {"type": "builtins.ValueError", "message": "Card declined"}
    assert ErrorFilter(("message:card*",)).classify(event).drop is True
    assert ErrorFilter(("message:card*",)).classify({"type": "x", "message": "ok"}).drop is False


def test_an_exception_instance_carries_no_frames_so_module_patterns_do_not_apply() -> None:
    assert _delivered(("module:__main__",)) == ["ValueError", "PaymentDeclined"]
