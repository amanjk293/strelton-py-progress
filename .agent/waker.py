#!/usr/bin/env python3
"""Wake agents that stopped. Standard library only.
  waker.py pulse              inside: wait 9 minutes, report on the worker
  waker.py watch ID [ID ...]  run OUTSIDE the sandbox, from cron"""
import json, os, subprocess, sys, time, urllib.request
from datetime import datetime, timezone
from pathlib import Path

DIR = Path(__file__).resolve().parent
CLOUD_KEY = os.getenv("OH_CLOUD_KEY")
CLOUD = os.getenv("OH_CLOUD_URL", "https://app.all-hands.dev")
STALE = 3600

def call(path, body=None):
    if CLOUD_KEY:
        base, head = CLOUD + "/api/v1/", {"X-Access-Token": CLOUD_KEY}
    else:
        base = os.getenv("AGENT_SERVER_URL", "http://localhost:8000").rstrip("/") + "/api/"
        head = {"X-Session-API-Key": os.environ["OH_SESSION_KEY"]}
    head["Content-Type"] = "application/json"
    data = None if body is None else json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(base + path, data, head), timeout=60) as r:
        return json.loads(r.read() or "null")

def age(stamp):
    t = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - (t if t.tzinfo else t.replace(tzinfo=timezone.utc))).total_seconds()

def wake(cid, role="agent"):
    """Returns a one-line report."""
    text = [{"type": "text", "text": f"HEARTBEAT for the {role}: continue your work now."}]
    if CLOUD_KEY:
        info = call(f"app-conversations?ids={cid}")[0]
        if not info or info["sandbox_status"] == "MISSING":
            return f"{role}: GONE. Start a new conversation from the backup repo."
        if info["sandbox_status"] == "PAUSED":
            call(f"sandboxes/{info['sandbox_id']}/resume", {})
            return f"{role}: sandbox resumed, will message on the next check"
        if info["sandbox_status"] != "RUNNING":
            return f"{role}: sandbox {info['sandbox_status']}"
        status = info.get("execution_status")
    else:
        info = call(f"conversations/{cid}")
        status = info["execution_status"]
    if status == "waiting_for_confirmation":
        return f"{role}: waiting for confirmation, turn confirmation OFF"
    if status == "running":
        if CLOUD_KEY or age(info["updated_at"]) < STALE:
            return f"{role}: running"
        call(f"conversations/{cid}/interrupt", {})
    path = f"app-conversations/{cid}/send-message" if CLOUD_KEY else f"conversations/{cid}/events"
    call(path, {"role": "user", "content": text, "run": True})
    return f"{role}: was {status}, woke it"

def pulse():
    """Inside the sandbox: wait, then report. No key is used or needed."""
    for minute in range(int(os.getenv("PULSE_MINUTES", "9"))):
        print(f"pulse: minute {minute}", flush=True)
        time.sleep(60)
    alive = Path("/tmp/agent-alive-worker")
    idle = int(time.time() - alive.stat().st_mtime) if alive.exists() else None
    log = subprocess.run(["git", "-C", str(DIR.parent), "log", "--oneline", "-10"],
                         capture_output=True, text=True).stdout
    print(f"worker last active {idle} seconds ago\nrecent commits:\n{log}")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "pulse"
    if cmd == "watch":
        for cid in sys.argv[2:]:
            try:
                print(datetime.now(), wake(cid))
            except Exception as e:
                print(datetime.now(), cid, type(e).__name__, e)
    else:
        pulse()
