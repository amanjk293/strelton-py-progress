# Session replay

Session replay records a bounded timeline of UI or request events so an error
can be reviewed with the actions that led to it. Replay is off by default. It
uses the same transport, redaction and consent boundaries as every other event.

## Enable replay

```python
import strelton

strelton.init(
    dsn="https://public@example.test/1",
    replays_session_sample_rate=0.1,
    replay_max_events=100,
    replay_max_bytes=256 * 1024,
)
```

`replays_session_sample_rate` samples sessions. A value of `0.1` records about
one session in ten. `replays_on_error_sample_rate` starts a replay when an
exception is captured even if session sampling did not select the session.

Environment variables are available for every option, for example
`STRELTON_REPLAYS_SESSION_SAMPLE_RATE`.

## Record events

```python
strelton.start_replay()
strelton.capture_replay_event({"type": "navigation", "path": "/checkout"})
strelton.capture_replay_event(
    {"type": "click", "selector": "#pay", "text": "Pay now"}
)
strelton.stop_replay()
```

`capture_replay()` accepts a full segment payload when an existing recorder
already produces replay data. `flush_replay()` forces the current segment
without ending the session.

## Bounds and masking

- `replay_max_events` bounds the number of events per segment.
- `replay_max_bytes` bounds the encoded segment size.
- `replay_segment_size` controls how many events are buffered before a segment
  is sent.
- `replay_mask_all_text=True` masks text values except structural keys.
- `replay_mask_all_inputs=True` masks form inputs.
- Sensitive key names, patterns and high-entropy values are filtered by the
  shared redactor.

Masking is applied when an event is recorded. Raw replay data is not retained.

## Error linking

When an exception is captured while a replay is active, the replay receives an
`error` entry with the captured event id. The replay id is also attached to the
exception event when the facade owns the recorder.

## What replay does not do

This SDK records replay data. It does not include a hosted replay player, DOM
snapshotting for browsers, or a cross-service session timeline. Those belong to
the ingest product.
