# Assumptions

- `D1`: all 17 README frameworks must have native tests. If one cannot install, mark it Experimental with the exact pip/runtime error.
- `D2`: version target is `1.5.0rc1`. TestPyPI only when credentials already exist. No real PyPI publish and no tags until the user says `PUBLISH <version>`.
- `D3`: one draft PR is allowed. No merge, no default-branch push, no force-push, no branch deletion.
- `D4`: oldest versions are computed from PyPI release dates and installability, never guessed.
- `D5`: Strelton Local MVP uses SQLite, one process, built-in UI, grouping, and Slack/email/webhook alerts. Kafka/ClickHouse is design only.
- `D6`: other-language SDKs, SOC 2, pricing, partnerships, hiring and legal are EXTERNAL.
- A test is DONE evidence only when it was run in a clean virtualenv.
- Performance gates are relative to the 2026-12-13 audit: exception 0.0572 ms, message 0.0309 ms, import 0.964x.
