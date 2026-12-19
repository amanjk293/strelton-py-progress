# Troubleshooting

The SDK is fail-open by design. A delivery problem should never become an
application error, so most failures are visible in diagnostics and counters
rather than in exceptions.

## First checks

```python
import strelton

print(strelton.is_initialized())
print(strelton.get_init_diagnostics())
print(strelton.stats())
```

`stats()["balanced"]` must be `true`. If it is `false`, compare `generated`,
`delivered`, `dropped`, `rejected`, `filtered` and `pending`.

## No events arrive

1. Confirm the DSN and that `STRELTON_ENABLED` is not `0`.
2. Run `strelton doctor` and read the network, TLS and clock probes.
3. Check consent: a withdrawn category silently filters matching events.
4. Check `sample_rate` and the active profile.
5. Check `before_send`; returning `None` drops the event by design.
6. Check the receiver's response code and the SDK's `rejected` counter.

## Sparse traffic is slow

The default now sends an idle event immediately. If a deployment still sees a
window delay, check for an explicit `adaptive_hysteresis` greater than `1`,
`adaptive_batching=False` with a large `batch_window`, or a custom transport
configuration in the environment.

## Memory grows under load

- Set `max_queue` to a bounded value.
- Enable `queue_dir` and `spool_on_overflow` so overflow is spooled, not held.
- Watch `queue_bytes` and `spool_bytes` in `stats()`.
- Run `tools/soak_process.py` with the same event size and rate as production.

## Events are duplicated

- Confirm only one process calls `init`.
- Check `dedupe_window`; duplicates inside the window are counted, not resent.
- Check that a fork or reloader is not starting a second transport.
- Confirm the receiver is not retrying accepted requests.

## Privacy review

Run the audit corpus and inspect the report:

```bash
PYTHONPATH=packages python3 tools/privacy_audit.py --json-out privacy-audit.json
```

The report lists the event surfaces checked and any raw secret that survived.
A failed audit is a release blocker.
