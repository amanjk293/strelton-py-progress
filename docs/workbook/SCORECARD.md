# SCORECARD

Generated: 2026-12-14T07:57:55Z

## Catalog (from the workbook)

| Metric | Count |
|---|---|
| Capabilities (PCAP ids) | 204 |
| Drills (D-* ids) | 108 |
| Plan items (P-* ids) | 70 |

### Capabilities by category

| Category | Count |
|---|---|
| ai_ml_gpu | 17 |
| context | 14 |
| data_stores | 15 |
| errors | 34 |
| feature_flags | 4 |
| runtime_health | 15 |
| jobs | 12 |
| logs | 8 |
| metrics | 7 |
| transport_persistence | 10 |
| profiling | 10 |
| privacy | 8 |
| sessions | 5 |
| tracing | 24 |
| security_posture | 21 |

## Implemented

| Metric | Value |
|---|---|
| Public symbols in runtime package | 661 |
| Registered drills | 121 |
| Done plan items | 147 |

## Reference SDK baseline

Source: `docs/workbook/EVIDENCE/comparison/baseline/REFERENCE.md`. Run 2026-12-14 on CPython 3.13.15. Commit `5f9ef55`. Wheel `reference_sdk-3.1.0-py3-none-any.whl` (475 KiB).

| Metric | Reference SDK 3.1.0 | Strelton 1.3.6 | Strelton / Reference SDK | Better |
|---|---|---|---|---|
| Import | 177.9 ms | 6.8 ms | 0.038x | Strelton |
| RSS delta | 42,616.0 KiB | 18,148.0 KiB | 0.426x | Strelton |
| Init | 3.9 ms | 146.3 ms | 37.890x | Reference |
| Capture 1000 | 276.5 ms | 33.6 ms | 0.122x | Strelton |

Single-run harness. Init and capture configurations differ; read those rows as directional only.
