"""
groma.github_sync
===================
GitHub Integration Engine.
Links commits to requirements without changing the requirements themselves: links live in the
sidecar file ``.groma/commit_links.yaml``, so a commit message never creates a requirement
version, history entry or suspect flag. Only a server gets those webhooks, so only it writes the file; in
shared-repo mode the links are read from ``git log`` instead (#352).
"""

from __future__ import annotations
from groma.confdir import config_dir

import re
import threading
from typing import Any

from groma.fileio import load_yaml, save_yaml, utcnow_iso
from groma.git_ops import run_git
from groma.modes import resolve_mode
from groma.store import Store

# Anything that looks like an ID (``FR-001``, ``REQ-SYS-001``). Only candidates that match an existing
# requirement are ever used, so ``UTF-8`` or ``CVE-2024-1234`` in ordinary text link nothing.
REQ_REF_PATTERN = re.compile(r'(?<![A-Za-z0-9])#?([A-Z0-9]+-(?:[A-Z0-9]+-)?\d+)(?![A-Za-z0-9-])', re.IGNORECASE)
UID_PATTERN = re.compile(r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b', re.IGNORECASE)

LINKS_FILE = "commit_links.yaml"
_write_lock = threading.Lock()


def parse_requirement_refs(text: str, known: dict[str, str] | None = None) -> list[str]:
    """Extract requirement references (upper-cased) from text.

    With ``known`` (a map of upper-cased ID or UID to requirement UID) only references that exist are returned.
    """
    if not text:
        return []
    found = {m.upper() for m in REQ_REF_PATTERN.findall(text)}
    found |= {m.upper() for m in UID_PATTERN.findall(text)}
    if known is not None:
        found &= set(known)
    return sorted(found)


def build_ref_index(store: Store) -> dict[str, str]:
    """Map upper-cased human ID and UID of every live requirement to its UID."""
    index: dict[str, str] = {}
    for uid, req in store.requirement_map().items():
        if req.get("deleted"):
            continue
        index[uid.upper()] = uid
        if req.get("id"):
            index[str(req["id"]).upper()] = uid
    return index


def _links_path(store: Store):
    return config_dir(store.root) / LINKS_FILE


def load_commit_links(store: Store, uid: str | None = None):
    path = _links_path(store)
    data = (load_yaml(path) if path.exists() else {}) or {}
    return data.get(uid, []) if uid is not None else data


def commits_for(store: Store, uid: str) -> list[dict[str, Any]]:
    """The commits that mention an item: what the webhook recorded, and in shared-repo mode what ``git log`` says."""
    links = list(load_commit_links(store, uid))
    if resolve_mode(store.config.mode) != "shared-repo":
        return links
    known = {str(link.get("sha")) for link in links}
    return links + [link for link in _commits_from_log(store, uid) if link["sha"] not in known]


def _commits_from_log(store: Store, uid: str) -> list[dict[str, Any]]:
    item = store.requirement_map().get(uid)
    if item is None:
        return []
    keys = {str(k).upper() for k in (uid, item.get("id")) if k}
    rc, out, _ = run_git(["log", "--fixed-strings", "--regexp-ignore-case", *(f"--grep={k}" for k in sorted(keys)),
                          "--format=%H%x1f%an%x1f%cI%x1f%B%x1e"], store.root)
    if rc != 0:   # no git, or no commits yet
        return []
    rc, remote, _ = run_git(["remote", "get-url", "origin"], store.root)
    on_github = re.search(r"github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?$", remote) if rc == 0 else None
    repo = on_github.group(1) if on_github else ""
    links = []
    for entry in filter(None, (e.strip() for e in out.split("\x1e"))):
        sha, author, date, message = entry.split("\x1f", 3)
        if keys & set(parse_requirement_refs(message)):   # FR-0010 contains FR-001 but does not mention it
            links.append({"repo": repo, "sha": sha[:8], "message": message.splitlines()[0][:120], "author": author,
                          "url": f"https://github.com/{repo}/commit/{sha}" if repo else "", "ref": "", "linked_at": date})
    return links[::-1]   # oldest first, like the recorded ones


def process_github_push_event(store: Store, payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Link the commits of a push payload to the requirements they mention; returns the new links."""
    results: list[dict[str, Any]] = []
    repo_name = payload.get("repository", {}).get("full_name", "github")
    ref = payload.get("ref", "")
    index = build_ref_index(store)

    with _write_lock:
        links = load_commit_links(store)
        changed = False
        for commit in payload.get("commits", []):
            full_sha = commit.get("id", "")
            sha = full_sha[:8]
            msg = commit.get("message", "")
            author = commit.get("author", {}).get("username") or commit.get("author", {}).get("name", "github")
            url = commit.get("url") or f"https://github.com/{repo_name}/commit/{full_sha}"

            for key in parse_requirement_refs(msg, index):
                uid = index[key]
                entries = links.setdefault(uid, [])
                if any(e.get("repo") == repo_name and e.get("sha") == sha for e in entries):
                    continue
                entries.append({
                    "repo": repo_name, "sha": sha, "message": msg.splitlines()[0][:120] if msg else "",
                    "author": author, "url": url, "ref": ref, "linked_at": utcnow_iso(),
                })
                changed = True
                results.append({"uid": uid, "req_id": key, "commit_sha": sha, "repo": repo_name})
        if changed:
            save_yaml(_links_path(store), links)
    return results


# ── Issues and pull requests that mention a requirement ─────────────────────────────────────────────
# Kept in their own sidecar file, ``.groma/github_links.yaml`` ({uid: [link, ...]}), for the same reason
# as commits: an issue being edited or closed is not a change to the requirement.
GITHUB_LINKS_FILE = "github_links.yaml"
# GitHub event name -> the kind of link, which is also the key the issue or PR sits under in the payload.
ISSUE_EVENTS = {"issues": "issue", "pull_request": "pull_request"}


def _github_links_path(store: Store):
    return config_dir(store.root) / GITHUB_LINKS_FILE


def load_github_links(store: Store, uid: str | None = None):
    path = _github_links_path(store)
    data = (load_yaml(path) if path.exists() else {}) or {}
    return data.get(uid, []) if uid is not None else data


def _state(kind: str, obj: dict[str, Any]) -> str:
    """``open``, ``closed`` or, for a pull request, ``merged`` (and ``draft`` while it is one)."""
    if kind == "pull_request":
        if obj.get("merged") or obj.get("merged_at"):
            return "merged"
        if obj.get("state") == "open" and obj.get("draft"):
            return "draft"
    return "closed" if obj.get("state") == "closed" else "open"


def process_github_issue_event(store: Store, event: str, payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Link an issue or pull request to the requirements its title or description mentions.

    Each event brings the issue or PR as it is now, so the links are brought up to date: added for new
    mentions, updated (title, state) for existing ones, and removed where a mention was taken out or the
    issue was deleted. Returns one entry per requirement now linked to it.
    """
    kind = ISSUE_EVENTS.get(event)
    if kind is None:
        return []
    obj = payload.get(kind)
    if not isinstance(obj, dict) or obj.get("number") is None:
        return []
    repo_name = payload.get("repository", {}).get("full_name", "github")
    number = int(obj["number"])
    deleted = payload.get("action") == "deleted"
    index = build_ref_index(store)
    text = f"{obj.get('title') or ''}\n{obj.get('body') or ''}"
    mentioned = set() if deleted else {index[k] for k in parse_requirement_refs(text, index)}
    link = {
        "kind": kind, "repo": repo_name, "number": number, "title": (obj.get("title") or "")[:200],
        "state": _state(kind, obj), "url": obj.get("html_url") or f"https://github.com/{repo_name}/"
        f"{'pull' if kind == 'pull_request' else 'issues'}/{number}",
        "author": (obj.get("user") or {}).get("login", ""), "updated_at": obj.get("updated_at") or utcnow_iso(),
    }
    same = lambda e: e.get("kind") == kind and e.get("repo") == repo_name and e.get("number") == number  # noqa: E731

    results: list[dict[str, Any]] = []
    with _write_lock:
        links = load_github_links(store)
        changed = False
        for uid in list(links):                      # drop or refresh the links this issue already has
            entries = links[uid]
            kept = [e for e in entries if not same(e)]
            if uid in mentioned:
                old = next((e for e in entries if same(e)), None)
                kept.append({**link, "linked_at": old.get("linked_at", utcnow_iso()) if old else utcnow_iso()})
            if kept != entries:
                changed = True
                if kept:
                    links[uid] = kept
                else:
                    del links[uid]
        for uid in mentioned - set(links):           # first link for this requirement
            links[uid] = [{**link, "linked_at": utcnow_iso()}]
            changed = True
        for uid in sorted(mentioned):
            req = store.requirement_map().get(uid) or {}
            results.append({"uid": uid, "req_id": req.get("id"), "kind": kind, "number": number,
                            "repo": repo_name, "state": link["state"]})
        if changed:
            save_yaml(_github_links_path(store), links)
    return results
