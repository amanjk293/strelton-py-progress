# BACKLOG (ranked by user harm)

Ranking rule: data loss, secret leaks, host-app crashes, wrong data first;
then missing core features; then speed; then ease of use; then new features.

| # | Item | Evidence | Status |
|---|---|---|---|
| 1 | BUG-1 redaction mangles identifiers like `full_dispatch_request` | operator report | to verify |
| 2 | BUG-2 unhandled Flask error reported `handled: true` | operator report | to verify |
| 3 | BUG-3 no source lines around frames by default | operator report | to verify |
| 4 | BUG-4 request fields duplicated in event | operator report | to verify |
| 5 | No scorecard: no automated Strelton-vs-sentry-sdk comparison over 30+ planted failures | mission requirement | not started |
| 6 | Fresh-subagent review of every diff | mission requirement | not started |

Add new items only with evidence (a reproduction command or a failing test).
