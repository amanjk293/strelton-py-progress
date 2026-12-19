# Removed compatibility imports

Strelton 1.5.7 removed the vendor-specific Python compatibility shims. The wire
format remains compatible, but these Python imports no longer exist:

| Removed import | Replacement |
| --- | --- |
| `import strelton.compat.sentry_sdk` | `import strelton` |
| `from strelton.compat.sentry_sdk import capture_exception` | `from strelton import capture_exception` |
| `from strelton.compat.sentry_sdk import capture_message` | `from strelton import capture_message` |
| `from strelton.compat.sentry_sdk import init` | `from strelton import init` |
| `from strelton.compat.sentry_sdk.integrations.django import DjangoIntegration` | `from strelton.integrations import DjangoIntegration` |
| `from strelton.compat.sentry_sdk.integrations.flask import FlaskIntegration` | `from strelton.integrations import FlaskIntegration` |
| `import strelton.ops.migrate` | No replacement; the migration scanner was removed |

## Migration steps

1. Replace the compatibility import with the public Strelton import.
2. Keep the same DSN and options. The transport continues to emit the compatible
   envelope media type.
3. Remove calls to the old migration scanner. Use the migration guides in this
   directory for framework-specific setup.

If a dependency imports the removed module directly, upgrade that dependency or
vendor the small compatibility adapter in application code.
