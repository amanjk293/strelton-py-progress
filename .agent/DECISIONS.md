# Decisions

- 2026-12-23: The real product is `strelton/py` (mature v1.6.8 repo), cloned to
  /workspace/strelton-py. The WORKER mission runs on that codebase; the
  /workspace/project SDK is the bootstrap prototype kept as a scorecard harness.
  Fixes are committed locally and pushed to the owner-provided temp account repo
  `amanjk293/strelton-py-progress` (owner explicitly instructed push; agent.md
  R-11 otherwise forbids it).
- 2026-12-23: Never make a check easier. For redaction add only precise token
  families (glpat-, npm_, SG.*.*, sk-ant-, hf_) with no false-positive risk; keep
  the entropy detector and existing patterns unchanged.
- 2026-12-23: Built a self-driving daemon (.agent/pipeline.py) that polls both
  conversations through the Cloud API and re-wakes whichever has finished,
  resuming paused sandboxes. Default is infinite (PIPELINE_MAX_MINUTES=0).
  Stop with `touch .agent/PIPELINE_OFF`; self-heal by running
  `bash .agent/ensure_pipeline.sh` at the start of a worker turn.
