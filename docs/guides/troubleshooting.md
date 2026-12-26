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

The report has the same keys in every phase, so a health endpoint can read
`stats()["failed"]` on its first request without a `KeyError`:

- before `init()`, every counter is zero, `health` is `"uninitialized"` and
  `post_shutdown` counts captures that arrived with no session to take them;
- while running, the report describes the live transport and has no `final` or
  `post_shutdown` key;
- after `close()`, the last report is kept, `final` is `true`, and
  `post_shutdown` counts captures that arrived since the close.

`health` describes the transport now, not its history. `failed`, `dropped`,
`rejected` and `queue_rejected` are cumulative for the session and never go
back down, so a single lost event at midnight would otherwise pin `degraded`
on a process that has been delivering cleanly ever since - useless as an alert
condition. Instead `degraded` means the last delivery attempt did not work, or
events are still waiting on disk for a retry, and it clears on the next batch
that goes through:

```text
AFTER_LOSS      delivered 1  failed 1  health degraded  reason delivery_issues
AFTER_RECOVERY  delivered 11 failed 1  health healthy   reason ""
```

`issues_since_success` is the raw counter behind that decision, and
`health_reason` distinguishes `delivery_issues` from `storage_issues`, which is
reported when the spool held a corrupt record (`spool_corrupt`, `unrecoverable`)
and stays until the next process. Alert on `health`, and audit `dropped` and
`drop_reasons` for what was lost.

## `init` raised, or the SDK is silently disabled

Option values are checked before anything is built. A wrong type raises
`TypeError` and a wrong value raises `ValueError`, both naming the option and the
values it accepts:

```text
strelton.init: invalid option 'queue_policy': expected drop_newest or drop_oldest
```

That covers `mode`, `queue_policy`, `wire_format`, `wire_version`,
`queue_encoding`, `envelope_type`, `profile` and the numeric ranges. Values that
get past the check but still fail later, such as a bad DSN, leave the SDK
disabled and log `strelton disabled after init failure`. `init()` returns `False`
in that case; pass `strict=True` to get the exception instead.

## No events arrive

1. Confirm the DSN and that `STRELTON_ENABLED` is not `0`.
2. Run `strelton doctor` and read the network, TLS and clock probes.
3. Check consent: a withdrawn category silently filters matching events.
4. Check `sample_rate` and the active profile.
5. Check `before_send`; returning `None` drops the event by design.
6. Check the receiver's response code and the SDK's `rejected` counter.
7. `tracing=True` alone keeps the documented default `traces_sample_rate` of `0.1`, so nine of
   ten traces are dropped by design. Use `traces_sample_rate=1.0` while reproducing a missing
   span; a request that is not sampled produces no span and no error.
8. A span with no parent transaction is never exported. That is why the data-app decorators
   (`streamlit_app`, `gradio_app`, `dash_app`, `panel_app`) start a transaction when nothing is
   being traced, and why a hand-rolled `start_span` outside a transaction captures nothing.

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
- Check `dedupe_window`. It is `0.0` by default, so strelton sends every capture, like
  sentry-sdk, rollbar, bugsnag and honeybadger do. Set it to a positive number of seconds to
  suppress repeats: identical errors inside the window are counted, not resent, and 120 repeated
  captures arrive as one event. Measured in `docs/benchmarks/dedupe-defaults.json`.
- Check that a fork or reloader is not starting a second transport.
- Confirm the receiver is not retrying accepted requests.

## Asyncio tasks after `init`

Strelton attaches its handler to the loop that is running when `init` is called
and to every loop created afterwards through `asyncio.new_event_loop` or
`asyncio.run`, so an ASGI server or a worker that builds its loop later still
reports unretrieved task errors. A loop that was already running in another
thread when `init` ran is not touched; call `init` from inside that thread to
cover it.

## Eventlet, gevent and green threads

`python -m strelton doctor` reports a `green_runtime` block: the library that
patched the interpreter, whether threads became greenlets, whether sockets did
too, and whether delivery can stall the hub.

- Full patching (`eventlet.monkey_patch()` or `gevent.monkey.patch_all()` before
  importing strelton) leaves `delivery_stalls_hub` false. The worker greenlet
  yields at every socket call, so it behaves.
- Patching threads but leaving sockets blocking leaves `delivery_stalls_hub`
  true. In `mode="thread"` (the default) the delivery worker runs on the
  runtime's thread pool - `eventlet.tpool` or gevent's hub thread pool - so a
  POST no longer stops the hub; `stats()["green_off_hub_delivery"]` is `true`
  while that is happening, and strelton logs one warning suggesting you patch
  sockets before importing strelton if you would rather deliver on green
  sockets. `mode="inline"` and `mode="at_exit"` have no worker, so they post on
  the caller's greenlet and do stall it for the length of the request; the
  warning says so and names the mode. `mode="dry_run"` never posts and logs
  nothing.

The same facts are in `transport.stats()` as `green_runtime`,
`green_threads_green`, `green_sockets_green`, `green_delivery_stalls_hub` and
`green_off_hub_delivery`.

## Exceptions that are dropped before they are sent

With the default `control_flow="drop"` strelton classifies a group of exceptions as control flow rather than
errors and never sends them: `KeyboardInterrupt`, `SystemExit`, `GeneratorExit`, `CancelledError`,
`Cancelled`, and the framework signals `HTTPException`, `Http404`, `NotFound`, `PermissionDenied`, `BadRequest`,
`SuspiciousOperation`, `DisallowedHost`, `Redirect`, `RedirectException`, `ClientDisconnect`,
`WebSocketDisconnect`. A Django or DRF user who expects 404s and permission denials to show up will see nothing,
and nothing is logged. `stats()` will not count them either, because they stop at the filter and never reach the
transport: `generated` stays at zero for them.

`strelton.init(control_flow="capture")` sends them like any other exception. Both settings are the same as
`STRELTON_CONTROL_FLOW` and `STRELTON_IGNORE_ERRORS`.

`ignore_errors` takes five shapes, and they are not interchangeable:

| entry | drops an event when |
| --- | --- |
| `ValueError` | the type name, or its last segment, is exactly `ValueError` |
| `type:ValueError` | the same thing, spelled out |
| `payment*` | the type name matches the glob, case-insensitively (`PaymentDeclined` matches) |
| `payments.*` | the qualified type name matches the glob (`payments.Declined` matches; `PaymentDeclined` does not) |
| `module:app.payments` | a frame module equals that or starts with it plus a dot; needs a traceback, so an exception object passed to `capture_exception` without one never matches |
| `message:card*` | the message matches the glob, case-insensitively |

A bare glob is matched against both the type name and the message, so `card*` covers a message starting with
"card" and a type called `CardDeclined`.

## What `flush_report()` means by `ok`

`ok` is `flushed and not timed_out and lossless`, and `flushed` is
`pending == 0`, where `pending` counts queued events, events in flight and
events sitting in the spool. Measured against collectors that misbehave:

| situation | ok | flushed | pending | delivered |
| --- | --- | --- | --- | --- |
| slow endpoint, deadline 0.4s, 2 events | false | false | 2 | 0 |
| slow endpoint, deadline 5s, 2 events | true | true | 0 | 2 |
| dead endpoint, `queue_dir` set | false | false | 2 | 0 |
| dead endpoint, no `queue_dir` | false | false | 2 | 0 |
| endpoint answering 500 | false | false | 2 | 0 |
| `before_send` returning `None` | true | true | 0 | 0 |

The last row is not a lie: you asked for those events to be dropped, and
`filtered` now counts them in the same report, next to `dropped` and
`rejected`. Read `ok` together with `delivered` and `filtered`; `ok` alone
says "nothing is left over", not "everything reached the collector".

## What `close()` reports, and where unsent events go

`close()` returns the same shape as `flush_report()` plus an outcome, and
`stats()` keeps that outcome after the close (`final` is `true`):

- `shutdown_remaining` is how many events were still pending when the deadline
  passed. `dropped` is cumulative and `drop_reasons["shutdown_drop"]` holds the
  ones given up at shutdown, so the same events appear in both fields in
  different roles: still pending at the deadline, then discarded.
- `shutdown_incomplete` is `true` when a delivery thread was still running at
  the deadline; then `stopped` is `false`, `memory_only` counts what is stranded
  in memory and `durable` and `lossless` are `false`. Those events never reach
  the network. Raise the timeout, or read the number and alert on it, because
  `dropped` stays `0` in this case: nothing was discarded by the SDK, the
  process simply stopped while the work was outstanding.
- `spool_preserved` is how many events were left on disk for the next process.
  That is only non-zero when you set `queue_dir`, which makes the spool yours:
  the next `init` replays it and `stats()["spool_recovered"]` counts what came
  back. Measured with twenty events against a dead endpoint and `close(0.3)`:
  `spool_preserved: 20, durable: true, lossless: true`, and the next run
  delivered all twenty.
- When a shutdown drops events that were not kept on disk, the SDK logs one
  warning - `strelton: 2 event(s) could not be delivered before shutdown and
  were not kept on disk; set queue_dir to preserve them for the next process`.
  It goes through the `strelton` logger, so it needs logging configured (or
  `init(debug=True)`); with `queue_dir` set the same shutdown logs nothing
  because the events are safe on disk.
- Without `queue_dir` the spool is a bounded overflow buffer for this process
  only. It is purged at `close()` and the events still in it are counted in
  `drop_reasons["shutdown_drop"]`: `spool_preserved: 0, durable: false`. It
  survives a crash (SIGKILL) but not a clean shutdown, so set `queue_dir` if you
  want events to outlive the process.

## `mode="at_exit"` and how the process ends

`at_exit` buffers events in memory and sends them when the interpreter shuts
down, so it only works for exits that run `atexit`: a normal return, `sys.exit`,
an unhandled exception, or an explicit `flush_report()`/`close()`. Measured with
two buffered events and a collector that accepts the request:

| exit | posts |
| --- | --- |
| normal return | 2 |
| `sys.exit(0)` | 2 |
| `flush_report(5.0)` then exit | 2 |
| `os._exit(0)` | 0 |

`os._exit()` skips `atexit` and `mode="thread"` loses the same events, so this
is a property of the process, not of `at_exit`; use `queue_dir` if a hard exit
must not lose data. The shutdown flush is bounded by `close(timeout=5.0)`, so an
endpoint that accepts connections and never answers adds about five seconds to
the exit, and a dead endpoint adds none.

## A `before_send` that raises, or returns the wrong thing

`before_send(event, hint)` and `before_send_transaction(event, hint)` take two arguments, and returning `None`
is how you drop an event on purpose. Everything else is treated as a bug in the hook and loses every event it
touches, so strelton logs one warning naming what happened and then stays quiet:

```text
before_send raised RuntimeError: hook bug; events it fails on are dropped and later failures are counted without another message
before_send returned str, not a dict or None; events it fails on are dropped and later failures are counted without another message
```

The first warning is the one to read, because a hook written as `def hook(event):` fails on every call with
`TypeError: hook() takes 1 positional argument but 2 were given`. The drops show up as `stats()["filtered"]`
with `get_telemetry()["drops"]["before_send"]` (or `before_send_transaction`, `event_scrubber`) counting the
reason, and `health` stays `healthy` because the transport never saw the events.

## A `handler` that raises, and what `dry_run` counts

`handler=` is your own sink. When it raises, strelton keeps capturing: it logs
one warning naming the exception the first time, counts the failure, and stops
repeating the message so a broken sink cannot flood your logs. In `dry_run` the
handler is the only sink, so an event it failed on is not delivered - it appears
in `stats()["filtered"]`, not in `delivered`. In the network modes the handler is
a tap beside the POST, so the event is still delivered.

`dry_run` counts like the queue does, which is what you want when you use it to
preview production numbers: `generated` counts every capture, `admitted` counts
what the transport accepted, and an event your `before_send` returns `None` for
lands in `filtered`. So `generated == admitted + queue_rejected` and
`accounted == sent + dropped + rejected + filtered + pending` both hold.

`close()` joins the worker threads with a deadline. Under eventlet, a patched
`Thread.join` raises `eventlet.timeout.Timeout` instead of returning when the
deadline passes, so strelton absorbs a green `Timeout` raised while joining its
own threads and reports the outcome in the `close()` report
(`shutdown_incomplete`, `shutdown_remaining`) rather than raising at you. The
filter cannot tell your timeout from ours: if you wrap `close()` in
`eventlet.Timeout(...)` and it expires inside that join, it is absorbed too.
Bound shutdown with `strelton.close(timeout=...)` and read the report instead.

## Privacy review

Run the audit corpus and inspect the report:

```bash
PYTHONPATH=packages python3 tools/privacy_audit.py --json-out privacy-audit.json
```

The report lists the event surfaces checked and any raw secret that survived.
A failed audit is a release blocker.
