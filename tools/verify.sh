#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
python3 tools/secret_scan.py packages tests tools README.md CLAIMS.md AUDIT_*.md
python3 tools/conformance.py
uv run --with ruff ruff check .
uv run --with mypy mypy packages/strelton
PYTHONPATH=packages:. uv run --with pytest --with requests --with httpx pytest -q
