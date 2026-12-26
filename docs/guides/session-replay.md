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

- `replay_max_events` bounds the events buffered per segment; overflow is
  discarded and counted in `stats()["replay"]["dropped"]`.
- `replay_max_bytes` bounds the encoded segment size.
- `replay_segment_size` controls how many events are buffered before a segment
  is sent.
- `replay_mask_all_text=True` masks text values except structural keys.
- `replay_mask_all_inputs=True` masks form inputs.
- Sensitive key names, patterns and high-entropy values are filtered by the
  shared redactor.

Masking is applied when an event is recorded. Raw replay data is not retained.

## Error linking

When an exception is captured while a replay is active, the two events point at
each other: the replay segment receives an `error` entry carrying the exception's
`event_id`, and the exception event carries the replay's `replay_id`. That is
what lets a UI go from an error to the actions that led to it.

`replays_on_error_sample_rate=1.0` starts the replay at the moment of capture, so
the exception event carries the id of a replay that began with it.

## Reading the counters

`strelton.stats()["replay"]` reports the recorder: `active`, `replay_id`,
`segments`, `events`, `buffered`, `buffered_bytes`, `dropped` and `sample_rate`.
The key is always present; with replay off it shows `active: False` and
`sample_rate: 0.0`.

`dropped` is the one to watch. `replay_max_events` caps the events held in one
segment buffer, so with `replay_segment_size=10, replay_max_events=2`, six
recorded events leave `events: 2, dropped: 5` - the recorder does not queue the
overflow, it discards it. Raise `replay_max_events` or send smaller segments if
that matters, and alert on `dropped` rather than assuming the recording is
complete.

## What replay does not do

This SDK records replay data. It does not include a hosted replay player, DOM
snapshotting for browsers, or a cross-service session timeline. Those belong to
the ingest product.
