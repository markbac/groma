#!/usr/bin/env python3
"""Groma update helper: lets an admin update a Docker install from the web page (Settings > Updates).

Run it on the host, not in the container, every minute from cron, for example::

    * * * * * /usr/bin/python3 /opt/stacks/groma/src/scripts/update_helper.py /opt/stacks/groma

The stack folder holds compose.yaml, ``src/`` (a git clone of Groma) and ``updates/``, which compose mounts
into the container as ``/updates`` with ``GROMA_UPDATE_DIR=/updates``. Groma only ever writes
``updates/request.json``; this script does the one job it is asked for and writes ``updates/status.json``:

* ``update``: ``git pull --ff-only`` in ``src/``, then ``docker compose up -d --build`` in the stack.
* ``check``: fetch and report how far behind the source is (also done on its own every 15 minutes).

Nothing in the container gets Docker access or a port to talk to: a request can only start these fixed
commands. Standard library only; one run at a time (a lock file); safe to run as often as you like.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

REQUEST_FILE = "request.json"
STATUS_FILE = "status.json"
LOG_LINES = 80


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path: Path, data: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def run(cmd: list[str], cwd: Path, timeout: int = 1800) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, f"$ {' '.join(cmd)}\n{exc}\n"
    return p.returncode, f"$ {' '.join(cmd)}\n{p.stdout}{p.stderr}"


def commit(src: Path, ref: str) -> Optional[dict[str, str]]:
    rc, out = run(["git", "log", "-1", "--format=%h%x09%s%x09%cI", ref], src, timeout=60)
    lines = out.splitlines()[1:]
    if rc != 0 or not lines:
        return None
    sha, subject, date = (lines[0].split("\t") + ["", "", ""])[:3]
    return {"commit": sha, "subject": subject, "date": date}


def look(src: Path, fetch: bool) -> dict[str, Any]:
    """The running source (HEAD) against its upstream branch, fetching first if asked."""
    if fetch:
        run(["git", "fetch", "-q"], src, timeout=120)
    rc, out = run(["git", "rev-list", "--count", "HEAD..@{u}"], src, timeout=60)
    behind = int(out.splitlines()[-1]) if rc == 0 and out.splitlines()[-1].strip().isdigit() else None
    return {"current": commit(src, "HEAD"), "latest": commit(src, "@{u}"), "behind": behind}


def update(stack: Path, src: Path) -> tuple[bool, str]:
    log = ""
    for cmd, cwd in ((["git", "pull", "--ff-only", "-q"], src),
                     (["docker", "compose", "up", "-d", "--build"], stack)):
        rc, out = run(cmd, cwd)
        log += out
        if rc != 0:
            return False, log
    return True, log


def tail(text: str) -> str:
    return "\n".join(text.splitlines()[-LOG_LINES:])


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("stack", type=Path, help="stack folder: compose.yaml, src/ and updates/")
    ap.add_argument("--src", default="src", help="git clone of Groma, relative to the stack (default src)")
    ap.add_argument("--updates", default="updates", help="folder shared with the container (default updates)")
    ap.add_argument("--check-every", type=int, default=900, help="seconds between checks for news (default 900)")
    args = ap.parse_args(argv)

    stack = args.stack.resolve()
    src, folder = stack / args.src, stack / args.updates
    folder.mkdir(parents=True, exist_ok=True)
    lock = open(folder / ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return 0                                    # the last run (an update, say) is still going

    status = read_json(folder / STATUS_FILE)
    request = read_json(folder / REQUEST_FILE)
    if request:
        (folder / REQUEST_FILE).unlink(missing_ok=True)
        action = request.get("action") if request.get("action") in ("update", "check") else "check"
        who = str(request.get("requested_by") or "unknown")
        if action == "update":
            status.update({"state": "running", "started_at": now(), "finished_at": None, "requested_by": who,
                           "message": "Pulling the latest source and rebuilding", "log": "", "checked_at": now()})
            write_json(folder / STATUS_FILE, status)
            ok, log = update(stack, src)
            status.update({"state": "succeeded" if ok else "failed", "finished_at": now(), "log": tail(log),
                           "message": "Updated and restarted" if ok else "The update failed: see the log"})
        else:
            status.update({"requested_by": who, "message": "Checked for updates"})
        status.update(look(src, fetch=True))
    else:
        age = None
        try:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(status["last_fetch"])).total_seconds()
        except (KeyError, ValueError, TypeError):
            pass
        fetch = age is None or age >= args.check_every
        status.update(look(src, fetch=fetch))
        if fetch:
            status["last_fetch"] = now()
    if request:
        status["last_fetch"] = now()
    status.setdefault("state", "idle")
    status["checked_at"] = now()                    # the heartbeat the web page looks for
    write_json(folder / STATUS_FILE, status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
