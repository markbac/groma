"""Version control the store depends on (ARC-04): the commit of a checkout and fetching a module from a remote.

``GitVcs`` runs git. ``NullVcs`` records the calls and touches nothing, so module logic can be tested with no git.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Protocol

from .git_ops import run_git

_REMOTE_SCHEMES = ("http", "https", "ssh", "git")
_SCP_LIKE_RE = re.compile(r"^[A-Za-z0-9._-]+@[A-Za-z0-9.-]+:[A-Za-z0-9._~/-]+$")
_REMOTE_REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")


def _validate_remote_url(url: str) -> None:
    """Allow only plain http(s)/ssh/git URLs or scp-style ``user@host:path``.

    Rejects option-like values (leading ``-``, e.g. ``--upload-pack=...``),
    whitespace/control characters, ``ext::``/``file:`` transports and local paths.
    """
    from urllib.parse import urlparse

    if not url or url.startswith("-") or any(c.isspace() or ord(c) < 32 for c in url):
        raise ValueError("Unsupported git remote")
    if _SCP_LIKE_RE.match(url):
        return
    parsed = urlparse(url)
    if parsed.scheme not in _REMOTE_SCHEMES or not parsed.hostname:
        raise ValueError(f"Unsupported git remote URI scheme for '{url}'")


def _validate_remote_ref(ref: str) -> None:
    if not _REMOTE_REF_RE.match(ref) or ".." in ref:
        raise ValueError(f"Invalid git_ref '{ref}'")


def _git_remote(args: list[str], cwd: Path) -> None:
    """Run git for a network operation: restricted transports, no prompts, timeout."""
    cmd = [
        "git",
        "-c", "protocol.allow=never",
        "-c", "protocol.https.allow=always",
        "-c", "protocol.http.allow=always",
        "-c", "protocol.ssh.allow=always",
        "-c", "protocol.git.allow=always",
        *args,
    ]
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        res = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, env=env, timeout=180)
    except subprocess.TimeoutExpired:
        raise ValueError(f"git {args[0]} timed out")
    if res.returncode != 0:
        raise ValueError(f"git {args[0]} failed: {(res.stderr or res.stdout).strip()[:500]}")


class Vcs(Protocol):
    def head_commit(self, path: Path) -> str:
        """The commit ``path`` is at, or an empty string when it is not a git checkout."""

    def fetch_checkout(self, remote: str, ref: str, target: Path, cwd: Path) -> None:
        """Make ``target`` a checkout of ``remote`` at ``ref``: fetch into it if it is one, else clone."""

    def is_repo(self, path: Path) -> bool:
        """True when ``path`` is inside a git working tree (with or without a first commit)."""

    def committed_text(self, root: Path, path: Path) -> str | None:
        """The text of ``path`` as of the last commit, or None when it has never been committed."""


class GitVcs:
    def head_commit(self, path: Path) -> str:
        code, sha, _ = run_git(["rev-parse", "HEAD"], path)
        return sha.strip()[:40] if code == 0 else ""

    def fetch_checkout(self, remote: str, ref: str, target: Path, cwd: Path) -> None:
        target.mkdir(parents=True, exist_ok=True)
        if (target / ".git").exists():
            _git_remote(["fetch", "origin"], target)
            _git_remote(["checkout", ref, "--"], target)
        else:
            _git_remote(["clone", "--branch", ref, "--", remote, str(target)], cwd)

    def is_repo(self, path: Path) -> bool:
        code, out, _ = run_git(["rev-parse", "--is-inside-work-tree"], path)
        return code == 0 and out.strip() == "true"

    def committed_text(self, root: Path, path: Path) -> str | None:
        try:
            rel = Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
        except ValueError:
            return None
        code, out, _ = run_git(["show", f"HEAD:./{rel}"], root)
        return out if code == 0 else None


class NullVcs:
    """Records what was asked and does nothing, so no git is needed."""

    def __init__(self, commit: str = "", committed: dict[str, str] | None = None) -> None:
        self.commit = commit
        self.committed = committed      # path (posix) -> committed text; None means "not a git repository"
        self.fetches: list[tuple[str, str, Path]] = []

    def is_repo(self, path: Path) -> bool:
        return self.committed is not None

    def committed_text(self, root: Path, path: Path) -> str | None:
        return (self.committed or {}).get(Path(path).as_posix())

    def head_commit(self, path: Path) -> str:
        return self.commit

    def fetch_checkout(self, remote: str, ref: str, target: Path, cwd: Path) -> None:
        self.fetches.append((remote, ref, target))
