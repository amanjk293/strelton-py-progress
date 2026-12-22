# VERDICT (skeptical outside review)

Status: first pass done by the maintainer agent with real repros, not yet an
independent pass. An independent reviewer must redo this in a clean venv and
replace this file.

## 1. Data loss on Django outside WSGI factories (FIXED in 29f7ec2e)
Reproduce at 80b49d95:
  cd .agent/scorecard && PYTHONPATH=../../packages ../../.venv/bin/python \
    runner.py strelton django_app django_value
Result was `"events": []` - every Django error vanished for test clients,
runserver and custom entry points. Cause: install_django() only ran inside
the get_wsgi_application wrapper.

## 2. Unhandled errors marked handled (FIXED in 44b69bcd)
Reproduce at 398035c8: a Flask 500 emitted
  mechanism={"type": "framework", "handled": true}
so a crash looked like a deliberately caught error. Framework errors are now
handled=false and each exception value carries its own mechanism.

## 3. Redaction destroyed the stack trace (FIXED in 398035c8)
Reproduce at 80b49d95:
  PYTHONPATH=packages .venv/bin/python -c \
  "from strelton.core.redaction import redact; print(redact('full_dispatch_request'))"
Printed [Filtered]. Every function name of 20+ characters was erased.

## 4. No source lines on frames (FIXED in 398035c8)
Frames carried no context_line/pre_context/post_context unless
allow_source_context=True, so the UI showed a bare function name.

## 5. Still open: scorecard is narrow
35 planted failures, but locals, breadcrumbs, exception groups, asyncio,
threading, multiprocessing, huge payloads and 500-frame stacks are not
covered. Until they are, "35/35" means "35 narrow checks pass", nothing more.
Also unproven: the package installed from a wheel in a clean venv, and the
0.3us capture figure is enqueue-only, not end-to-end.
