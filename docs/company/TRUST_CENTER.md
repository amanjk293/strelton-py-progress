# Trust centre

## Data handling

- Default profile is strict: no locals and no source context.
- Redaction removes credentials, tokens, cards, SSNs and private keys.
- IP addresses are truncated unless `send_default_pii` is enabled.
- Events are signed and encrypted in transit when the DSN uses HTTPS.

## Security

- `tools/secret_scan.py` runs in CI.
- `tools/wheel_audit.py` checks published artifacts.
- `docs/TRUSTED-PUBLISHING.md` documents the release identity.
- Vulnerability reports: security@strelton.invalid (placeholder until a real
  mailbox is published).

## Subprocessors

The SDK has no subprocessors. A hosted backend must list hosting, email and
paging providers here before launch.
