"""
groma.item_types
==================
How each item type is written and checked (#389, #390): the label and help of its main text field, the
editor sections it shows, and its default verification method.

Each setting can be given per type in ``hierarchy.yaml`` (``description_label``, ``description_help``,
``sections``, ``default_verification``). A type that does not say gets the built-in default for its kind:
requirements are written as "shall" statements and verified by test; work items and strategic items are
described in plain words and have no verification method.
"""

from __future__ import annotations

from typing import Any, Optional

from . import layout

# Every editor section, in the order the editor shows them.
ALL_SECTIONS = ("content", "planning", "relationships", "acceptance", "verification", "approval",
                "safety", "nfr", "compliance", "attachments", "discussion", "history")
# What a work or strategic item needs: what it is, when, how it links, and the conversation about it.
WORK_SECTIONS = ("content", "planning", "relationships", "acceptance", "attachments", "discussion", "history")
STRATEGIC_TYPES = frozenset({"theme", "initiative", "epic", "feature"})

_LABELS: dict[str, tuple[str, str]] = {
    "story": ("Story", "As a <who>, I want <what>, so that <why>."),
    "theme": ("Outcome", "The outcome this achieves and how you will know it has been reached."),
    "initiative": ("Outcome", "The outcome this achieves and how you will know it has been reached."),
    "epic": ("Outcome", "The capability users get and the outcome it serves."),
    "feature": ("Description", "What the feature does for its users."),
    "task": ("Description", "The work to be done and how you will know it is finished."),
    "bug": ("Description", "What happens, what should happen, and how to reproduce it."),
    "issue": ("Description", "What was seen, where, and how to reproduce it."),
    "spike": ("Description", "The question to answer and the time box."),
    "stakeholder_need": ("Need", "What the stakeholder needs, in their own words."),
}
_REQUIREMENT_LABEL = ("Shall statement", "One testable statement: \"The <system> shall <do something> <measurably>\".")


def _cfg(hierarchy: Any, req_type: Optional[str]) -> Any:
    types = getattr(hierarchy, "types", None) or {}
    return types.get(req_type or "") if isinstance(types, dict) else None


def is_work(req_type: Optional[str], hierarchy: Any = None) -> bool:
    return layout.family(req_type, hierarchy) == "work"


def description_label(req_type: Optional[str], hierarchy: Any = None) -> tuple[str, str]:
    """``(label, help)`` for the main text field of ``req_type``."""
    cfg = _cfg(hierarchy, req_type)
    default = _LABELS.get(req_type or "") or (("Description", "What this item is about.")
                                               if is_work(req_type, hierarchy) else _REQUIREMENT_LABEL)
    label = getattr(cfg, "description_label", None) or default[0]
    help_text = getattr(cfg, "description_help", None) or default[1]
    return label, help_text


def sections(req_type: Optional[str], hierarchy: Any = None) -> list[str]:
    """The editor sections ``req_type`` shows."""
    cfg = _cfg(hierarchy, req_type)
    chosen = getattr(cfg, "sections", None)
    if chosen:
        return [s for s in chosen if s in ALL_SECTIONS]
    return list(WORK_SECTIONS if is_work(req_type, hierarchy) else ALL_SECTIONS)


def default_verification(req_type: Optional[str], hierarchy: Any = None) -> Optional[str]:
    """The verification method a new item of ``req_type`` starts with; None for types that are not verified."""
    chosen = getattr(_cfg(hierarchy, req_type), "default_verification", None)
    if chosen is not None:  # "none" (or "") says the type is not verified
        return None if str(chosen).strip().lower() in ("", "none") else str(chosen)
    if req_type == "stakeholder_need":      # shown to the stakeholder, not proven by a test case (#448)
        return "demonstration"
    return None if is_work(req_type, hierarchy) else "test"


def presentation(req_type: Optional[str], hierarchy: Any = None) -> dict[str, Any]:
    """Everything the editor needs to lay out ``req_type`` (sent with ``GET /hierarchy``)."""
    label, help_text = description_label(req_type, hierarchy)
    return {"description_label": label, "description_help": help_text,
            "sections": sections(req_type, hierarchy),
            "default_verification": default_verification(req_type, hierarchy),
            "family": layout.family(req_type, hierarchy)}
