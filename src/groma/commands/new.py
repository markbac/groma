"""
groma.commands.new
====================
``req new <type>`` (#398): create an item, principle or decision in the repository itself, with no server.

With ``--title`` nothing is asked, so scripts, CI and coding agents can use it. Without it, the command
prompts for the fields that were not given.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

import click

from .common import cli, _repo_root


@contextmanager
def _opened(repo: Optional[str]) -> Iterator[Any]:
    """The loaded store, with the git user as the author of the changes and failures shown as plain messages."""
    from ..actor import local_author
    from ..identity import git_identity
    from ..services.errors import ServiceError
    from ..store import Store
    root = Path(repo).resolve() if repo else _repo_root()
    store = Store(root)
    store.load()
    me = git_identity(root)
    token = local_author.set(me.name if me else None)
    try:
        yield store
    except (ServiceError, ValueError) as exc:  # the store's own refusals are all ValueErrors
        raise click.ClickException(str(exc)) from exc
    finally:
        local_author.reset(token)


def _ask(given: dict[str, Any], questions: list[tuple[str, str, Any]]) -> dict[str, Any]:
    """``given`` completed by prompts when there is no title, else as it is. Questions are (field, text, type)."""
    if given.get("title") is None:
        for name, text, kind in questions:
            if given.get(name) is None:
                default = None if name == "title" else ""
                given[name] = click.prompt(text, default=default, show_default=False, type=kind)
    if not (given.get("title") or "").strip():
        raise click.ClickException("A title is required")
    return {k: v for k, v in given.items() if v not in (None, "", ())}


def _number(value: str) -> Any:
    try:
        return float(value) if value else ""
    except ValueError:
        raise click.BadParameter("Give a number, or leave it blank")


def _unused(kind: str, rid: Optional[str], existing: dict[str, dict[str, Any]]) -> None:
    from ..fileio import validate_id
    if rid:
        validate_id(rid, f"{kind} id")
        if any(e.get("id") == rid and not e.get("deleted") for e in existing.values()):
            raise ValueError(f"ID '{rid}' is already used by another {kind}")


def _created(kind: str, item: dict[str, Any]) -> None:
    click.echo(click.style(f"Created {kind}: {item['id']} ({item['uid']})", fg="green"))
    if not (item.get("content") or {}).get("description"):
        click.echo("It has no description yet, which req validate reports as an error.", err=True)


def _options(*options: Callable) -> Callable:
    def apply(fn: Callable) -> Callable:
        for option in reversed(options):
            fn = option(fn)
        return fn
    return apply


_common = _options(
    click.option("--title", default=None, help="One-line summary. With it, nothing is asked."),
    click.option("--id", "item_id", default=None, help="ID (default: the next free one)."),
    click.option("--description", default=None, help="What it is, in full."),
    click.option("--rationale", default=None, help="Why it is needed."),
    click.option("--owner", default=None, help="Accountable person."),
    click.option("--tag", "tags", multiple=True, help="Tag (repeat for more)."),
    click.option("--repo", default=None, help="Path to the requirements repository root."),
)
_planning = _options(
    click.option("--parent", default=None, help="ID or UID of the parent item."),
    click.option("--product", default=None, help="Product to put a top-level item in."),
    click.option("--assignee", default=None, help="Person doing the work."),
    click.option("--iteration", default=None, help="Sprint or other iteration."),
    click.option("--estimate", type=float, default=None, help="Effort, in the repository's unit."),
    click.option("--priority", type=click.Choice(["critical", "high", "medium", "low"]), default=None),
    click.option("--domain", default=None, help="Domain the item belongs to."),
)


def _create_item(req_type: str, repo: Optional[str], parent: Optional[str], product: Optional[str],
                 item_id: Optional[str], tags: tuple[str, ...], description: Optional[str],
                 rationale: Optional[str], **fields: Any) -> None:
    from ..item_types import description_label, is_work
    from ..services.requirements import RequirementService
    with _opened(repo) as store:
        types = store.hierarchy.types
        if types and req_type not in types:
            raise ValueError(f"'{req_type}' is not an item type here. Types: {', '.join(types)}, principle, decision")
        work = is_work(req_type, store.hierarchy)
        given = {"id": item_id, "description": description, "rationale": rationale, "tags": tags, **fields}
        questions: list[tuple[str, str, Any]] = [("id", "ID (blank for the next free one)", str), ("title", "Title", str)]
        if not work:
            questions.append(("description", description_label(req_type, store.hierarchy)[0], str))
        questions.append(("owner", "Owner", str))
        questions += ([("assignee", "Assignee", str), ("iteration", "Iteration", str), ("estimate", "Estimate", _number)]
                      if work else [("domain", "Domain", str)])
        values = _ask(given, questions)
        values["content"] = {"description": values.pop("description", ""), "rationale": values.pop("rationale", ""),
                             "extended_description": ""}
        if values.get("tags"):
            values["tags"] = list(values["tags"])
        if parent:
            values["parentId"] = store.resolve_uid(parent)
            if not values["parentId"]:
                raise ValueError(f"Parent '{parent}' not found")
        if product:
            values["product"] = product
        item = RequirementService(store, lambda event, payload: None).create({**values, "req_type": req_type})
        _created(req_type, item)


class _TypeGroup(click.Group):
    """``principle`` and ``decision``, plus a command for every item type (a repository can define its own)."""

    def list_commands(self, ctx: click.Context) -> list[str]:
        from ..stores.hierarchy_store import default_hierarchy_data
        return [*default_hierarchy_data()["types"], *super().list_commands(ctx)]

    def get_command(self, ctx: click.Context, cmd_name: str) -> Optional[click.Command]:
        return super().get_command(ctx, cmd_name) or self._item_command(cmd_name)

    @staticmethod
    def _item_command(req_type: str) -> click.Command:
        def callback(**kwargs: Any) -> None:
            _create_item(req_type, **kwargs)
        return click.command(req_type, help=f"Create an item of type {req_type}.")(_common(_planning(callback)))


@cli.group(cls=_TypeGroup)
def new():
    """Create an item, principle or decision. Give --title to be asked nothing.

    For example: req new story --title "Pay by card" --parent EP-001
    """


@cli.group("new-agile", cls=_TypeGroup, hidden=True)
def new_agile():
    """Deprecated name for 'req new'."""


@new.command("requirement")
@click.option("--type", "req_type", default="functional", show_default=True, help="Item type.")
@_common
@_planning
def new_requirement(req_type: str, **kwargs: Any):
    """Create an item of the type given with --type."""
    _create_item(req_type, **kwargs)


@new.command("principle")
@click.option("--area", default=None, help="Area, for example security.")
@click.option("--category", default=None, help="Category within the area.")
@_common
def new_principle(repo: Optional[str], item_id: Optional[str], description: Optional[str], rationale: Optional[str],
                  tags: tuple[str, ...], **fields: Any):
    """Create a principle."""
    with _opened(repo) as store:
        values = _ask({"id": item_id, "description": description, "rationale": rationale, "tags": tags, **fields},
                      [("id", "ID, for example P-LOGGING (blank to make one)", str), ("title", "Title", str),
                       ("description", "Principle statement", str)])
        _unused("principle", values.get("id"), store.principle_map())
        values["content"] = {"description": values.pop("description", ""), "rationale": values.pop("rationale", ""),
                             "implications": "", "exceptions": ""}
        _created("principle", store.create_principle({**values, "tags": list(tags)}))


def next_decision_id(decisions: dict[str, dict[str, Any]]) -> str:
    # Deleted decisions and old aliases count too: a number is never used twice.
    names = [n for d in decisions.values() for n in (d.get("id"), *(d.get("aliases") or []))]
    numbers = [int(m.group(1)) for n in names for m in [re.fullmatch(r"DEC-(\d+)", n or "")] if m]
    return f"DEC-{max(numbers, default=0) + 1:03d}"


def _new_decision(repo: Optional[str], item_id: Optional[str], description: Optional[str], rationale: Optional[str],
                  tags: tuple[str, ...], **fields: Any) -> None:
    with _opened(repo) as store:
        values = _ask({"id": item_id, "description": description, "rationale": rationale, "tags": tags, **fields},
                      [("id", "ID (blank for the next free one)", str), ("title", "Title", str),
                       ("description", "What has to be decided and why it matters", str)])
        _unused("decision", values.get("id"), store.decision_map())
        values.setdefault("id", next_decision_id(store.decision_map()))
        values["content"] = {"context": "", "description": values.pop("description", ""), "impact": "",
                             "resolution_criteria": "", "resolution": None, "options": [], "chosen_option": None,
                             "rationale": values.pop("rationale", "")}
        _created("decision", store.create_decision({**values, "tags": list(tags), "status": "proposed"}))


_decision_options = _options(
    click.option("--due", default=None, help="Date it is needed by (YYYY-MM-DD)."),
    click.option("--priority", type=click.Choice(["critical", "high", "medium", "low"]), default=None),
    _common,
)


@new.command("decision")
@_decision_options
def new_decision(**kwargs: Any):
    """Record a decision that is needed (it starts as Pending)."""
    _new_decision(**kwargs)


@new.command("tbd", hidden=True)
@_decision_options
def new_tbd(**kwargs: Any):
    """Deprecated name for 'req new decision'."""
    _new_decision(**kwargs)
