
## 2026-12-22 06:30Z BUG-1 and BUG-3 fixed (commit 398035c8)
Reproduced with real code, then fixed:
- BUG-1 REPRODUCED. `Redactor().redact("full_dispatch_request")` returned
  `[Filtered]`: any 20+ character run of `[A-Za-z0-9+/_=-]` was treated as a
  high-entropy secret. Fixed by recognising word-like snake_case identifiers
  (`_looks_like_identifier`) and by exempting code-identifier keys
  (function/module/filename/abs_path/package/symbol/transaction/logger/
  culprit) from value scanning. Verified provider token shapes (GitHub, AWS,
  Slack, Stripe, Google, JWT, cards, SSN, email, Bearer) are still redacted.
- BUG-3 REPRODUCED. Frames had only abs_path/filename/function/in_app/lineno/
  module. `_CAPTURE_SOURCE` defaulted to False. Now default True; frames carry
  context_line, pre_context, post_context, redacted, cached per file revision
  (lru_cache on filename+mtime+size+lineno), opt out with
  allow_source_context=False.
- BUG-2 NOT reproduced as `handled: true`. Worse: `mechanism` is `{}` for
  every exception, so unhandled errors are not marked at all. Next task.
- BUG-4 REPRODUCED: client_ip, headers and query appear both at event top
  level and inside `request`.
- Found the gate was red at HEAD (mypy method-assign in frameworks_auto.py);
  fixed. Also found `uv pip install -e` yields a stale non-editable copy.
- Full suite: 525 passed, 55 skipped, 1 flaky failure
  (test_trace_cross_service, passes in isolation).
# JOURNAL (newest first)

## 2026-12-22 05:45Z Baseline
- Imported upstream master `80b49d95` (v1.6.7) into `/workspace/project`.
- Created the `.agent/` memory system: STATE, BACKLOG, DECISIONS, JOURNAL,
  BLOCKED, SCORES, VERDICT, REVIEW_PROMPT.
- Created the perpetual automation (hourly) so the mission restarts after any
  interruption, including a credit-limit reset.
- Next: verify the four known bugs with executable evidence.

No claims yet. Nothing has been measured in this workspace so far.
