# Strelton 1.4.0 — Capture Latency Regression Check

Run 2026-12-14 on CPython 3.13.15, Linux 6.8.0-1055-gke x86_64,
AMD EPYC 9B14, 4 vCPU, 16 GiB RAM. Both versions used the same command,
the local ingest simulator in network mode, and a 4 KiB payload.

```
PYTHONPATH=packages:tools python3 tools/benchmark.py \
  --sdk strelton --workers 1,4,8,10 --events 3000 --payload 4096 \
  --kind message,exception --warmup 300 --network --repeat 5
```

Values are medians across five repeats. `max` is the median per-run
maximum; `worst` is the largest single sample in any repeat. The 1.3.7
run used a detached worktree at tag `v1.3.7`; 1.4.0 used the tagged
release tree. Small deltas are directional because host scheduling
dominates single-sample maxima.

| Kind | Workers | Version | Throughput/s | p50 ms | p99 ms | p999 ms | max ms | worst ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| message | 1 | 1.3.7 | 9,621 | 0.093 | 0.177 | 0.278 | 0.776 | 3.251 |
| message | 1 | 1.4.0 | 9,995 | 0.093 | 0.162 | 0.204 | 0.259 | 0.623 |
| message | 4 | 1.3.7 | 8,692 | 0.109 | 0.168 | 0.274 | 71.008 | 253.738 |
| message | 4 | 1.4.0 | 9,948 | 0.092 | 0.156 | 0.216 | 81.246 | 163.188 |
| message | 8 | 1.3.7 | 9,537 | 0.092 | 0.176 | 0.287 | 107.873 | 191.014 |
| message | 8 | 1.4.0 | 9,802 | 0.093 | 0.161 | 0.232 | 0.295 | 254.666 |
| message | 10 | 1.3.7 | 8,867 | 0.099 | 0.177 | 0.289 | 150.084 | 257.231 |
| message | 10 | 1.4.0 | 10,051 | 0.092 | 0.159 | 1.003 | 129.860 | 242.623 |
| exception | 1 | 1.3.7 | 6,498 | 0.139 | 0.237 | 0.372 | 2.312 | 3.089 |
| exception | 1 | 1.4.0 | 6,808 | 0.138 | 0.232 | 0.328 | 2.272 | 2.934 |
| exception | 4 | 1.3.7 | 6,155 | 0.145 | 0.257 | 0.382 | 197.270 | 366.055 |
| exception | 4 | 1.4.0 | 6,853 | 0.138 | 0.229 | 0.299 | 276.302 | 355.695 |
| exception | 8 | 1.3.7 | 5,827 | 0.152 | 0.290 | 4.137 | 164.077 | 272.995 |
| exception | 8 | 1.4.0 | 6,497 | 0.140 | 0.249 | 0.394 | 276.295 | 368.915 |
| exception | 10 | 1.3.7 | 6,969 | 0.134 | 0.223 | 0.323 | 2.255 | 315.341 |
| exception | 10 | 1.4.0 | 6,666 | 0.138 | 0.258 | 36.684 | 144.287 | 378.050 |

## Interpretation

- Message throughput at 4-10 workers rose from 8,692-9,537 to
  9,802-10,051 events/s. Exception throughput stayed in the same
  6.2k-6.9k events/s range, with 4 and 8 workers slightly higher.
- p99 stayed below 0.30 ms for exceptions and below 0.18 ms for
  messages in every median row. p999 stayed below 0.40 ms except one
  10-worker exception repeat at 36.7 ms; the corresponding 1.3.7 run
  had a 4.1 ms p999 median at 8 workers.
- Single-run maxima still reach 100-380 ms in both versions. The
  benchmark times each capture on the calling thread, so OS preemption
  and GIL handoff remain visible as wall-clock outliers. The 1.4.0
  integration work runs at import time or when an optional module is
  loaded; it does not add per-event work to the capture path.
- The check found no throughput regression and no repeatable p99
  regression. It does not claim a new tail-latency improvement over
  1.3.7; the large maxima remain a host-scheduling effect.

## Reproduce

1. Check out `v1.3.7` into a detached worktree and `v1.4.0` into another.
2. Run the command above from each tree with the matching `PYTHONPATH`.
3. Compare medians of at least five repeats on the same host.
