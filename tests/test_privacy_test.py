from __future__ import annotations

import hashlib
import hmac

from strelton.ops.privacy import run_privacy_test


def test_privacy_corpus_is_scrubbed_and_report_is_signed():
    report = run_privacy_test(key="test-key")
    assert report["ok"] is True
    assert report["findings"] == []
    assert report["events"] >= 2
    expected = hmac.new(
        b"test-key", report["sha256"].encode(), hashlib.sha256
    ).hexdigest()
    assert report["signature"] == expected
    assert len(report["sha256"]) == 64
