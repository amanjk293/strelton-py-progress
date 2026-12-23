# Capture-overhead comparison: Strelton vs Sentry Python SDK

Date: 2026-12-23. Strelton 1.6.8 (development workspace). Sentry Python SDK
3.1.0. Measured on a single Linux container (Python 3.13), one machine, warm
interpreter.

## What this measures

This is a **capture-overhead** comparison, not an end-to-end ingestion
comparison. Both SDKs use a null transport, so the numbers cover the work from
`capture_message` / `capture_exception` up to the point a transport would send.
For the reference SDK the benchmark disables default integrations and tracing
and keeps `attach_stacktrace` on. Absolute numbers depend on hardware and load;
only the gap between the two SDKs on the same machine is meaningful.

Reproduce:

```bash
STRELTON_BASELINE_SDK=sentry_sdk PYTHONPATH=packages:. \
  uv run --with sentry-sdk python3 tools/benchmark.py --sdk both \
  --events 800 --workers 1,10 --payload 0 --kind exception --repeat 2 --no-isolate
```

Swap `--kind exception` for `--kind message` for the message path.

## Message capture (0-byte payload, 1500 events, 2 repeats)

| workers | SDK | p50 ms | p99 ms | events/s |
|---:|---|---:|---:|---:|
| 1 | Strelton | 0.0564 | 0.0883 | 16962 |
| 1 | Sentry 3.1.0 | 1.9312 | 2.9433 | 501 |
| 10 | Strelton | 0.0678 | 11.1190 | 12128 |
| 10 | Sentry 3.1.0 | 19.1547 | 31.7889 | 508 |

## Exception capture with stack (0-byte payload, 800 events, 2 repeats)

| workers | SDK | p50 ms | p99 ms | events/s |
|---:|---|---:|---:|---:|
| 1 | Strelton | 0.1961 | 0.3113 | 4883 |
| 1 | Sentry 3.1.0 | 0.4824 | 0.8921 | 1941 |
| 10 | Strelton | 2.8579 | 3.6047 | 3407 |
| 10 | Sentry 3.1.0 | 4.6304 | 13.0362 | 1929 |

## Reading the result honestly

- The message path shows the largest gap because the reference SDK builds and
  serializes the event synchronously on the caller thread, while Strelton hands
  work to its own queue.
- The exception path is the fairer test of stack capture; there Strelton is
  roughly 2-2.5x lower on p50 and about 3x lower on p99 at high concurrency.
- Strelton's 10-worker message p99 (11.1 ms) shows a contention tail that the
  1-worker run does not; it is still well under the reference SDK's 31.8 ms.
- These numbers say nothing about hosted features (grouping UI, alerting,
  tracing backends). They only compare local capture cost under identical,
  transport-free conditions.

## Memory footprint (2000 messages, 256-byte payload, 1 worker, 2 repeats)

| SDK | RSS peak MB | RSS growth MB | tracemalloc peak MB |
|---|---:|---:|---:|
| Strelton | 39.8 | 0.35 | 0.14 |
| Sentry 3.1.0 | 47.9 | 4.55 | 3.13 |

RSS includes the interpreter baseline, so the meaningful figures are growth and
tracemalloc peak: Strelton grew by about 0.35 MB versus 4.55 MB, and its
tracemalloc peak was about 0.14 MB versus 3.13 MB. Reproduce with `--mode
memory`.

```bash
STRELTON_BASELINE_SDK=sentry_sdk PYTHONPATH=packages:. \
  uv run --with sentry-sdk python3 tools/benchmark.py --mode memory --sdk both \
  --events 2000 --workers 1 --payload 256 --kind message --repeat 2 --no-isolate
```
