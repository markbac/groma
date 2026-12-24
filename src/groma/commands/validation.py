"""
groma.commands.validation
===========================
Validation and checksum verification subcommands.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional
import click

from .common import cli, _repo_root


@cli.command()
@click.option("--repo", default=None, help="Path to the requirements repository root.")
@click.option("--rules", "check_rules", is_flag=True,
              help="Also check the parent and child rules: the rule set itself, and items that break an error-mode rule.")
@click.option("--strict", is_flag=True, help="Fail on warnings as well.")
def validate(repo: Optional[str], check_rules: bool, strict: bool):
    """Run full validation suite. Exit 1 on errors."""
    root = Path(repo).resolve() if repo else _repo_root()

    from ..store import Store
    from ..validation import validate_all
    store = Store(root)
    store.load()
    result = validate_all(store)

    errors = list(result.get("errors", []))
    warnings = list(result.get("warnings", []))
    if check_rules:
        from .. import workflow_rules
        for problem in workflow_rules.check_config(store.hierarchy):
            errors.append({"uid": "", "message": f"Rule set: {problem}"})
        for hit in workflow_rules.audit(store.hierarchy, store.requirement_map()):
            line = {"uid": hit["uid"], "message": f"{hit['id']}: {hit['message']} (rule {hit['rule']})"}
            if hit["forced"]:
                click.echo(f"{click.style('Forced', fg='cyan')}: {line['message']}")
            elif hit["mode"] == "error":
                errors.append(line)
            else:
                warnings.append(line)

    if warnings:
        click.echo(f"\n{click.style('Warnings', fg='yellow')} ({len(warnings)}):")
        for w in warnings:
            click.echo(f"  [{w.get('uid', '')[:8]}] {w.get('message', '')}")

    if errors:
        click.echo(f"\n{click.style('Errors', fg='red')} ({len(errors)}):")
        for e in errors:
            click.echo(f"  [{e.get('uid', '')[:8]}] {e.get('message', '')}")
        sys.exit(1)
    elif strict and warnings:
        click.echo(click.style(f"Validation failed: {len(warnings)} warning(s), and --strict was given.", fg="red"))
        sys.exit(1)
    else:
        click.echo(click.style(f"Validation passed. {len(warnings)} warning(s).", fg="green"))


@cli.command()
@click.option("--repo", default=None, help="Path to the requirements repository root.")
@click.option("--approvals", is_flag=True,
              help="Also show what backs each approval, and check it against validation.approval_evidence.")
def verify(repo: Optional[str], approvals: bool):
    """Verify all content hashes, and with --approvals who signed each approval. Exit 1 on a problem."""
    root = Path(repo).resolve() if repo else _repo_root()
    from ..store import Store
    from ..features.integrity import verify_hashes
    store = Store(root)
    store.load()

    # The same check as Insights > Health in the UI (#392).
    label = {"requirement": "requirement", "principle": "principle", "decision": "tbd"}
    failures = [f"{label[m['kind']]} {m['id']}: hash mismatch" for m in verify_hashes(store)["mismatches"]]

    if approvals:
        from .. import evidence
        verdicts = {}
        for e in evidence.report(store):
            verdicts[e["uid"]] = e["item_signature"]
            click.echo(f"{e['id'] or e['uid']}: approved by {e['approved_by']} -- item signature {e['item_signature']}, "
                       f"commit {e['commit'][:8] + ' ' if e['commit'] else ''}{e['commit_signature']}")
            if e["item_signature"] == "invalid":
                failures.append(f"approval {e['id'] or e['uid']}: the signature is not {e['approved_by']}'s")
        live = [r for r in store.requirement_map().values() if not r.get("deleted")]
        for level, uid, message in evidence.check_policy(root, store.config.validation.approval_evidence, live, verdicts):
            if level == "error":
                failures.append(f"approval {store.requirement_map()[uid].get('id') or uid}: {message}")

    if failures:
        click.echo(click.style("Hash verification FAILED:" if not approvals else "Verification FAILED:", fg="red"))
        for f in failures:
            click.echo(f"  {f}")
        sys.exit(1)
    else:
        click.echo(click.style("All hashes and approvals verified OK." if approvals else "All hashes verified OK.", fg="green"))
