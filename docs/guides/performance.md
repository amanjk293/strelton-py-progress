# Performance tuning

Strelton is designed for a low, predictable per-event cost. The defaults now
favour latency: a sparse event is sent immediately instead of waiting for a
batch window, while a sustained burst still coalesces into large batches.

## Profiles

| Profile | Intended use | Main settings |
|---|---|---|
| `strict` | regulated or privacy-sensitive services | no source context, no locals, minimal metadata |
| `minimal` | smallest footprint | no source context, no locals, zero breadcrumbs |
| `recommended` | general production | source context, locals and 100 breadcrumbs |
| `latency` | interactive and low-traffic services | immediate-first adaptive batching, 1 ms window |
| `throughput` | high-volume workers and batch jobs | adaptive batching off, `batch_size` 128 instead of 64 |

```python
import strelton

strelton.init(
    dsn="https://public@example.test/1",
    profile="latency",
    release="checkout@1.2.3",
    environment="production",
)
```

Profiles only set what they name: `strict` and `minimal` turn source context and
locals off (`minimal` also sets `max_breadcrumbs=0`), `recommended` turns them on
with 100 breadcrumbs, `latency` sets a 1 ms window, `throughput` turns adaptive
batching off and raises `batch_size` to 128. Anything you pass to `init()`
overrides the profile.

## What the transport does

- One event on an idle queue is delivered without a window delay.
- Under load, the collector waits for the configured window and fills a batch.
- `adaptive_hysteresis` controls how many consecutive observations are needed
  before the transport switches between immediate and batch mode. The default
  is `1`, so sparse traffic does not pay a fixed P99 tax.
- `reuse_connections=True` keeps HTTP/HTTPS connections alive. It falls back to
  a fresh `urllib` request when a proxy or an unusual endpoint requires it.
- `workers` controls parallel sends. More workers increase throughput and
  connection use; fewer workers reduce resource use.
- `max_queue`, `spool_max_events` and `spool_max_bytes` bound memory. Overflow
  is spooled when `spool_on_overflow=True`, otherwise it is counted as dropped.
- `queue_max_bytes` bounds the queue by bytes instead of event count. When it is
  set, events are encoded before admission so the accounting is exact, and an
  event that would cross the ceiling is spooled to disk if a `queue_dir` is
  configured, otherwise it is dropped by `queue_policy`. The ceiling counts
  queued payload bytes, not the transient event dict. `queue_max_bytes=0`, the
  default, keeps count-based admission.

## Where the time goes

`tools/bench_capture_stages.py` times each stage on a realistic event (3.7 KB JSON: 20 breadcrumbs,
tags, user, three-frame traceback). Numbers are `--count 2000` on this host; the JSON is in
`docs/benchmarks/capture-stages.json`.

| Stage | p50 | p99 |
|---|---|---|
| `exception_snapshot`, 3 frames | 0.009 ms | 0.016 ms |
| `exception_snapshot`, 30 frames | 0.208 ms | 0.331 ms |
| `_enrich` | 0.007 ms | 0.011 ms |
| filter classify + prune | 0.002 ms | 0.003 ms |
| dedupe fingerprint (window on) | 0.008 ms | 0.016 ms |
| JSON encode, standalone | 0.037 ms | 0.055 ms |
| queue payload, passthrough (under 2 KB or a shallow queue) | 0.0005 ms | 0.0006 ms |
| queue payload, exact (`queue_max_bytes`) | 0.052 ms | 0.084 ms |
| `capture_exception`, end to end | 0.089 ms | 0.163 ms |
| `capture_exception`, `queue_max_bytes` on, spooling | 0.820 ms | 1.233 ms |
| redaction, on the worker | 0.255 ms | 0.427 ms |

Read it as two budgets. The caller pays about 0.09 ms for a realistic event, and the largest single
slice is JSON encoding at 0.037 ms once the queue is deeper than `queue_compact_after` (16) or the
event is over `queue_compact_min_bytes` (2048); a small event on a shallow queue skips that entirely
and costs 0.0005 ms for the payload. No other caller stage dominates, so there is no cheap win hiding
in the capture path.

The worker pays 0.255 ms of redaction per event, about 90% of `_finalize_event`, walking about 234
nodes and making about 211 `_key_is_sensitive` calls per event. One worker therefore tops out near
3,900 events/s, which is what turns a slow receiver into a deep queue and a p99 tail. That is the
number to attack for throughput, and it is why `workers` is the setting that moves delivery tail
latency. Redacted values are cached by their own text, so a repeated key name, log level or module
path costs one dict lookup; a workload where every string is unique gains less. Measured on the same
event with every breadcrumb message and traceback line made unique: 1.81 vs 1.93 ms per event, a 6%
win against 30% when values repeat.

Two costs are worth knowing before you turn a knob on. `queue_max_bytes` encodes and compresses every
admission, which is 0.052 ms against 0.0005 ms, and once the ceiling is reached the overflow path
spools to disk at 0.82 ms p50: a 2000-capture run held 262,090 of 262,144 bytes (about 320 queued
events), spooled 1,720 and dropped none. Compression returns 3.7 KB to 0.8 KB, so the trade is 4.6x
more events per byte of queue against that admission cost. A 30-frame traceback costs 23x a 3-frame
one (0.208 vs 0.009 ms), so locals and deep recursion dominate the snapshot stage, not the queue.

## Startup cost

`init()` is module import, not regexes. Measured on this host with the facade already importable,
median of 11 fresh processes per column:

| Stage | before | after |
|---|---|---|
| `init()` | 114.4 ms | 91.8 ms |
| process start to first delivered event | 121.1 ms | 120.2 ms |

The 22 ms came out of the init path, not out of the work, which is why the first-event row does not
move. `strelton.core.redaction` - 27 ms of module plus its regex constants - used to load during init
because the facade and the breadcrumb buffer each built a `Redactor` at import; both are lazy now and
the module is imported by the first delivery instead. The remaining 2.8 ms came from
`observability/__init__.py`, which re-exported `remote_profile` eagerly; it resolves through
`__getattr__` now, like `ai` and `ops` already did. `tests/test_redaction_warm.py` and
`tests/test_lazy_package_exports.py` pin both with fresh-process assertions on `sys.modules` after
`init()`.

That first delivery is not always a worker thread: an idle queue flushes immediately, so the first
error in a process pays the redaction import on the thread that captured it - 21 ms on this host,
measured with `cProfile` on a fresh process. The gate now times one warm-up capture separately as
`capture_cold_ms` (thresholded at 500 ms, recorded in the history) and keeps it out of the percentiles,
which describe steady state only. Before that split, a short run put the cold sample in the p99.9 tail
and failed the 1 ms limit while every warm sample sat at 0.1 ms.

What is left is import: 157 modules during init, `strelton._facade` alone 67 ms, the optional
integration modules another 11 ms, and after that it is a long tail - the largest single module left is
`observability.transport` at 5.7 ms of self time, then `config` 3.4 ms and `hashlib` 2.9 ms. There is
no longer one module worth 20 ms to defer. Lazy imports move cost to first capture rather than
removing it, so the next step is a per-module budget over `_facade`'s eager imports with the
first-event number above as the guard.

## Tuning checklist

1. Start with `profile="latency"` for request-serving processes.
2. Use `profile="throughput"` for workers that emit bursts.
3. Set `batch_size` to a value the receiver accepts in one request.
4. Keep `max_queue` large enough for the longest expected receiver outage.
5. Enable `reuse_connections` unless a proxy requires one connection per request.
6. Watch `strelton.stats()` for `balanced`, `dropped`, `queue_bytes`,
   `events_per_request` and `partial_batch_reasons`.
7. Run the benchmark before and after a change; do not tune from intuition.

## Measuring

```bash
PYTHONPATH=packages python3 tools/benchmark.py --events 20000 --concurrency 100
PYTHONPATH=packages python3 tools/bench_capture.py --events 20000
PYTHONPATH=packages python3 tools/soak_process.py --seconds 300
```

Record the commit, Python version, CPU count, event size and receiver behaviour
with every result. A benchmark without those facts is not reproducible.

## Interpreting results

- Compare percentiles, not averages. A good average can hide a bad P99.
- Run an A/A test before trusting an A/B difference.
- Treat a result as inconclusive when the confidence intervals overlap.
- Keep the receiver and the network out of the SDK number when measuring SDK
  overhead, and include them when measuring end-to-end delivery.
