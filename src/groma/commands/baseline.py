"""
groma.commands.baseline
=========================
``req baseline create``, ``list`` and ``diff`` (#398). They work on the repository itself, so they need no server.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import click

from .common import cli, _repo_root
from .queries import print_diff


@cli.group()
def baseline():
    """Create, list and compare baselines (git tags named baseline/<name>)."""


def _store(repo: Optional[str]):
    from ..git_ops import is_git_repo
    from ..store import Store
    root = Path(repo).resolve() if repo else _repo_root()
    if not is_git_repo(root):
        raise click.ClickException(f"Not a git repository: {root}")
    store = Store(root)
    store.load()
    return store


@baseline.command("create")
@click.argument("name")
@click.option("-m", "--message", default=None, help="Message kept on the tag.")
@click.option("--allow-dirty", is_flag=True, help="Go ahead although some changes are not committed (they are left out).")
@click.option("--repo", default=None, help="Path to the requirements repository root.")
def baseline_create(name: str, message: Optional[str], allow_dirty: bool, repo: Optional[str]):
    """Baseline the last commit as NAME."""
    from ..services import baselines
    from ..services.errors import DirtyWorkingTree, ServiceError
    try:
        made = baselines.create(_store(repo), name, message, allow_dirty)
    except DirtyWorkingTree as exc:
        raise click.ClickException("Commit these changes first, or pass --allow-dirty to leave them out: "
                                   + ", ".join(exc.extra["uncommitted"]))
    except ServiceError as exc:
        raise click.ClickException(exc.message)
    click.echo(click.style(f"Created baseline {made['name']} at {made['sha'][:7]}", fg="green"))
    if made["uncommitted"]:
        click.echo("Not included (uncommitted): " + ", ".join(made["uncommitted"]))


@baseline.command("list")
@click.option("--repo", default=None, help="Path to the requirements repository root.")
def baseline_list(repo: Optional[str]):
    """List the baselines, newest first."""
    from ..services import baselines
    found = baselines.list_all(_store(repo))
    for t in found:
        click.echo(f"{t['name'].removeprefix(baselines.PREFIX)}\t{t['date'][:10]}\t{t['message']}")
    if not found:
        click.echo("No baselines yet.")


@baseline.command("diff")
@click.argument("name")
@click.argument("other", required=False)
@click.option("--repo", default=None, help="Path to the requirements repository root.")
def baseline_diff(name: str, other: Optional[str], repo: Optional[str]):
    """Show what changed from baseline NAME to baseline OTHER (default: the last commit)."""
    from ..features.diff import ref_diff
    from ..services import baselines
    store = _store(repo)
    known = {t["name"] for t in baselines.list_all(store)}
    tags = [baselines.PREFIX + n.removeprefix(baselines.PREFIX) for n in (name, other) if n]
    for tag in tags:
        if tag not in known:
            raise click.ClickException(f"There is no baseline '{tag.removeprefix(baselines.PREFIX)}' (see req baseline list)")
    print_diff(ref_diff(store.root, tags[0], tags[1] if other else "HEAD"), name)
