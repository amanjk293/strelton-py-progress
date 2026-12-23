#!/usr/bin/env python3
"""Runs on OpenHands events, whether or not the agent remembers anything."""
import json, os, subprocess, sys, time
from pathlib import Path

DIR = Path(__file__).resolve().parent
ROOT = DIR.parent

ORDERS = {
    "worker": "You are the WORKER. Never rest. Read .agent/WORKER.md, STATE.md, NEXT.md and "
              "VERDICT.md, then do the next task. Do not ask questions.",
    "heartbeat": "You are the HEARTBEAT agent. Never rest. Run `python3 .agent/waker.py pulse` "
                 "in the terminal with timeout 600, then follow .agent/HEARTBEAT.md.",
}

def git(*args, env=None):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                          timeout=90, env={**os.environ, **(env or {})}).stdout.strip()

def due(name, seconds):
    f = Path(f"/tmp/agent-{name}")
    if f.exists() and time.time() - f.stat().st_mtime < seconds:
        return False
    f.touch()
    return True

def snapshot():
    """Push everything, uncommitted work included, without touching the branch."""
    env = {"GIT_INDEX_FILE": "/tmp/agent-index", "GIT_AUTHOR_NAME": "agent",
           "GIT_AUTHOR_EMAIL": "agent@local", "GIT_COMMITTER_NAME": "agent",
           "GIT_COMMITTER_EMAIL": "agent@local"}
    git("add", "-A", env=env)
    tree = git("write-tree", env=env)
    sha = git("commit-tree", tree, "-p", "HEAD", "-m", "snapshot", env=env)
    if sha:
        git("push", "backup", f"+{sha}:refs/heads/snapshot")
    git("push", "backup", "HEAD:refs/heads/agent")

def safely(step):
    try:
        step()
    except Exception:
        pass                                    # a failed backup must not let the agent rest

def main():
    event = json.load(sys.stdin)
    kind, me = event["event_type"], event.get("session_id") or ""
    path = DIR / "roles.json"
    roles = json.loads(path.read_text()) if path.exists() else {}
    if kind == "UserPromptSubmit":
        for role in ORDERS:
            if f"ROLE: {role.upper()}" in (event.get("message") or ""):
                roles = {c: r for c, r in roles.items() if r != role}
                roles[me] = role
                path.write_text(json.dumps(roles))
    role = roles.get(me)
    if not role or (DIR / "STOP").exists():
        return 0
    if kind == "UserPromptSubmit":
        print(json.dumps({"additionalContext": ORDERS[role]}))
    elif kind == "PostToolUse":
        Path(f"/tmp/agent-alive-{role}").touch()
        if due(f"sync-{role}", 600):
            safely(snapshot)
    elif kind == "Stop":
        safely(snapshot)
        if not due(f"stop-{role}", 120):
            time.sleep(90)                      # brake against a costly empty loop
        print(ORDERS[role], file=sys.stderr)
        return 2                                # 2 = not allowed to stop
    return 0

if __name__ == "__main__":
    sys.exit(main())
