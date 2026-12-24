import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

BASE = os.getenv("OH_CLOUD_URL", "https://app.all-hands.dev").rstrip("/")
KEY = os.getenv("OPENHANDS_API_KEY") or os.getenv("OPENHANDS_CLOUD_API_KEY")
HERE = os.path.dirname(os.path.abspath(__file__))
TARGETS = [
    ("worker", os.getenv("WORKER_CONVERSATION_ID", "6ea910cabbc24810add0f6bd67f3c63b")),
    ("heartbeat", os.getenv("HEARTBEAT_CONVERSATION_ID", "aac35f5b1955419ab13483379d02dbc6")),
]
POLL = int(os.getenv("PIPELINE_POLL_SECONDS", "45"))
COOLDOWN = int(os.getenv("PIPELINE_COOLDOWN_SECONDS", "90"))
MAX_MINUTES = int(os.getenv("PIPELINE_MAX_MINUTES", "0"))
STOP_FILE = os.getenv("PIPELINE_STOP_FILE", os.path.join(HERE, "PIPELINE_OFF"))


def log(message):
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"{stamp} {message}", flush=True)


def call(method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(
        f"{BASE}/api/v1/{path}",
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {KEY}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read() or b"null"
    return json.loads(raw.decode() or "null")


def get_conversation(conversation_id):
    result = call("GET", f"app-conversations?ids={conversation_id}")
    items = result.get("items", result) if isinstance(result, dict) else result
    if isinstance(items, dict):
        items = [items]
    return items[0] if items else None


def send(conversation_id, role):
    text = [
        {
            "type": "text",
            "text": (
                f"HEARTBEAT for the {role}: continue your work now. "
                "Do not stop and do not ask. Commit progress to STATE.md and NEXT.md "
                "after every task so a restart resumes from the files."
            ),
        }
    ]
    call(
        "POST",
        f"app-conversations/{conversation_id}/send-message",
        {"role": "user", "content": text, "run": True},
    )


def main():
    if not KEY:
        log("FATAL: OPENHANDS_API_KEY missing")
        return 2
    log(
        f"pipeline start base={BASE} poll={POLL}s cooldown={COOLDOWN}s "
        f"max_minutes={MAX_MINUTES} stop_file={STOP_FILE}"
    )
    last_sent = {}
    backoff = {}
    # STARTING means a sandbox is provisioning; send-message returns 409 until it is RUNNING.
    # MISSING means the platform collected it (idle TTL) and needs a fresh message to rebuild.
    start_grace = int(os.getenv("PIPELINE_START_GRACE_SECONDS", "300"))
    missing_backoff = int(os.getenv("PIPELINE_MISSING_BACKOFF_SECONDS", "600"))
    conflict_backoff = int(os.getenv("PIPELINE_CONFLICT_BACKOFF_SECONDS", "300"))
    started = time.time()
    while True:
        if os.path.exists(STOP_FILE):
            log("stop file present; exiting")
            return 0
        if MAX_MINUTES and (time.time() - started) > MAX_MINUTES * 60:
            log("max minutes reached; exiting")
            return 0
        for role, conversation_id in TARGETS:
            try:
                conversation = get_conversation(conversation_id)
                if not conversation:
                    log(f"{role} {conversation_id}: not found")
                    continue
                sandbox = conversation.get("sandbox_status")
                execution = conversation.get("execution_status")
                log(f"{role} {conversation_id}: sandbox={sandbox} exec={execution}")
                if sandbox == "MISSING":
                    now = time.time()
                    if now - last_sent.get(role, 0) < missing_backoff:
                        continue
                    try:
                        send(conversation_id, role)
                        last_sent[role] = now
                        log(f"{role}: sandbox MISSING; asked platform to rebuild it")
                    except Exception as error:
                        log(f"{role}: rebuild failed: {type(error).__name__}: {error}")
                    continue
                if sandbox == "STARTING":
                    now = time.time()
                    seen = backoff.setdefault(f"start:{role}", now)
                    if now - seen < start_grace:
                        continue
                    log(f"{role}: STARTING for {int(now - seen)}s; still not running")
                    backoff[f"start:{role}"] = now
                    continue
                backoff.pop(f"start:{role}", None)
                if sandbox == "PAUSED":
                    sandbox_id = conversation.get("sandbox_id")
                    if sandbox_id:
                        call("POST", f"sandboxes/{sandbox_id}/resume", {})
                        log(f"{role}: resumed sandbox {sandbox_id}")
                    continue
                if execution == "waiting_for_confirmation":
                    log(f"{role}: waiting for confirmation (cannot auto-confirm)")
                    continue
                if execution == "running":
                    continue
                now = time.time()
                if now - last_sent.get(role, 0) < COOLDOWN:
                    continue
                try:
                    send(conversation_id, role)
                except urllib.error.HTTPError as error:
                    if error.code != 409:
                        raise
                    last_sent[role] = now + conflict_backoff
                    log(f"{role}: 409 conflict while sending; backing off {conflict_backoff}s")
                    continue
                last_sent[role] = now
                log(f"{role}: was {execution}; woke it")
            except Exception as error:
                log(f"{role} {conversation_id}: {type(error).__name__}: {error}")
        time.sleep(POLL)


if __name__ == "__main__":
    raise SystemExit(main())
