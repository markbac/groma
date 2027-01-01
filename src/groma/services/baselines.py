"""Baselines: annotated ``baseline/<name>`` tags on HEAD. Used by the API and by ``req baseline``."""

from __future__ import annotations

from typing import Any, Optional

from groma.features.uncommitted import uncommitted as uncommitted_files
from groma.git_ops import InvalidRef, git_create_tag, git_list_tags
from groma.identity import MissingIdentity, for_action, git_env
from groma.store import Store
from .errors import DirtyWorkingTree, GitFailure, Invalid, NoGitIdentity

PREFIX = "baseline/"
BASELINE_DIRS = ("requirements", "work", "principles", "tbds", "decisions", "modules", "products")


def _describe_dirty(store: Store) -> list[str]:
    """Ids of changed items, and the names of other changed files ("Product: Bike light")."""
    return sorted({e["id"] or e["title"] or e["path"] for e in uncommitted_files(store, BASELINE_DIRS)})


def list_all(store: Store) -> list[dict[str, Any]]:
    """Every baseline tag, newest first: ``{name, sha, date, message}``, where name includes the prefix."""
    return git_list_tags(store.root, prefix=PREFIX)


def create(store: Store, name: str, message: Optional[str] = None, allow_dirty: bool = False) -> dict[str, Any]:
    name = name.strip().replace(" ", "-")
    if not name:
        raise Invalid("name is required")
    tag = f"{PREFIX}{name}"
    message = message or f"Baseline: {name}"
    try:
        who = for_action(store)
    except MissingIdentity as exc:
        raise NoGitIdentity(str(exc)) from exc
    # A tag points at HEAD, so uncommitted edits would silently be left out of the baseline.
    uncommitted = _describe_dirty(store)
    if uncommitted and not allow_dirty:
        raise DirtyWorkingTree("Commit these changes first (or pass allow_dirty: true): " + ", ".join(uncommitted),
                               uncommitted=uncommitted)
    if uncommitted:
        message += "\n\nCreated with uncommitted changes not included in this baseline: " + ", ".join(uncommitted)
    try:
        sha = git_create_tag(store.root, tag, message, env=git_env(who, committer=who.author))
    except InvalidRef as exc:
        raise Invalid(f"'{name}' cannot be used as a baseline name: git does not allow it in a tag") from exc
    except RuntimeError as exc:
        raise GitFailure(str(exc)) from exc
    return {"tag": tag, "sha": sha, "name": name, "message": message, "uncommitted": uncommitted}
