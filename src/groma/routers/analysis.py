"""
groma.routers.analysis
========================
FastAPI router for validation endpoints.
"""

from __future__ import annotations

import logging
from fastapi import APIRouter, Depends

from groma.features import criteria
from groma.store import Store
from groma.validation import validate_all, validate_single
from .deps import get_store

log = logging.getLogger(__name__)

router = APIRouter(tags=["validation"])


@router.get("/validate")
def run_validation(store: Store = Depends(get_store)):
    return _named(store, validate_all(store))


def _named(store: Store, report: dict) -> dict:
    """Each finding with the kind, id and title of its item, so a list of them can name and open it (#447)."""
    tables = {"requirement": store.requirement_map(), "principle": store.principle_map(), "decision": store.decision_map(),
              "product": store.product_map()}
    for finding in (f for level in ("errors", "warnings") for f in report[level]):
        kind = next((k for k, t in tables.items() if finding.get("uid") in t), "")
        item = tables[kind][finding["uid"]] if kind else {}
        finding.update(kind=kind, id=item.get("id", ""), title=item.get("title", ""))
    return report


@router.get("/validate/{uid}")
def validate_artefact(uid: str, store: Store = Depends(get_store)):
    return _named(store, validate_single(store, uid))


@router.post("/analysis/generate-ac")
def generate_ac_scenarios(payload: dict):
    """Acceptance criteria suggested from the statement (#439)."""
    return {"status": "ok", "scenarios": criteria.suggest(str(payload.get("title") or ""), str(payload.get("description") or ""),
                                                          str(payload.get("req_type") or "functional"))}


from groma.intelligence import detect_duplicate_requirements, generate_test_cases_from_spec
from fastapi import HTTPException

@router.get("/analysis/detect-duplicates")
def detect_duplicates(threshold: float = 0.4, store: Store = Depends(get_store)):
    return detect_duplicate_requirements(store, threshold=threshold)


@router.post("/analysis/generate-tests/{uid}")
def generate_tests(uid: str, store: Store = Depends(get_store)):
    req = store.get_requirement(uid)
    if not req:
        raise HTTPException(status_code=404, detail=f"Requirement '{uid}' not found")
    tests = generate_test_cases_from_spec(req)
    return {"uid": uid, "test_cases": tests}

