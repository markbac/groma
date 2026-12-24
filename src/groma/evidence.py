"""
groma.evidence
================
Evidence for approvals in git: is the commit that brought an approval in signed by the approver (#353)?

A squash or rebase merge on the git host makes a new commit that the approver did not sign. A repository that
relies on signed commits has to merge with merge commits.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path
from typing import Any, Optional

from groma import signing
from groma.git_ops import is_git_repo, run_git

_SIGNATURE = re.compile(r"SIG-v\d-[A-Za-z0-9_-]+")
# Commits never change, so a good result holds for as long as the keys are the same.
_verified: set[tuple[str, str, str]] = set()


def introduced(root: Path) -> dict[str, str]:
    """Approval signature -> the newest commit that added it. Moving a file does not count."""
    rc, out, _ = run_git(["log", "-M", "-p", "-U0", "--no-color", "--no-ext-diff", "--format=%x00%H",
                          "-G", "SIG-v[0-9]-", "--", "*.yaml"], root)
    found: dict[str, str] = {}
    if rc != 0:
        return found
    for part in out.split("\x00")[1:]:
        sha, _, patch = part.partition("\n")
        for line in patch.splitlines():
            if line.startswith("+"):
                for signature in _SIGNATURE.findall(line):
                    found.setdefault(signature, sha.strip())
    return found


def commit_status(root: Path, sha: str, keys: list[str]) -> str:
    """``signed`` (by one of ``keys``), ``unsigned`` or ``wrong_key``."""
    cached = (str(root), sha, "\n".join(keys))
    if cached in _verified:
        return "signed"
    rc, mark, _ = run_git(["cat-file", "commit", sha], root)
    if rc != 0 or "\ngpgsig" not in mark.split("\n\n", 1)[0]:
        return "unsigned"
    if keys:
        with tempfile.TemporaryDirectory() as tmp:
            signers = Path(tmp) / "allowed_signers"
            signers.write_text(signing.allowed_signers(keys), encoding="utf-8", newline="\n")
            rc, _, _ = run_git(["-c", f"gpg.ssh.allowedSignersFile={signers.as_posix()}", "verify-commit", sha], root)
        if rc == 0:
            _verified.add(cached)
            return "signed"
    return "wrong_key"


def commit_evidence(root: Path, items: list[dict[str, Any]]) -> dict[str, dict[str, str]]:
    """For each approved item: ``{"status", "commit"}``. ``uncommitted`` is an approval git does not have yet."""
    approved = [r for r in items if (r.get("approval") or {}).get("signature")]
    if not approved or not is_git_repo(root):
        return {r["uid"]: {"status": "uncommitted", "commit": ""} for r in approved}
    commits = introduced(root)
    out = {}
    for r in approved:
        approval = r["approval"]
        sha = commits.get(str(approval["signature"]), "")
        # Older approvals do not say who signed, but a verified login means that a server made the commit.
        by_server = approval.get("signer") == signing.SERVER or bool(approval.get("identity_verified"))
        keys = signing.public_keys(root, None if by_server else str(approval.get("approved_by", "")))
        out[r["uid"]] = {"status": commit_status(root, sha, keys) if sha else "uncommitted", "commit": sha}
    return out


def report(store: Any) -> list[dict[str, Any]]:
    """Both kinds of evidence for every signed approval, for `req verify --approvals` and the audit package."""
    from groma.auth import check_approval
    items = [r for r in store.requirement_map().values()
             if not r.get("deleted") and (r.get("approval") or {}).get("signature")]
    commits = commit_evidence(store.root, items)
    return [{"uid": r["uid"], "id": r.get("id"), "title": r.get("title", ""),
             "approved_by": r["approval"].get("approved_by"), "approved_date": r["approval"].get("approved_date"),
             "signed_version": r["approval"].get("signed_version"), "signed_hash": r["approval"].get("signed_hash"),
             "signer": r["approval"].get("signer") or "approver", "signature": r["approval"]["signature"],
             "item_signature": check_approval(r, store.root, shared=is_shared(store.config)),
             "commit_signature": commits[r["uid"]]["status"], "commit": commits[r["uid"]]["commit"]}
            for r in sorted(items, key=lambda r: str(r.get("id") or r["uid"]))]


def is_shared(config: Any) -> bool:
    """Do people work on this repository in clones of their own?"""
    from groma.modes import resolve_mode
    return "shared-repo" in (resolve_mode(config.mode), config.mode) or config.server.upstream is not None


def check_policy(root: Path, policy: Optional[str], items: list[dict[str, Any]],
                 verdicts: dict[str, str]) -> list[tuple[str, str, str]]:
    """``(level, uid, message)`` for each approved item without the evidence that ``approval_evidence`` asks for."""
    if not policy:
        return []
    approved = [r for r in items if (r.get("approval") or {}).get("status") == "approved"]
    commits = commit_evidence(root, approved) if policy in ("signed_commit", "both") else {}
    out = []
    for r in approved:
        uid, who = r["uid"], r["approval"].get("approved_by")
        if policy in ("item_signature", "both"):
            verdict = verdicts.get(uid, "none")
            if verdict != "valid" or not str(r["approval"].get("signature", "")).startswith(signing.PREFIX):
                out.append(("error", uid, f"The approval by {who} has no valid signature made with their own key or "
                            "the server's: approve it again"))
        if policy in ("signed_commit", "both"):
            status = commits.get(uid, {}).get("status", "unsigned")
            if status == "uncommitted":
                out.append(("warning", uid, "The approval is not committed yet, so no signed commit backs it"))
            elif status != "signed":
                out.append(("error", uid, f"The commit with the approval by {who} is "
                            + ("not signed" if status == "unsigned" else "not signed with their key")))
    return out
