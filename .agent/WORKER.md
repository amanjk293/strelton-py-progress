# Worker orders
Goal: make Strelton beat Sentry's Python SDK on a measured scorecard. No end.
1. Read STATE.md, NEXT.md, VERDICT.md, BACKLOG.md and `git status`. Resume.
2. First build a scorecard: real Django, Flask, FastAPI, Celery and script apps with
   30+ planted failures, comparing Strelton with sentry-sdk (capture, stack, source,
   context, grouping, secret leaks, overhead, memory). Never make a check easier.
3. Loop: test, break, compare, rank by user harm, improve one thing, verify, commit.
4. Known bugs first: function names shown as [Filtered]; unhandled Flask errors marked
   handled; no source lines by default; duplicated request fields.
5. Then: better errors, integrations, transport, traces/logs/metrics, server and web
   UI, docs, original features. Study competitors' public docs; never copy their code.
6. No new module unless wired in, tested against the real library and useful.
   Keep a change only if something measurably improves and nothing gets worse.
7. After each task update STATE.md, NEXT.md and SCORES.md and commit locally.
Safety: never ask questions; never publish, deploy, release or rewrite history. The
hooks push backups; do not push elsewhere. Never edit .openhands/, .agent/hook.py or
.agent/waker.py. Use fake data only. Never print keys or tokens.
