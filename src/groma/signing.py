"""
groma.signing
===============
Approval signatures that verify in every clone (#353).

Each person has an Ed25519 key. The private half stays on their machine (``~/.groma/keys/``); the public half is
committed in ``.groma/keys/<name>.pub``, so every clone and CI can check who approved what. A server signs with a
key of its own, recording the person who was logged in. Keys are ordinary OpenSSH keys, so the same one can sign
git commits. A ``.pub`` file may have several lines: add a new key below the old one and old approvals still verify.

Whoever can change ``.groma/keys/`` decides who may sign as whom, so changes there need a review (CODEOWNERS).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Iterable, Optional

from groma.confdir import config_dir, legacy_home
from groma.git_ops import run_git
from groma.models.config import RepoConfig
from groma.stores.records import file_name

PREFIX = "SIG-v3-"
SERVER = "server"                       # approval["signer"] when a server signed for a logged-in user
SERVER_PUBLIC = "_server.pub"           # no user name gives this file name: file_name() never starts with "_"
SERVER_PRIVATE = ".signing_key"


class NoKey(RuntimeError):
    """There is no key to sign with."""


# -- where keys are ---------------------------------------------------------------------------------

def private_path(user: str) -> Path:
    base = os.environ.get("GROMA_KEY_DIR")
    return (Path(base) if base else legacy_home() / "keys") / file_name(user)


def public_path(root: Path, user: Optional[str]) -> Path:
    """The committed public key(s) of ``user``, or the server's for None."""
    return config_dir(root) / "keys" / (SERVER_PUBLIC if user is None else f"{file_name(user)}.pub")


def server_private_path(root: Path) -> Path:
    return config_dir(root) / SERVER_PRIVATE


def _key_id(line: str) -> str:
    """``ssh-ed25519 AAAA...`` without the comment."""
    return " ".join(line.split()[:2])


def public_keys(root: Path, user: Optional[str]) -> list[str]:
    path = public_path(root, user)
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return [_key_id(line) for line in lines if line.startswith("ssh-ed25519 ")]


def fingerprint(key: str) -> str:
    digest = hashlib.sha256(base64.b64decode(key.split()[1])).digest()
    return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")


# -- making and publishing keys ---------------------------------------------------------------------

def _load(path: Path) -> Any:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import load_ssh_private_key
    try:
        key = load_ssh_private_key(path.read_bytes(), password=None)
    except (OSError, ValueError, TypeError) as exc:
        raise NoKey(f"Could not read the signing key {path}: {exc}") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise NoKey(f"{path} is not an Ed25519 key")
    return key


def _public_of(path: Path) -> str:
    from cryptography.hazmat.primitives import serialization as s
    return _load(path).public_key().public_bytes(s.Encoding.OpenSSH, s.PublicFormat.OpenSSH).decode()


def create(path: Path) -> None:
    """Write a new private key, readable by its owner only. Never replaces one."""
    from cryptography.hazmat.primitives import serialization as s
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    data = Ed25519PrivateKey.generate().private_bytes(s.Encoding.PEM, s.PrivateFormat.OpenSSH, s.NoEncryption())
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as fh:
        fh.write(data)


def publish(root: Path, user: Optional[str], private: Path) -> bool:
    """Add the public half of ``private`` to the repository. True when it was not there yet."""
    key = _public_of(private)
    if key in public_keys(root, user):
        return False
    path = public_path(root, user)
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(old + ("\n" if old and not old.endswith("\n") else "") + f"{key} {user or 'groma server'}\n",
                    encoding="utf-8", newline="\n")
    return True


def ensure_server_key(root: Path, config: Any = None) -> Path:
    """The server's private key, made and published the first time. Its public half is committed at once, or the
    first approvals would not verify anywhere else."""
    from groma.auth import ensure_secrets_ignored
    private = server_private_path(root)
    if not private.exists():
        ensure_secrets_ignored(root)
        create(private)
    if publish(root, None, private) and run_git(["rev-parse", "HEAD"], root)[0] == 0:
        from groma.git_ops import commit, stage_file
        path = public_path(root, None)
        try:
            stage_file(root, path)
            git = (config or RepoConfig()).git
            commit(root, "Publish the server's signing key", git.commit_name, git.commit_email, paths=[path])
        except RuntimeError:
            pass    # left uncommitted; `req doctor` says so
    return private


# -- approvals --------------------------------------------------------------------------------------

def _message(uid: str, approval: dict[str, Any]) -> bytes:
    return json.dumps(["groma-approval-v3", uid, str(approval.get("signed_version", "")),
                       str(approval.get("approved_by", "")), str(approval.get("signed_hash", "")),
                       str(approval.get("approved_date", "")), str(approval.get("signer") or ""),
                       bool(approval.get("identity_verified"))], ensure_ascii=False).encode("utf-8")


def can_sign(root: Path, user: str) -> bool:
    """Has this machine a key for ``user`` whose public half is in the repository?"""
    path = private_path(user)
    try:
        return path.exists() and _public_of(path) in public_keys(root, user)
    except NoKey:
        return False


def sign(root: Path, uid: str, approval: dict[str, Any], config: Any = None) -> bool:
    """Sign ``approval`` in place with the server's key for a logged-in user, or the approver's own key.
    False when the approver has none here."""
    user = str(approval.get("approved_by", ""))
    if approval.get("identity_verified"):
        private = ensure_server_key(root, config)
        approval["signer"] = SERVER
    elif can_sign(root, user):
        private = private_path(user)
        approval.pop("signer", None)
    else:
        return False
    raw = _load(private).sign(_message(uid, approval))
    approval["signature"] = PREFIX + base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return True


def signer_keys(root: Path, approval: dict[str, Any]) -> list[str]:
    """The keys that may have signed ``approval``."""
    return public_keys(root, None if approval.get("signer") == SERVER else str(approval.get("approved_by", "")))


def verify(root: Path, uid: str, approval: dict[str, Any]) -> bool:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from cryptography.hazmat.primitives.serialization import load_ssh_public_key
    text = str(approval.get("signature", ""))[len(PREFIX):]
    try:
        raw = base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))
    except ValueError:
        return False
    for line in signer_keys(root, approval):
        try:
            key = load_ssh_public_key(line.encode())
            if isinstance(key, Ed25519PublicKey):
                key.verify(raw, _message(uid, approval))
                return True
        except (InvalidSignature, ValueError):
            continue
    return False


# -- commits ----------------------------------------------------------------------------------------

def commit_args(root: Path, server: bool = False) -> list[str]:
    """``git -c`` options that say which key signs a commit: the server's for a logged-in user, otherwise the
    user's own git signing set-up, or their Groma key when git has none."""
    from groma.actor import current_actor
    from groma.identity import git_identity
    if server or current_actor.get() is not None:
        private = ensure_server_key(root)
    else:
        if run_git(["config", "user.signingkey"], root)[0] == 0 or run_git(["config", "gpg.format"], root)[0] == 0:
            return []
        me = git_identity(root)
        if me is None or not can_sign(root, me.name):
            return []
        private = private_path(me.name)
    return ["-c", "gpg.format=ssh", "-c", f"user.signingkey={private.as_posix()}"]


def allowed_signers(keys: Iterable[str]) -> str:
    return "".join(f'groma namespaces="git" {key}\n' for key in keys)
