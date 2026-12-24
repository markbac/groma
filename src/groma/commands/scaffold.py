"""
groma.commands.scaffold
=========================
Scaffolding helpers and repository initialization subcommands.
"""

from __future__ import annotations
from groma.confdir import config_dir

import sys
import shutil
from pathlib import Path
from typing import Optional
import click

from ..repo_init import write_base_repo as _write_base_repo
from ..repo_init import write_enums as _write_enums
from ..repo_init import write_product as _write_product
from ..repo_init import finish_init as _finish_init
from .common import cli
from .scaffold_demo import populate_demo_data


def _finish(root: Path, repo_id: str, title: str, default_area: Optional[str] = None, mode: Optional[str] = None) -> None:
    """Operating mode (#346), product, opening area and first commit (#388), then next steps that match what was done."""
    if mode:
        from ..fileio import load_yaml, save_yaml
        cfg_path = config_dir(root) / "config.yaml"
        save_yaml(cfg_path, {**(load_yaml(cfg_path) or {}), "mode": mode})
        click.echo(f"  Mode: {mode}")
    if mode == "shared-repo" and (root / ".git").exists():
        from ..merge import driver_command, install
        install(root, driver_command())   # before the first commit, so it includes .gitattributes
    done = _finish_init(root, repo_id, title, default_area=default_area)
    if done["product"]:
        click.echo(f"  Product: {done['product']} (selected when the UI opens)")
    click.echo("  Git: " + ("first commit made" if done["committed"] else
                            "not committed (commit the new files yourself)"))
    _print_next_steps(root, committed=done["committed"], mode=mode)


def _print_next_steps(root: Path, committed: bool = True, mode: Optional[str] = None) -> None:
    import shutil as _sh
    click.echo("")
    click.echo("Next steps:")
    click.echo(f"  cd {root}")
    if not committed:
        if not (root / ".git").exists() and _sh.which("git"):
            click.echo("  git init")
        click.echo("  git add . && git commit -m 'chore: initialise requirements repository'")
    if mode == "shared-repo":
        click.echo("  git remote add origin <url> && git push -u origin HEAD")
        click.echo("  (each person then clones it and runs `req setup` once)")
    elif mode == "server":
        click.echo("  req user add <name> --role admin")
    click.echo("  req serve")


def _parse_packs(value: Optional[str], flavour: str) -> list[str]:
    """Pack areas from ``--principles``: ``all``, ``none``, or a comma separated list. None means the flavour's default."""
    from ..principles import FLAVOUR_PACKS, pack_areas
    available = pack_areas()
    if value is None:
        default = [a for a in FLAVOUR_PACKS[flavour] if a in available]
        if sys.stdin.isatty():
            click.echo("Principle packs: " + ", ".join(available))
            value = click.prompt("Packs to include (comma separated, 'all' or 'none')", default=",".join(default))
        else:
            return default
    value = value.strip().lower()
    if value == "all":
        return list(available)
    if value in ("none", ""):
        return []
    chosen = [a.strip() for a in value.split(",") if a.strip()]
    unknown = [a for a in chosen if a not in available]
    if unknown:
        raise click.ClickException(f"Unknown principle pack(s): {', '.join(unknown)}. Available: {', '.join(available)}")
    return chosen


def _install_packs(root: Path, areas: list[str]) -> None:
    """Add the chosen principle packs and print what was added."""
    if not areas:
        click.echo("  Principles: none (add later with 'req principles add-pack <area>')")
        return
    from ..services.principles import PrincipleService
    from ..store import Store
    store = Store(root)
    store.load()
    counts = PrincipleService(store).install_packs(areas)
    categories = {p.get("category") for p in store.principle_map().values()}
    click.echo(f"  {sum(counts.values())} principles in {len(areas)} areas and {len(categories)} categories:")
    for area, n in counts.items():
        click.echo(f"    {area:<22} {n}")


_MODE_OPTION = click.option(
    "--mode", type=click.Choice(["local", "server", "shared-repo"]), default=None,
    help="How the repository is used: by one person (local, the default), through a server with logins, or by "
         "people who each have their own clone (shared-repo).")

_PRINCIPLES_OPTION = click.option(
    "--principles", "principles", default=None,
    help="Principle packs to include: 'all', 'none' or a comma separated list of areas. "
         "Default: a set suited to the variant (asked for when run in a terminal).")


@cli.group(invoke_without_command=True)
@click.option("--repo", default=None, help="Path for the new requirements repository root.")
@click.option("--title", default="", help="Repository title.")
@click.option("--id", "repo_id", default="", help="Repository ID (slug).")
@_MODE_OPTION
@click.pass_context
def init(ctx, repo: Optional[str], title: str, repo_id: str, mode: Optional[str]):
    """Initialise a new requirements repository.

    \b
    Variants:
      req init           Blank repository (asks for ID and title)
      req init demo      Pre-filled IoT sensor product example
      req init defaults  Blank repo with a standard set of engineering principles
    """
    if ctx.invoked_subcommand is not None:
        if mode:
            raise click.UsageError(f"Put --mode after the variant: req init {ctx.invoked_subcommand} --mode {mode}")
        return

    root = Path(repo).resolve() if repo else Path.cwd()
    if (config_dir(root) / "config.yaml").exists():
        click.echo(f"Repository already initialised at {root}", err=True)
        sys.exit(1)

    if not repo_id:
        repo_id = click.prompt("Repository ID (slug)", default=root.name)
    if not title:
        title = click.prompt("Repository title", default=repo_id.replace("-", " ").title())

    _write_base_repo(root, repo_id, title)
    _write_enums(root, domains=[])

    click.echo(click.style(f"Initialised requirements repository at {root}", fg="green"))
    click.echo(f"  Config: {config_dir(root) / 'config.yaml'}")
    click.echo(f"  Enums:  {config_dir(root) / 'enums.yaml'}")
    _finish(root, repo_id, title, mode=mode)


@init.command("defaults")
@click.option("--repo", default=None)
@click.option("--title", default="", help="Repository title.")
@click.option("--id", "repo_id", default="", help="Repository ID (slug).")
@_PRINCIPLES_OPTION
@_MODE_OPTION
def init_defaults(repo: Optional[str], title: str, repo_id: str, principles: Optional[str], mode: Optional[str]):
    """Initialise with default principles, enums, and full type system.

    Loads from src/groma/defaults/ -- edit those files to change what
    gets pre-populated. Principles come as packs, one per area (see 'req principles packs').
    """
    from ..fileio import save_yaml, load_yaml
    from ..store import Store

    root = Path(repo).resolve() if repo else Path.cwd()
    if (config_dir(root) / "config.yaml").exists():
        click.echo(f"Repository already initialised at {root}", err=True)
        sys.exit(1)

    if not repo_id:
        repo_id = click.prompt("Repository ID (slug)", default=root.name)
    if not title:
        title = click.prompt("Repository title", default=repo_id.replace("-", " ").title())

    packs = _parse_packs(principles, "defaults")
    _write_base_repo(root, repo_id, title)

    # Load defaults from the package data files
    defaults_dir = Path(__file__).parent.parent / "defaults"
    default_enums_path = defaults_dir / "enums.yaml"
    default_workflow_path = defaults_dir / "workflow.yaml"
    default_templates_path = defaults_dir / "templates.yaml"

    enums_to_write: dict = {}

    if not default_enums_path.exists():
        click.echo(click.style(
            f"Warning: defaults/ files not found at {defaults_dir} -- "
            "using empty enums. Run 'req init' instead or check your installation.",
            fg="yellow",
        ), err=True)
        _write_enums(root, domains=[])
    else:
        default_enums = load_yaml(default_enums_path)
        enums_to_write = {
            "domain":             default_enums.get("domain", []),
            "discipline":         default_enums.get("discipline", []),
            "feature":            default_enums.get("feature", []),
            "component":          default_enums.get("component", []),
            "team":               default_enums.get("team", []),
            "owner":              default_enums.get("owner", []),
            "safety_class":       default_enums.get("safety_class", []),
            "tags":               default_enums.get("tags", []),
            "nfr_keys":           default_enums.get("nfr_keys", []),
            "id_domain":          default_enums.get("id_domain", {}),
            "estimate_unit":      "points",
            "relationship_types": [],
        }
        save_yaml(config_dir(root) / "enums.yaml", enums_to_write)

    # Write workflow config into config.yaml
    if default_workflow_path.exists():
        workflow_data = load_yaml(default_workflow_path)
        config_path = config_dir(root) / "config.yaml"
        config_data = load_yaml(config_path) or {}
        config_data["workflow"] = workflow_data
        save_yaml(config_path, config_data)

    if default_templates_path.exists():
        shutil.copy(str(default_templates_path), str(config_dir(root) / "templates.yaml"))

    store = Store(root)
    store.load()

    type_count = len(store.hierarchy.types)

    click.echo(click.style(f"Initialised repository with defaults at {root}", fg="green"))
    _install_packs(root, packs)
    click.echo(f"  Enums: {len(enums_to_write.get('domain', []))} domains, "
               f"{len(enums_to_write.get('team', []))} teams, "
               f"{len(enums_to_write.get('nfr_keys', []))} NFR keys")
    click.echo(f"  Types: {type_count} item types (agile + systems engineering)")
    click.echo(f"  Workflows: lightweight, sprint, formal, safety_formal")
    click.echo(f"  DoR/DoD: story, task, bug, spike, epic, safety, functional")
    click.echo()
    click.echo(f"  Edit defaults: {defaults_dir}/")
    _finish(root, repo_id, title, mode=mode)


@init.command("demo")
@click.option("--repo", default=None)
@_MODE_OPTION
def init_demo(repo: Optional[str], mode: Optional[str]):
    """Initialise with the full IoT environmental sensor demo dataset."""
    from ..store import Store
    from ..fileio import load_yaml, save_yaml

    root = Path(repo).resolve() if repo else Path.cwd()
    if (config_dir(root) / "config.yaml").exists():
        click.echo(f"Repository already initialised at {root}", err=True)
        sys.exit(1)

    _write_base_repo(root, "iot-sensor", "IoT Environmental Sensor Platform")
    _cfg = load_yaml(config_dir(root) / "config.yaml") or {}
    _cfg["repo_description"] = (
        "Production-grade IoT Environmental Sensor Platform supporting Matter over Thread, Wi-Fi 6, "
        "and MQTT/TLS cloud telemetry. Features ultra-low-power coin-cell power management, UK PSTI / EU RED "
        "cybersecurity baselines, ISO 26262 safety classifications, and ATAM Architecture Tradeoff Analysis."
    )
    _cfg.setdefault("validation", {}).update({
        "require_owner": False,
        "warn_on_missing_test_ref": False,
    })
    save_yaml(config_dir(root) / "config.yaml", _cfg)
    _write_enums(root,
        domains=["need","sensing","comms","power","mechanical","thermal",
                 "industrial","security","safety","compliance","ux",
                 "manufacture","identity","firmware","data","cost","system"],
        nfr_keys=["sampling_rate_hz","accuracy_degc","accuracy_rh_pct","accuracy_hpa",
                  "battery_life_months","setup_time_minutes","latency_ms",
                  "range_m","ip_rating","mtbf_hours","mass_g","battery_count"],
        id_domain={"N":"N","SR":"SR","SYS":"SYS","DR":"DR"},
    )
    enums_path = config_dir(root) / "enums.yaml"
    enums = load_yaml(enums_path)
    enums["owner"] = [
        "systems.lead", "firmware.lead", "hardware.lead",
        "product.management", "security.lead", "id.lead", "qa.lead",
    ]
    enums["safety_class"] = ["SIL-1","SIL-2","SIL-3","SIL-4","ASIL-A","ASIL-B","ASIL-C","ASIL-D","Cat-1","Cat-2","Cat-3"]
    enums["team"] = ["firmware","hardware","systems","security","product","id","qa","manufacture"]
    enums["tags"] = ["critical-path","psti","matter","tls","ota","nfr","battery","ui","regulatory","security"]
    enums["component"] = ["sensor","radio","power","mcu","enclosure","label","firmware","web-ui"]
    enums["discipline"] = ["FW","HW","Sys","Mfg","ID","SW","QA"]
    save_yaml(enums_path, enums)
    _write_product(root, "env-sensor-v1", "Environmental Sensor v1")

    store = Store(root)
    store.load()
    populate_demo_data(root, store)
    _finish(root, "iot-sensor", "IoT Environmental Sensor Platform", mode=mode)
    from .scaffold_demo_family import git_history
    history = git_history(root)
    if history:
        click.echo(f"  History: baseline {history.get('baseline')}, a change after it, "
                   f"change set {history.get('changeset')} (open)")


@init.command("agile")
@click.option("--repo", default=None)
@click.option("--title", default="", help="Repository title.")
@click.option("--id", "repo_id", default="", help="Repository ID (slug).")
@_PRINCIPLES_OPTION
@_MODE_OPTION
def init_agile(repo: Optional[str], title: str, repo_id: str, principles: Optional[str], mode: Optional[str]):
    """Initialise with agile workflow types."""
    from ..fileio import save_yaml

    root = Path(repo).resolve() if repo else Path.cwd()
    if (config_dir(root) / "config.yaml").exists():
        click.echo(f"Repository already initialised at {root}", err=True)
        sys.exit(1)

    if not repo_id:
        repo_id = click.prompt("Repository ID (slug)", default=root.name)
    if not title:
        title = click.prompt("Repository title", default=repo_id.replace("-", " ").title())

    packs = _parse_packs(principles, "agile")
    _write_base_repo(root, repo_id, title)

    defaults_dir = Path(__file__).parent.parent / "defaults"

    enums = {
        "domain": ["product", "platform", "infrastructure", "security", "data"],
        "discipline": ["BE", "FE", "iOS", "Android", "DevOps", "QA", "Security"],
        "team": ["backend", "frontend", "mobile", "platform", "security", "qa"],
        "owner": [],
        "tags": ["critical-path", "tech-debt", "security", "regulatory", "blocked"],
        "nfr_keys": ["latency_ms", "throughput_rps", "uptime_pct", "error_rate_pct"],
        "estimate_unit": "points",
        "id_domain": {
            "TH": "theme", "IN": "initiative", "EP": "epic",
            "FT": "feature", "US": "story", "TK": "task", "BG": "bug", "SP": "spike",
        },
    }
    save_yaml(config_dir(root) / "enums.yaml", enums)

    templates_src = defaults_dir / "templates.yaml"
    if templates_src.exists():
        shutil.copy(str(templates_src), str(config_dir(root) / "templates.yaml"))

    click.echo(click.style(f"Initialised agile repository at {root}", fg="green"))
    click.echo(f"  Types: theme, initiative, epic, feature, story, task, bug, spike")
    click.echo(f"  Workflows: lightweight, sprint")
    click.echo(f"  DoR/DoD: story, task, bug, spike, epic")
    click.echo(f"  Estimate unit: points (change in .groma/enums.yaml)")
    _install_packs(root, packs)
    _finish(root, repo_id, title, default_area="work", mode=mode)


@init.command("systems")
@click.option("--repo", default=None)
@click.option("--title", default="", help="Repository title.")
@click.option("--id", "repo_id", default="", help="Repository ID (slug).")
@_PRINCIPLES_OPTION
@_MODE_OPTION
def init_systems(repo: Optional[str], title: str, repo_id: str, principles: Optional[str], mode: Optional[str]):
    """Initialise with systems engineering defaults and formal review workflow."""
    from ..fileio import load_yaml, save_yaml

    root = Path(repo).resolve() if repo else Path.cwd()
    if (config_dir(root) / "config.yaml").exists():
        click.echo(f"Repository already initialised at {root}", err=True)
        sys.exit(1)

    if not repo_id:
        repo_id = click.prompt("Repository ID (slug)", default=root.name)
    if not title:
        title = click.prompt("Repository title", default=repo_id.replace("-", " ").title())

    packs = _parse_packs(principles, "systems")
    _write_base_repo(root, repo_id, title)

    defaults_dir = Path(__file__).parent.parent / "defaults"

    default_enums_path = defaults_dir / "enums.yaml"
    if default_enums_path.exists():
        enums = load_yaml(default_enums_path)
        save_yaml(config_dir(root) / "enums.yaml", {
            "domain":       enums.get("domain", []),
            "discipline":   enums.get("discipline", []),
            "team":         enums.get("team", []),
            "owner":        enums.get("owner", []),
            "safety_class": enums.get("safety_class", []),
            "tags":         enums.get("tags", []),
            "nfr_keys":     enums.get("nfr_keys", []),
            "id_domain":    enums.get("id_domain", {}),
            "estimate_unit": "days",
        })
    else:
        _write_enums(root, domains=[])

    default_workflow_path = defaults_dir / "workflow.yaml"
    if default_workflow_path.exists():
        workflow_data = load_yaml(default_workflow_path)
        config_path = config_dir(root) / "config.yaml"
        config_data = load_yaml(config_path) or {}
        config_data["workflow"] = workflow_data
        save_yaml(config_path, config_data)

    for fname in ("templates.yaml",):
        src = defaults_dir / fname
        if src.exists():
            shutil.copy(str(src), str(config_dir(root) / fname))

    click.echo(click.style(f"Initialised systems engineering repository at {root}", fg="green"))
    click.echo(f"  Types: stakeholder_need, functional, performance, security, safety, interface, compliance, constraint, operational, physical")
    click.echo(f"  Workflows: formal, safety_formal")
    click.echo(f"  Safety formal guards: requires ACs + safety_classification for approval")
    _install_packs(root, packs)
    _finish(root, repo_id, title, mode=mode)
