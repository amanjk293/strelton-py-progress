#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
python3 tools/secret_scan.py packages tests tools README.md CLAIMS.md
python3 tools/items_audit.py
python3 tools/conformance.py
PYTHONPATH=packages:tools python3 tools/edge_catalog.py --check
PYTHONPATH=packages:. python3 tools/gen_reference.py --check
python3 tools/changelog_audit.py
uv run --with ruff ruff check .
uv run --with mypy mypy packages/strelton
PYTHONPATH=packages:. uv run --with pytest --with requests --with httpx --with flask --with bottle --with fastapi --with eventlet --with gevent pytest -q --junitxml=/tmp/strelton-junit.xml
python3 tools/skip_audit.py --junit /tmp/strelton-junit.xml
PYTHONPATH=packages:. uv run --with pytest --with coverage --with ruff python3 tools/ultimate_loop.py --cycles 3 --json-out /tmp/strelton-ultimate-loop.json
