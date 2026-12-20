# Release comparison: 1.6.3 and 1.6.4

This report tests whether the V4 soak throughput decline reported for 1.6.4 is
reproducible under a controlled matrix.

## Method

| Setting | Value |
|---|---|
| Host | 4 vCPU AMD EPYC 9B14 |
| Python | 3.13.15 |
| Client threads | 50 |
| Transport workers | 2 |
| Batch size | 64 |
| Max queue | 100,000 |
| Events per run | 50,000 |
| Runs per version | 10 |
| Execution | Fresh `uv run --isolated` process per run |
| Order | Alternating forward and reverse each round |
| Sink | Local `ThreadingHTTPServer` returning 200 |
| Memory | `tracemalloc` enabled |

The harness is `tools/bench_release_compare.py` with
`tools/bench_release_worker.py`. Raw results are in
`docs/benchmarks/release-compare-1.6.3-1.6.4.json`.

## Results

| Version | Runs | Throughput median | Throughput range | p50 median | p95 median | p99 median | Peak RSS median | Slow runs (<2500/s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.6.3 | 10 | 3,339.16/s | 1,626.09–3,385.66/s | 12.823 ms | 18.577 ms | 22.251 ms | 144.4 MiB | 2/10 |
| 1.6.4 | 10 | 3,341.04/s | 1,597.82–3,398.04/s | 12.712 ms | 18.638 ms | 22.407 ms | 144.4 MiB | 2/10 |

### 1.6.4 versus 1.6.3

| Metric | V4 single run | Controlled 10-run median |
|---|---:|---:|
| Throughput | −6.21% | +0.06% |
| API P50 | — | −0.86% |
| API P95 | — | +0.33% |
| API P99 | — | +0.71% |

The V4 comparison uses the retest report's soak figures: 2,585.17 events/s for
1.6.3 and 2,424.68 events/s for 1.6.4.

## Run-to-run variance

The benchmark remains bimodal:

- Fast mode: roughly 3,280–3,400/s, p95 around 18–19 ms.
- Slow mode: roughly 1,600–1,640/s, p95 around 40–41 ms.

Both modes occur in both versions. Slow runs: 1.6.3 `2/10`, 1.6.4 `2/10`.
The mode follows the run window, not the SDK version.

Statistical checks:

| Metric | Mann-Whitney p |
|---|---:|
| Throughput | 0.678 |
| API P50 | 0.970 |
| API P95 | 0.910 |
| API P99 | 0.571 |

Fisher exact p for the slow-mode counts is 1.000.

## Code review

Between `v1.6.3` and `v1.6.4`, runtime changes are limited to:

- Trace-context header, baggage and span-link helpers.
- Strict W3C trace-ID parsing and remote-parent handling.
- The PyPI README image URLs.

No change was found in the capture hot path, queue admission, batching,
spool acknowledgment or HTTP delivery loop. The measured capture latency is
also unchanged: p50 12.823 ms to 12.712 ms, p99 22.251 ms to 22.407 ms.

## Conclusion

The V4 soak decline is not reproducible as a version effect. Under 10
alternating fresh-process runs per version, 1.6.4 is within 1% of 1.6.3 on
median throughput, P50 and P95, and within 1% on P99. The difference is not
statistically supported.

1.6.4 should be described as performance-stable relative to 1.6.3. The V4
single run is consistent with the same bimodal host variance seen in earlier
releases.
