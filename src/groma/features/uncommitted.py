"""
groma.features.uncommitted
============================
Every file Groma writes that differs from the last commit, with a name a person recognises (#383, #420): items by
their id and title, and the files around them (products, modules, iterations, settings) as "Product: Bike light".
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

from groma.confdir import config_dir
from groma.git_ops import item_changes
from groma.layout import ARTEFACT_DIRS, is_module_path

# (kind, store method giving the path, store collection) of the records that have a version of their own.
KINDS = (("requirement", "req_path", "requirements"), ("principle", "principle_path", "principles"),
         ("decision", "decision_path", "decisions"))
# The uid of a file that is not an item, as the commit dialog sends it back.
FILE_PREFIX = "file:"
ITEM_DIRS = ARTEFACT_DIRS + ("tbds",)
# Never offered for commit, even where .gitignore has lost its entry.
PRIVATE = (".secret_key", ".signing_key", "users.yaml")

_SETTINGS = {
    "iterations.yaml": "Iterations", "config.yaml": "Settings", "enums.yaml": "Vocabulary",
    "hierarchy.yaml": "Item types and workflows", "lint.yaml": "Writing check settings", "templates.yaml": "Templates",
    "custom_fields.yaml": "Custom fields", "automation_rules.yaml": "Automation rules", "help.yaml": "Help text",
}
_RECORDS = {"reviews": "Review request", "filter_presets": "Saved filter", "notification_prefs": "Notification settings",
            "keys": "Approval key"}


def _item_label(item: dict[str, Any] | None, fallback: str) -> str:
    return " ".join(str(v) for v in ((item or {}).get("id"), (item or {}).get("title")) if v) or fallback


def _title(record: dict[str, Any] | None, fallback: str) -> str:
    return str((record or {}).get("title") or fallback)


def file_name(store: Any, rel: str) -> str:
    """What to call the file at ``rel`` (relative to the root, ``/`` separated)."""
    path = PurePosixPath(rel)
    parts = path.parts
    if parts[0] == "products" and len(parts) > 2:
        what = {"_product.yaml": "Product", "_product.lock": "Module versions of"}.get(path.name, f"{path.name} of")
        title = _title(store.product_map().get(parts[1]), parts[1])
        return f"{what}: {title}" if what == "Product" else f"{what} {title}"
    if is_module_path(path):  # type: ignore[arg-type]
        mod_id = parts[1] if parts[0] == "modules" else parts[2]
        title = _title(store.module_map().get(mod_id), mod_id)
        if path.name == "_module.yaml":
            return f"Module: {title}"
        item = (store.module_requirement_map().get(mod_id) or {}).get(path.stem)
        return f"{_item_label(item, path.name)} (module {title})"
    if parts[0] == config_dir(store.root).name and len(parts) > 1:
        if parts[1] in _RECORDS and len(parts) > 2:
            return f"{_RECORDS[parts[1]]}: {path.stem}"
        return _SETTINGS.get(path.name, f"Settings: {path.stem}")
    if parts[0] in ("comments", "attachments") and len(parts) > 1:
        uid = PurePosixPath(parts[1]).stem
        item = next((m[uid] for m in (store.requirement_map(), store.principle_map(), store.decision_map()) if uid in m), None)
        label = _item_label(item, uid)
        return f"Comment on {label}" if parts[0] == "comments" else f"Attachment {path.name} on {label}"
    if rel in (".gitignore", ".gitattributes"):
        return f"Git settings: {rel}"
    return rel


def uncommitted(store: Any, prefixes: tuple[str, ...] | None = None) -> list[dict[str, Any]]:
    """Everything uncommitted under ``prefixes`` (by default, everywhere Groma writes)."""
    settings = config_dir(store.root).name
    root = store.root.resolve()
    by_path: dict[str, tuple[str, str, dict]] = {}
    for kind, path_fn, collection in KINDS:
        for uid, data in getattr(store, collection).items():
            try:
                by_path[getattr(store, path_fn)(uid).resolve().relative_to(root).as_posix()] = (uid, kind, data)
            except ValueError:
                continue
    out = []
    for rel, state in item_changes(store.root, prefixes or (*ITEM_DIRS, settings, "comments", "attachments",
                                                            ".gitignore", ".gitattributes")):
        hit = by_path.get(rel) if state != "deleted" else None
        if hit is not None:
            uid, kind, data = hit
            out.append({"uid": uid, "id": data.get("id"), "title": data.get("title", ""), "kind": kind,
                        "req_type": data.get("req_type"), "version": data.get("version"), "path": rel,
                        "state": state, "deleted": bool(data.get("deleted"))})
            continue
        path = PurePosixPath(rel)
        if path.name in PRIVATE or path.parts[:2] == (settings, "local"):
            continue
        out.append({"uid": FILE_PREFIX + rel, "id": None, "title": file_name(store, rel), "kind": "file",
                    "req_type": None, "version": None, "path": rel, "state": state, "deleted": False})
    return out


def label(entry: dict[str, Any]) -> str:
    """An entry of ``uncommitted`` in one line: "US-002 Lock the door" or "Product: Bike light"."""
    return entry["title"] if entry["kind"] == "file" else _item_label(entry, entry["path"])


def labels(entries: list[dict[str, Any]], limit: int = 5) -> str:
    """The first few entries as one phrase, with how many more there are."""
    names = list(dict.fromkeys(label(e) for e in entries))
    more = len(names) - limit
    return ", ".join(names[:limit]) + (f" and {more} more" if more > 0 else "")
