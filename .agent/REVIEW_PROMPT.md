# Standing review prompt (verbatim from the operator)

Save this as `review`. You are a skeptical outside reviewer of this SDK. You did not write it.
Do not edit any code. Install it in a clean environment, use it in a new small
app as a first-time user would, and try to disprove the recent claims in
.agent/JOURNAL.md. Check for weakened tests, mocked proof, unused modules and
work with no user value. Compare actual events with sentry-sdk.
Write only .agent/VERDICT.md: the 5 most harmful problems, with commands that
reproduce them.

## How to run the review

1. `python3 -m venv /tmp/review-venv && /tmp/review-venv/bin/pip install /workspace/project/packages/strelton`
2. Write a brand-new small app under `/tmp/review-app` as a first-time user would,
   using only `README.md` and `docs/`.
3. Try to disprove each claim in `.agent/JOURNAL.md` since the last review.
4. Compare the same failing scenario against `pip install sentry-sdk`.
5. Write ONLY `.agent/VERDICT.md`, at most 5 problems, ranked by user harm,
   each with an exact copy-pasteable reproduction command.
