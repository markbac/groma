"""
groma.stores.comment_store
============================
Discussion comments on requirements, principles and decisions, one file each: ``comments/<item uid>/<comment uid>.yaml``.
Older repositories have one file per item, ``comments/<item uid>.yaml`` (see ``records``).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, Optional

from groma.fileio import utcnow_iso, uuid7
from groma.stores.records import RecordFolder


def comments_path(repo_root: Path, uid: str) -> Path:
    """The folder with an item's comments."""
    return repo_root / "comments" / uid


def folder(repo_root: Path, uid: str) -> RecordFolder:
    path = comments_path(repo_root, uid)
    return RecordFolder(path, "uid", legacy=path.with_name(f"{uid}.yaml"))


def get_comments(repo_root: Path, uid: str) -> list[dict[str, Any]]:
    """An item's comments, oldest first."""
    return sorted(folder(repo_root, uid).all(), key=lambda c: (str(c.get("created_at") or ""), str(c["uid"])))


def recent(repo_root: Path, since: datetime) -> Iterator[tuple[str, dict[str, Any]]]:
    """``(item uid, comment)`` for every comment made after ``since``."""
    base = repo_root / "comments"
    if not base.is_dir():
        return
    cutoff = since.isoformat()
    for uid in sorted({p.stem if p.suffix == ".yaml" else p.name for p in base.iterdir() if not p.name.startswith(".")}):
        for comment in get_comments(repo_root, uid):
            if str(comment.get("created_at") or "") >= cutoff:
                yield uid, comment


def add_comment(
    repo_root: Path,
    uid: str,
    text: str,
    author: str,
    reply_to: Optional[str] = None,
) -> dict[str, Any]:
    comment = {
        "uid": uuid7(),
        "text": text,
        "author": author,
        "created_at": utcnow_iso(),
        "updated_at": None,
        "reply_to": reply_to,
        "resolved": False,
    }
    folder(repo_root, uid).put(comment)
    return comment


def _change(repo_root: Path, uid: str, comment_uid: str, **changes: Any) -> Optional[dict[str, Any]]:
    comments = folder(repo_root, uid)
    comment = comments.get(comment_uid)
    if comment is None:
        return None
    comment.update(changes)
    comments.put(comment)
    return comment


def update_comment(repo_root: Path, uid: str, comment_uid: str, text: str) -> Optional[dict[str, Any]]:
    return _change(repo_root, uid, comment_uid, text=text, updated_at=utcnow_iso())


def resolve_comment(repo_root: Path, uid: str, comment_uid: str, resolved: bool = True) -> Optional[dict[str, Any]]:
    return _change(repo_root, uid, comment_uid, resolved=resolved)


def delete_comment(repo_root: Path, uid: str, comment_uid: str) -> bool:
    return folder(repo_root, uid).delete(comment_uid)
