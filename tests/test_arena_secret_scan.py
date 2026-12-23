import base64

from benchmarks.arena.apps import parity_app


def _record(body: bytes) -> dict:
    return {"body_b64": base64.b64encode(body).decode()}


def test_secret_scan_flags_an_unredacted_upload():
    from benchmarks.arena.run import _wire_has_secret

    assert _wire_has_secret([_record(b'{"url":"/?token=' + parity_app.SECRET.encode() + b'"}')])
    assert not _wire_has_secret([_record(b'{"url":"/?token=<redacted>"}')])
    assert not _wire_has_secret([])


def test_parity_probe_sends_the_secret_in_query_and_header():
    assert parity_app.SECRET.encode() in parity_app.QUERY
    assert (b"x-api-key", parity_app.SECRET.encode()) in parity_app.HEADERS
    assert parity_app.CLIENT_HEADERS["X-Api-Key"] == parity_app.SECRET


def test_leak_control_reproduces_the_pre_fix_behaviour():
    from benchmarks.arena.leak_control import disabled_query_redaction
    from strelton.integrations import web

    clean = web._scrub_query({"token": "abc"})
    assert clean == "token=<redacted>"
    with disabled_query_redaction():
        assert web._scrub_query({"token": "abc"}) == "{'token': 'abc'}"
    assert web._scrub_query({"token": "abc"}) == "token=<redacted>"
