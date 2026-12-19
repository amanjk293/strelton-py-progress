# Strelton and Sentry Python SDK

This page records an honest comparison as of Strelton 1.5.9. It is not a
general claim that one SDK is better for every team. Sentry has years of
production history, a hosted product and a very broad ecosystem. Strelton is a
small, pure-Python SDK with a local-first operations surface and strict
resource bounds.

## Local benchmark

The comparison document used 20,000 messages with 100 concurrent producers.
Strelton delivered the batch faster and used fewer bytes per event. That result
measures the local SDK and a local receiver; it does not measure a hosted
ingestion pipeline, a real network or a long-running production service.

To reproduce:

```bash
PYTHONPATH=packages python3 tools/benchmark.py --events 20000 --concurrency 100
```

## Where Strelton is stronger

- Zero runtime dependencies and a pure-Python install.
- Bounded queue, bounded spool, bounded attachment size and explicit drop
  counters.
- Immediate delivery for sparse traffic and batching under load.
- Local operations primitives: issues, alerts, dashboards, status pages,
  synthetic checks, anomaly detection, releases and audit records.
- Privacy-first defaults: deny-listed keys, pattern detection, entropy checks,
  consent categories and a runnable audit corpus.
- Crash files, fork handling and process-lifecycle hooks are built in.
- The whole release can be built, verified, attested and published from the
  repository.

## Where Sentry is stronger

- A mature hosted UI, issue workflow, ownership and team collaboration.
- A much larger integration catalogue and longer production history.
- Mobile, browser, native and game-engine SDKs under one product.
- Source-map processing, release health dashboards and alert routing at scale.
- Session replay, tracing and profiling are integrated into a hosted product.
- A large ecosystem of documentation, examples and third-party guides.

## Feature map

| Capability | Strelton 1.5.9 | Sentry Python 3.1.0 |
|---|---|---|
| Error capture and grouping | local grouping and issue store | hosted grouping and issue workflow |
| Transactions and spans | yes | yes |
| Breadcrumbs | yes, bounded and redacted | yes |
| Logs and metrics | yes, local stores | hosted product |
| Session replay | recorder with masking and error linking | hosted replay with rrweb |
| Profiling | local profiler and profiles | hosted continuous profiling |
| Alerts | webhook, Slack, Teams, Discord, email-style channels | hosted alert rules and routing |
| Releases and health | local release store | hosted release health |
| Framework adapters | broad pure-Python set | broad and long-tested set |
| Privacy controls | deny keys, patterns, entropy, consent, audit | mature controls and hosted policies |
| Dependencies | zero | more moving parts |
| Hosted product | not included | yes |

## Choosing

Choose Sentry when the team needs a hosted workflow, mobile and browser
coverage, source maps and a large integration catalogue today. Choose Strelton
when the SDK must stay small, bounded, dependency-free and local-first, or when
the team wants to own the ingestion and operations surface.

The honest summary is: Strelton wins on local cost, bounds and privacy
defaults; Sentry wins on ecosystem and product breadth.
