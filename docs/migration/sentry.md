# Migrate from the Sentry Python SDK

`strelton` accepts the Sentry-shaped call names on purpose, so most code changes
are an import and an `init()`. Nothing here needs a bridge package.

## 1. Initialisation

```python
# before
import sentry_sdk
sentry_sdk.init(dsn="https://key@o0.ingest.sentry.io/1", traces_sample_rate=0.1)

# after
import strelton
strelton.init(dsn="https://key@ingest.example.com/1", traces_sample_rate=0.1)
```

Options that keep their Sentry spelling: `dsn`, `environment`, `release`,
`dist`, `debug`, `sample_rate`, `traces_sample_rate`, `traces_sampler`,
`max_breadcrumbs`, `before_send`, `before_send_transaction`,
`before_breadcrumb`, `before_send`, `event_scrubber`, `default_integrations`,
`integrations`, `server_name`, `send_default_pii`.

Options Sentry does not have, which are worth turning on during the move:

| Option | Why |
| --- | --- |
| `mode="thread"` (default) | Sending happens off the request path; `inline` is for tests. |
| `queue_dir="..."` | Disk spool, so a crash or SIGKILL does not lose queued events. |
| `redaction_enabled=True` (default) | Header, message and local scrubbing before serialisation. |
| `dedupe_window=60` | Repeat suppression with a count instead of N identical events. |
| `allowed_hosts=[...]` | Refuse to start against an unexpected collector. |
| `strict=True` | Unknown option names raise instead of warning. |

`init()` returns `True` when the client is active. A key or host that fails
validation disables the client, prints one line to stderr, and leaves the
process running — check `strelton.is_initialized()` or `strelton.init` return
value in your own health check.

## 2. Error reporting

| Sentry | Strelton |
| --- | --- |
| `sentry_sdk.capture_exception(exc)` | `strelton.capture_exception(exc)` |
| `sentry_sdk.capture_exception()` | `strelton.capture_exception()` (uses `sys.exc_info()`) |
| `sentry_sdk.capture_message("x")` | `strelton.capture_message("x")` |
| `sentry_sdk.flush(timeout=2)` | `strelton.flush(2.0)` |
| `sentry_sdk.new_scope()` / `push_scope` | `strelton.configure_scope()` |
| `sentry_sdk.add_breadcrumb(...)` | `strelton.add_breadcrumb(...)` |
| `sentry_sdk.start_transaction(...)` | `strelton.start_transaction(...)` |
| `sentry_sdk.start_span(...)` | `strelton.start_span(...)` |
| `sentry_sdk.init(dsn=..., integrations=[...])` | same argument, `strelton.init(integrations=[...])` |

`capture_exception` and `capture_message` return the event id, as Sentry does.

## 3. Scopes and context

```python
# before
with sentry_sdk.push_scope() as scope:
    scope.set_tag("tenant", tenant_id)
    scope.set_extra("order", order)
    sentry_sdk.capture_exception(exc)

# after
strelton.configure_scope(tags={"tenant": tenant_id}, extra={"order": order})
strelton.capture_exception(exc)
```

Per-call data is also accepted directly: `strelton.capture_exception(exc, tenant=tenant_id)`.

## 4. Filtering and scrubbing

`before_send(event, hint) -> event | None` keeps the Sentry signature: return
`None` to drop, return the event to keep it. Strelton runs its own redaction
before `before_send`, so a callback sees the scrubbed event:

```python
def before_send(event, hint):
    if event["exception"]["values"][0]["value"] == "card [Filtered]":
        return None
    return event
```

To drop whole exception types, set `STRELTON_IGNORE_ERRORS` (comma separated
names, for example `ZeroDivisionError,KeyboardInterrupt`). This is a process
setting rather than an `init()` argument, which is why the equivalent of the
common Sentry `before_send`-based ignore list is one environment variable
instead of a callback.

## 5. Integrations

Frameworks and libraries are detected when their package is installed; there is
no `sentry_sdk.integrations.django.DjangoIntegration()` object to import. To
turn one off, pass the name: `strelton.init(dsn=..., disabled_integrations=["celery"])`.
`strelton doctor` lists what was detected and what was skipped.

## 6. Behaviour that differs, on purpose

- **Zero runtime dependencies.** The transport is the standard library.
- **Bounded memory.** `max_queue` caps the in-memory queue; overflow either goes
  to the disk spool or is counted in `dropped` with a reason, never silently.
- **Delivered means accepted.** `flush()` returns a report with `delivered`,
  `dropped`, `drop_reasons` and `in_flight`, so "0.5 s flush" and "everything
  arrived" are separate facts you can assert on.
- **A rejected key is loud and self-healing.** The first HTTP 401/403 logs one
  warning and sets `health_reason="auth_rejected"`; the next accepted delivery
  clears it, so fixing the key needs no restart.

## 7. Verify the move

```bash
python -m strelton doctor        # config, key shape, host allowlist, integrations
python -m strelton send-event --dry-run   # one synthetic event, nothing leaves the box
```

Then compare `strelton.stats()` against the Sentry numbers you recorded before
the switch: `delivered`, `dropped`, `drop_reasons`, `queue_wait_p99_ms`.
