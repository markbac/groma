"""``req key``: the keys people sign approvals with (#353)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import click

from .common import cli, _repo_root


def _who(root: Path, name: Optional[str]) -> str:
    from ..identity import NO_IDENTITY, git_identity
    me = git_identity(root)
    if name or me:
        return name or (me.name if me else "")
    raise click.ClickException(NO_IDENTITY)


def _publish(root: Path, user: str) -> None:
    from ..git_ops import commit, is_git_repo, stage_file
    from ..identity import NO_IDENTITY, git_identity
    from ..signing import NoKey, private_path, public_path, publish
    try:
        added = publish(root, user, private_path(user))
    except NoKey as exc:
        raise click.ClickException(str(exc))
    path = public_path(root, user)
    rel = path.relative_to(root).as_posix()
    if not added:
        click.echo(f"The public key is already in {rel}.")
        return
    if not is_git_repo(root):
        click.echo(f"Wrote the public key to {rel}.")
        return
    me = git_identity(root)
    if me is None:
        raise click.ClickException(f"Wrote {rel}, but could not commit it. {NO_IDENTITY}")
    try:
        stage_file(root, path)
        commit(root, f"Publish the signing key of {user}", me.name, me.email, paths=[path])
    except RuntimeError as exc:
        raise click.ClickException(f"Wrote {rel}, but could not commit it: {exc}")
    click.echo(f"Committed the public key as {rel}. Share it with `req sync` or a pull request.")


@cli.group()
def key():
    """The key you sign approvals with. The private half never leaves this computer."""


@key.command("init")
@click.option("--name", default=None, help="Whose key it is. Default: your git user.name, which is who approvals name.")
@click.option("--repo", default=None, help="Path to the requirements repository root.")
def init(name: Optional[str], repo: Optional[str]):
    """Make your key if you have none yet, and publish its public half in this repository."""
    from ..signing import create, private_path
    root = Path(repo).resolve() if repo else _repo_root()
    user = _who(root, name)
    path = private_path(user)
    if path.exists():
        click.echo(f"Using the key you have: {path}")
    else:
        create(path)
        click.echo(f"Made a signing key for {user}: {path}\nKeep it private and back it up.")
    _publish(root, user)


@key.command("publish")
@click.option("--name", default=None, help="Whose key it is. Default: your git user.name.")
@click.option("--repo", default=None, help="Path to the requirements repository root.")
def publish_cmd(name: Optional[str], repo: Optional[str]):
    """Commit the public half of the key you have to this repository."""
    root = Path(repo).resolve() if repo else _repo_root()
    _publish(root, _who(root, name))


@key.command("list")
@click.option("--repo", default=None, help="Path to the requirements repository root.")
def list_cmd(repo: Optional[str]):
    """The public keys in this repository."""
    from ..confdir import config_dir
    from ..signing import fingerprint
    root = Path(repo).resolve() if repo else _repo_root()
    lines = [line for path in sorted((config_dir(root) / "keys").glob("*.pub"))
             for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("ssh-ed25519 ")]
    for line in lines:
        click.echo(f"{line.split(' ', 2)[2] if line.count(' ') > 1 else '?'}  {fingerprint(line)}")
    if not lines:
        click.echo("No signing keys yet: run `req key init`.")
