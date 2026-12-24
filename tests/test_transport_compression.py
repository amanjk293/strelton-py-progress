import gzip
import time

from strelton.observability.transport import (
    _GZIP_LARGE_BYTES,
    _gzip_level,
)


def _envelope(repeat: int = 200) -> bytes:
    return (
        b'{"event_id":"abc","exception":{"values":[{"type":"ValueError",'
        b'"stacktrace":{"frames":[{"filename":"app.py","lineno":42,'
        b'"context_line":"raise ValueError(\\"boom\\")"}]}}]}}\n'
    ) * repeat


def test_every_flush_size_uses_the_same_level():
    assert _gzip_level(0) == 6
    assert _gzip_level(_GZIP_LARGE_BYTES) == 6
    assert _gzip_level(_GZIP_LARGE_BYTES * 4) == 6


def test_level_six_keeps_the_ratio_level_nine_buys():
    body = _envelope()
    six = gzip.compress(body, compresslevel=6)
    nine = gzip.compress(body, compresslevel=9)
    assert len(six) <= len(nine) * 1.01, (len(six), len(nine))
    assert gzip.decompress(six) == body


def test_level_six_is_faster_than_nine_on_a_batch():
    body = _envelope(2000)

    def best_of(level: int) -> float:
        samples = []
        for _ in range(5):
            started = time.perf_counter()
            gzip.compress(body, compresslevel=level)
            samples.append(time.perf_counter() - started)
        return min(samples)

    assert best_of(6) < best_of(9)
