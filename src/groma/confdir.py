"""Where a repository keeps Groma's settings and sidecar files.

New repositories use ``.groma/``. Repositories made before the rename (when the tool was called reqtool)
have ``.reqtool/`` instead, and keep using it until someone renames the folder (``git mv .reqtool .groma``).
This module has no imports from the rest of the package, so anything can use it.
"""
from __future__ import annotations

import os
from pathlib import Path

CONFIG_DIR = ".groma"
LEGACY_CONFIG_DIR = ".reqtool"     # remove the fallback in a later release (see legacy.py)
# Folders in it with one record per file, and personal state (#352). They are not settings.
RECORD_DIRS = ("reviews", "filter_presets", "notification_prefs", "local")


def config_dir(root: str | os.PathLike[str]) -> Path:
    """The repository's settings folder: ``.groma``, or ``.reqtool`` in a repository not yet moved over."""
    root = Path(root)
    new, old = root / CONFIG_DIR, root / LEGACY_CONFIG_DIR
    if not new.exists() and old.is_dir():
        return old
    return new


def config_dir_names() -> tuple[str, str]:
    """Both folder names, for matching paths (file watcher, .gitignore checks)."""
    return CONFIG_DIR, LEGACY_CONFIG_DIR


def legacy_home() -> Path:
    """The per-user folder (downloaded tools): ``~/.groma``, or ``~/.reqtool`` if only that exists."""
    new, old = Path.home() / CONFIG_DIR, Path.home() / LEGACY_CONFIG_DIR
    if not new.exists() and old.is_dir():
        return old
    return new
