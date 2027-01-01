"""
groma.features.insight
========================
Read-only views over the requirement graph: traceability, lifecycle blockers, product overview,
roadmap, impact preview and the release readiness gate (ENH-01/02/03/06, FEAT-01/03).
"""

from __future__ import annotations

from typing import Any, Optional

from groma import layout
from groma.graph import relationship_target

VERIFIED = ("passed", "verified")
STRATEGIC = ("theme", "initiative", "epic")
# A requirement is "approved or later" once it has passed review.
APPROVED_STATES = ("approved", "baselined", "verified")


def _live(store) -> dict[str, dict]:
    return {u: r for u, r in store.requirement_map().items() if not r.get("deleted")}


def _ref(r: dict) -> dict:
    return {"uid": r["uid"], "id": r.get("id"), "title": r.get("title", ""), "status": r.get("status"),
            "req_type": r.get("req_type")}


def _pct(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 1) if whole else 0.0


def is_verified(req: dict) -> bool:
    return (req.get("verification") or {}).get("status") in VERIFIED


# --- ENH-01 traceability --------------------------------------------------------

def requirement_trace(store, uid: str) -> Optional[dict[str, Any]]:
    """Upstream and downstream links of one requirement, its gaps and coverage percentages."""
    live = _live(store)
    req = live.get(uid)
    if req is None:
        return None
    graph = store.graph
    upstream = []
    for rel in req.get("relationships") or []:
        target = relationship_target(rel)
        if target and target in live:
            upstream.append({**_ref(live[target]), "relationship": rel.get("type", ""), "suspect": bool(rel.get("suspect"))})
    downstream = []
    for src, rel_type in graph.incoming.get(uid, []):
        if src in live:
            downstream.append({**_ref(live[src]), "relationship": rel_type})
    children = [_ref(live[c]) for c in graph.children.get(uid, []) if c in live]
    gaps = []
    if not upstream and not req.get("parentId"):
        gaps.append("no_upstream")
    if not downstream and not children:
        gaps.append("no_downstream")
    if not is_verified(req):
        gaps.append("not_verified")
    covered_children = sum(1 for c in children if is_verified(live[c["uid"]]))
    return {
        "uid": uid, "id": req.get("id"), "upstream": upstream, "downstream": downstream, "children": children,
        "gaps": gaps,
        "coverage": {
            "downstream_traced_pct": _pct(1 if (downstream or children) else 0, 1),
            "children_verified_pct": _pct(covered_children, len(children)),
        },
    }


# --- ENH-02 lifecycle -------------------------------------------------------------

LIFECYCLE = ("draft", "review", "approved", "verified", "baselined")


def lifecycle(store, uid: str) -> Optional[dict[str, Any]]:
    """Where the requirement is on the draft to baselined strip, and what blocks the next step."""
    live = _live(store)
    req = live.get(uid)
    if req is None:
        return None
    status = req.get("status", "draft")
    stage = "draft"
    if status in ("in_review", "reviewed", "review"):
        stage = "review"
    if status == "approved":
        stage = "approved"
    if status == "approved" and is_verified(req):
        stage = "verified"
    baselined = _baselined_uids(store).get(uid, [])
    if stage == "verified" and baselined:
        stage = "baselined"
    blockers = []
    for tbd in store.open_tbds_for(req):
        blockers.append({"code": "pending_decision", "message": f"Pending decision {tbd}"})
    if not is_verified(req) and status in APPROVED_STATES:
        blockers.append({"code": "not_verified", "message": "Verification has not passed"})
    trace = requirement_trace(store, uid)
    if trace and "no_upstream" in trace["gaps"] and req.get("req_type") not in STRATEGIC:
        blockers.append({"code": "trace_gap", "message": "No upstream parent or link"})
    for rel in req.get("relationships") or []:
        if rel.get("suspect"):
            blockers.append({"code": "suspect_link", "message": f"Suspect link ({rel.get('type', '')})"})
    return {"uid": uid, "stages": list(LIFECYCLE), "stage": stage, "blockers": blockers,
            "baselines": baselined}


def _baselined_uids(store) -> dict[str, list[str]]:
    """uid -> baseline names whose tagged tree contains the requirement file (empty without git)."""
    from groma.git_ops import git_list_tags, is_git_repo, run_git
    out: dict[str, list[str]] = {}
    if not is_git_repo(store.root):
        return out
    for tag in git_list_tags(store.root, prefix="baseline/"):
        code, listing, _ = run_git(["ls-tree", "-r", "--name-only", tag["name"], "--", "requirements"], store.root)
        if code != 0:
            continue
        for path in listing.splitlines():
            if path.endswith(".yaml"):
                uid = path.rsplit("/", 1)[-1][:-5]
                out.setdefault(uid, []).append(tag["name"])
    return out


# --- ENH-03 overview --------------------------------------------------------------

def requirement_items(store, product_id: Optional[str] = None) -> list[dict[str, Any]]:
    """The live requirements (not work items or issues) of a product, its module requirements included, or of the
    whole repository. One definition, so the Overview and Metrics counts agree (#377)."""
    reqs = store.resolved_requirements(product_id) if product_id else store.requirement_map()
    return [r for r in reqs.values()
            if not r.get("deleted") and layout.family(r.get("req_type"), store.hierarchy) == "requirement"]


def overview(store, product_id: Optional[str] = None) -> dict[str, Any]:
    live = requirement_items(store, product_id)
    total = len(live)
    approved = sum(1 for r in live if r.get("status") in APPROVED_STATES)
    verified = sum(1 for r in live if is_verified(r))
    traced = sum(1 for r in live if (r.get("relationships") or r.get("parentId")))
    by_status: dict[str, int] = {}
    for r in live:
        by_status[r.get("status", "draft")] = by_status.get(r.get("status", "draft"), 0) + 1
    from groma.validation import validate_all
    result = validate_all(store)
    decisions = store.decisions_in_product(product_id)
    return {
        "product": product_id,
        "counts": {"requirements": total,
                   "modules": len((store.product_map().get(product_id) or {}).get("modules") or []) if product_id else len(store.module_map()), "products": len(store.product_map()),
                   "open_tbds": sum(1 for d in store.pending_decisions() if d["uid"] in decisions),
                   "decisions": len(decisions)},
        "by_status": by_status,
        "percentages": {"approved": _pct(approved, total), "verified": _pct(verified, total),
                        "traced": _pct(traced, total)},
        "validation": {"errors": len(result.get("errors", [])), "warnings": len(result.get("warnings", []))},
        "baselines": sorted(_baseline_names(store)),
    }


def _baseline_names(store) -> list[str]:
    from groma.git_ops import git_list_tags, is_git_repo
    if not is_git_repo(store.root):
        return []
    return [t["name"] for t in git_list_tags(store.root, prefix="baseline/")]


# --- ENH-06 roadmap ---------------------------------------------------------------

def roadmap(store, product: Optional[str] = None) -> list[dict[str, Any]]:
    """Theme -> Initiative -> Epic tree with status, target release and a health flag; one product's when given."""
    live = _live(store)
    if product:
        scoped = store.resolved_requirements(product)
        live = {u: r for u, r in live.items() if u in scoped}
    graph = store.graph

    def node(uid: str) -> dict[str, Any]:
        r = live[uid]
        kids = [node(c) for c in graph.children.get(uid, []) if c in live and live[c].get("req_type") in STRATEGIC]
        leaves = [live[d] for d in graph.descendants(uid) if live[d].get("req_type") not in STRATEGIC]
        rollup = store.compute_progress_rollup(uid)
        done, total = rollup["done_items"], rollup["total_items"]
        blocked = sum(1 for x in leaves for rel in x.get("relationships") or [] if rel.get("suspect"))
        if not leaves:
            health, reason = "grey", "Nothing planned under it yet"
        elif blocked:
            health, reason = "red", f"{blocked} suspect link{'s' if blocked > 1 else ''} to review"
        elif done == total:
            health, reason = "green", "Everything under it is done"
        else:
            health, reason = "amber", f"{done} of {total} items done"
        return {**_ref(r), "target_release": r.get("target_release") or r.get("release"),
                "progress_pct": rollup["progress_pct"], "done_items": done, "total_items": total,
                "done_estimate": rollup["done_estimate"], "total_estimate": rollup["total_estimate"],
                "children_count": len(leaves), "health": health, "health_reason": reason, "children": kids}

    roots = [u for u, r in live.items() if r.get("req_type") in STRATEGIC
             and (not r.get("parentId") or live.get(r["parentId"], {}).get("req_type") not in STRATEGIC)]
    return [node(u) for u in sorted(roots, key=lambda u: live[u].get("id") or u)]


# --- FEAT-03 impact preview ---------------------------------------------------------

def impact_preview(store, uid: str, proposed: dict[str, Any]) -> Optional[dict[str, Any]]:
    """What saving ``proposed`` would do: changed fields, items that go suspect, baselines touched."""
    from groma.fileio import compute_requirement_hash
    live = _live(store)
    current = live.get(uid)
    if current is None:
        return None
    merged = {**current, **{k: v for k, v in proposed.items() if v is not None}}
    if isinstance(proposed.get("content"), dict):
        merged["content"] = {**(current.get("content") or {}), **proposed["content"]}
    changed = sorted(k for k in proposed if proposed[k] is not None and current.get(k) != merged.get(k))
    content_changes = compute_requirement_hash(merged) != compute_requirement_hash(current)
    suspect = []
    if content_changes:
        for src, rel_type in store.graph.suspect_closure(uid):
            if src in live:
                suspect.append({**_ref(live[src]), "relationship": rel_type})
    return {"uid": uid, "changed_fields": changed, "content_changed": content_changes,
            "would_become_suspect": suspect, "affects_baselines": _baselined_uids(store).get(uid, []),
            "open_tbds": store.open_tbds_for(current)}


# --- FEAT-01 readiness gate ---------------------------------------------------------

def release_readiness(store, product_id: Optional[str] = None) -> dict[str, Any]:
    """Policy findings that should stop a release. ``ready`` is true when there are none. ``checks`` says what was
    looked at, and which figures are only reported, so that a pass cannot be read as more than it is (#421)."""
    from groma.features.uncommitted import ITEM_DIRS, label, uncommitted
    from groma.validation import validate_all
    reqs = store.resolved_requirements(product_id) if product_id else store.requirement_map()
    live = {u: r for u, r in reqs.items() if not r.get("deleted")}
    policy = store.config.gate
    findings: list[dict[str, str]] = []

    def add(code: str, item: dict, message: str) -> None:
        findings.append({"code": code, "uid": item["uid"], "id": item.get("id") or item["uid"],
                         "title": item.get("title", ""), "message": message})

    report = validate_all(store)
    records = {**store.decision_map(), **store.principle_map(), **live}
    for level, entries in report.items():
        for e in entries:
            uid = e.get("uid", "")
            stale = e.get("code") == "approval_stale"
            if level != "errors" and not stale:
                continue
            if product_id and (uid in store.requirement_map() and uid not in live
                               or uid in store.product_map() and uid != product_id):
                continue    # another product's problem
            item = records.get(uid) or {"uid": uid, "id": uid or e.get("field"), "title": ""}
            add("approval_stale" if stale else "validation_error", item, e.get("message", ""))

    requirements = [r for r in live.values() if layout.family(r.get("req_type"), store.hierarchy) == "requirement"
                    and r.get("status") != "deprecated"]
    approvable = [r for r in requirements if _can_be_approved(store, r)]
    for r in live.values():
        approved = r.get("status") in APPROVED_STATES
        if approved:
            for tbd in store.open_tbds_for(r):
                add("pending_decision_on_approved", r, f"Approved item waits on pending decision {tbd}")
        if r.get("safety_related") and not is_verified(r):
            add("unverified_safety", r, "Safety-related item is not verified")
        for rel in r.get("relationships") or []:
            if rel.get("suspect"):
                add("suspect_link", r, f"{rel.get('type', '').replace('_', ' ').capitalize()} link is suspect and needs review")
        if approved and not (r.get("relationships") or r.get("parentId")) and r.get("req_type") not in STRATEGIC:
            add("trace_gap", r, "Approved item has no parent or traceability link")
    if policy.require_approved:
        for r in approvable:
            if r.get("status") not in APPROVED_STATES:
                add("not_approved", r, "Requirement is not approved")
    if policy.require_verified:
        for r in requirements:
            if not is_verified(r) and not r.get("safety_related"):     # those are reported above
                add("not_verified", r, "Requirement is not verified")
    for entry in uncommitted(store, ITEM_DIRS):
        findings.append({"code": "dirty_baseline", "uid": "" if entry["kind"] == "file" else entry["uid"],
                         "id": entry["id"] or label(entry), "title": entry["title"] if entry["id"] else "",
                         "message": "Uncommitted change would not be in a baseline"})

    found = [f["code"] for f in findings]
    checks = [{"code": code, "label": text, "required": True, "count": found.count(code), "detail": ""}
              for code, text in GATE_CHECKS]
    for code, text, required, done, of in (
            ("not_approved", "approved", policy.require_approved,
             sum(r.get("status") in APPROVED_STATES for r in approvable), len(approvable)),
            ("not_verified", "verified", policy.require_verified,
             sum(is_verified(r) for r in requirements), len(requirements))):
        checks.append({"code": code, "label": f"Requirements are {text}", "required": required, "count": found.count(code),
                       "detail": f"{done} of {of} requirements {text} ({'required' if required else 'not required'})"})
    return {"ready": not findings, "count": len(findings), "findings": findings, "checks": checks}


GATE_CHECKS = (
    ("validation_error", "No validation errors"),
    ("approval_stale", "Approved text has not changed since approval"),
    ("pending_decision_on_approved", "Approved items wait on no pending decision"),
    ("unverified_safety", "Safety-related items are verified"),
    ("suspect_link", "No suspect links"),
    ("trace_gap", "Approved items trace to a parent or link"),
    ("dirty_baseline", "Everything is committed"),
)


def _can_be_approved(store, req: dict) -> bool:
    """False for a type whose workflow has no approved state, such as a stakeholder need."""
    wf = store.get_workflow_for_type(req.get("req_type", "functional"))
    return wf is None or any(s.id in APPROVED_STATES for s in wf.states)


# --- MOD-10 strategic summary ---------------------------------------------------------

def strategic_summary(store, uid: str) -> Optional[dict[str, Any]]:
    """Roll-up for a Theme, Initiative or Epic: child counts, completion, estimate, pending decisions, validation."""
    from groma.validation import validate_all
    live = _live(store)
    req = live.get(uid)
    if req is None:
        return None
    members = [uid, *[d for d in store.graph.descendants(uid) if d in live]]
    below = [live[m] for m in members[1:]]
    by_type: dict[str, dict[str, int]] = {}
    for r in below:
        counts = by_type.setdefault(r.get("req_type", "functional"), {})
        counts[r.get("status", "draft")] = counts.get(r.get("status", "draft"), 0) + 1
    progress = store.compute_progress_rollup(uid)
    open_tbds = sorted({t for m in members for t in store.open_tbds_for(live[m])})
    scope = set(members)
    result = validate_all(store)
    errors = [e for e in result.get("errors", []) if e.get("uid") in scope]
    warnings = [w for w in result.get("warnings", []) if w.get("uid") in scope]
    return {
        "uid": uid, "id": req.get("id"), "req_type": req.get("req_type"),
        "children": len(store.graph.children.get(uid, [])), "descendants": len(below),
        "by_type": by_type,
        "progress_pct": progress.get("progress_pct", 0.0), "total_estimate": progress.get("total_estimate", 0.0),
        "done_estimate": progress.get("done_estimate", 0.0), "open_tbds": open_tbds,
        "validation": {"errors": len(errors), "warnings": len(warnings), "ok": not errors},
    }


def metrics(store: Any, product: Optional[str] = None) -> dict[str, Any]:
    """Requirement metrics (work items are not counted), for one product or the whole repository.
    Used by ``GET /metrics`` and ``req stats`` (#397), so both report the same numbers."""
    from collections import Counter
    from datetime import datetime, timedelta, timezone
    reqs = requirement_items(store, product)
    principles = store.live_principles()
    tbds = store.live_tbds()

    status_counts = Counter(r.get("status", "draft") for r in reqs)
    domain_counts = Counter(r.get("domain") or "unclassified" for r in reqs)
    priority_counts = Counter(r.get("priority", "medium") for r in reqs)

    no_owner = sum(1 for r in reqs if not r.get("owner"))
    no_ac = sum(1 for r in reqs if not r.get("acceptance_criteria"))
    no_rationale = sum(1 for r in reqs if not (r.get("content") or {}).get("rationale"))
    no_verification = sum(1 for r in reqs if (r.get("verification") or {}).get("status", "not_started") == "not_started")
    safety_related = sum(1 for r in reqs if r.get("safety_related"))
    open_tbds = len(tbds)  # pending decisions (#371)
    suspect_links = sum(1 for r in reqs for rel in r.get("relationships") or [] if rel.get("suspect"))

    approved = status_counts.get("approved", 0)
    in_review = status_counts.get("in_review", 0) + status_counts.get("reviewed", 0)
    draft = status_counts.get("draft", 0)

    cutoff = datetime.now(timezone.utc) - timedelta(days=30)
    recent_changes = 0
    for r in reqs:
        for h in r.get("history", []):
            try:
                dt_str = h.get("date", "")
                if dt_str:
                    dt = datetime.fromisoformat(str(dt_str).replace("Z", "+00:00"))
                    if dt > cutoff:
                        recent_changes += 1
            except Exception:
                pass

    asil_counts = Counter(r.get("asil_level") or r.get("safety_classification") or "non_safety" for r in reqs if r.get("safety_related"))

    return {
        "totals": {
            "requirements": len(reqs),
            "principles": len(principles),
            "tbds": len(tbds),
            "open_tbds": open_tbds,
            "safety_related": safety_related,
            "suspect_links": suspect_links,
        },
        "status": dict(status_counts),
        "domain": dict(domain_counts),
        "priority": dict(priority_counts),
        "approval_funnel": {
            "draft": draft,
            "in_review": in_review,
            "approved": approved,
            "approval_rate_pct": round(approved / len(reqs) * 100, 1) if reqs else 0,
        },
        "quality_gaps": {
            "no_owner": no_owner,
            "no_ac": no_ac,
            "no_rationale": no_rationale,
            "not_verified": no_verification,
        },
        "velocity": {
            "changes_last_30d": recent_changes,
        },
        "widgets": [
            {"id": "w1", "type": "funnel", "title": "Approval Burndown", "data": {"approved": approved, "draft": draft, "in_review": in_review}},
            {"id": "w2", "type": "safety", "title": "ASIL Safety Classification", "data": dict(asil_counts)},
            {"id": "w3", "type": "gaps", "title": "Requirement Quality Gaps", "data": {"no_owner": no_owner, "no_ac": no_ac, "not_verified": no_verification}},
        ],
    }
