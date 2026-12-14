# SCORECARD

Generated: 2026-12-14T14:18:40Z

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
| jobs | 12 |
| logs | 8 |
| metrics | 7 |
| privacy | 8 |
| profiling | 10 |
| runtime_health | 15 |
| security_posture | 21 |
| sessions | 5 |
| tracing | 24 |
| transport_persistence | 10 |

## Implemented

| Metric | Value |
|---|---|
| Public symbols in runtime package | 728 |
| Registered drills | 123 |
| Done plan items | 179 |

## Reference SDK baseline

Source: `docs/workbook/REFERENCE-BASELINE.md`. Run 2026-12-13 on CPython 3.13.15. Commit `5f9ef55`. Wheel `reference_sdk-3.1.0-py3-none-any.whl` (475 KiB).

| Metric | Reference SDK 3.1.0 | Strelton 1.4.0 | Strelton / Reference SDK | Better |
|---|---|---|---|---|
| Import | 177.9 ms | 6.6 ms | 0.037x | Strelton |
| RSS delta | 42,616.0 KiB | 1,280.0 KiB | 0.030x | Strelton |
| Init | 3.9 ms | 172.2 ms | 44.595x | Reference |
| Capture 1000 | 276.5 ms | 32.4 ms | 0.117x | Strelton |

Single-run harness. Init and capture configurations differ; read those rows as directional only.
