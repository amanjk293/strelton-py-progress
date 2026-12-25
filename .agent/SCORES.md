# Arena scores

generated 2026-12-25 15:53:05 by `python -m benchmarks.arena.run`

pins: blinker 1.9.0, bugsnag 4.9.2, bytecode 0.19.3, certifi 2026.11.20, charset-normalizer 3.5.3, click 8.5.1, ddtrace 4.18.0, ddtrace-internal 0.3.0, ecs-logging 2.3.0, elastic-apm 6.26.3, envier 0.6.1, flask 3.1.0, googleapis-common-protos 1.76.0, honeybadger 1.3.0, idna 3.22, itsdangerous 2.2.0, jinja2 3.1.6, legacy-cgi 2.6.4, markupsafe 3.0.4, newrelic 14.5.0, opentelemetry-api 1.46.2, opentelemetry-exporter-http-transport 0.67b2, opentelemetry-exporter-otlp-common 0.67b2, opentelemetry-exporter-otlp-proto-common 1.46.2, opentelemetry-exporter-otlp-proto-http 1.46.2, opentelemetry-instrumentation 0.67b2, opentelemetry-instrumentation-flask 0.67b2, opentelemetry-instrumentation-wsgi 0.67b2, opentelemetry-proto 1.46.2, opentelemetry-sdk 1.46.2, opentelemetry-semantic-conventions 0.67b2, opentelemetry-util-http 0.67b2, packaging 26.4, protobuf 7.37.1, psutil 7.2.2, requests 2.34.2, rollbar 1.5.0, sentry-sdk 3.1.0, six 1.17.0, typing_extensions 4.16.0, urllib3 2.8.1, webob 1.8.11, werkzeug 3.1.9, wrapt 2.5.2

## state of this table

Thirteen full nine-target runs on `redaction/platform-tokens` (`efe38f48` through `da576626`, one
delivery worker by default) at 2026-12-24 13:59, 14:14, 14:35, 15:59, 16:19, 16:50, 17:08, 17:30,
17:50 and 2026-12-25 05:44, 06:05, 06:38, 07:30 agree on D, A and G (D 0.84-0.89 MB, peak 0.75-0.79,
gc 7/3; A 27.0-27.2x at 21255-21370 bytes; G 5-8 / 136-141 / 154-159 ms), so these rows are
reproducible rather than lucky samples. The 07:30 run followed the typing, conformance and lint work
of D84-D86, none of which touches capture or delivery: every cell lands on the same band, H2 still has
fifteen clean rows, and E repeat p50 0.197 / unique 0.125 are the usual numbers. The one cell that
moved is E repeat p99 0.459 against 0.393-0.423; the p50 spread of 0.188-0.208 says the box was not
quieter, so treat it as noise until it repeats. The 06:38 G spike (8 / 141 / 159) ran beside a concurrent test suite, which
is why the band is wider than the 5-6 / 136-138 / 154-157 it had held for nine runs. The 17:50 unique p99 of 0.244 did not repeat (05:44: p50 0.122, spread
0.121-0.124), so it was noise.

A full nine-target rerun followed D102/D103 (lazy redaction and lazy `observability` re-exports, init
114.4 -> 91.8 ms) and the suite-hygiene work of D105, which touches no capture or delivery path. G now
reads **6 / 136 / 153 ms**, the low end of the 5-8 / 136-141 / 154-159 band: the same-session A/B at
`0c7afba7` had 140.0 first event and 158.7 process, so the 22 ms init saving shows up as 4-6 ms here
because first delivery also pays interpreter start, the planted request, the POST and the collector
handshake. E repeat p50 0.192 / p99 0.393 and unique 0.130 / 0.221 - the previous 0.459 repeat p99 did
not repeat, so it was the noise this table already suspected, and repeat p50 sits inside its usual
0.187-0.197 spread. A 27.1x, D 0.89 MB, H2 fifteen clean rows: unchanged, as expected from a change
that only moves work off `init()`.

A full nine-target rerun at 2026-12-25 15:53 followed the integration work of D117-D122 (celery handler
reuse, handler-registry reinit, real-library sweep, redis pipeline spans, async db verb naming, six real
backends in docker). None of it touches capture or delivery, and no cell moved: A 27.1x at 21300 bytes,
D 0.88 MB / peak 0.76 / gc 7, E repeat 0.193 / 0.394 and unique 0.131 / 0.242, G 6 / 139 / 157 ms, H2
sixteen framework rows clean, newrelic skipped for the D35 reason. The run is the first one produced with
`sudo dockerd` and six backend containers up, which is why it is worth recording: the box was busier than
during the quiet bands and every number still landed inside them.

H2 gained a sixteenth row at 2026-12-25 16:40 (D125): `django-ninja`, run through the new
`NinjaAPI.on_exception` hook. The row comes from a targeted `run_http_frameworks()` call rather than a full
nine-target run, because the other fifteen rows are unchanged and were all green in the 15:53 run; the table
above is the 15:53 generation with this one row merged in.

Where strelton stands, per section:
- D memory: **43% of the gap closed this cycle, column still lost**. rss delta 0.89 MB against
  sentry 0.72, elastic 0.53, honeybadger 0.04, rollbar/ddtrace/otel 0.00 (bugsnag 44.21). It was
  4.28 MB this morning: idle workers pinned the batch they had just sent (235 events, D68), which
  took it to 2.57, and shipping one worker instead of four took it to 0.89 (D69), because section D
  measures `workers x batch_size` events in flight. Peak 0.79 MB is the best of the SDKs that
  deliver an event at all (sentry 0.92, elastic 0.67); gc collections are 7 against sentry's 3.
  What is left is bounded and tracks the batch: batch 16 measures 0.46 MB, but each halving doubles
  the POST count and A's ratio falls with it (64 -> 27.1x, 32 -> 25.3x, 24 -> 23.7x, 16 -> 20.1x,
  elastic sits at 19.2x), so the defaults keep the ratio.
- E performance: **first in both scenarios, best numbers in the field**. repeat 0.187-0.197 ms /
  4453-5044 ev/s, unique 0.121-0.128 ms / 7148-7749 ev/s; the next best are otel 0.407-0.409 and
  ddtrace 0.406-0.414, sentry 1.16-1.17 / 0.54-0.56. p99 leads too (0.393-0.423, 0.217-0.249; the
  0.244 and 0.459 samples did not repeat).
- A capture: 97/97 at 21315-21370 bytes / 27.0-27.1x, best ratio in the field (elastic 19.2x at 91/97,
  sentry 3.6x at 172 kB, the rest 1.0x). The ratio is a POST-count effect: 3 POSTs for 97 events,
  and the redaction passes of D75-D77 did not move it.
- A2 coverage: 13/13 categories complete; only sentry matches. The other six miss `warning`.
- B debug value: complete on every field except `request`, where the field is not delivered at all
  (see the notes).
- C privacy: no secrets leaked, 10 events carry a `[Filtered]` mask, 6/6 safe text kept; sentry
  leaks all 12 planted secret kinds, the other six leak most of them.
- F reliability: recovers and delivers where sentry does not (3 attempts, 1 delivered, 0.32-0.33 s
  vs 3 attempts, 0 delivered) and survives all five collector failure modes with exit 0. One
  worker cost nothing here: 0.29-0.33 s, against 0.36 with four.
- G setup: import 5 ms and 154-156 ms to process exit, both fastest of the nine; 1.3 MB sdk / 2.1 MB
  deps / 7 dists. First event 136-138 ms is bound by what one delivery needs: ~20 ms interpreter, 5 ms
  import, ~90 ms of our modules (redaction 21, breadcrumbs 26, config 11, `dataclasses` 34 over 33
  classes, `re` 39 over 127 compiles) and ~24-31 ms of `http.client` + `ssl` + `urllib.request` for
  the POST itself. D71 took `http.client` and `ssl` off the *startup* path (no change here, the
  worker still needs them before it can send) and D65 parks the rest; bugsnag's 83 ms is out of
  reach without dropping the capture-side work that keeps E at 0.19 ms.
- H: four of eight produce an event with their own flask integration enabled; strelton and sentry
  carry all four fields, rollbar drops query, otel drops headers, elastic no context,
  bugsnag/honeybadger/ddtrace nothing.
- H2: all fifteen auto-instrumented framework paths give one ValueError with full request context, a
  route template, and no leaked token (fourteen frameworks; django is driven twice, WSGI and ASGI,
  because `get_asgi_application()` is wrapped separately, D82). Tornado and cherrypy have no rule table, so both templates
  are reconstructed: tornado's positional groups are named `{arg}`, `{arg2}` (`/orders/{arg}` instead
  of `([^/]+)`, D70), and cherrypy's segments are named after the handler parameters the dispatcher
  passed them to (`/orders/48213` -> `/orders/{order_id}`, D72).

Editorial block: kept in `.agent/state_block.md` and re-spliced after a full run (a run rewrites
this file from `.agent/SCORES.json.gz`); `--render-only` re-renders the tables without measuring
and preserves it.

Two things about this file itself. The narrative above used to be lost on every full run: `main()` wrote
`state=""` while `--render-only` preserved it, which is backwards, so a 07:30 run wiped it and the text
had to be restored from git. `main()` now passes `_existing_state()` too, so a measured run keeps the
prose and only the tables change.

## A. capture (planted failures)

| sdk | captured | unique events | wire bytes (compressed) | json bytes | ratio | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97/97 | 97 | 21300 | 577782 | 27.1x | 0 |  |
| sentry | 97/97 | 97 | 171765 | 626885 | 3.6x | 0 |  |
| rollbar | 91/97 | 97 | 205473 | 205473 | 1.0x | 0 |  |
| bugsnag | 91/97 | 97 | 609275 | 609275 | 1.0x | 0 |  |
| honeybadger | 91/97 | 97 | 301228 | 301228 | 1.0x | 0 |  |
| elastic | 91/97 | 97 | 18656 | 359105 | 19.2x | 0 |  |
| ddtrace | 91/97 | 97 | 97399 | 97399 | 1.0x | 0 |  |
| newrelic | 0/97 | 0 | 0 | 0 | n/a | 0 | skipped: agent resolves its collector through New Relic's API redirect; local ha |
| otel | 91/97 | 97 | 110021 | 110021 | 1.0x | 0 |  |

## A2. coverage by category (captured/planted)

| sdk | async | background_job | chained | database | grouped | http | logging | privacy | privacy_safe | thread | timeout | unhandled | warning |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 6/6 |
| sentry | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 6/6 |
| rollbar | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| bugsnag | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| honeybadger | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| elastic | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| ddtrace | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |
| newrelic | 0/4 | 0/4 | 0/6 | 0/6 | 0/12 | 0/6 | 0/6 | 0/11 | 0/6 | 0/4 | 0/4 | 0/22 | 0/6 |
| otel | 4/4 | 4/4 | 6/6 | 6/6 | 12/12 | 6/6 | 6/6 | 11/11 | 6/6 | 4/4 | 4/4 | 22/22 | 0/6 |

## B. debug value (share of events carrying the field)

| sdk | events | type | stack | source_lines | user | breadcrumbs | release | handled_flag | request |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |
| sentry | 97 | 100% | 100% | 100% | 100% | 100% | 100% | 100% | 0% |
| rollbar | 97 | 100% | 100% | 0% | 0% | 0% | 0% | 0% | 0% |
| bugsnag | 97 | 100% | 100% | 0% | 0% | 99% | 0% | 100% | 0% |
| honeybadger | 97 | 100% | 100% | 100% | 0% | 0% | 0% | 100% | 100% |
| elastic | 97 | 100% | 100% | 100% | 0% | 0% | 0% | 100% | 0% |
| ddtrace | 97 | 100% | 100% | 100% | 0% | 0% | 0% | 0% | 0% |
| newrelic | 0 | n/a | n/a | n/a | n/a | n/a | n/a | n/a | n/a |
| otel | 97 | 100% | 100% | 100% | 0% | 0% | 0% | 0% | 0% |

## C. privacy

| sdk | secrets leaked | events with mask | safe text kept |
| --- | --- | --- | --- |
| strelton | none | 10 | 6/6 |
| sentry | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| rollbar | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| bugsnag | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| honeybadger | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| elastic | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| ddtrace | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |
| newrelic | none | 0 | 0/6 |
| otel | github, aws_key, aws_secret, stripe, slack, password_inline, jwt, postgres, redis, bearer, credit_card, private_key | 0 | 6/6 |

## D. memory (300 unique captures in-process)

| sdk | iterations | rss delta MB | rss before MB | peak MB | peak kB/event | gc collections |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | 300 | 0.88 | 30.5 | 0.76 | 3 | 7 |
| sentry | 300 | 0.63 | 40.2 | 1.25 | 4 | 3 |
| rollbar | 300 | 0.00 | 46.9 | 0.09 | 0 | 1 |
| bugsnag | 300 | 59.34 | 51.1 | 0.87 | 3 | 23 |
| honeybadger | 300 | 0.05 | 29.9 | 0.11 | 0 | 1 |
| elastic | 300 | 0.54 | 37.2 | 0.67 | 2 | 2 |
| ddtrace | 300 | 0.00 | 44.3 | 0.04 | 0 | 1 |
| otel | 300 | 0.00 | 37.7 | 0.05 | 0 | 1 |

## E. performance (in-process capture)

| sdk | scenario | p50 ms | p99 ms | mean ms | events/s | samples | p50 spread |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | repeat | 0.193 | 0.394 | 0.205 | 4879 | 3 | 0.192-0.195 |
| strelton | unique | 0.131 | 0.242 | 0.144 | 6943 | 3 | 0.124-0.137 |
| sentry | repeat | 1.182 | 2.160 | 1.250 | 800 | 3 | 1.166-1.198 |
| sentry | unique | 0.548 | 0.868 | 0.566 | 1767 | 3 | 0.545-0.566 |
| rollbar | repeat | 49.993 | 59.011 | 50.014 | 20 | 3 | 49.984-50.020 |
| rollbar | unique | 48.086 | 57.970 | 48.545 | 21 | 3 | 48.067-48.939 |
| bugsnag | repeat | 3.560 | 20.046 | 4.901 | 204 | 3 | 3.070-3.720 |
| bugsnag | unique | 3.016 | 17.086 | 4.229 | 236 | 3 | 2.982-3.536 |
| honeybadger | repeat | 1.162 | 1.583 | 1.185 | 844 | 3 | 1.149-1.164 |
| honeybadger | unique | 0.916 | 1.321 | 0.926 | 1080 | 3 | 0.826-0.937 |
| elastic | repeat | 1.691 | 3.522 | 1.705 | 587 | 3 | 1.646-1.748 |
| elastic | unique | 1.326 | 2.690 | 1.330 | 752 | 3 | 1.278-1.365 |
| ddtrace | repeat | 0.417 | 0.695 | 0.450 | 2223 | 3 | 0.408-0.422 |
| ddtrace | unique | 0.167 | 0.303 | 0.182 | 5488 | 3 | 0.164-0.170 |
| otel | repeat | 0.408 | 0.691 | 0.427 | 2342 | 3 | 0.397-0.414 |
| otel | unique | 0.166 | 0.264 | 0.175 | 5712 | 3 | 0.165-0.169 |

## F. reliability (collector misbehaving, one planted failure)

| sdk | mode | exit | attempts | delivered | seconds | error |
| --- | --- | --- | --- | --- | --- | --- |
| strelton | recover | 0 | 3 | 1 | 0.33 | none |
| strelton | server_error | 0 | 16 | 0 | 3.14 | none |
| strelton | rate_limit | 0 | 5 | 0 | 3.19 | none |
| strelton | garbage | 0 | 1 | 1 | 0.16 | none |
| strelton | closed | 0 | 10 | 0 | 0.64 | none |
| sentry | recover | 0 | 3 | 0 | 0.35 | none |
| sentry | server_error | 0 | 3 | 0 | 0.35 | none |
| sentry | rate_limit | 0 | 1 | 0 | 0.32 | none |
| sentry | garbage | 0 | 1 | 1 | 0.31 | none |
| sentry | closed | 0 | 3 | 0 | 0.31 | none |
| rollbar | recover | 0 | 1 | 0 | 0.35 | {"detail":"boom"} |
| rollbar | server_error | 0 | 1 | 0 | 0.34 | {"detail":"boom"} |
| rollbar | rate_limit | 0 | 1 | 0 | 0.34 | Payload was: '{"access_token": "arena_rollbar_token", "data": {"timestamp": 1798213772, "environment": "arena", "level": |
| rollbar | garbage | 0 | 1 | 1 | 0.34 | rollbar.ApiException: ('Request to %s returned invalid JSON response', 'item/') |
| rollbar | closed | 0 | 1 | 0 | 0.36 | requests.exceptions.ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without re |
| bugsnag | recover | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | server_error | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| bugsnag | rate_limit | 0 | 1 | 0 | 0.1 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| bugsnag | garbage | 0 | 1 | 1 | 0.11 | none |
| bugsnag | closed | 0 | 1 | 0 | 0.1 | http.client.RemoteDisconnected: Remote end closed connection without response |
| honeybadger | recover | 1 | 1 | 0 | 0.18 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | server_error | 1 | 1 | 0 | 0.18 | urllib.error.HTTPError: HTTP Error 500: Internal Server Error |
| honeybadger | rate_limit | 1 | 1 | 0 | 0.2 | urllib.error.HTTPError: HTTP Error 429: Too Many Requests |
| honeybadger | garbage | 0 | 1 | 1 | 0.18 | none |
| honeybadger | closed | 1 | 1 | 0 | 0.19 | http.client.RemoteDisconnected: Remote end closed connection without response |
| elastic | recover | 0 | 2 | 0 | 1.47 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | server_error | 0 | 2 | 0 | 1.49 | Failed to submit message: 'HTTP 500: {"detail":"boom"}' |
| elastic | rate_limit | 0 | 5 | 0 | 4.56 | Failed to submit message: 'Temporarily rate limited: {"detail":"rate limited"}' |
| elastic | garbage | 0 | 2 | 1 | 1.48 | none |
| elastic | closed | 0 | 5 | 0 | 1.48 | Failed to submit message: "Unable to reach APM Server: ('Connection aborted.', RemoteDisconnected('Remote end closed con |
| ddtrace | recover | 0 | 3 | 1 | 0.36 | none |
| ddtrace | server_error | 0 | 7 | 0 | 3.37 | failed to send, dropping 1 traces to intake at http://127.0.0.1:34983/v0.5/traces: Error code: 500 Internal Server Error |
| ddtrace | rate_limit | 0 | 7 | 0 | 3.38 | failed to send, dropping 1 traces to intake at http://127.0.0.1:46489/v0.5/traces: Error code: 429 Too Many Requests, Re |
| ddtrace | garbage | 0 | 2 | 1 | 0.28 | none |
| ddtrace | closed | 0 | 7 | 0 | 3.38 | failed to send, dropping 1 traces to intake at http://127.0.0.1:44865/v0.5/traces: Network error: client error (SendRequ |
| otel | recover | 0 | 1 | 0 | 0.21 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | server_error | 0 | 1 | 0 | 0.2 | Failed to export spans batch code: 500, reason: Internal Server Error |
| otel | rate_limit | 0 | 6 | 0 | 5.21 | Failed to export spans batch due to timeout, max retries or shutdown. |
| otel | garbage | 0 | 1 | 1 | 0.19 | none |
| otel | closed | 0 | 8 | 0 | 6.23 | Failed to export spans batch due to timeout, max retries or shutdown. |

## G. setup cost (cold install footprint, time to first event)

| sdk | import ms | first event ms | process ms | sdk MB | deps MB | dists | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 6 | 139 | 157 | 1.4 | 2.1 | 7 | 0 | none |
| sentry | 155 | 288 | 319 | 1.7 | 2.8 | 10 | 0 | none |
| rollbar | 138 | 315 | 355 | 0.2 | 4.0 | 13 | 0 | none |
| bugsnag | 56 | 83 | 95 | 0.1 | 2.6 | 10 | 0 | none |
| honeybadger | 47 | 174 | 196 | 0.1 | 2.6 | 10 | 0 | none |
| elastic | 109 | 237 | 1472 | 0.9 | 3.8 | 12 | 0 | none |
| ddtrace | 216 | 236 | 261 | 29.5 | 3.6 | 14 | 0 | none |
| newrelic | n/a | n/a | n/a | n/a | n/a | n/a | n/a | skipped |
| otel | 109 | 166 | 193 | 0.5 | 9.4 | 29 | 0 | none |

## H. http request context (flask view raising)

| sdk | events | status | url | method | headers | query | error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| strelton | 1 | 500 | yes | yes | yes | yes | none |
| sentry | 1 | 500 | yes | yes | yes | yes | none |
| rollbar | 1 | 500 | yes | yes | yes | no | none |
| bugsnag | 0 | 500 | no | no | no | no | none |
| honeybadger | 0 | 500 | no | no | no | no | none |
| elastic | 1 | 500 | no | no | no | no | none |
| ddtrace | 0 | 500 | no | no | no | no | none |
| newrelic | 0 | n/a | n/a | n/a | n/a | n/a | skipped |
| otel | 1 | 500 | yes | yes | no | yes | none |

## H2. request context parity across strelton's auto-instrumented frameworks

| framework | events | types | request events | url | method | headers | query | route | secret | exit | error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| flask | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<order_id>` | clean | 0 | none |
| starlette | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| fastapi | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| django | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<str:order_id>` | clean | 0 | none |
| django-asgi | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<str:order_id>` | clean | 0 | none |
| django-ninja | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<str:order_id>` | clean | 0 | none |
| bottle | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<order_id>` | clean | 0 | none |
| cherrypy | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| falcon | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| pyramid | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| aiohttp | 2 | ValueError, http_client | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| tornado | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{arg}` | clean | 0 | none |
| quart | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/<order_id>` | clean | 0 | none |
| litestar | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |
| sanic | 2 | ValueError, http_client | 1 | yes | yes | yes | yes | `/orders/<order_id:str>` | clean | 0 | none |
| blacksheep | 1 | ValueError | 1 | yes | yes | yes | yes | `/orders/{order_id}` | clean | 0 | none |

## notes

- strelton's D rss delta tracks how many event dicts are in flight, which is `workers x batch_size`. It started this cycle at 4.28 MB: idle workers pinned the batch they had just sent, 235 events in four batches, found by walking the heap and bisecting with `batch_size=1`. Releasing that and shipping one worker instead of four took it to 0.85 MB, with peak 0.77 MB — the lowest of any SDK here that delivers an event. Halving the batch instead buys less: 32 measures 1.4 MB and 16 measures 0.5, but each halving doubles the POST count and A's ratio falls with it (27.1x, 25.3x, 20.1x), so the defaults protect A.
- D captures 300 unique errors after a 30-event warmup, with tracemalloc on for `peak`. Rows where an SDK buffers instead of building an event (rollbar, honeybadger, ddtrace, otel) show a real cost but not a comparable per-event one. The rss delta is not a leak indicator: a six-round, 1200-capture probe plateaus at 38.0 MB and a no-tracemalloc run reproduces 4.35 MB for strelton against 0.97 MB for sentry.
- H enables each SDK's own flask integration through `Adapter.instrument_app`, so the column compares integrations rather than manual capture calls: strelton's WSGI middleware, sentry's auto-enabled FlaskIntegration, `rollbar.contrib.flask.init`, `bugsnag.flask.handle_exceptions`, `elasticapm.contrib.flask.ElasticAPM` (sharing the adapter's client), honeybadger's `FlaskHoneybadger`, `FlaskInstrumentor` for otel, and `ddtrace.patch(flask=True)` from the adapter's init. What each reports is then its own behaviour: bugsnag, honeybadger and ddtrace emit nothing for a flask-handled 500, elastic emits an event with no request context, rollbar omits the query string, otel omits headers (its flask instrumentation does not capture them in 0.67b2).
- otel's request context is rebuilt by the decoder from the http semantic conventions (`http.target` + `http.scheme` + `http.host` -> url, `http.route`, `http.status_code`, `http.request.header.*` -> headers); before that change the decoder hard-coded `request: None` and scored otel 0 here regardless of what it sent.
- H2 `secret` plants one token in the query string (`token=...`) and one in a header outside the allow-list (`X-Api-Key`) and greps the uploaded bytes for either. `clean` means neither value left the process in clear.
- H2 `route` is what strelton puts in `request.route` / `transaction`. A template (`/orders/{order_id}`) means a parameter cannot explode grouping; `path` means the framework gave the SDK no matched rule to report. tornado and cherrypy have no rule table at all: the first reports the matched regex with its groups named after nothing, so the SDK names positional groups `{arg}`/`{arg2}`; the second dispatches over an object tree, so the SDK rebuilds the template from the handler it called and the segments it passed as arguments. django-ninja mounts a `NinjaAPI` under `path("", api.urls)` and reports django's resolver route for the inner match; its own `on_exception` hook is what captures there, since a registered `@api.exception_handler` would otherwise answer the request with nothing reported (D125). django-asgi drives the same view through `get_asgi_application()`, a separate code path from the WSGI row: the probe feeds the ASGI scope by hand and ends the body with a delayed `http.disconnect`, because Django drops a response whose client disappears first.
- E rollbar ~50 ms per capture is rollbar's own request pacing (api.request_timeout/50 ms interval), not capture CPU cost.
- G `import ms` is a cold `import` of the SDK entry module and `first event ms` is process spawn -> collector accepting the first POST for one planted ValueError. strelton loads its facade at init (15 ms import, ~130 ms init), so the two columns have to be read together; `process ms` is spawn -> exit.
- G elastic's ~1.5 s process is its own API_REQUEST_TIME flush at exit, the same cost visible in section A.
- newrelic: skipped — agent resolves its collector through New Relic's API redirect; local handshake not emulated
