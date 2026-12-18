from __future__ import annotations

from strelton.core.breadcrumbs import (
    clear_breadcrumbs,
    get_breadcrumbs,
    record_console,
    record_queue,
)
from strelton.observability.print_capture import capture_print


def test_console_and_queue_breadcrumbs_are_recorded() -> None:
    clear_breadcrumbs()
    record_console("stdout", "hello from print")
    record_queue("publish", "orders", system="nats")
    crumbs = get_breadcrumbs()
    assert [crumb["category"] for crumb in crumbs] == ["console", "queue"]
    assert crumbs[0]["message"] == "hello from print"
    assert crumbs[1]["data"]["system"] == "nats"


def test_print_capture_emits_console_breadcrumbs() -> None:
    clear_breadcrumbs()
    with capture_print(enabled=True, echo=False):
        print("captured line")
    assert any(
        crumb["category"] == "console" and "captured line" in crumb["message"]
        for crumb in get_breadcrumbs()
    )
