"""Which product an item belongs to (#387).

One rule, used by the tree, board, backlog, issues, roadmap and Insights:

* an item belongs to the products whose ``root_requirements`` list its top-level ancestor (itself, for an item
  with no parent);
* module items belong to the products that include the module (``resolved_requirements`` adds those);
* an item no product claims is **unassigned**. It is shown in an "Unassigned" group of the tree, not counted in
  any product.

Two cases keep older repositories working: with one product (or none), every item belongs to it; and while no
product lists any root yet, every item belongs to every product, as before.
"""

from __future__ import annotations

from typing import Any, Optional

from groma.fileio import utcnow_iso, validate_id
from groma.graph import relationship_target
from groma.store_parts._host import StoreHost
from .locking import _locked


class ProductScopeMixin(StoreHost):
    def top_ancestor(self, uid: str) -> str:
        """The uid of the top-level item above ``uid`` (``uid`` itself when it has no parent). Cycle-safe."""
        seen: set[str] = set()
        current = uid
        while current not in seen:
            seen.add(current)
            parent = (self.requirements.get(current) or {}).get("parentId")
            if not parent or parent not in self.requirements:
                return current
            current = parent
        return current

    def _claims(self) -> dict[str, list[str]]:
        """``{root uid: [product ids that list it]}``."""
        claims: dict[str, list[str]] = {}
        for pid, product in self.products.items():
            for ref in product.get("root_requirements") or []:
                uid = ref.get("uid") if isinstance(ref, dict) else ref
                if uid:
                    claims.setdefault(str(uid), []).append(pid)
        return claims

    def scoping_active(self) -> bool:
        """True when products divide the items: more than one product and at least one lists a root."""
        return len(self.products) > 1 and bool(self._claims())

    def products_of(self, uid: str) -> list[str]:
        """The products ``uid`` belongs to; empty when it is unassigned (only possible while scoping is active)."""
        if not self.scoping_active():
            return list(self.products)
        return list(self._claims().get(self.top_ancestor(uid), []))

    def product_membership(self) -> dict[str, list[str]]:
        """``{uid: [product ids]}`` for every local item. Computed once per call, not per item."""
        if not self.scoping_active():
            everyone = list(self.products)
            return {uid: everyone for uid in self.requirements}
        claims = self._claims()
        tops: dict[str, str] = {}
        return {uid: list(claims.get(tops.setdefault(uid, self.top_ancestor(uid)), [])) for uid in self.requirements}

    @_locked
    def assign_to_product(self, product_id: str, uid: str, *, exclusive: bool = True) -> dict[str, Any]:
        """Put ``uid``'s top-level item into ``product_id``: listed in its ``root_requirements``. With ``exclusive``
        it is taken out of every other product, so each item sits under one product. Returns the product."""
        from groma.fileio import compute_product_hash
        if product_id not in self.products:
            raise ValueError(f"Product '{product_id}' not found")
        if uid not in self.requirements:
            raise KeyError(uid)
        root = self.top_ancestor(uid)
        changed: list[str] = []
        for pid, product in self.products.items():
            refs = list(product.get("root_requirements") or [])
            listed = any((r.get("uid") if isinstance(r, dict) else r) == root for r in refs)
            if pid == product_id and not listed:
                refs.append({"uid": root})
            elif pid != product_id and listed and exclusive:
                refs = [r for r in refs if (r.get("uid") if isinstance(r, dict) else r) != root]
            else:
                continue
            product["root_requirements"] = refs
            product["last_modified"] = utcnow_iso()
            product["content_hash"] = compute_product_hash(product)
            self.storage.write(self.root / "products" / validate_id(pid, "product id") / "_product.yaml", product)
            changed.append(pid)
        if changed:
            self._resolved_cache.clear()
        return self.products[product_id]

    def decisions_in_product(self, product_id: Optional[str]) -> set[str]:
        """Uids of the live decisions that concern ``product_id`` (#427): those an item of the product links to or
        names in its text, and those no item refers to yet, which would otherwise show nowhere."""
        live = {uid for uid, d in self.decisions.items() if not d.get("deleted")}
        if not product_id or not self.scoping_active():
            return live
        mine = self.resolved_requirements(product_id)
        used_by: dict[str, set[str]] = {}
        for uid, r in {**self.requirements, **mine}.items():
            if r.get("deleted"):
                continue
            targets = {relationship_target(rel) for rel in r.get("relationships") or []}
            for d in {*self.decisions_linked_from(r), *self.decision_markers(r), *(t for t in targets if t and t in live)}:
                used_by.setdefault(d, set()).add(uid)
        return {uid for uid in live if uid not in used_by or used_by[uid] & mine.keys()}

    def unassigned_roots(self) -> list[dict[str, Any]]:
        """Live top-level local items that no product claims (empty unless scoping is active)."""
        if not self.scoping_active():
            return []
        claims = self._claims()
        return [r for uid, r in self.requirements.items()
                if not r.get("deleted") and not r.get("parentId") and uid not in claims]

    def product_title(self, product_id: Optional[str]) -> Optional[str]:
        if not product_id:
            return None
        return (self.products.get(product_id) or {}).get("title") or product_id
