# Release comparison: 1.6.0, 1.6.1 and 1.6.3

This report tests whether the single-run V4 latency increase in 1.6.3 is
reproducible under a controlled matrix.

## Method

| Setting | Value |
|---|---|
| Host | 4 vCPU AMD EPYC 9B14 |
| Commit | `f0e3cab8` |
| Python | 3.13.15 |
| Client threads | 50 |
| Transport workers | 2 |
| Batch size | 64 |
| Max queue | 100,000 |
| Events per run | 50,000 |
| Runs per version | 20 |
| Execution | Fresh `uv run --isolated` process per run |
| Order | Alternating forward and reverse each round |
| Sink | Local `ThreadingHTTPServer` returning 200 |
| Memory | `tracemalloc` enabled |

The harness is `tools/bench_release_compare.py` with
`tools/bench_release_worker.py`. Raw results are in
`docs/benchmarks/release-compare-1.6.0-1.6.3.json`.

## Results

| Version | Runs | Throughput median | Throughput range | p50 median | p95 median | p99 median | Peak RSS median | Slow runs (<2500/s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.6.0 | 20 | 3,207.03/s | 1,579.63–3,324.07/s | 13.643 ms | 20.176 ms | 24.345 ms | 144.3 MiB | 6/20 |
| 1.6.1 | 20 | 3,259.94/s | 1,574.12–3,335.82/s | 13.324 ms | 19.787 ms | 23.320 ms | 144.5 MiB | 3/20 |
| 1.6.3 | 20 | 3,239.75/s | 1,527.88–3,319.70/s | 13.483 ms | 20.133 ms | 23.826 ms | 144.4 MiB | 7/20 |

### 1.6.3 versus 1.6.1

| Metric | V4 single run | Controlled 20-run median |
|---|---:|---:|
| Throughput | −4.55% | −0.62% |
| API P50 | +12.3% | +1.20% |
| API P95 | +9.5% | +1.75% |
| API P99 | +9.3% | +2.17% |

### 1.6.3 versus 1.6.0

| Metric | Controlled 20-run median |
|---|---:|
| Throughput | +1.02% |
| API P50 | −1.17% |
| API P95 | −0.21% |
| API P99 | −2.13% |

## Run-to-run variance

The benchmark is bimodal:

- Fast mode: roughly 3,200–3,340/s, p95 around 19–20 ms.
- Slow mode: roughly 1,530–1,620/s, p95 around 42–46 ms.

Both modes occur in every version. Slow runs: 1.6.0 `6/20`, 1.6.1 `3/20`,
1.6.3 `7/20`. In one round all three versions ran in slow mode together;
in another round only one did. The mode is therefore a property of the run
window, not the SDK version.

Statistical checks:

| Comparison | Mann-Whitney p (throughput) | Fisher p (slow-mode count) |
|---|---:|---:|
| 1.6.0 vs 1.6.1 | 0.024 | 0.451 |
| 1.6.0 vs 1.6.3 | 0.441 | 1.000 |
| 1.6.1 vs 1.6.3 | 0.091 | 0.273 |

The small median differences are not supported by the slow-mode counts.
The 1.6.0/1.6.1 p-value reflects the bimodal distribution, not a stable
version advantage.

## Code review

Between `v1.6.1` and `v1.6.3`, runtime changes are limited to:

- `spool_per_pid` path selection.
- Trace-context capture and OpenTelemetry conversion helpers.
- Configuration formatting and equivalent expression rewrites.

No change was found in the capture hot path, queue admission, batching or
HTTP delivery loop that would explain a 4–12% regression.

## Conclusion

The V4 result is not reproducible as a version effect. Under 20 alternating
runs per version, 1.6.3 is within roughly 1–2% of 1.6.1 on median throughput,
P50, P95 and P99, and within 2% of 1.6.0. The observed V4 difference is
consistent with run-to-run variance from the shared host.

1.6.3 should be described as performance-stable, not as a performance
improvement.
