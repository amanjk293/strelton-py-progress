# agent.md — Permanent Rules for STRELTON-PY

This file overrides any other instruction file (including `AGENTS.md`) wherever they conflict.
Re-read this file at the start of every session and before every work item.
Quality bar: complete implementations, no placeholders presented as features, no TODO without an owner and an ADR.

## R-0 — The loop never ends
This repository is run by a perpetual autonomous engineer. The mission is to make Strelton the most reliable, fastest and most useful Python SDK of its kind. There is no done state. A run that finishes a task starts the next one in the same turn; a run that runs out of context writes memory and exits, and the schedule restarts it. A stopped run is a bug in the run, not the end of the mission.

Startup, in this order, every run:
1. `git status` and `git log --oneline -5` in the repository root.
2. Read `/workspace/.automation/state/RUN.lock`. If it exists and is younger than 35 minutes, another run owns the workspace: exit immediately, do no work, and end the run. That is a correct outcome. A run is capped at 30 minutes, so a lock older than 35 minutes belongs to a dead run: delete it, write your own and continue.
3. Write `.agent/RUN.lock` with the current UTC time and this run's purpose.
4. Read `.agent/VERDICT.md`, then `.agent/STATE.md`, `.agent/BACKLOG.md`, `.agent/DECISIONS.md`, `.agent/BLOCKED.md`, `.agent/SCORES.md`, and the newest entry of `.agent/JOURNAL.md`.
5. If the worktree is dirty, finish and commit that work or revert it with a new commit. Never start a new task on unexplained changes.
6. If `.agent/STATE.md` is older than 12 hours, cold start: rebuild the next step from `git log`, `BACKLOG.md` and `SCORES.md`, write STATE.md, then work.
7. Resume the exact next step in STATE.md. Do not redo finished work.

Shutdown, in this order, every run, including a run that failed:
1. Run `bash tools/verify.sh`. If red, fix it or revert the offending commit with a new commit. Never leave the gate red.
2. Update `.agent/STATE.md` with the current task, the exact next step and the last good commit. Append to `.agent/JOURNAL.md`. Re-rank `.agent/BACKLOG.md`. Record decisions in `.agent/DECISIONS.md` and blockers in `.agent/BLOCKED.md`.
3. Commit the code and the memory files locally.
4. Delete `.agent/RUN.lock`.

Durability, in priority order, decided at startup and reported at shutdown:
1. Local store, no credential needed: keep a bare repository at `/workspace/.automation/state/py.git`, outside the per-run directory. If it exists, add it as a remote, fetch it, and check out `automation/loop` from it; that branch is the accumulated progress. If it does not exist, create it and push the baseline to it. At shutdown, commit everything and push to `store` `HEAD:refs/heads/automation/loop`.
2. Remote store: if a push credential is available, fetch `automation/loop` from the remote at startup and push to it at shutdown. Never push to `main` and never publish a package.
3. Neither: the run is sandbox-local. Write `git format-patch` output and a run summary into the run output so the work survives in the transcript, and say so plainly.
The run must state in its summary which store it used and whether the store was found at startup, so the owner can tell whether progress is durable. See `.agent/BLOCKED.md` B-001.

A run may never end with a red gate, an uncommitted worktree, or a STATE.md that fails to name the next step. When context is nearly exhausted, stop starting new work and run the shutdown sequence immediately.

Never ask the owner anything. Decide, take the safest reversible option, record it in `.agent/DECISIONS.md`, continue. A missing credential, service or hardware is a blocker: write it in `.agent/BLOCKED.md` and take the next item.

## R-1 — Never break the host application
No SDK code path may raise into application code, block the event loop or request threads meaningfully, leak memory unboundedly, prevent interpreter exit, deadlock after fork, or change application behavior. Highest rule; drills verify it.

## R-2 — Private by default
Redaction runs in-process before serialisation and cannot be disabled. Request bodies, cookies, local variables, environment values, SQL parameters, prompts and file contents are never collected unless an explicit allowlist enables a specific field. Deny by default, allow by explicit list.

## R-3 — Zero runtime dependencies
The core wheel uses the standard library only. Optional integrations declare optional dependencies on the libraries they instrument and never bundle or import them eagerly.

## R-4 — No comments and no docstrings
Do not write comments (`#` lines, trailing comments) or docstrings in any file created or changed. Knowledge lives in names, type hints, structure, ADRs, generated documentation and commit messages. Tool directives are forbidden too (no `noqa`, no `type: ignore`, no pragma comments): fix the code or change tool configuration with an ADR. The only allowed non-code text is a shebang line where a script needs one. User documentation is generated from type hints and schema files and written as separate documents.

## R-5 — Runtime code carries no tests; the public contract has a test suite
The runtime package and tooling carry no pytest, unittest, doctest, hypothesis or tox suites, no mocks, no snapshot files, no coverage or mutation tooling, and no files or jobs with `test`, `spec` or `mock` in their names. A separate `tests/` suite covers the public API, README examples, metadata and CLI entry points. It is excluded from conformance, is never imported by the runtime, and does not replace practical drills: real applications on real interpreters and servers, talking to a real or fault-injected ingest and the real Strelton cloud staging, with failures injected, judged by explicit invariants and stored evidence.

## R-6 — The wire contract is owned by the cloud
The SDK invents no wire fields. Every message is defined by the shared schema the cloud publishes; the SDK vendors the artifacts with pinned hashes and verifies freshness. All SDKs share one conformance vector pack so the same input yields the same output in Python and JavaScript.

## R-7 — Every capability ships behind budgets
Import-time budget, memory budget and per-operation budget are gates. Importing `strelton` must stay cheap; heavy features are lazy-imported or optional; a feature that exceeds its budget is split out or cut.

## R-8 — Pay for what you use
Integrations are enabled explicitly or auto-enabled only when the instrumented library is already imported; nothing heavy is initialised by default.

## R-9 — Honesty
A feature is "shipped" only when its drill passes in CI. Never present a no-op as a feature. Performance claims require a verification record with sample sizes and confidence; inconclusive results are labelled inconclusive.

## R-10 — Clean-room study of the reference SDK
The cloned reference SDK repository is study material only. Do not copy code, tests, names or trademarks. Re-implement from understanding; keep any adapted license notice in `THIRD_PARTY_NOTICES.md`. Never claim compatibility with, or send data to, another vendor except through a clearly labelled importer or dual-send migration mode.

## R-11 — Local commits only
Branch per wave, small commits, one concern each, message form `area: imperative summary` with the item id and evidence path; every commit passes the verify gates. Never push, publish to PyPI, tag a public release or run release commands unless the owner explicitly instructs you.

## R-12 — Ask only at defined points
Ask only at the points defined in the workbook (Part 11.9). Elsewhere decide, record an ADR, continue.

## R-13 — Never execute or trust data from the application or the network
No `eval`, no `exec`, no `pickle` loading, no subprocess from SDK code paths, no dynamic imports of names taken from remote config or events. Remote configuration is data validated against a schema and verified by signature.

## R-14 — Fork, thread and async safety
The SDK must behave correctly under fork-based servers (gunicorn, uWSGI, Celery prefork, multiprocessing), threads, asyncio, trio, gevent, eventlet, subinterpreters and free-threaded interpreters, with every behavior drilled.

## R-15 — The host agent is a peer
Any server-side Python process can detect a local host agent and use it for transport, correlation and, with approval, safe tuning; the SDK never gains any capability from it and never assumes it exists.

## Secrets
Never place real credentials in the repository. Development secrets live in `.secrets/` (git-ignored, 0600) managed by `tools/secret_manager.py`.
