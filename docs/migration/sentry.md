# Migrating from Sentry

Strelton ships an API facade for source-level migration:

```python
import strelton.compat.sentry_sdk as sentry_sdk

sentry_sdk.init(dsn="https://<key>@strelton.example.com/1")
sentry_sdk.capture_exception(exc)
```

The facade exposes the common `init`, `capture_exception`, `capture_message`,
`configure_scope`, `new_scope`, `set_tag`, `set_user`, `add_breadcrumb`,
`start_transaction`, `start_span`, `flush` and `close` names, maps the common
Sentry options, and provides the familiar integration class names. It is an
API facade, not a claim that Sentry's private wire protocol is implemented.

The recommended permanent path remains the clearly labelled, one-way source
importer:

```bash
strelton migrate from-sentry --root .
```

The preview lists every `sentry_sdk` reference and prints a unified diff. Nothing is written.

Apply the rewrite with:

```bash
strelton migrate from-sentry --root . --apply
```

Each changed file gets a `.strelton.bak` backup. The importer rewrites:

- `import sentry_sdk` to `import strelton`
- `import sentry_sdk as sentry` to `import strelton as sentry`
- `from sentry_sdk import init, capture_exception` to `from strelton import ...`
- `sentry_sdk.<name>` to `strelton.<name>`

The command exits non-zero and refuses to write a file when it finds surfaces with no Strelton equivalent:

- `sentry_sdk.integrations`
- `sentry_sdk.profiler`
- `sentry_sdk.metrics`
- `sentry_sdk.crons`
- `sentry_sdk.consts`

Review those call sites manually. For a staged rollout, keep the existing Sentry SDK active and send a second copy of telemetry through the [OpenTelemetry bridge](opentelemetry.md). That is a labelled dual-send migration, not a compatibility claim.
