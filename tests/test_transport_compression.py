import gzip

from strelton.observability.transport import (
    _GZIP_LARGE_BYTES,
    _gzip_level,
)


def test_level_matches_the_sentry_default_for_normal_flushes():
    assert _gzip_level(0) == 9
    assert _gzip_level(_GZIP_LARGE_BYTES) == 9


def test_multi_megabyte_flushes_drop_to_a_cheaper_level():
    assert _gzip_level(_GZIP_LARGE_BYTES + 1) == 6


def test_level_nine_is_worth_its_cpu_on_a_real_envelope():
    body = (
        b'{"event_id":"abc","exception":{"values":[{"type":"ValueError",'
        b'"stacktrace":{"frames":[{"filename":"app.py","lineno":42,'
        b'"context_line":"raise ValueError(\\"boom\\")"}]}}]}}\n'
    ) * 200
    small = len(gzip.compress(body, compresslevel=1))
    full = len(gzip.compress(body, compresslevel=9))
    assert full < small * 0.75, (small, full)
    assert gzip.decompress(gzip.compress(body, compresslevel=9)) == body
