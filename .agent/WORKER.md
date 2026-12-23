# WORKER — NEW MISSION

GOAL: Strelton's Python SDK beats every competitor on measured results.
Competitors: sentry-sdk, rollbar, bugsnag, honeybadger, ddtrace, newrelic,
elastic-apm, opentelemetry-sdk. Use each only for what it actually supports.

## PHASE 1: BUILD THE ARENA (no SDK changes until it runs)
In benchmarks/arena/, one command installs each SDK at a pinned latest version,
runs identical apps against a local fake collector (never real services), decodes
what each SDK actually sent and writes .agent/SCORES.md.
Apps: Django, Flask, FastAPI, Celery, asyncio, CLI script, AWS Lambda style.

## MEASURE
A. Capture: 100+ planted failures. Unhandled errors, threads, async tasks,
   background jobs, logging errors, chained and grouped exceptions, warnings,
   crashes at exit, fork, out of memory, timeouts, database and HTTP failures.
B. Debug value of each event: correct type, message, stack, source lines, safe
   locals, request, user, breadcrumbs, trace link, release, handled flag.
C. Grouping: same bug grouped together, different bugs kept apart.
D. Privacy: planted secrets leaked, and useful text wrongly masked.
E. Performance: import time, init time, capture p50/p99, request overhead,
   throughput, CPU, memory, bytes sent.
F. Reliability: loss and duplicates under network outage, slow server, rate
   limits, full disk, kill -9, fork and shutdown.
G. Developer experience: lines of code and seconds from install to first event,
   frameworks working with no manual setup, clarity of errors when misconfigured.

## FAIR PLAY
Same features on, same sampling, same work. Compare speed only when the events
carry comparable information. Run performance 10+ times and report the median
and spread. Publish losses as plainly as wins. Never special-case the arena,
weaken a check or remove a competitor's advantage.

## TARGETS
Best or tied on every measure in A to D and F. At least 20% better than
sentry-sdk in E. Fewer setup steps than any competitor in G.

## PHASE 2: CLOSE GAPS, FOREVER
1. Run the arena. List every measure where anyone beats Strelton.
2. Pick the biggest gap by user harm: wrong or missing data, then reliability,
   then privacy, then performance, then developer experience, then new features.
3. Write in .agent/NEXT.md: the number now, the target, and how you will get it.
4. Study how the winner achieves it. Learn the idea; never copy code.
5. Fix the whole gap end to end, not one edge of it. Redesign if needed.
6. Rerun tests and the arena. Keep the change only if the number improves and
   nothing else drops. Commit with before and after numbers.
7. Repeat.

## WHAT DOES NOT COUNT AS WORK
- A probe that shows behaviour is already fine. Note it in one line and move on.
- Tests that only pin existing behaviour, unless they guard a fix.
- Tiny consistency cleanups while any bigger gap is open.
- Running the full drill sweep after every small edit. Run targeted tests per
  change, and the full sweep before a commit that closes a gap.
If 3 tasks in a row move no number, stop that line of work and pick the next gap.

## WHEN EVERY TARGET IS MET
Make the arena harder: new failure types, frameworks, loads and competitor
releases. Then add features users need that no competitor does well.

Never publish, deploy or release. Never ask questions. Never end your turn.
Start with Phase 1 now.
