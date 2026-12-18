# 0099 — Remove cloud billing and payment modules

## Context

`strelton.cloud` was built as a backend/reference control plane for a hosted
product. Stage 4 added usage metering, quotas, overage pricing and invoices.
Stage 5 added persisted invoices, payment records and a signed payment webhook.
None of this is used by the SDK user-facing API, none of it sends data home,
and the project owner asked to remove it as unnecessary surface area.

## Decision

Remove `strelton.cloud.billing` and `strelton.cloud.payments` completely:

- Plan definitions move to `strelton.cloud.plans`, which keeps only the
  free/team/enterprise retention windows.
- Remove usage metering, quota decisions, overage pricing, invoices, payment
  records, the payment webhook, the `/usage`, `/invoice`, `/invoices` and
  `/payments/webhook` HTTP routes, and their OpenAPI entries.
- Drop the `usage`, `invoices` and `payments` SQLite tables. Existing databases
  keep those tables as unused data; no migration deletes user data.
- Remove `BillingLedger`, `UsageDecision`, `QuotaExceededError`, `sign_payload`,
  `payment_json` and `parse_payment_event` from the public cloud exports.
- Remove `--webhook-secret`, `STRELTON_CLOUD_WEBHOOK_SECRET` and the Kubernetes
  webhook secret example.

Regions, tenancy, ingest, audit, retention purge, export/delete, rate limiting
and deployment remain unchanged.

## Consequences

- The cloud API is smaller and has no financial or payment-provider code.
- Spec items that described cloud billing/payments are removed from the item
  audit rather than counted as implemented.
- A future hosted service that needs billing owns it outside this SDK.
- No public SDK behavior outside `strelton.cloud` changes, so the removal is
  safe for host applications under R-1.
