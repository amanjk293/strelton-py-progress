#!/usr/bin/env bash
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
: "${GITHUB_TOKEN:?GITHUB_TOKEN is not set}"
URL="https://x-access-token:${GITHUB_TOKEN}@github.com/amanjk293/strelton-py-progress.git"
git push --quiet "$URL" HEAD:main HEAD:automation/loop || exit 1
echo "pushed $(git rev-parse --short HEAD) to main and automation/loop"
