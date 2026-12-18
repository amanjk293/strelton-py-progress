from __future__ import annotations

from strelton.core.connection import parse_connection

DSN = "https://bra_test_" + "f" * 24 + "@localhost/42"


def test_envelope_url_uses_project_envelope_path() -> None:
    connection = parse_connection(DSN)
    assert connection.envelope_url == "https://localhost/api/42/envelope/"


def test_explicit_endpoint_overrides_derived_envelope_url() -> None:
    connection = parse_connection(DSN)
    connection.endpoint = "https://collector.example/ingest"
    assert connection.envelope_url == "https://collector.example/ingest"
