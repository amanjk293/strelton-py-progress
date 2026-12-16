# Compliance notes

- GDPR/CCPA: `strelton.consent` records category consent; `set_consent` and
  `get_consent` expose it, and `STRICT_REGIONS` defaults to errors only.
- Data minimisation: the `strict` profile disables locals and source context.
- Subject access: event handlers can export or delete events before enqueue.
- Retention: `QuotaManager` carries the retention window for backend storage.
- Audit: `AuthStore.audit_log` records token scope checks.
- DPIA: the privacy impact report is produced by `strelton privacy-test`.
