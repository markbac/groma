"""
groma.features.changesets
===========================
Group edits on a git branch, review the requirement and field-level diff, then merge (FEAT-02).
"""

from __future__ import annotations

import re
from typing import Any

from groma.git_ops import run_git, is_git_repo
from groma.identity import MissingIdentity, for_action, git_env
from .diff import ref_diff
from .uncommitted import labels, uncommitted

PREFIX = "changeset/"
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,60}$")
TRACKED = ("requirements", "work", "principles", "decisions", "modules", "products")


class ChangeSetError(ValueError):
    pass


def _git(store, *args: str) -> str:
    code, out, err = run_git(list(args), store.root)
    if code != 0:
        raise ChangeSetError((err or out).strip() or f"git {args[0]} failed")
    return out.strip()


def _branch(name: str) -> str:
    name = re.sub(r"\s+", "-", (name or "").strip())      # "Release 1.0" becomes Release-1.0, as for baselines (#425)
    if not NAME.match(name or "") or ".." in name:
        raise ChangeSetError("Change set names use letters, digits, spaces, '.', '_' and '-'")
    return PREFIX + name


def _require_clean(store, action: str) -> None:
    """Refuse ``action`` while there are uncommitted changes, naming them (#420)."""
    changes = uncommitted(store, TRACKED)
    if changes:
        raise ChangeSetError(f"Commit or discard your changes before {action}: {labels(changes)}")


def current_branch(store) -> str:
    return _git(store, "rev-parse", "--abbrev-ref", "HEAD")


def _base_of(store, branch: str) -> str:
    code, out, _ = run_git(["config", f"branch.{branch}.reqtool-base"], store.root)
    return out.strip() if code == 0 and out.strip() else "main"


def create(store, name: str) -> dict[str, Any]:
    """Start a change set from the current branch and switch to it."""
    if not is_git_repo(store.root):
        raise ChangeSetError("The repository is not under git")
    branch = _branch(name)
    base = current_branch(store)
    if base.startswith(PREFIX):
        raise ChangeSetError("Already on a change set: merge or leave it first")
    _require_clean(store, "starting a change set")
    _git(store, "checkout", "-b", branch)
    _git(store, "config", f"branch.{branch}.reqtool-base", base)
    store.load()
    return {"name": branch[len(PREFIX):], "branch": branch, "base": base}


def current(store) -> str | None:
    """The name of the change set the repository is on, if it is on one."""
    code, here, _ = run_git(["symbolic-ref", "--short", "-q", "HEAD"], store.root)      # works before the first commit too
    here = here.strip()
    return here[len(PREFIX):] if code == 0 and here.startswith(PREFIX) else None


def _merged(store, branch: str, base: str) -> bool:
    """Whether a merge commit in ``base`` brought in the tip of ``branch``. A branch with nothing of its own yet is
    also contained in its base, so being contained is not enough to call it merged."""
    code, out, _ = run_git(["rev-list", "--merges", "--parents", base, "--"], store.root)
    tip = _git(store, "rev-parse", branch)
    return code == 0 and any(tip in line.split()[2:] for line in out.splitlines())


def delete(store, name: str) -> dict[str, Any]:
    """Delete the branch of a change set that is merged, so nothing is lost (#425)."""
    branch = _branch(name)
    if branch not in _branches(store):
        raise ChangeSetError(f"No change set named '{name}'")
    if branch == current_branch(store):
        raise ChangeSetError("You are on this change set: switch to another branch first")
    if not _merged(store, branch, _base_of(store, branch)):
        raise ChangeSetError(f"{name} is not merged: deleting it would lose its changes")
    _git(store, "branch", "-D", branch)
    return {"deleted": branch[len(PREFIX):]}


def listing(store) -> list[dict[str, Any]]:
    if not is_git_repo(store.root):
        return []
    here = current_branch(store)
    out = _git(store, "branch", "--list", PREFIX + "*", "--format=%(refname:short)")
    return [{"name": b[len(PREFIX):], "branch": b, "base": _base_of(store, b), "current": b == here,
             "merged": _merged(store, b, _base_of(store, b))}
            for b in out.splitlines() if b]


def diff(store, name: str) -> dict[str, Any]:
    branch = _branch(name)
    base = _base_of(store, branch)
    try:
        return {"name": name, "base": base, **ref_diff(store.root, base, branch)}
    except ValueError as exc:
        raise ChangeSetError(str(exc))


def switch(store, target: str) -> dict[str, Any]:
    """Leave the change set (``target`` is the base branch name) or enter another one."""
    _require_clean(store, "switching")
    branches = _branches(store)
    dest = target if target in branches else _branch(target)
    if dest not in branches:
        raise ChangeSetError(f"No branch or change set named '{target}'")
    _git(store, "checkout", dest)
    store.load()
    return {"branch": current_branch(store)}


def _branches(store) -> set[str]:
    return set(_git(store, "branch", "--format=%(refname:short)").splitlines())


def merge(store, name: str, reviewed_by: str) -> dict[str, Any]:
    """Merge a change set into its base. A named reviewer is required (the review step)."""
    if not (reviewed_by or "").strip():
        raise ChangeSetError("reviewed_by is required: a change set is merged only after review")
    branch = _branch(name)
    base = _base_of(store, branch)
    _require_clean(store, "merging")
    try:
        who = for_action(store)
    except MissingIdentity as exc:
        raise ChangeSetError(str(exc))
    _git(store, "checkout", base)
    message = f"Merge change set {name} (reviewed by {reviewed_by.strip()})"
    code, out, err = run_git(["merge", "--no-ff", branch, "-m", message], store.root, git_env(who))
    if code != 0:
        run_git(["merge", "--abort"], store.root)
        _git(store, "checkout", branch)
        store.load()
        raise ChangeSetError("Merge conflict: " + (err or out).strip()[:300])
    store.load()
    return {"merged": name, "into": base, "reviewed_by": reviewed_by.strip(), "sha": _git(store, "rev-parse", "--short", "HEAD")}
