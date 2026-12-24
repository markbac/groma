"""Audit package: a zip of the repository state for an external reviewer."""

from __future__ import annotations

import io
import json
import zipfile

from typing import Iterable, Optional

from groma import evidence
from groma.confdir import config_dir
from groma.store import Store
from groma.fileio import utcnow_iso


CONTENT = ("signatures", "requirements", "traceability", "history", "validation", "decisions")
DEFAULT_CONTENT = ("signatures", "requirements")
SCOPES = ("repository", "product", "module", "selection")


class AuditScopeError(ValueError):
    pass


def _scoped(store: Store, scope: str, product: Optional[str], module: Optional[str],
            uids: Optional[Iterable[str]]) -> dict[str, dict]:
    if scope not in SCOPES:
        raise AuditScopeError(f"scope must be one of {', '.join(SCOPES)}")
    if scope == "repository":
        return dict(store.requirement_map())
    if scope == "product":
        if product not in store.product_map():
            raise AuditScopeError(f"Product '{product}' not found")
        return dict(store.resolved_requirements(product))
    if scope == "module":
        if module not in store.module_map():
            raise AuditScopeError(f"Module '{module}' not found")
        return dict(store.module_requirement_map().get(module or "", {}))
    wanted = {store.resolve_uid(u) or u for u in (uids or [])}  # a human id such as FR-042 is accepted too
    if not wanted:
        raise AuditScopeError("selection scope needs at least one uid")
    return {u: r for u, r in store.requirement_map().items() if u in wanted}


def generate_audit_package(store: Store, scope: str = "repository", product: Optional[str] = None,
                           module: Optional[str] = None, uids: Optional[Iterable[str]] = None,
                           include: Optional[Iterable[str]] = None) -> bytes:
    """Zipped 21 CFR Part 11 / ISO 26262 audit package for a scope, with the parts the caller selects (ENH-07)."""
    include = tuple(include) if include is not None else DEFAULT_CONTENT
    unknown = [c for c in include if c not in CONTENT]
    if unknown:
        raise AuditScopeError("unknown content: " + ", ".join(unknown))
    reqs = _scoped(store, scope, product, module, uids)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        manifest = {
            "dossier_type": "ISO 26262 / 21 CFR Part 11 Regulatory Compliance Package",
            "generated_at": utcnow_iso(),
            "repo_id": store.config.repo_id,
            "repo_title": store.config.repo_title,
            "scope": scope, "product": product, "module": module,
            "content": list(include),
            "total_requirements": len(reqs),
            "total_principles": len(store.principle_map()),
        }
        zf.writestr("audit_manifest.json", json.dumps(manifest, indent=2))
        if "signatures" in include:
            # Each approval with what its signature and its commit prove, and the keys to check them with (#353).
            zf.writestr("cryptographic_signatures.json",
                        json.dumps([e for e in evidence.report(store) if e["uid"] in reqs], indent=2, default=str))
            for path in sorted((config_dir(store.root) / "keys").glob("*.pub")):
                zf.writestr(f"public_keys/{path.name}", path.read_text(encoding="utf-8", errors="replace"))
        if "requirements" in include:
            zf.writestr("requirements_dump.json", json.dumps(list(reqs.values()), indent=2))
        if "traceability" in include:
            from groma.features.insight import requirement_trace
            trace = [t for u in reqs if (t := requirement_trace(store, u))] if scope != "module" else []
            zf.writestr("traceability.json", json.dumps(trace, indent=2))
        if "history" in include:
            zf.writestr("history.json", json.dumps(
                {r.get("id") or u: r.get("history", []) for u, r in reqs.items()}, indent=2))
        if "validation" in include:
            from groma.validation import validate_all
            zf.writestr("validation.json", json.dumps(validate_all(store), indent=2, default=str))
        if "decisions" in include:
            zf.writestr("decisions.json", json.dumps(store.live_decision_records(), indent=2, default=str))
    buffer.seek(0)
    return buffer.getvalue()
