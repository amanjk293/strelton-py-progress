from __future__ import annotations

import pytest

from strelton.ops.error_codes import explain_code


def test_known_code_has_fix_and_docs():
    entry = explain_code("str-1001")
    assert entry["code"] == "STR-1001"
    assert "DSN" in entry["fix"]
    assert entry["docs"].endswith("str-1001")


def test_unknown_code_is_rejected():
    with pytest.raises(KeyError):
        explain_code("STR-9999")
