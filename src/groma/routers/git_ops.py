"""
groma.routers.git_ops
=======================
FastAPI router for Git operations.
"""

from __future__ import annotations

import copy
import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from groma.store import Store
from groma.layout import ARTEFACT_DIRS
from groma.models import CommitRequest
from groma.git_ops import (
    has_conflicts, is_git_repo, item_changes, stage_file, unstage_file, commit as git_commit, git_status, git_log, NothingToCommit, attribution)
from groma.identity import MissingIdentity, with_trailers
from groma import sync
from groma.actor import current_role
from groma.permissions import can
from .deps import get_store, not_found, conflict

log = logging.getLogger(__name__)

router = APIRouter(tags=["git"])


@router.get("/git/status")
def get_git_status(request: Request, store: Store = Depends(get_store)):
    out: dict = git_status(store.root)
    if is_git_repo(store.root):
        out["sync"] = sync.status(store.root)
        out["items"] = changed_items(store)
        if request.app.state.upstream.state:
            out["upstream"] = request.app.state.upstream.state
    else:
        out["items"] = []
    return out


def changed_items(store: Store) -> list[dict]:
    """Every item whose file differs from the last commit (#383, #385): new, modified or staged."""
    by_path: dict[str, tuple[str, str, dict]] = {}
    root = store.root.resolve()
    for kind, path_fn, collection in _KINDS:
        for uid, data in getattr(store, collection).items():
            try:
                rel = getattr(store, path_fn)(uid).resolve().relative_to(root).as_posix()
            except ValueError:
                continue
            by_path[rel] = (uid, kind, data)
    out = []
    for rel, state in item_changes(store.root, ARTEFACT_DIRS + ("tbds",)):
        hit = by_path.get(rel)
        if hit is None:
            continue
        uid, kind, data = hit
        out.append({"uid": uid, "id": data.get("id"), "title": data.get("title", ""), "kind": kind,
                    "req_type": data.get("req_type"), "version": data.get("version"), "path": rel,
                    "state": state, "deleted": bool(data.get("deleted"))})
    return out


def _sync_call(fn):
    try:
        return fn()
    except sync.SyncError as exc:
        status = 502 if exc.code in ("git_error", "timeout") else 409
        raise HTTPException(status_code=status, detail={"error": exc.code, "message": str(exc)})


@router.post("/git/fetch")
def git_fetch(store: Store = Depends(get_store)):
    """Fetch from the remote (#348). Nothing in the working tree changes."""
    return _sync_call(lambda: sync.fetch(store.root))


@router.post("/git/pull")
def git_pull(request: Request, store: Store = Depends(get_store)):
    """Bring in the upstream's commits, reload, and report what validation finds."""
    with request.app.state.upstream.exclusive():
        return _sync_call(lambda: sync.pull_store(store))


@router.post("/git/push")
def git_push(store: Store = Depends(get_store)):
    return _sync_call(lambda: sync.push(store.root))


@router.post("/git/sync")
def git_sync(request: Request, body: Optional[dict] = None, store: Store = Depends(get_store)):
    """Fetch, pull, reload and validate, then push (unless ``{"push": false}``).

    On a server whose changes are paused because it and its upstream both have new commits (#354), this is how an
    administrator brings them together."""
    upstream = request.app.state.upstream
    if upstream.paused and not can(current_role.get() or "admin", "manage_repo"):
        raise HTTPException(status_code=403, detail={"error": "forbidden", "message": "Only an administrator can bring "
                                                     "the server and its upstream together"})
    push_changes = bool((body or {}).get("push", True))
    if upstream.config and upstream.config.push == "branch":
        push_changes = False    # its commits go to a branch of their own, below
    with upstream.exclusive():
        result = _sync_call(lambda: sync.sync_store(store, push_changes))
    if upstream.config:
        upstream.tick()
    return result


@router.post("/git/commit")
def batch_commit(body: CommitRequest, store: Store = Depends(get_store)):
    """Commit the listed items together (#385), one commit per author (#347). Each item's version is set for
    the commit first (#384). With no ``uids``, commit what is already staged."""
    if has_conflicts(store.root):
        raise conflict("Working tree has unresolved merge conflicts")
    found = [(uid, kind, p) for uid, kind, p in (_artefact(store, uid) for uid in body.uids) if p is not None]
    try:
        if body.uids:
            groups: dict[tuple, list[tuple[str, str, Path]]] = {}
            for item in found:
                who = attribution(store, [item[2]])
                groups.setdefault((who.author, who.committer, tuple(who.trailers)), []).append(item)
        else:
            staged = [store.root / f for f in git_status(store.root)["staged"]]
            who = attribution(store, [p for p in staged if p.suffix == ".yaml" and p.exists()])
            groups = {(who.author, who.committer, tuple(who.trailers)): []}
    except MissingIdentity as exc:
        raise HTTPException(status_code=409, detail={"error": "no_git_identity", "message": str(exc)})
    if not groups:
        raise conflict("Nothing staged to commit")
    message = (body.message or "").strip()
    if not message:
        raise HTTPException(status_code=422, detail={"error": "invalid", "message": "A commit message is required"})
    shas: list[str] = []
    committed: list[str] = []
    for (author, committer, trailers), group in groups.items():
        snapshots = {uid: copy.deepcopy(_collection(store, kind)[uid]) for uid, kind, _ in group}
        try:
            for uid, kind, p in group:
                store.commit_version(kind, uid, increment=body.increment or "patch", summary=message,
                                     change_ref=body.change_ref)
                stage_file(store.root, p)
            shas.append(git_commit(
                store.root, with_trailers(message, list(trailers)), author.name, author.email,
                paths=[p for _, _, p in group] or None, committer_name=committer.name,
                committer_email=committer.email, sign=store.config.git.sign_commits))
            committed += [uid for uid, _, _ in group]
        except (NothingToCommit, RuntimeError) as exc:
            for uid, kind, p in group:
                _restore(store, kind, uid, snapshots[uid])
                unstage_file(store.root, p)
            if isinstance(exc, NothingToCommit) and not shas:
                raise conflict(str(exc))
            raise HTTPException(status_code=500, detail={
                "error": "git_error", "message": str(exc), "commits": shas, "committed": committed})
    return {"commit_sha": shas[-1] if shas else None, "commits": shas, "committed": committed}


_KINDS = (("requirement", "req_path", "requirements"), ("principle", "principle_path", "principles"),
          ("decision", "decision_path", "decisions"))


def _artefact(store: Store, uid: str) -> tuple[str, str, Optional[Path]]:
    for kind, path_fn, collection in _KINDS:
        if uid in getattr(store, collection):
            p = getattr(store, path_fn)(uid)
            if p.exists():
                return uid, kind, p
    return uid, "", None


def _collection(store: Store, kind: str) -> dict:
    return getattr(store, next(c for k, _, c in _KINDS if k == kind))


def _restore(store: Store, kind: str, uid: str, snapshot: dict) -> None:
    getattr(store, f"restore_{kind}")(uid, snapshot)


@router.get("/git/log/{uid}")
def get_git_log(uid: str, store: Store = Depends(get_store)):
    for get_path in (store.req_path, store.principle_path, store.decision_path):
        p = get_path(uid)
        if p.exists():
            return git_log(store.root, p)
    raise not_found(uid)
