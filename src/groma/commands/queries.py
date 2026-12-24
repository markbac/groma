"""
groma.commands.queries
========================
Querying subcommands (show, history, diff, stats).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Optional
import click

from .common import cli, _repo_root


# ---------------------------------------------------------------------------
# show & history
# ---------------------------------------------------------------------------

def _name(store: Any, uid: str) -> str:
    """``ID  Title`` of any artefact, or the uid when there is no such item."""
    for collection in (store.requirement_map(), store.principle_map(), store.decision_map()):
        if uid in collection:
            return f"{collection[uid].get('id', uid)}  {collection[uid].get('title', '')}"
    return uid


def _summary(store: Any, uid: str, item: dict[str, Any]) -> None:
    """Print what a reader needs from an artefact: no hashes, empty fields or bookkeeping."""
    def field(label: str, value: Any) -> None:
        if value not in (None, "", [], {}):
            click.echo(f"  {label + ':':<14}{', '.join(map(str, value)) if isinstance(value, list) else value}")

    def section(label: str, lines: list[str]) -> None:
        if lines:
            click.echo()
            click.echo(click.style(label, bold=True))
            for line in lines:
                click.echo(f"  {line}")

    content = item.get("content") or {}
    click.echo(click.style(f"{item.get('id', uid)}  {item.get('title', '')}", bold=True))
    field("Type", item.get("req_type") or item.get("type"))
    for label, key in (("Status", "status"), ("Priority", "priority"), ("Version", "version"), ("Owner", "owner"),
                       ("Assignee", "assignee"), ("Iteration", "iteration"), ("Estimate", "estimate"),
                       ("Domain", "domain"), ("Area", "area"), ("Category", "category"), ("Due", "due"), ("Tags", "tags")):
        field(label, item.get(key))
    if item.get("parentId"):
        field("Parent", _name(store, item["parentId"]))
    field("UID", uid)
    field("Changed", str(item.get("last_modified") or "")[:10])
    for label, key in (("Context", "context"), ("Description", "description"), ("Rationale", "rationale"),
                       ("Details", "extended_description"), ("Impact", "impact"), ("Implications", "implications"),
                       ("Exceptions", "exceptions"), ("Chosen option", "chosen_option"), ("Decision", "resolution")):
        section(label, str(content.get(key) or "").splitlines())
    section("Acceptance criteria", [f"{ac.get('id', '-')}  {ac.get('text', '')}" for ac in item.get("acceptance_criteria") or []])
    section("Links", [f"{r.get('type')}  {_name(store, r['target']['uid'])}" + ("  (suspect)" if r.get("suspect") else "")
                      for r in item.get("relationships") or [] if (r.get("target") or {}).get("uid")])
    section("Children", sorted(_name(store, u) for u, r in store.requirement_map().items()
                               if r.get("parentId") == uid and not r.get("deleted")))


@cli.command()
@click.argument("id_or_uid")
@click.option("--json", "as_json", is_flag=True, help="Print the whole record as JSON.")
@click.option("--yaml", "as_yaml", is_flag=True, help="Print the whole record as YAML.")
@click.option("--repo", default=None, help="Path to the requirements repository root.")
def show(id_or_uid: str, as_json: bool, as_yaml: bool, repo: Optional[str]):
    """Print a readable summary of an item, principle or decision."""
    if as_json and as_yaml:
        raise click.UsageError("Give --json or --yaml, not both")
    from ..store import Store
    store = Store(Path(repo).resolve() if repo else _repo_root())
    store.load()
    uid = store.resolve_uid(id_or_uid) or store.resolve_decision(id_or_uid)
    if uid is None:
        uid = next((u for u, p in store.principle_map().items() if id_or_uid in (u, p.get("id"))), None)
    if uid is None:
        click.echo(f"Not found: {id_or_uid}", err=True)
        sys.exit(1)
    item = next(c[uid] for c in (store.requirement_map(), store.principle_map(), store.decision_map()) if uid in c)
    if as_json:
        click.echo(json.dumps(item, indent=2, default=str))
    elif as_yaml:
        from ..fileio import dump_yaml
        click.echo(dump_yaml(item), nl=False)
    else:
        _summary(store, uid, item)


@cli.command()
@click.argument("id_or_uid")
@click.option("--repo", default=None)
def history(id_or_uid: str, repo: Optional[str]):
    """Print git log for an artefact."""
    root = Path(repo).resolve() if repo else _repo_root()
    from ..store import Store
    from ..git_ops import git_log
    store = Store(root)
    store.load()

    uid = None
    for collection in (store.requirement_map(), store.principle_map(), store.decision_map()):
        for item_uid, item in collection.items():
            if item_uid == id_or_uid or item.get("id") == id_or_uid:
                uid = item_uid
                break
        if uid:
            break

    if uid is None:
        click.echo(f"Not found: {id_or_uid}", err=True)
        sys.exit(1)

    for get_path in (store.req_path, store.principle_path, store.decision_path):
        p = get_path(uid)
        if p.exists():
            entries = git_log(root, p)
            for e in entries:
                click.echo(f"{e['sha'][:7]}  {e['date'][:10]}  {e['author_name']}  {e['subject']}")
            return

    click.echo("No git history found (file not yet committed).")


# ---------------------------------------------------------------------------
# diff & stats
# ---------------------------------------------------------------------------

def print_diff(result: dict[str, Any], since: str) -> None:
    """Print what ``features.diff.ref_diff`` found (also used by ``req baseline diff``)."""
    total = sum(result["summary"].values())
    if not total:
        click.echo(click.style(f"No requirement changes since {since}", fg="green"))
        return
    click.echo(click.style(f"{total} change(s) since {since}", bold=True))
    click.echo()
    for item in result["added"]:
        click.echo(click.style(f"  + {item['id']}", fg="green") + f"  {item.get('title', '')}")
    for item in result["removed"]:
        click.echo(click.style(f"  - {item['id']}", fg="red") + f"  {item.get('title', '')}")
    for item in result["modified"]:
        fields = {f["field"]: f for f in item["fields"]}
        ver = fields.pop("version", None)
        click.echo(click.style(f"  ~ {item['id']}", fg="yellow") + f"  {item.get('title', '')}"
                   + (f"  v{ver['old']} -> v{ver['new']}" if ver else ""))
        for name, f in fields.items():
            click.echo(f"      {name}:")
            click.echo(click.style(f"        - {str(f.get('old', ''))[:60]}", fg="red"))
            click.echo(click.style(f"        + {str(f.get('new', ''))[:60]}", fg="green"))


@cli.command()
@click.option("--since", default="HEAD~1", help="Git ref to diff against (commit SHA, tag, or HEAD~N).")
@click.option("--repo", default=None)
def diff(since: str, repo: Optional[str]):
    """Show requirement changes since a git ref (worked out from the repository itself, no server needed)."""
    root = Path(repo).resolve() if repo else _repo_root()
    from ..features.diff import ref_diff
    from ..git_ops import InvalidRef, is_git_repo, validate_ref
    if not is_git_repo(root):
        click.echo(f"Not a git repository: {root}", err=True)
        sys.exit(1)
    try:
        validate_ref(since)
        result = ref_diff(root, since, "HEAD")
    except (InvalidRef, ValueError) as exc:
        click.echo(str(exc), err=True)
        sys.exit(2)

    print_diff(result, since)


@cli.command()
@click.option("--repo", default=None)
def stats(repo: Optional[str]):
    """Print a quick metrics summary to stdout (read from the repository itself, no server needed)."""
    root = Path(repo).resolve() if repo else _repo_root()
    from ..features.insight import metrics
    from ..store import Store
    store = Store(root)
    store.load()
    data = metrics(store)

    totals = data.get("totals", {})
    status = data.get("status", {})
    gaps   = data.get("quality_gaps", {})
    funnel = data.get("approval_funnel", {})
    vel    = data.get("velocity", {})

    click.echo(click.style("Requirements", bold=True))
    click.echo(f"  Total:        {totals.get('requirements', 0)}")
    click.echo(f"  Principles:   {totals.get('principles', 0)}")
    click.echo(f"  Pending decisions: {totals.get('open_tbds', 0)}")
    click.echo()

    click.echo(click.style("Status", bold=True))
    for s, n in sorted(status.items(), key=lambda x: -x[1]):
        bar = "█" * min(n, 40)
        click.echo(f"  {s:<16} {n:>4}  {bar}")
    click.echo(f"  Approval rate: {funnel.get('approval_rate_pct', 0)}%")
    click.echo()

    click.echo(click.style("Quality gaps", bold=True))
    req_total = totals.get("requirements", 1)
    for gap, n in gaps.items():
        pct = round(n / req_total * 100) if req_total else 0
        colour = "red" if n > 0 else "green"
        click.echo(click.style(f"  {gap.replace('_',' '):<24} {n:>4} ({pct}%)", fg=colour))
    click.echo()

    click.echo(click.style("Activity", bold=True))
    click.echo(f"  Changes last 30d: {vel.get('changes_last_30d', 0)}")
