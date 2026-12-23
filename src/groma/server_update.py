"""Update the server from the web UI (Settings > Updates), through a helper that runs outside the container.

The server never updates itself: inside a container it cannot rebuild its own image without control of
Docker, which would be control of the whole host. Instead ``GROMA_UPDATE_DIR`` names a folder shared with
a small helper on the host (``deploy/update_helper.py``, run every minute from cron). The two talk only
through files in that folder:

``request.json``  written here when an admin asks: ``{"action": "update" | "check", "requested_by", "requested_at"}``.
                  The helper does nothing else: it pulls the source and rebuilds, or just looks for news.
``status.json``   written by the helper: ``state`` (idle, running, succeeded, failed), the ``current`` and
                  ``latest`` commits, ``behind`` (how many commits the server is behind), ``checked_at``
                  (its heartbeat), and for the last update ``started_at``, ``finished_at``, ``message`` and ``log``.

Without ``GROMA_UPDATE_DIR`` the feature is off and the UI says how to set it up.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from . import __version__

REQUEST_FILE = "request.json"
STATUS_FILE = "status.json"
ACTIONS = ("update", "check")
HELPER_STALE_SECONDS = 5 * 60      # the helper runs every minute; older than this and it is probably not running


class UpdateError(Exception):
    """A request the helper cannot take: ``code`` is ``disabled``, ``busy`` or ``bad_action``."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def update_dir() -> Optional[Path]:
    raw = os.environ.get("GROMA_UPDATE_DIR", "").strip()
    return Path(raw) if raw else None


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _read_json(path: Path) -> Optional[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _age_seconds(stamp: Any) -> Optional[float]:
    try:
        when = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return (_now() - when).total_seconds()


def get_status() -> dict[str, Any]:
    """What the Updates page shows. Never raises: a missing or unreadable file is reported, not an error."""
    folder = update_dir()
    out: dict[str, Any] = {"enabled": folder is not None, "version": __version__}
    if folder is None:
        return out
    status = _read_json(folder / STATUS_FILE) or {}
    request = _read_json(folder / REQUEST_FILE)
    age = _age_seconds(status.get("checked_at")) if status.get("checked_at") else None
    out.update({
        "state": status.get("state") or "unknown",
        "current": status.get("current"),
        "latest": status.get("latest"),
        "behind": status.get("behind"),
        "checked_at": status.get("checked_at"),
        "started_at": status.get("started_at"),
        "finished_at": status.get("finished_at"),
        "requested_by": status.get("requested_by"),
        "message": status.get("message"),
        "log": status.get("log"),
        "helper_running": age is not None and age <= HELPER_STALE_SECONDS,
        "pending": request,
    })
    if request and out["state"] not in ("running",):
        out["state"] = "requested"
    return out


def request_update(action: str, actor: str) -> dict[str, Any]:
    """Leave a request for the helper. Only one at a time; the helper picks it up within a minute."""
    folder = update_dir()
    if folder is None:
        raise UpdateError("disabled", "Updating from the web page is not set up on this server (GROMA_UPDATE_DIR)")
    if action not in ACTIONS:
        raise UpdateError("bad_action", f"Unknown action '{action}' (expected update or check)")
    current = get_status()
    if current.get("state") in ("requested", "running"):
        raise UpdateError("busy", "An update or check is already waiting or running")
    request = {"action": action, "requested_by": actor or "unknown", "requested_at": _now().isoformat(timespec="seconds")}
    tmp = folder / (REQUEST_FILE + ".tmp")
    tmp.write_text(json.dumps(request, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, folder / REQUEST_FILE)     # the helper never sees half a file
    return get_status()
