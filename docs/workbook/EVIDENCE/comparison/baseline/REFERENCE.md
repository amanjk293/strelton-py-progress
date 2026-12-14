# Comparison Baseline — Reference SDK (P-008)

Run 2026-12-14 on CPython 3.13.15. Strelton figures are the median of 3 runs; reference figures are from 2026-12-13.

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

## Measurement harness

Both packages were imported in a fresh interpreter. The harness records wall time around the import, `ru_maxrss` before and after the import, init time and 1,000 `capture_message` calls.

```
$ PYTHONPATH=packages python3 /tmp/bench.py reference
{"capture_1000_ms": 276.531, "import_ms": 177.855, "init_ms": 3.861,
 "name": "reference", "rss_after_kb": 79564, "rss_before_kb": 36948,
 "rss_delta_kb": 42616, "version": "3.1.0"}

$ PYTHONPATH=packages python3 /tmp/bench.py strelton
{"capture_1000_ms": 33.637, "import_ms": 6.841, "init_ms": 146.295,
 "name": "strelton", "rss_after_kb": 29796, "rss_before_kb": 11648,
 "rss_delta_kb": 18148, "version": "1.3.6"}
```

## Interpretation

- Import: Reference SDK 177.9 ms and +41.6 MiB RSS; Strelton 6.8 ms and +17.7 MiB RSS in this harness.
- Init: Reference SDK 3.9 ms without a DSN and without default integrations; Strelton 146.3 ms in dry-run mode with a handler. The two init configurations are not equivalent.
- Capture: Reference SDK 276.5 ms for 1,000 messages without a DSN; Strelton 33.6 ms for 1,000 dry-run messages with a handler. Dry-run short-circuits delivery, so this number is a lower bound, not a transport comparison.
- The harness is a single process per SDK. Strelton figures are the median of 3 runs; the comparison is directional, not a statistical benchmark.

## Reproduce

1. Build and install the wheel as above.
2. Run the harness with the `reference` and `strelton` arguments.
3. Keep the same interpreter and machine for comparisons.
