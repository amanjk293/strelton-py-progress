# RUM quickstart

Strelton accepts Sentry-compatible browser envelopes, so an existing browser
loader can send page loads, errors and replays to a Strelton DSN.

1. Create a public DSN with a `bra_pub_` key.
2. Configure the browser loader with that DSN and `tracesSampleRate`.
3. Send a test page load:

```js
Sentry.init({
  dsn: "https://bra_pub_example@ingest.strelton.invalid/1",
  tracesSampleRate: 0.1,
  replaysSessionSampleRate: 0.0,
});
Sentry.captureMessage("rum smoke test");
```

4. Confirm the request in `strelton doctor` or your ingest dashboard.
5. Keep `replaysSessionSampleRate` at `0` until you have a privacy review.

The server accepts `application/x-sentry-envelope` with `X-Sentry-Auth` and
`Authorization: Bearer` headers. Browser keys are public; never use
`bra_live_` keys in a browser.
