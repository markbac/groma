"""
groma.features.reviews
========================
Review requests bound to a content hash (FEAT-04). Stored in ``.groma/reviews/``, one file per
request (#352), so they never alter the requirement's own hash. A request goes stale when the content changes after it was made.
"""

from __future__ import annotations
from groma.confdir import config_dir

import uuid
from typing import Any, Optional

from groma.fileio import utcnow_iso
from groma.stores.records import RecordFolder


def folder(store) -> RecordFolder:
    base = config_dir(store.root)
    return RecordFolder(base / "reviews", "id", legacy=base / "reviews.yaml", unpack=lambda data: (data or {}).get("requests", []))


def _load(store) -> list[dict[str, Any]]:
    return sorted(folder(store).all(), key=lambda r: (str(r.get("requested_at") or ""), r["id"]))


def _view(row: dict, req: Optional[dict]) -> dict:
    stale = row["status"] == "pending" and req is not None and req.get("content_hash") != row["content_hash"]
    return {**row, "status": "stale" if stale else row["status"]}


def request_review(store, uid: str, reviewers: list[str], requested_by: str) -> list[dict[str, Any]]:
    req = store.get_requirement(uid)
    if req is None:
        raise KeyError(uid)
    with store.lock:
        rows = _load(store)
        created = []
        for reviewer in dict.fromkeys(r.strip() for r in reviewers if r and r.strip()):
            # a fresh request replaces an older pending one for the same person
            for r in rows:
                if r["uid"] == uid and r["reviewer"] == reviewer and r["status"] == "pending":
                    folder(store).delete(r["id"])
            row = {"id": uuid.uuid4().hex[:12], "uid": uid, "reviewer": reviewer, "requested_by": requested_by,
                   "requested_at": utcnow_iso(), "content_hash": req.get("content_hash", ""),
                   "version": req.get("version", ""), "status": "pending"}
            folder(store).put(row)
            created.append(row)
    return created


def list_requests(store, uid: Optional[str] = None, reviewer: Optional[str] = None) -> list[dict[str, Any]]:
    rows = [r for r in _load(store) if (uid is None or r["uid"] == uid) and (reviewer is None or r["reviewer"] == reviewer)]
    return [_view(r, store.requirement_map().get(r["uid"])) for r in rows]


def record_approval(store, uid: str, approver: str) -> None:
    """Mark the approver's pending request for this uid as approved."""
    with store.lock:
        for r in _load(store):
            if r["uid"] == uid and r["reviewer"] == approver and r["status"] == "pending":
                r["status"], r["completed_at"] = "approved", utcnow_iso()
                folder(store).put(r)


def approvals(store, uid: str) -> dict[str, Any]:
    """Who approved which version: the signed approval plus earlier ones from the history."""
    req = store.get_requirement(uid)
    if req is None:
        raise KeyError(uid)
    out = []
    for entry in req.get("history") or []:
        summary = entry.get("summary", "")
        if summary.startswith("Approved by "):
            out.append({"approved_by": summary[len("Approved by "):], "version": entry.get("version"),
                        "date": entry.get("date") or entry.get("timestamp")})
    current = req.get("approval") or {}
    return {"approvals": out, "current": {k: current.get(k) for k in
            ("status", "approved_by", "approved_date", "signed_version", "signed_hash", "identity_verified")},
            "current_hash": req.get("content_hash")}
