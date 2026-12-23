"""
reqtool.artefacts
=================
The rules every stored artefact (requirement, principle, decision/TBD) follows when it is created,
changed or deleted: how the version moves, how the content hash is kept, and what the append-only
history records. One implementation, so the three kinds cannot drift apart.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Optional

from pydantic import BaseModel

from .actor import resolve_author
from .fileio import (
    bump_version, compute_principle_hash, compute_requirement_hash, compute_tbd_hash, parse_semver, utcnow_iso,
)
from .models import Requirement


@dataclass(frozen=True)
class ArtefactKind:
    """What differs between kinds: where they live in the store and which fields their hash covers."""
    name: str
    collection: str                      # attribute of Store that holds them
    hash_fn: Callable[[dict[str, Any]], str]


REQUIREMENT = ArtefactKind("requirement", "requirements", compute_requirement_hash)
PRINCIPLE = ArtefactKind("principle", "principles", compute_principle_hash)
DECISION = ArtefactKind("decision", "decisions", compute_tbd_hash)

# Decisions (#371). A decision is pending (status ``proposed``) until it is accepted, rejected or superseded.
# ``open`` and ``in_progress`` are the statuses of the old TBD kind, still read so an unmigrated repository works.
PENDING_DECISION_STATUSES = ("proposed", "open", "in_progress")
DECISION_STATUSES = ("proposed", "accepted", "rejected", "superseded")
LEGACY_DECISION_STATUS = {"open": "proposed", "in_progress": "proposed", "resolved": "accepted", "cancelled": "rejected"}
# Link types that point a requirement at a decision. ``tbd`` is the old name.
DECISION_LINK_TYPES = ("decision", "tbd")
# ``[DEC-012]`` in requirement text names a decision; ``[TBD-002]`` is an old marker, resolved through an alias.
DECISION_MARKER = re.compile(r"\[((?:DEC|TBD)-[A-Za-z0-9_-]+)\]")


def legacy_decision_status(status: Optional[str]) -> Optional[str]:
    """The decision status for a status of the old TBD kind; other values are returned unchanged."""
    return LEGACY_DECISION_STATUS.get(status, status) if status else status


def is_pending_decision(item: Mapping[str, Any]) -> bool:
    """True for a live decision that has not been made yet."""
    return not item.get("deleted") and item.get("status") in PENDING_DECISION_STATUSES

# Nested blocks whose sub-fields a caller may send alone (for example just ``approval.approved_by``).
DEEP_MERGE_KEYS = frozenset({"content", "approval", "review", "verification", "implementation"})


def history_entry(version: str, author: str, summary: str, change_ref: Optional[str] = None,
                  now: Optional[str] = None) -> dict[str, Any]:
    """One audit record. The author is the logged-in user when there is one."""
    return {"version": version, "date": now or utcnow_iso(), "modified_by": resolve_author(author),
            "summary": summary, "commit_sha": None, "change_ref": change_ref}


def seal_new(kind: ArtefactKind, data: dict[str, Any], author: str) -> dict[str, Any]:
    """Stamp a freshly built artefact: first history entry, content hash, timestamps unchanged."""
    data["history"] = [history_entry("1.0.0", author, "Initial draft.", now=data.get("created"))]
    data["content_hash"] = kind.hash_fn(data)
    return data


def apply_fields(data: dict[str, Any], fields: Mapping[str, Any], deep_merge: bool = False) -> None:
    """Write ``fields`` onto ``data``. With ``deep_merge`` the nested blocks are merged, not replaced."""
    for key, value in fields.items():
        if deep_merge and key in DEEP_MERGE_KEYS and isinstance(value, dict) and isinstance(data.get(key), dict):
            data[key] = {**data[key], **value}
        else:
            data[key] = value


def record_change(kind: ArtefactKind, data: dict[str, Any], increment: str, author: str,
                  summary: str, change_ref: Optional[str] = None, *, bump: bool = True) -> bool:
    """After ``data`` was edited: rehash, bump the version if the content changed, stamp the time and
    append to the history (never truncated: it is the audit trail). Returns whether the content changed.

    With ``bump=False`` (a git repository, #384) the version is left alone: it moves when the change is
    committed (see :func:`record_commit`), so a plain save never changes the version the UI shows."""
    old_hash = data.get("content_hash", "")
    new_hash = kind.hash_fn(data)
    changed = new_hash != old_hash
    if changed:
        if bump:
            data["version"] = bump_version(data.get("version", "1.0.0"), increment)
        data["content_hash"] = new_hash
    now = utcnow_iso()
    data["last_modified"] = now
    data["history"] = list(data.get("history") or []) + [
        history_entry(data["version"], author, summary, change_ref, now=now)]
    return changed


def _semver_key(version: str) -> tuple[int, int, int]:
    v = parse_semver(version)
    return int(v["major"]), int(v["minor"]), int(v["patch"])


def record_commit(kind: ArtefactKind, data: dict[str, Any], committed: Optional[Mapping[str, Any]],
                  increment: str, author: str, summary: str, change_ref: Optional[str] = None) -> bool:
    """Before ``data`` is committed: set the version the commit carries and add the commit's history entry.

    ``committed`` is the copy in the last commit (None for a file never committed). The version moves once
    per commit, from the committed version, and only when the content differs from that copy: saving five
    times and committing once is one version step. A new item keeps its first version. Returns whether
    the version moved."""
    data["content_hash"] = kind.hash_fn(data)
    moved = False
    if committed is not None and committed.get("content_hash") != data["content_hash"]:
        base = str(committed.get("version") or "1.0.0")
        target = bump_version(base, increment)
        ahead = _semver_key(str(data.get("version") or "0.0.0")) >= _semver_key(target)
        if not ahead:  # already bumped past the committed copy (an older repository): keep it
            data["version"] = target
        moved = data.get("version") != committed.get("version")
    now = utcnow_iso()
    data["last_modified"] = now
    data["history"] = list(data.get("history") or []) + [
        history_entry(data.get("version", "1.0.0"), author, summary, change_ref, now=now)]
    return moved


def mark_deleted(data: dict[str, Any]) -> None:
    """Soft delete: the file stays (git history, restores) and the item drops out of every live view."""
    data["deleted"] = True
    data["last_modified"] = utcnow_iso()


# ---------------------------------------------------------------------------
# New requirements are built from the typed model (ARC-06)
# ---------------------------------------------------------------------------

# Keys the tool sets itself: a caller cannot supply them when creating an item.
_SYSTEM_KEYS = frozenset({
    "schema_version", "type", "tool_version", "uid", "id", "version",
    "content_hash", "created", "last_modified", "deleted", "history",
})


def _plain(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(by_alias=True, mode="json", exclude_unset=True)
    return copy.deepcopy(value)


def requirement_defaults() -> dict[str, Any]:
    """Every key of a stored requirement with its default, in file order (``uid`` and ``id`` are ``None``)."""
    out: dict[str, Any] = {}
    for name, field in Requirement.model_fields.items():
        key = field.alias or name
        out[key] = None if field.is_required() and name != "title" else _plain(field.get_default(call_default_factory=True))
    return out


def new_requirement(fields: Mapping[str, Any], *, uid: str, item_id: str, now: str, tool_version: str) -> dict[str, Any]:
    """A new requirement: the model's defaults, overridden by the supplied ``fields`` that the model knows."""
    data = requirement_defaults()
    for key in data:
        if key not in _SYSTEM_KEYS and key in fields:
            data[key] = fields[key]
    data.update(uid=uid, id=item_id, tool_version=tool_version, created=now, last_modified=now)
    return data
