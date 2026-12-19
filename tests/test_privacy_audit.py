from __future__ import annotations

from tools.privacy_audit import audit


def test_privacy_audit_covers_every_event_surface() -> None:
    report = audit()
    assert report["passed"], report
    assert report["leaked"] == []
    assert report["fields_scanned"] >= 50
    assert report["filtered_markers"] >= 10
    assert all(report["checks"].values())
