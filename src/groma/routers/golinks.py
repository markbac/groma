"""
groma.routers.golinks
=======================
Short links by human ID, for pasting into issues, chat and documents: ``/go/CL-FR-1``.

``GET /go/{ref}`` needs no login and does not look anything up: it sends the browser to the web UI at
``#/go/{ref}``. The UI then asks ``GET /lookup/{ref}``, which does need a login in ``required`` mode, and
opens the item. So a link survives the sign-in page, and the public part never says whether an ID exists.
"""

from __future__ import annotations

from typing import Any, Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse

from groma import layout
from groma.routers.deps import get_store
from groma.store import Store

router = APIRouter(tags=["links"])

MAX_REF_LENGTH = 120


def _match(item: dict[str, Any], key: str) -> bool:
    return not item.get("deleted") and (str(item.get("uid", "")).upper() == key or str(item.get("id", "")).upper() == key)


def resolve_ref(store: Store, ref: str) -> Optional[dict[str, Any]]:
    """The item a human ID or UID names (any case), with the UI area that shows it, or ``None``."""
    key = ref.strip().upper()
    if not key:
        return None
    for req in store.requirement_map().values():
        if _match(req, key):
            area = "work" if layout.family(req.get("req_type"), store.hierarchy) == "work" else "requirements"
            return {"kind": "requirement", "uid": req["uid"], "id": req.get("id"), "title": req.get("title", ""),
                    "area": area, "type": "requirement"}
    for reqs in store.module_requirement_map().values():    # shared module requirements (read-only in the UI)
        for req in reqs.values():
            if _match(req, key):
                return {"kind": "requirement", "uid": req["uid"], "id": req.get("id"), "title": req.get("title", ""),
                        "area": "requirements", "type": "requirement"}
    for principle in store.principle_map().values():
        if _match(principle, key):
            return {"kind": "principle", "uid": principle["uid"], "id": principle.get("id"),
                    "title": principle.get("title", ""), "area": "principles", "type": "principle"}
    for decision in store.decision_map().values():
        if _match(decision, key):
            return {"kind": "decision", "uid": decision["uid"], "id": decision.get("id"),
                    "title": decision.get("title", ""), "area": "decisions", "type": "decision"}
    return None


@router.get("/go/{ref}", include_in_schema=True, summary="Short link to an item by its ID")
def go_link(ref: str):
    """Send the browser to the web UI, which opens the item with this ID (``CL-FR-1``) or UID.

    Public: nothing is looked up here, so it works before sign-in and reveals nothing.
    """
    if len(ref) > MAX_REF_LENGTH:
        raise HTTPException(status_code=404, detail="Not found")
    # Relative, so it also works when groma is served under a sub-path behind a reverse proxy.
    return RedirectResponse(url=f"../#/go/{quote(ref, safe='')}", status_code=302)


@router.get("/lookup/{ref}", summary="Find an item by its ID or UID")
def lookup(ref: str, store: Store = Depends(get_store)):
    """The requirement, work item, principle or decision with this human ID or UID (any case)."""
    found = resolve_ref(store, ref) if len(ref) <= MAX_REF_LENGTH else None
    if found is None:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": f"No item has the ID '{ref}'"})
    return found
