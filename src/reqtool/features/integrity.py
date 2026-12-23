"""Content-hash check (``req verify`` and Insights → Health, #392).

Every stored item carries the hash of its content. A mismatch means the file was edited outside reqtool (or
damaged), so its approval signature and baselines no longer prove what they say.
"""

from __future__ import annotations

from typing import Any

from reqtool.fileio import compute_principle_hash, compute_requirement_hash, compute_tbd_hash


def verify_hashes(store: Any) -> dict[str, Any]:
    """``{"ok": bool, "checked": n, "mismatches": [{kind, uid, id, title, stored, computed}]}``."""
    mismatches: list[dict[str, Any]] = []
    checked = 0
    sources = (
        ("requirement", store.requirement_map(), compute_requirement_hash, True),
        ("principle", store.principle_map(), compute_principle_hash, False),
        ("decision", store.decision_map(), compute_tbd_hash, False),
    )
    for kind, items, compute, skip_deleted in sources:
        for uid, item in items.items():
            if skip_deleted and item.get("deleted"):
                continue
            stored = item.get("content_hash", "")
            if not stored:
                continue
            checked += 1
            computed = compute(item)
            if stored != computed:
                mismatches.append({"kind": kind, "uid": uid, "id": item.get("id", uid), "title": item.get("title", ""),
                                   "stored": stored, "computed": computed})
    return {"ok": not mismatches, "checked": checked, "mismatches": mismatches}
