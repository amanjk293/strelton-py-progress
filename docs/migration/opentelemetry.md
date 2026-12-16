# Migrate from OpenTelemetry

Strelton emits W3C `traceparent` headers and accepts incoming trace context.
Keep your OpenTelemetry exporter or point the OTLP collector at a
Strelton-compatible ingest. Use `strelton.start_span` and
`strelton.start_transaction` for manual instrumentation.
