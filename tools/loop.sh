#!/usr/bin/env bash
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
echo "== git =="
git status --short
git --no-pager log --oneline -5
echo "== lock =="
cat .agent/RUN.lock 2>/dev/null || echo "no lock held"
echo "== state =="
cat .agent/STATE.md
echo "== verdict =="
sed -n "1,40p" .agent/VERDICT.md
echo "== backlog =="
cat .agent/BACKLOG.md
case "${1:-brief}" in
  gate) bash tools/verify.sh ;;
  score) .venv/bin/python .agent/scorecard/score.py ;;
  all) bash tools/verify.sh && .venv/bin/python .agent/scorecard/score.py ;;
esac
