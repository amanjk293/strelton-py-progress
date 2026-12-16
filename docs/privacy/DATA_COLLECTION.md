# Data collection

Strelton collects only what you enable. The default profile is `strict`.

| Category | Default | What is sent | How to disable |
| --- | --- | --- | --- |
| Errors | On | Exception type, message, stack frames, tags, context | `sample_rate=0` |
| Messages | On | Message text, level, tags, context | `before_send` |
| Breadcrumbs | On, 100 | Logs, HTTP, DB and navigation breadcrumbs | `max_breadcrumbs=0` |
| Traces | On, 10% | Span names, ops, durations, attributes | `tracing=False` or `traces_sample_rate=0` |
| Logs | On when captured | Message, level, attributes, trace ids | Do not call `capture_log` or filter with `before_send` |
| Metrics | On when captured | Name, value, unit, tags, exemplars | Do not call `strelton.metrics.*` |
| Profiles | Off | Stack samples, allocations | `profiling=False` |
| Replays | Off | DOM and interaction snapshots | `replay=False` |
| Source context | Off | Lines around stack frames | `profile="strict"` |
| Locals | Off | Allowlisted local variables | `profile="strict"` |

## Never collected by default

- Request or response bodies.
- Cookies, authorization headers and API keys.
- Local variables and source lines.
- Passwords, card numbers and email addresses are redacted by pattern.

## Turn everything off

```python
import strelton
strelton.init(dsn="...", sample_rate=0, tracing=False, max_breadcrumbs=0)
```

Or set `STRELTON_ENABLED=0`.

## Prove it

Run `strelton privacy-test` and `strelton verify`. The privacy report scans the
real serialized payload for a secret corpus and prints a SHA-256 digest and an
HMAC signature.

## DSN handling

The DSN contains an ingest key. Strelton never logs the full DSN; init failures
redact userinfo before writing a warning.
