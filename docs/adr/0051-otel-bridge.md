# ADR-0051 — OpenTelemetry Bridge

Status: accepted
Date: 2026-12-13

## Context

Workbook P-065 and PCAP-T16 require an OpenTelemetry bridge.

## Decision

- `to_otel_span` converts a Strelton span mapping, or any object exposing `to_dict`, into an OpenTelemetry-shaped payload.
- Trace and span identifiers must be 32 and 16 hexadecimal characters. Parent and link identifiers are validated the same way.
- Timestamps become Unix nanoseconds; operation names map to OpenTelemetry span kinds; status names map to status codes.
- `OTelBridge` optionally calls a caller-supplied exporter, records exported and failed counts and never raises from `export`.
- A resource mapping is copied onto each payload.

## Consequences and limits

- The SDK does not depend on the OpenTelemetry packages.
- The bridge emits plain mappings; callers adapt them to their exporter SDK.
- Resource attributes are caller-supplied; there is no automatic service detection.
- Failed exports are counted and dropped, not retried.

## Update 2026-12-23 — what `export_to_otel` has to get right

Probing the tracer path against `opentelemetry-sdk` with an in-memory exporter showed the
payload was fine and the hand-off was not: every bridged span arrived with the wall clock as
its start time and a near-zero duration, `SPAN_KIND_INTERNAL` regardless of operation, and a
brand-new trace id, because the OTel API has no way to pin ids through `start_span`.

`export_to_otel` now passes `start_time`/`end_time` in nanoseconds, derives the span kind from
the operation (`http.server`, `websocket.server`, `rpc.server` → server; `http.client`, `rpc.client`,
`db`, `db.vector`, `scrapy` → client; `queue.publish` → producer; `queue.consume`, `queue.process`
→ consumer; `*.server`/`*.client` by suffix; everything else internal), and parents the bridged
span on the span it mirrors so the trace id and the original span id both survive. The parent
context has to carry a sampled `TraceFlags`, otherwise the SDK's parent-based sampler drops the
span and nothing reaches the exporter at all.
