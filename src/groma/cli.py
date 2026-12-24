"""
groma.cli
===========
Command-line interface. Every command works on the repository's own files (``--repo``, ``GROMA_REPO`` or the
current folder), so none needs a server; a running server picks the changes up from disk.
"""

from __future__ import annotations

from .commands.common import cli, _repo_root
from .commands.scaffold import _write_base_repo, _write_enums, _write_product
from .commands.server import _launch_ui_auto

# Import subcommands to ensure they are registered on the `cli` Click group
from .commands import new, baseline, scaffold, validation, exports, queries, server, users, migrate, features, lint, tools, principles, shared, keys  # noqa: F401

__all__ = [
    "cli",
    "_repo_root",
    "_write_base_repo",
    "_write_enums",
    "_write_product",
    "_launch_ui_auto",
]

if __name__ == "__main__":
    cli()
