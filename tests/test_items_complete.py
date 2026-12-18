from __future__ import annotations

from tools.items_audit import audit_items, spec_ids


def test_all_improvement_items_are_done() -> None:
    result = audit_items()
    assert result["ok"] is True, result["problems"]
    assert result["count"] == 173
    assert result["done"] == 173


def test_spec_ids_match_expected_shape() -> None:
    ids = spec_ids()
    assert len(ids) == 173
    assert ids[0] == "A01"
    assert ids[-1] == "K10"
