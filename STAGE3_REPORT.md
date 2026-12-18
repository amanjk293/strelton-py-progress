# Stage 3 report — delivery and proof

Status: complete on branch `stage3-delivery`.

Stage 3 closes the delivery-and-proof gaps left by Stage 2: C24 delivery
proofs, J12 benchmarks in CI and J15 release checklist/canary rollout. J05 was
already complete in Stage 2. The work also fixed two transport accounting
defects found by the new proofs.

## C24 — delivery proofs in CI

`tools/delivery_proof.py` drives the production `Transport` through a seeded
fake HTTP edge and a virtual clock. Queueing, batching, retries, backoff,
spooling, counters, flush and close are the real implementation; only the
network edge and time source are substituted.

Invariants checked for every seed:

- every generated event is delivered, dropped, rejected, queued or in flight;
- `strelton.stats()["balanced"]` is true and drop reasons sum to dropped;
- the fake edge never receives an event ID twice;
- delivered count matches the transport's sent count;
- queue depth and spool bytes stay inside their bounds;
- send, flush and close stay inside their wall-clock deadlines;
- the fork child starts a clean transport and drains its own events.

Coverage:

- `tests/test_delivery_simulator.py` runs deterministic inline and threaded
  seeds plus the fork check in normal CI.
- `.github/workflows/delivery-proof.yml` runs ten shards of 100,000 inline
  seeds nightly (one million seeds total) and a threaded run with the fork
  check.
- `.github/workflows/stage1-conformance.yml` runs 100 threaded seeds and the
  fork check on every pull request.

Two real defects were fixed while making the proofs pass:

1. `Transport.stats()` counted an event both as queued and in flight when a
   failed active batch was preserved to the spool. The invariant reported
   `generated < accounted`. Counters now derive the unaccounted total once and
   split it into queued and in flight without double counting.
2. `Transport.close()` computed remaining work from the queue and spool
   separately, which double counted preserved in-flight events, and it could
   record `shutdown_drop` while workers were still alive. Close now waits for
   workers before accounting, drops exactly the unaccounted total, and returns
   `shutdown_incomplete` instead of inventing losses when the deadline is too
   short.

## J12 — benchmarks in CI

`tools/bench_gate.py` measures capture p50/p95/p99, exception payload bytes,
cold import and init, throughput against a real local sink, and RSS growth. It
compares the run with
`docs/benchmarks/baseline.json`, writes a JSONL history and
regenerates `docs/benchmarks.md`.

The CI `benchmarks` job now runs the gate with explicit thresholds and uploads
the history, latest result and markdown page as the `benchmark-history`
artifact for 90 days. The checked-in history starts with a passing baseline
run: capture p50 0.072 ms, p99 0.132 ms, import p99 11.8 ms, init p99 182.8 ms,
1077-byte exception payload, 17,967 events/s and 0.3 MB RSS growth.

## J15 — release checklist and canary rollout

- `docs/release/CHECKLIST.md` is the owner checklist from freeze through
  promotion and sign-off.
- `docs/release/CANARY.md` documents the opt-in pre-release channel and the
  exact TestPyPI install command.
- `docs/release/ROLLBACK.md` defines yank-not-delete, user rollback, fix-forward
  and communication rules.
- `tools/release_checklist.py` enforces PEP 440 versions, matching version
  files, a changelog section and a clean tree.
- `.github/workflows/release-candidate.yml` builds, checks and publishes a
  candidate to TestPyPI or PyPI with trusted publishing. It defaults to
  TestPyPI and supports a dry run.

Actual publication remains an owner action: it needs repository release
permissions and a TestPyPI/PyPI trusted publisher. The workflow does not run on
push.

## Validation

```text
pytest                         288 passed, 36 skipped
ruff check packages tools tests all checks passed
mypy packages                   success, 247 source files
tools/conformance.py            403 files, 0 problems
tools/secret_scan.py            0 findings
tools/claims.py --check         43 integrations checked
delivery proof, 100k inline     2,400,000 events, 0 failures
delivery proof, threaded        fork check passed
bench gate                      all thresholds passed
```

The one-million-seed nightly run is configured but has not executed on this
host; the first scheduled run is the acceptance evidence for that scale. No
TestPyPI or PyPI artifact was published from this workspace.
