"""
groma.features.query
======================
A small query language for requirements (FEAT-09)::

    status:approved type:safety no:verification "brake pedal" -tag:legacy

Terms are ANDed. ``key:value`` matches a field (case-insensitive), ``no:field`` finds items where the
field is empty, ``has:field`` where it is set, a leading ``-`` negates, and bare words search the
title and description. An unknown field is an error, not an empty result (#444).
"""

from __future__ import annotations

import difflib
import re
import shlex
from typing import Any, Callable, Iterable, Mapping

from groma.models import Requirement

FIELD_ALIASES = {"type": "req_type", "owner": "owner", "id": "id", "status": "status", "priority": "priority",
                 "tag": "tags", "tags": "tags", "module": "module", "safety": "safety_related"}
# Names _value reads from inside the item.
DERIVED_FIELDS = ("verification", "description", "acceptance_criteria", "criteria", "relationships", "links", "parent")
_STORED = {(f.alias or name).lower(): f.alias or name for name, f in Requirement.model_fields.items()}
# Stored by other parts of the tool, so not on the model.
_EXTRA = ("aliases", "converted_from", "converted_to", "rank", "release", "deleted")
# Offered while typing, most useful first.
SUGGESTED = ("status", "type", "priority", "owner", "assignee", "tag", "iteration", "verification", "domain", "component",
             "feature", "target_release", "safety", "risk", "id", "parent", "links", "criteria", "description")
_NAME = re.compile(r"[a-z_][a-z0-9_.-]*")


class QueryError(ValueError):
    pass


def _value(req: dict[str, Any], field: str) -> Any:
    if field == "verification":
        return (req.get("verification") or {}).get("status")
    if field == "description":
        return (req.get("content") or {}).get("description")
    if field in ("acceptance_criteria", "criteria"):
        return (req.get("content") or {}).get("acceptance_criteria") or req.get("acceptance_criteria")
    if field in ("relationships", "links", "parent"):
        return req.get("relationships") if field != "parent" else req.get("parentId")
    name = FIELD_ALIASES.get(field, field)
    name = _STORED.get(name, name)
    if name in req:
        return req[name]
    return next((v for k, v in (req.get("custom_fields") or {}).items() if str(k).lower() == field), None)


def custom_keys(store: Any) -> set[str]:
    """Custom fields a query may name: those in the schema, and those any item already has."""
    keys = {str(f.get("key")) for f in store.load_custom_field_schema() if isinstance(f, dict) and f.get("key")}
    for r in store.requirement_map().values():
        keys.update(str(k) for k in r.get("custom_fields") or {})
    return keys


def _check_field(field: str, custom: Iterable[str]) -> str:
    known = {*FIELD_ALIASES, *DERIVED_FIELDS, *_STORED, *_EXTRA, *(c.lower() for c in custom)}
    if field in known:
        return field
    near = difflib.get_close_matches(field, sorted(known), n=1, cutoff=0.6)
    raise QueryError(f"Unknown field '{field}'." + (f" Did you mean '{near[0]}'?" if near else
                                                     f" Fields include {', '.join(SUGGESTED[:6])}."))


def suggestions(store: Any) -> dict[str, list[str]]:
    """Field name -> values in use (empty where there is no short list), for completing a query as it is typed."""
    live = [r for r in store.requirement_map().values() if not r.get("deleted")]
    out: dict[str, list[str]] = {}
    for field in (*SUGGESTED, *sorted(custom_keys(store))):
        values: set[str] = set()
        if field not in ("id", "parent", "links", "criteria", "description"):
            for r in live:
                v = _value(r, field.lower())
                values.update(str(x) for x in (v if isinstance(v, (list, tuple)) else [v])
                              if isinstance(x, (str, int, float, bool)) and x != "")
        out[field] = sorted(values) if len(values) <= 50 else []
    out["no"] = out["has"] = [f for f in SUGGESTED if f != "id"]
    return out


def _empty(v: Any) -> bool:
    return v in (None, "", [], {}) or v == "not_started"


def _matches(v: Any, wanted: str) -> bool:
    wanted = wanted.lower()
    if isinstance(v, (list, tuple, set)):
        return any(str(x).lower() == wanted for x in v)
    if isinstance(v, bool):
        return str(v).lower() == wanted
    return v is not None and str(v).lower() == wanted


def parse(query: str, custom: Iterable[str] = ()) -> Callable[[dict[str, Any]], bool]:
    try:
        tokens = shlex.split(query or "")
    except ValueError as exc:
        raise QueryError(f"Unbalanced quote in query: {exc}") from exc
    tests: list[Callable[[dict[str, Any]], bool]] = []
    for tok in tokens:
        negate = tok.startswith("-") and len(tok) > 1
        body = tok[1:] if negate else tok
        key, sep, val = body.partition(":")
        is_field = bool(sep and _NAME.fullmatch(key.lower()))      # "10:30" and quoted phrases are text
        if is_field and val:
            key = key.lower()
            if key == "no":
                test = (lambda f: lambda r: _empty(_value(r, f)))(_check_field(val.lower(), custom))
            elif key == "has":
                test = (lambda f: lambda r: not _empty(_value(r, f)))(_check_field(val.lower(), custom))
            else:
                test = (lambda f, w: lambda r: _matches(_value(r, f), w))(_check_field(key, custom), val)
        elif is_field:
            raise QueryError(f"'{tok}' has no value after the colon")
        else:
            needle = body.lower()
            test = (lambda n: lambda r: n in f"{r.get('title', '')} {(r.get('content') or {}).get('description', '')} {r.get('id', '')}".lower())(needle)
        tests.append((lambda t: lambda r: not t(r))(test) if negate else test)
    return lambda req: all(t(req) for t in tests)


def run(requirements: Mapping[str, dict], query: str, custom: Iterable[str] = ()) -> list[dict]:
    match = parse(query, custom)
    return [r for r in requirements.values() if not r.get("deleted") and match(r)]
