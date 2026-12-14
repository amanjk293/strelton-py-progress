# Performance Drills — 1.3.7 (append-only)

Run 2026-12-14 on CPython 3.13.15.

```
$ PYTHONPATH=packages:tools python3 -m tools.drillkit perf
PASS perf (7813.6 ms)
```

Full drill run: 121 passed, 0 failed.

The capture-latency before/after tables for 1.3.7 are in
`EVIDENCE/comparison/baseline/STRELTON-1.3.7.md`. Headline: exceptions p999
fell from 78-226 ms to 0.29-0.55 ms at 4-10 workers, exception throughput rose
44-51%, and p50 fell about 31%.
