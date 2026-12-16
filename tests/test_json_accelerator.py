from __future__ import annotations

import json

from strelton import _json


def test_dumps_and_loads_round_trip():
    value = {"message": "café", "n": 3, "nested": [1, 2, None]}
    encoded = _json.dumps(value)
    assert json.loads(encoded) == value
    assert _json.loads(_json.dumps_bytes(value)) == value
