# Production readiness

This is the checklist for running Strelton in a latency-sensitive service.
Each item produces evidence; a passing probe is not the same as a production
history.

## Before the first deploy

- [ ] Pin an exact release and record its SHA-256.
- [ ] Set `release`, `environment` and `server_name`.
- [ ] Choose a profile: `latency` for request processes, `throughput` for
  bursty workers.
- [ ] Set a bounded `max_queue` and, if the receiver can be unavailable, a
  `queue_dir` with `spool_on_overflow=True`.
- [ ] Set `reuse_connections=True` unless a proxy requires otherwise.
- [ ] Confirm the privacy posture with `strelton.capture_exception` on a
  canary containing a fake secret.
- [ ] Confirm consent defaults with the owner; do not infer them from region.
- [ ] Run `strelton doctor` against the real endpoint.

## Evidence to collect

| Evidence | Command |
|---|---|
| Unit, conformance and lint gates | `bash tools/verify.sh` |
| Privacy audit over every event surface | `PYTHONPATH=packages python3 tools/privacy_audit.py --json-out docs/workbook/EVIDENCE/privacy/audit.json` |
| Registered drills | `PYTHONPATH=packages:tools python3 -m drillkit` |
| Six-hour process soak | `PYTHONPATH=packages python3 tools/soak_process.py --hours 6 --output docs/benchmarks/soak-<version>.json` |
| Crash recovery | `PYTHONPATH=packages:. pytest -q tests/test_crash_recovery.py tests/test_crashfiles.py` |
| Release provenance | `python3 tools/release_gate.py --version <version> --artifacts-dir dist` |

## Soak interpretation

The soak result must report `passed: true`, which now requires `balanced: true`
in every sample (`imbalanced_samples: 0`), bounded SDK memory growth, bounded
RSS growth and no thread growth. Before this was enforced the tool sampled
`stats()["balanced"]` and never looked at it, so a run that leaked accounting
could still report `passed: true`. `dropped` is reported alongside them: it is
not a pass criterion, because the queue policy decides what overflow means, but
a non-zero value on a local sink is worth explaining before you trust the run.

A short smoke run is useful for a change review but it is not a six-hour
stability result.

## Canary rollout

1. Deploy to one instance or one percent of traffic.
2. Compare `strelton.stats()` and the service's own latency percentiles against
   the previous release.
3. Check `dropped`, `balanced`, `queue_bytes`, `events_per_request` and
   `partial_batch_reasons`.
4. Roll back if the SDK adds measurable P99 latency, grows memory without
   bound, or drops events.
5. Keep the previous release available until the canary has survived a full
   traffic cycle.

## Incident checklist

- [ ] Confirm the SDK is initialized and `stats()["balanced"]` is true.
- [ ] Check receiver health and credentials.
- [ ] Check disk space when `queue_dir` is configured.
- [ ] Check consent and redaction settings before assuming an event was lost.
- [ ] Capture `strelton.get_init_diagnostics()` and a redacted sample.
- [ ] Open a support ticket with the release, Python version and evidence.
