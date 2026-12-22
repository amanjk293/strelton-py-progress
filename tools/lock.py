#!/usr/bin/env python3
import argparse
import datetime
import os
import subprocess
import sys
import uuid

STORAGE = "github.com/amanjk293/strelton-py-progress"
LOCK_REF = "refs/heads/runlock"
LOCAL_REF = "refs/remotes/strelton-lock/runlock"
STALE_MINUTES = 12
RUN_ID_FILE = os.path.join(".git", "strelton-run-id")


def storage_url():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("GITHUB_TOKEN is not set")
    return f"https://x-access-token:{token}@{STORAGE}.git"


def git(args, check=True):
    proc = subprocess.run(["git", *args], capture_output=True, text=True)
    if check and proc.returncode != 0:
        sys.stderr.write(f"git {' '.join(args[:2])} failed: {proc.stderr.strip()}\n")
        sys.exit(5)
    return proc


def remote_sha():
    proc = git(["ls-remote", storage_url(), LOCK_REF], check=False)
    if proc.returncode != 0:
        sys.exit(f"cannot reach storage: {proc.stderr.strip()[:200]}")
    out = proc.stdout.strip()
    return out.split()[0] if out else None


def fetch_commit(sha):
    git(["fetch", "--quiet", "--force", storage_url(), f"{sha}:{LOCAL_REF}"])
    age = git(["log", "-1", "--format=%ct", LOCAL_REF]).stdout.strip()
    message = git(["log", "-1", "--format=%s", LOCAL_REF]).stdout.strip()
    return int(age), message


def lock_commit(note):
    tree = git(["rev-parse", "HEAD^{tree}"]).stdout.strip()
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    run_id = read_run_id() or str(uuid.uuid4())
    write_run_id(run_id)
    message = f"lock {run_id} {stamp} {note}"
    return git(["commit-tree", tree, "-m", message]).stdout.strip(), run_id


def read_run_id():
    if os.path.exists(RUN_ID_FILE):
        with open(RUN_ID_FILE) as handle:
            return handle.read().strip() or None
    return None


def write_run_id(run_id):
    with open(RUN_ID_FILE, "w") as handle:
        handle.write(run_id)


def push_lock(sha, expected):
    lease = f"--force-with-lease={LOCK_REF}:{expected or ''}"
    proc = git(["push", "--quiet", lease, storage_url(), f"{sha}:{LOCK_REF}"], check=False)
    return proc.returncode == 0, proc.stderr.strip()


def acquire(note):
    current = remote_sha()
    expected = ""
    if current:
        age, message = fetch_commit(current)
        minutes = (datetime.datetime.now(datetime.timezone.utc).timestamp() - age) / 60.0
        if minutes < STALE_MINUTES:
            print(f"busy {minutes:.1f} min: {message}")
            return 3
        print(f"taking over a stale lock ({minutes:.1f} min old): {message}")
        expected = current
    sha, run_id = lock_commit(note)
    ok, error = push_lock(sha, expected)
    if not ok:
        print(f"lost the race for the lock: {error[:200]}")
        return 4
    print(f"acquired {sha[:10]} by {run_id}")
    return 0


def refresh(note):
    run_id = read_run_id()
    current = remote_sha()
    if not run_id or not current:
        print("no lock to refresh")
        return 3
    _age, message = fetch_commit(current)
    if run_id not in message:
        print(f"lock is owned by another run: {message}")
        return 3
    sha, _ = lock_commit(note)
    ok, error = push_lock(sha, current)
    if not ok:
        print(f"refresh lost the lock: {error[:200]}")
        return 4
    print(f"refreshed {sha[:10]}")
    return 0


def release():
    run_id = read_run_id()
    current = remote_sha()
    if not current:
        print("no lock to release")
        return 0
    _age, message = fetch_commit(current)
    if not run_id or run_id not in message:
        print(f"not the owner, leaving the lock alone: {message}")
        return 3
    lease = f"--force-with-lease={LOCK_REF}:{current}"
    proc = git(["push", "--quiet", lease, storage_url(), f":{LOCK_REF}"], check=False)
    if proc.returncode != 0:
        print(f"release failed: {proc.stderr.strip()[:200]}")
        return 4
    if os.path.exists(RUN_ID_FILE):
        os.remove(RUN_ID_FILE)
    print("released")
    return 0


def status():
    current = remote_sha()
    if not current:
        print("free")
        return 0
    age, message = fetch_commit(current)
    minutes = (datetime.datetime.now(datetime.timezone.utc).timestamp() - age) / 60.0
    print(f"held {minutes:.1f} min: {message}")
    return 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["acquire", "refresh", "release", "status"])
    parser.add_argument("--note", default="")
    args = parser.parse_args()
    return {
        "acquire": lambda: acquire(args.note),
        "refresh": lambda: refresh(args.note),
        "release": release,
        "status": status,
    }[args.action]()


if __name__ == "__main__":
    sys.exit(main())
