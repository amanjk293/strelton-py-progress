# Comparison Baseline — Reference SDK (P-008)

Run 2026-12-13 on CPython 3.13.15. Strelton 1.4.1 carries forward the
1.4.0 figures because the runtime code is unchanged; reference figures are
from 2026-12-13.

## Build from clone

```
$ git clone --depth 1 <reference-sdk-repo> /tmp/reference-sdk
$ cd /tmp/reference-sdk && git rev-parse --short HEAD
5f9ef55
$ python3 -m pip wheel . --no-deps -w /tmp/reference-wheel
Successfully built reference-sdk
$ sha256sum /tmp/reference-wheel/reference_sdk-3.1.0-py3-none-any.whl
5ab5891694afa649a565f04d3568d381d7a44d39344c83646354594113e955e2
```

Wheel: `reference_sdk-3.1.0-py3-none-any.whl`, 475 KiB. Installed with `pip install`.

Strelton 1.4.1 carries forward the 1.4.0 runtime figures because the runtime
code is unchanged. The 1.4.0 measurement was from commit `58570a32` using the
wheel `strelton-1.4.0-py3-none-any.whl` (298 KiB, SHA-256
`c95baa4dd1f68a535df4afe78f0c512cf86c84122c8f1bbd360b2074f7fe4356`). The
1.4.1 wheel is `strelton-1.4.1-py3-none-any.whl` (298 KiB, SHA-256
`0533f8d616f7ca500293da685157be06e91b47e09ef6390f420febebda0a8f3d`).

## Measurement harness

Both packages were imported in a fresh interpreter. The harness records wall
time around the import, `ru_maxrss` before and after the import, init time and
1,000 `capture_message` calls.

```
$ PYTHONPATH=packages python3 /tmp/bench.py reference
{"capture_1000_ms": 276.531, "import_ms": 177.855, "init_ms": 3.861,
 "name": "reference", "rss_after_kb": 79564, "rss_before_kb": 36948,
 "rss_delta_kb": 42616, "version": "3.1.0"}

$ PYTHONPATH=packages python3 /tmp/bench.py strelton
{"capture_1000_ms": 32.423, "import_ms": 6.556, "init_ms": 172.183,
 "name": "strelton", "rss_after_kb": 11008, "rss_before_kb": 9728,
 "rss_delta_kb": 1280, "version": "1.4.1"}
```

## Interpretation

- Import: Reference SDK 177.9 ms and +41.6 MiB RSS; Strelton 6.6 ms and
  +1.3 MiB RSS in this harness.
- Init: Reference SDK 3.9 ms without a DSN and without default integrations;
  Strelton 172.2 ms in dry-run mode with a handler. The two init
  configurations are not equivalent.
- Capture: Reference SDK 276.5 ms for 1,000 messages without a DSN; Strelton
  32.4 ms for 1,000 dry-run messages with a handler. Dry-run short-circuits
  delivery, so this number is a lower bound, not a transport comparison.
- The harness is a single process per SDK. Strelton figures are the median of
  3 runs; the comparison is directional, not a statistical benchmark.

## Reproduce

1. Build and install the reference wheel as above.
2. Run the harness with the `reference` and `strelton` arguments.
3. Keep the same interpreter and machine for comparisons.
