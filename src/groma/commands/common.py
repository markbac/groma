"""
groma.commands.common
=======================
Common CLI utilities, root helpers and root Click group.
"""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path
import click

from ..logconfig import configure_logging


# Default repo root: cwd or GROMA_REPO env var
def _repo_root() -> Path:
    env = os.environ.get("GROMA_REPO")
    if env:
        return Path(env).resolve()
    return Path.cwd()


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------

@click.group()
def cli():
    """groma -- requirements management for engineering programmes."""
    # Piped output on Windows uses the ANSI code page: print "?" for a character it lacks rather than crash.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    # Warnings and errors only, on stderr, so command output is unchanged; `req serve` raises it to INFO.
    configure_logging()
