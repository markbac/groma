"""
groma.git_ops
===============
Git integration. Wraps the git CLI via subprocess.
"""

from __future__ import annotations

import logging
import re
import subprocess
from pathlib import Path
from typing import Optional

log = logging.getLogger(__name__)

_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/~^@{}+-]{0,199}$")


class InvalidRef(ValueError):
    """A user-supplied git ref / tag name failed validation."""


def validate_ref(ref: str) -> str:
    """Return ``ref`` if it is a safe git revision or tag name, else raise InvalidRef.

    Rejects anything starting with ``-`` (option injection, e.g. ``--output=...``),
    ranges (``..``), whitespace/control characters and over-long values.
    """
    if not isinstance(ref, str) or not _REF_RE.match(ref) or ".." in ref or ref.endswith(".lock"):
        raise InvalidRef(f"Invalid git ref: {ref!r}")
    return ref


def run_git(args: list[str], cwd: Path, env: Optional[dict[str, str]] = None) -> tuple[int, str, str]:
    """Run a git command, return (returncode, stdout, stderr). ``env`` adds to the environment."""
    import os
    result = subprocess.run(
        ["git"] + args,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, **env} if env else None,
    )
    return result.returncode, result.stdout.strip(), result.stderr.strip()


def _porcelain(args: list[str], cwd: Path) -> tuple[int, list[str]]:
    """``git status --porcelain`` lines with their leading status column intact (run_git strips the output,
    which turned the first line's " M" into "M " and misreported it as staged).

    Git prints these paths from the top of the repository. They are returned relative to ``cwd``, and files outside
    it are left out, so a Groma folder inside a larger repository works (#453)."""
    result = subprocess.run(["git", "-c", "core.quotepath=false", *args], cwd=str(cwd), capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    prefix = repo_prefix(cwd)
    lines = []
    for line in result.stdout.splitlines():
        if len(line) < 4:
            continue
        name = line[3:].split(" -> ")[-1].strip().strip('"')
        if name.startswith(prefix):
            lines.append(line[:3] + name[len(prefix):])
    return result.returncode, lines


def repo_prefix(path: Path) -> str:
    """Where ``path`` is below the top of its git repository, as ``docs/groma/``; empty at the top (or without git)."""
    if (path / ".git").exists():
        return ""
    rc, out, _ = run_git(["rev-parse", "--show-prefix"], path)
    return out if rc == 0 else ""


def is_git_repo(path: Path) -> bool:
    rc, _, _ = run_git(["rev-parse", "--git-dir"], path)
    return rc == 0


def remotes(path: Path) -> list[str]:
    """Names of the configured git remotes."""
    rc, out, _ = run_git(["remote"], path)
    return out.split() if rc == 0 else []


_IN_PROGRESS_MARKERS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")


def has_conflicts(path: Path) -> bool:
    """True if a merge/rebase/cherry-pick is in progress or any file is unmerged.

    Cheap and exact: it looks for git's in-progress markers and asks for unmerged
    index entries, instead of parsing the whole of ``git status``.
    """
    git_dir = path / ".git"
    if not git_dir.is_dir():    # a folder inside a larger repository, or a linked worktree
        rc, out, _ = run_git(["rev-parse", "--absolute-git-dir"], path)
        git_dir = Path(out) if rc == 0 and out else git_dir
    if git_dir.is_dir() and any((git_dir / m).exists() for m in _IN_PROGRESS_MARKERS):
        return True
    rc, out, _ = run_git(["ls-files", "-u"], path)
    return rc == 0 and bool(out.strip())


def dirty_paths(path: Path, prefixes: tuple[str, ...]) -> list[str]:
    """Paths with uncommitted changes (staged, unstaged or untracked) under any of ``prefixes``."""
    rc, lines = _porcelain(["status", "--porcelain", "-uall", "--", *prefixes], path)
    if rc != 0:
        return []
    return [line[3:] for line in lines]


def item_changes(path: Path, prefixes: tuple[str, ...]) -> list[tuple[str, str]]:
    """``(relative path, state)`` for each uncommitted file under ``prefixes``, untracked files listed one by
    one (#383). ``state`` is ``new`` (never committed), ``staged``, ``modified`` or ``deleted``."""
    rc, lines = _porcelain(["status", "--porcelain", "--no-renames", "-uall", "--", *prefixes], path)
    if rc != 0:
        return []
    changes = []
    for line in lines:
        xy, fname = line[:2], line[3:]
        if "D" in xy:
            state = "deleted"
        elif xy == "??" or xy[0] == "A":
            state = "new"
        elif xy[1] in ("M", "T"):
            state = "modified"
        else:
            state = "staged"
        changes.append((fname, state))
    return changes


def git_status(path: Path) -> dict[str, list[str]]:
    """Return staged, unstaged, and untracked file lists."""
    rc, lines = _porcelain(["status", "--porcelain"], path)
    staged, unstaged, untracked = [], [], []
    for line in lines:
        xy = line[:2]
        fname = line[3:]
        if xy[0] in ("A", "M", "D", "R", "C") and xy[0] != " ":
            staged.append(fname)
        if xy[1] in ("M", "D"):
            unstaged.append(fname)
        if xy == "??":
            untracked.append(fname)
    return {"staged": staged, "unstaged": unstaged, "untracked": untracked}


def stage_file(repo_root: Path, file_path: Path) -> None:
    """Stage a single file."""
    rel = file_path.relative_to(repo_root)
    rc, _, err = run_git(["add", "--", str(rel)], repo_root)
    if rc != 0 and file_path.exists():      # a deletion that is staged already has nothing left to add
        raise RuntimeError(f"git add failed: {err}")


def unstage_file(repo_root: Path, file_path: Path) -> None:
    """Remove a single file from the index (best effort), keeping its working-tree content."""
    rel = file_path.relative_to(repo_root)
    run_git(["reset", "-q", "--", str(rel)], repo_root)


class NothingToCommit(RuntimeError):
    """Raised by commit() when there is nothing staged."""


def commit(
    repo_root: Path,
    message: str,
    author_name: str = "Requirements Tool",
    author_email: str = "groma@example.com",
    paths: Optional[list[Path]] = None,
    *,
    committer_name: Optional[str] = None,
    committer_email: Optional[str] = None,
    sign: bool = False,
) -> str:
    """Commit staged files and return the commit SHA.

    The committer defaults to the author. With ``paths``, only those files are committed
    (``git commit --only``); anything else that happens to be staged is left staged and uncommitted.
    """
    env_extras = {
        "GIT_AUTHOR_NAME": author_name,
        "GIT_AUTHOR_EMAIL": author_email,
        "GIT_COMMITTER_NAME": committer_name or author_name,
        "GIT_COMMITTER_EMAIL": committer_email or author_email,
    }
    import os
    env = {**os.environ, **env_extras}
    if sign:
        from .signing import commit_args
        key = commit_args(repo_root)
    else:
        key = []
    result = subprocess.run(
        ["git", *key, "commit", "-m", message] + (["-S"] if sign else [])
        + (["--only", "--", *[str(Path(p).relative_to(repo_root)) for p in paths]] if paths else []),
        cwd=str(repo_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        if "nothing to commit" in detail or "no changes added to commit" in detail:
            raise NothingToCommit("Nothing staged to commit")
        raise RuntimeError(f"git commit failed: {detail}")
    # Extract SHA
    rc, sha, _ = run_git(["rev-parse", "HEAD"], repo_root)
    return sha if rc == 0 else ""


def attribution(store, paths: list[Path]):
    """Who a commit of ``paths`` is attributed to (see ``groma.identity``)."""
    from .identity import for_commit
    return for_commit(store, paths)


def amend_commit(repo_root: Path) -> str:
    """Amend the last commit (used for post-commit SHA writeback)."""
    result = subprocess.run(
        ["git", "commit", "--amend", "--no-edit"],
        cwd=str(repo_root),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"git commit --amend failed: {result.stderr}")
    rc, sha, _ = run_git(["rev-parse", "HEAD"], repo_root)
    return sha if rc == 0 else ""


def git_log(repo_root: Path, file_path: Path, max_count: int = 20) -> list[dict]:
    """Return git log entries for a specific file."""
    rel = str(file_path.relative_to(repo_root))
    rc, out, _ = run_git(
        ["log", f"--max-count={max_count}", "--pretty=format:%H|%an|%ae|%ai|%s", "--", rel],
        repo_root,
    )
    entries = []
    if rc == 0 and out:
        for line in out.splitlines():
            parts = line.split("|", 4)
            if len(parts) == 5:
                entries.append({
                    "sha": parts[0],
                    "author_name": parts[1],
                    "author_email": parts[2],
                    "date": parts[3],
                    "subject": parts[4],
                })
    base = commit_url_base(repo_root) if entries else None
    if base:
        for e in entries:
            e["url"] = f"{base}/{e['sha']}"
    return entries


def commit_url_base(repo_root: Path) -> Optional[str]:
    """``https://host/owner/repo/commit`` for an ``origin`` on GitHub, GitLab or Bitbucket, else None (#392), so
    the UI can link each commit of an item to the web page that shows it."""
    import re
    rc, out, _ = run_git(["remote", "get-url", "origin"], repo_root)
    url = out.strip() if rc == 0 else ""
    m = (re.match(r"^git@([^:]+):(.+?)(?:\.git)?/?$", url)
         or re.match(r"^(?:ssh://git@|https?://(?:[^@/]+@)?)([^/:]+)(?::\d+)?/(.+?)(?:\.git)?/?$", url))
    if not m:
        return None
    host, path = m.group(1), m.group(2)
    if "github" in host or "gitlab" in host:
        return f"https://{host}/{path}/{'-/commit' if 'gitlab' in host else 'commit'}"
    if "bitbucket" in host:
        return f"https://{host}/{path}/commits"
    return None


def git_create_tag(repo_root: Path, tag_name: str, message: str = "",
                   env: Optional[dict[str, str]] = None) -> str:
    """Create an annotated git tag at HEAD. Returns the SHA. ``env`` can name the tagger."""
    validate_ref(tag_name)
    if message:
        rc, out, err = run_git(["tag", "-a", tag_name, "-m", message], repo_root, env)
    else:
        rc, out, err = run_git(["tag", tag_name], repo_root, env)
    if rc != 0:
        raise RuntimeError(f"git tag failed: {err}")
    rc2, sha, _ = run_git(["rev-parse", tag_name + "^{}"], repo_root)
    return sha if rc2 == 0 else ""


def git_list_tags(repo_root: Path, prefix: str = "") -> list[dict]:
    """List tags, optionally filtered by prefix. Returns [{name, sha, date, message}]."""
    pattern = f"{prefix}*" if prefix else "*"
    rc, out, _ = run_git(
        ["tag", "-l", pattern, "--format=%(refname:short)|%(objectname:short)|%(creatordate:iso)|%(subject)"],
        repo_root,
    )
    tags = []
    if rc == 0 and out:
        for line in out.splitlines():
            if not line.strip():
                continue
            parts = line.split("|", 3)
            if len(parts) >= 2:
                tags.append({
                    "name": parts[0],
                    "sha": parts[1],
                    "date": parts[2] if len(parts) > 2 else "",
                    "message": parts[3] if len(parts) > 3 else "",
                })
    return sorted(tags, key=lambda t: t.get("date", ""), reverse=True)


def git_diff_tree(repo_root: Path, ref_a: str, ref_b: str = "HEAD") -> list[dict]:
    """List files changed between two refs. Returns [{path, status}]."""
    validate_ref(ref_a)
    validate_ref(ref_b)
    rc, out, _ = run_git(["diff", "--relative", "--name-status", ref_a, ref_b, "--"], repo_root)
    changes = []
    if rc == 0 and out:
        for line in out.splitlines():
            parts = line.split("\t", 1)
            if len(parts) == 2:
                changes.append({"status": parts[0], "path": parts[1]})
    return changes


def git_show_file(repo_root: Path, ref: str, file_path: Path) -> Optional[str]:
    """Return file content at a specific git ref, or None if not found."""
    validate_ref(ref)
    try:
        rel = file_path.relative_to(repo_root).as_posix()
        rc, out, _ = run_git(["show", f"{ref}:./{rel}"], repo_root)
        return out if rc == 0 else None
    except Exception:
        return None
