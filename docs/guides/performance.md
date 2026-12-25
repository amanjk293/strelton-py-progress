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
| `throughput` | high-volume workers and batch jobs | adaptive batching off, larger batches |

```python
import strelton

strelton.init(
    dsn="https://public@example.test/1",
    profile="latency",
    release="checkout@1.2.3",
    environment="production",
)
```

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
