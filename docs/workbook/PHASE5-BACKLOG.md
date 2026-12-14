# Phase 5 backlog

Status: proposed. No Phase 5 implementation has started. The release gate for
1.4.1 remains the current baseline.

## Themes

| Id | Theme | Why now | Priority |
|---|---|---|---|
| P5-01 | Remote configuration in `init` and tracing | The remote-config module exists, but it is not part of the normal startup path | P0 |
| P5-02 | Free-threaded and subinterpreter validation | The current concurrency evidence covers the GIL build only | P0 |
| P5-03 | Staging runs for AI provider adapters | Real-package tests prove patching, not provider behaviour under load | P1 |
| P5-04 | Broader cloud and data-platform integrations | The adapter surface is broad but uneven across managed data services | P1 |

## P5-01 — Wire remote configuration into init and tracing

Goal: make signed remote configuration a first-class startup input without
weakening the local defaults or the zero-dependency core.

Work items:

- load and verify the signed bundle before instrumentation starts;
- apply sampling, filters and feature flags from the bundle to tracing and
  event delivery;
- expose the resolved configuration and its source in `get_init_diagnostics()`;
- keep a local kill switch and a documented last-known-good fallback;
- emit one redacted configuration-change event with bundle id, not contents;
- add drills for bad signature, expired bundle, schema mismatch, offline start
  and rollback.

Acceptance criteria:

- `init` remains under the import and startup budgets with remote config
  enabled;
- a failed bundle never raises into the host application;
- the same bundle produces the same effective settings across processes;
- no remote value reaches `eval`, dynamic imports, or unvalidated field names.

## P5-02 — Free-threaded and subinterpreter validation

Goal: prove the SDK is safe on CPython free-threaded builds and isolated
subinterpreters, not only on the GIL build.

Work items:

- run the existing concurrency and transport drills on a free-threaded
  interpreter;
- add a subinterpreter drill using `interpreters` where available;
- audit module-level state, locks, atexit hooks and background threads for
  per-interpreter ownership;
- verify fork, thread, asyncio and interpreter-shutdown behaviour;
- add CI coverage for the supported free-threaded and subinterpreter versions.

Acceptance criteria:

- no cross-interpreter event leakage or shared mutable global state;
- no deadlock or lost flush during interpreter shutdown;
- import, memory and capture budgets are recorded for each interpreter mode;
- unsupported modes fail closed with a clear diagnostic.

## P5-03 — Staging runs for AI provider adapters

Goal: move from structural patching tests to controlled provider runs.

Work items:

- define a staging matrix for OpenAI, Anthropic, Gemini, Cohere, Mistral,
  Groq, LiteLLM, Ollama, Together, Fireworks and vLLM;
- use short-lived staging credentials and a fixed prompt corpus;
- record latency, token usage, cost events, retries, streaming and error
  mapping per provider;
- keep prompt and response content out of telemetry by default;
- run a nightly smoke subset and a pre-release full subset;
- publish a pass/fail matrix with provider and adapter versions.

Acceptance criteria:

- every supported provider has at least one real staging run;
- cost and token events reconcile with provider-reported usage;
- no adapter captures prompt or response content without explicit consent;
- provider failures degrade to metadata-only error events.

## P5-04 — Broader cloud and data-platform integrations

Goal: close the largest managed-platform gaps without turning the core into an
integration bundle.

Work items:

- add real-package coverage for Kafka, Snowflake, BigQuery, Redshift,
  Databricks, dbt and managed Airflow;
- add AWS, Azure and GCP serverless and queue variants beyond the current SQS,
  Pub/Sub and Service Bus paths;
- add Kubernetes workload, job and event telemetry beyond pod health;
- add service-mesh and gateway trace-context extraction where the protocol
  allows it;
- keep each integration in its optional extra and its own CI job.

Acceptance criteria:

- each new adapter has a real-package test and a drill;
- missing clients skip cleanly and report through the integration registry;
- no new runtime dependency enters the core wheel;
- provider-specific fields stay behind a shared, validated event schema.

## Sequencing and owner decisions

1. P5-01 first, because it changes startup and tracing behaviour.
2. P5-02 in parallel with P5-01, because it constrains global state.
3. P5-03 after the 1.5 transport and configuration surface is stable.
4. P5-04 continuously, one provider family per release.

Owner decisions required before implementation:

- which remote-config signature and bundle format is authoritative;
- which free-threaded and subinterpreter versions are supported;
- which staging providers have approved credentials and spend limits;
- which cloud platforms are release-blocking for 1.5.

## Exit criteria for Phase 5

- remote configuration is verified, observable and fails closed;
- free-threaded and subinterpreter support is drilled or explicitly unsupported;
- AI adapters have reproducible staging evidence;
- the new platform integrations pass real-package CI;
- the scorecard, reference docs and release records are updated in the same
  wave.
