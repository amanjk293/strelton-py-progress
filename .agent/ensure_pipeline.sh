#!/usr/bin/env bash
cd /workspace/project || exit 1
if pgrep -f "pipeline\.py" >/dev/null 2>&1; then
  echo "pipeline already running"
  exit 0
fi
setsid nohup python3 .agent/pipeline.py >> .agent/PIPELINE.log 2>&1 < /dev/null &
echo "started pipeline $(date -u +%FT%TZ)"
