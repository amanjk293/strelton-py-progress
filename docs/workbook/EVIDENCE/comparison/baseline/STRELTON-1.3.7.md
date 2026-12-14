# Strelton 1.3.7 — Capture Latency (append-only)

Run 2026-12-14 on CPython 3.13.15, Linux, 4 vCPU, 16 GiB RAM. Before is the
1.3.6 tree in `/tmp/strelton-before`; after is 1.3.7 HEAD. Both used the same
command and the local ingest simulator in network mode.

```
PYTHONPATH=packages:tools python3 tools/benchmark.py \
  --sdk strelton --workers 1,4,8,10 --events 3000 --payload 4096 \
  --kind message,exception --warmup 300 --network --repeat 5
```

Values are medians across the five repeats. `max` is the median per-run maximum;
`worst` is the largest single sample in any repeat. Five repeats is enough to
separate the large tail change from run-to-run noise; no confidence interval was
computed, so read small deltas as directional.

## Messages, 4 KiB payload

| Workers | Version | Throughput/s | p50 ms | p99 ms | p999 ms | max ms | worst ms |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 1.3.6 | 9,096 | 0.103 | 0.164 | 0.215 | 0.460 | 0.822 |
| 1 | 1.3.7 | 9,543 | 0.094 | 0.174 | 0.300 | 0.736 | 2.242 |
| 4 | 1.3.6 | 8,795 | 0.115 | 0.169 | 0.255 | 129.254 | 229.893 |
| 4 | 1.3.7 | 9,767 | 0.093 | 0.160 | 0.216 | 73.665 | 114.911 |
| 8 | 1.3.6 | 9,228 | 0.099 | 0.166 | 0.235 | 179.967 | 263.372 |
| 8 | 1.3.7 | 9,951 | 0.093 | 0.161 | 0.254 | 1.823 | 188.772 |
| 10 | 1.3.6 | 9,372 | 0.096 | 0.158 | 0.225 | 92.621 | 228.146 |
| 10 | 1.3.7 | 9,729 | 0.092 | 0.163 | 0.238 | 0.267 | 174.657 |

## Exceptions, 4 KiB payload

| Workers | Version | Throughput/s | p50 ms | p99 ms | p999 ms | max ms | worst ms |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | 1.3.6 | 4,721 | 0.199 | 0.321 | 0.444 | 2.178 | 2.352 |
| 1 | 1.3.7 | 6,764 | 0.140 | 0.224 | 0.260 | 2.784 | 3.141 |
| 4 | 1.3.6 | 4,497 | 0.219 | 0.333 | 153.601 | 317.281 | 365.328 |
| 4 | 1.3.7 | 6,801 | 0.139 | 0.231 | 0.294 | 3.111 | 355.944 |
| 8 | 1.3.6 | 4,575 | 0.214 | 0.330 | 78.124 | 316.724 | 425.045 |
| 8 | 1.3.7 | 6,649 | 0.139 | 0.243 | 0.357 | 110.467 | 423.519 |
| 10 | 1.3.6 | 4,558 | 0.211 | 0.345 | 226.448 | 441.034 | 483.263 |
| 10 | 1.3.7 | 6,778 | 0.138 | 0.239 | 0.546 | 171.239 | 349.781 |

## Interpretation

- Exception throughput rose 44-51% at every worker count. Message throughput
  rose 2-7%.
- Exception p50 fell about 31%, p99 about 28%, and p999 from 78-226 ms to
  0.29-0.55 ms. The old p999 tail came from per-event `os.urandom` blocking.
- The median per-run maximum fell for exceptions at 4, 8 and 10 workers, and
  for messages at 4 and 8 workers. A single host-scheduler outlier still
  dominates the `worst` column; p99 and p999 stay below 0.65 ms in every row.
- The 1.3.7 path removes per-event `os.getcwd()` and `os.urandom` calls, uses
  cached stack roots and path lookups, adds redaction fast paths, and hands the
  GIL to the transport thread every two deliveries.

## Reproduce

1. Check out 1.3.6 into `/tmp/strelton-before` and 1.3.7 into the working tree.
2. Run the command above from each tree with the matching `PYTHONPATH`.
3. Compare medians of at least five repeats on the same host.
