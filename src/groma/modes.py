"""
groma.modes
=============
How a repository is used (#346).

``local``
    One person, one repository, no login.
``server``
    A central ``groma-server`` with logins and roles, used by many clients.
``shared-repo``
    Each person runs groma locally against their own clone and shares work by pushing to and pulling
    from a git remote. The git host and CI act as the gatekeeper.

The repository's default is ``mode`` in ``.groma/config.yaml``. ``GROMA_MODE`` overrides it on one
machine, so a server can host a checkout of a repository whose default is ``shared-repo``.
"""

from __future__ import annotations

import os
from typing import Optional

MODES = ("local", "server", "shared-repo")


def resolve_mode(configured: Optional[str] = None, explicit: Optional[str] = None) -> str:
    mode = (explicit or os.environ.get("GROMA_MODE") or configured or "local").strip().lower()
    if mode not in MODES:
        raise ValueError(f"Invalid operating mode '{mode}' (expected one of {MODES})")
    return mode


# Need one server that everybody is connected to. In a clone there is nobody else to show or lock out, and a
# webhook would announce changes that have not been pushed yet, and may never be.
NEEDS_SERVER = ("presence", "locks", "webhooks")


def unavailable_features(mode: str) -> list[str]:
    """What cannot work in ``mode``, for clients to leave out."""
    return list(NEEDS_SERVER) if mode == "shared-repo" else []


def default_auth(mode: str) -> str:
    """The authentication mode an operating mode runs with unless one is given."""
    return "required" if mode == "server" else "local"
