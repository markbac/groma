"""
groma.features.version_step
=============================
Which version step a change calls for (#426): major when the statement of a requirement or principle changed, minor
when its acceptance criteria, rationale or other content did, patch for the rest. Both commit dialogs use it.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from groma import layout
from groma.identity import committed_copy

STEPS = ("patch", "minor", "major")


def _criteria(item: Mapping[str, Any]) -> list[str]:
    return [str(ac.get("text") or ac.get("description") or "").strip() for ac in item.get("acceptance_criteria") or []]


def suggest(before: Optional[Mapping[str, Any]], after: Mapping[str, Any], kind: str = "requirement",
            hierarchy: Any = None) -> dict[str, str]:
    """``{step, reason}`` for the change from ``before`` (the committed copy, None for a new item) to ``after``."""
    if before is None:
        return {"step": "patch", "reason": "New: it keeps its first version"}
    old, new = before.get("content") or {}, after.get("content") or {}
    changed = [k for k in dict.fromkeys([*old, *new]) if (old.get(k) or None) != (new.get(k) or None)]
    stated = kind == "principle" or (kind == "requirement" and layout.family(after.get("req_type"), hierarchy) == "requirement")
    if "description" in changed and stated:
        return {"step": "major", "reason": "Statement changed"}
    if _criteria(before) != _criteria(after):
        return {"step": "minor", "reason": "Acceptance criteria changed"}
    if changed:
        name = changed[0].replace("_", " ").capitalize()
        return {"step": "minor", "reason": f"{name} changed"}
    return {"step": "patch", "reason": "Only the title, details or wording around the content changed"}


def for_item(store: Any, kind: str, path: Any, after: Mapping[str, Any]) -> dict[str, str]:
    return suggest(committed_copy(store.root, path), after, kind, store.hierarchy)
