"""
groma.features.notifications
==============================
Mentions, review requests and status changes as an inbox plus Slack or Teams text (FEAT-10).

Preferences are one file per user in ``.groma/notification_prefs/``. An inbox is personal, so it is one file per
user in ``.groma/local/``, which git ignores (#352). In shared-repo mode an event only happens in the clone where
somebody made the change, so review requests and mentions are worked out from the reviews and comments that git
brings in, and the inbox file only holds the rest.
"""

from __future__ import annotations
from groma.confdir import config_dir

import logging
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from groma.features import reviews
from groma.fileio import load_yaml, save_yaml, utcnow_iso
from groma.modes import resolve_mode
from groma.stores import comment_store
from groma.stores.records import RecordFolder, file_name

log = logging.getLogger(__name__)

NOTIFY_EVENTS = ("mention", "review_requested", "status_changed", "decision_accepted")
MENTION = re.compile(r"(?<![\w@])@([A-Za-z0-9][A-Za-z0-9_.-]{0,63})")
INBOX_LIMIT = 500
SHARED_EVENTS = ("mention", "review_requested")   # worked out from shared records in shared-repo mode
MENTION_DAYS = 30


def mentions(text: str) -> list[str]:
    return list(dict.fromkeys(MENTION.findall(text or "")))


def describe(event: str, payload: dict) -> str:
    """One line of plain text for chat webhooks and the inbox."""
    label = payload.get("id") or payload.get("uid", "")
    if event == "mention":
        return f"{payload.get('by', 'Someone')} mentioned @{payload.get('user', '')} on {label}"
    if event == "review_requested":
        return f"{payload.get('by', 'Someone')} asked {payload.get('reviewer', '')} to review {label}"
    if event == "status_changed":
        return f"{label} moved from {payload.get('from', '?')} to {payload.get('to', '?')}"
    if event == "decision_accepted":
        return f"{payload.get('decision', '')} was accepted: check the wording of {label}"
    if event in ("requirement_approved", "approved"):
        return f"{label} was approved by {payload.get('approved_by', '')}"
    return f"{event.replace('_', ' ')}: {label}"


def chat_body(fmt: str, event: str, payload: dict) -> dict | None:
    """The JSON body for a ``slack`` or ``teams`` webhook (both accept ``{"text": ...}``); None for plain json."""
    if fmt in ("slack", "teams"):
        return {"text": describe(event, payload)}
    return None


def prefs_folder(store) -> RecordFolder:
    base = config_dir(store.root)
    return RecordFolder(base / "notification_prefs", "user", legacy=base / "notification_prefs.yaml",
                        unpack=lambda data: [{**p, "user": user} for user, p in (data or {}).items() if isinstance(p, dict)])


def get_prefs(store, user: str) -> dict[str, Any]:
    saved = prefs_folder(store).get(user) or {}
    return {"events": saved.get("events", list(NOTIFY_EVENTS)), "muted": saved.get("muted", False)}


def set_prefs(store, user: str, events: list[str], muted: bool) -> dict[str, Any]:
    unknown = [e for e in events if e not in NOTIFY_EVENTS]
    if unknown:
        raise ValueError("Unknown notification event(s): " + ", ".join(unknown))
    prefs = {"events": events, "muted": bool(muted)}
    with store.lock:
        prefs_folder(store).put({"user": user, **prefs})
    return prefs


def _old_inbox(store) -> Path:
    return config_dir(store.root) / "inbox.yaml"


def _inbox_path(store, user: str) -> Path:
    return config_dir(store.root) / "local" / f"inbox-{file_name(user)}.yaml"


def _load_inbox(store, user: str) -> dict[str, Any]:
    """``items`` kept for this user, and ``read``: which of the worked-out ones were read."""
    items: list[dict] = []
    read: list[str] = []
    try:
        if _old_inbox(store).exists():
            items += [i for i in (load_yaml(_old_inbox(store)) or {}).get("items", []) if i.get("to") == user]
        path = _inbox_path(store, user)
        if path.exists():
            data = load_yaml(path) or {}
            items += data.get("items", [])
            read = list(data.get("read", []))
    except Exception:
        log.warning("Could not read the inbox of %s", user, exc_info=True)
    return {"items": items, "read": read}


def _save_inbox(store, user: str, data: dict[str, Any]) -> None:
    split_inbox(store)
    _write_inbox(store, user, data)


def _write_inbox(store, user: str, data: dict[str, Any]) -> None:
    path = _inbox_path(store, user)
    ignore = path.parent / ".gitignore"
    if not ignore.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        ignore.write_text("# Personal to this machine\n*\n", encoding="utf-8")
    save_yaml(path, {"items": data["items"][-INBOX_LIMIT:], "read": data["read"][-INBOX_LIMIT:]})


def split_inbox(store) -> int:
    """Move the old shared ``inbox.yaml`` into one file per user. Returns how many entries were moved."""
    old = _old_inbox(store)
    if not old.exists():
        return 0
    items = (load_yaml(old) or {}).get("items", [])
    users = {i["to"]: _load_inbox(store, i["to"]) for i in items if i.get("to")}
    for user, data in users.items():
        _write_inbox(store, user, data)
    old.unlink()
    return len(items)


def recipients(store, event: str, payload: dict) -> list[str]:
    if event == "mention":
        return [payload["user"]] if payload.get("user") else []
    if event == "review_requested":
        return [payload["reviewer"]] if payload.get("reviewer") else []
    if event in ("status_changed", "decision_accepted"):
        owner = (store.requirement_map().get(payload.get("uid", "")) or {}).get("owner")
        return [owner] if owner else []
    return []


def deliver(store, event: str, payload: dict) -> None:
    """Event subscriber: add inbox entries for the recipients who have not opted out."""
    if event not in NOTIFY_EVENTS:
        return
    users = [u for u in recipients(store, event, payload) if u != payload.get("by")]
    if not users:
        return
    if _shared(store) and event in SHARED_EVENTS:
        return
    with store.lock:
        for user in users:
            prefs = get_prefs(store, user)
            if prefs["muted"] or event not in prefs["events"]:
                continue
            data = _load_inbox(store, user)
            data["items"].append({"id": uuid.uuid4().hex[:12], "to": user, "event": event, "uid": payload.get("uid", ""),
                                  "text": describe(event, payload), "at": utcnow_iso(), "read": False})
            _save_inbox(store, user, data)


def _shared(store) -> bool:
    return resolve_mode(store.config.mode) == "shared-repo"


def _worked_out(store, user: str) -> list[dict]:
    """Open review requests, and mentions of the last 30 days, whichever clone they were made in."""
    prefs = get_prefs(store, user)
    if prefs["muted"]:
        return []

    def entry(event: str, key: str, uid: str, by: str, at: str) -> dict:
        found = store.get_artefact(uid)
        label = (found[0].get("id") if found else None) or uid
        return {"id": f"{event}-{key}", "to": user, "event": event, "uid": uid, "at": at,
                "text": describe(event, {"id": label, "by": by, "user": user, "reviewer": user})}

    out = []
    if "review_requested" in prefs["events"]:
        out += [entry("review_requested", r["id"], r["uid"], r["requested_by"], r["requested_at"])
                for r in reviews.list_requests(store, reviewer=user)
                if r["status"] in ("pending", "stale") and r["requested_by"] != user]
    if "mention" in prefs["events"]:
        since = datetime.now(timezone.utc) - timedelta(days=MENTION_DAYS)
        out += [entry("mention", c["uid"], uid, c.get("author", ""), c["created_at"])
                for uid, c in comment_store.recent(store.root, since)
                if c.get("author") != user and user in mentions(c.get("text", ""))]
    return out


def inbox(store, user: str, unread_only: bool = False) -> list[dict]:
    """Newest first."""
    data = _load_inbox(store, user)
    items = list(data["items"])
    if _shared(store):
        items = [i for i in items if i["event"] not in SHARED_EVENTS]
        items += [{**i, "read": i["id"] in data["read"]} for i in _worked_out(store, user)]
        items.sort(key=lambda i: str(i.get("at") or ""))
    return [i for i in reversed(items) if not (unread_only and i["read"])]


def mark_read(store, user: str, item_id: str) -> bool:
    with store.lock:
        if not any(i["id"] == item_id for i in inbox(store, user)):
            return False
        data = _load_inbox(store, user)
        kept = [i for i in data["items"] if i["id"] == item_id]
        for i in kept:
            i["read"] = True
        if not kept and item_id not in data["read"]:
            data["read"].append(item_id)
        _save_inbox(store, user, data)
    return True
