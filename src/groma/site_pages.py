"""Requirements as Markdown pages of a documentation site (#454).

Plain Markdown with a fixed anchor for each item, so the site decides how it looks. The MkDocs plugin
(``mkdocs_plugin.py``) puts the pages in the site; nothing here needs MkDocs.
"""

from __future__ import annotations

import posixpath
import re
from typing import Any, Iterable, Optional

from groma import layout
from groma.graph import relationship_target
from groma.store import Store
from groma.stores.hierarchy_store import get_workflow_for_type, state_label

FIELDS = ("description", "extended_description", "rationale", "acceptance_criteria", "links", "priority", "verification", "status")


class PageError(ValueError):
    """The pages cannot be made; the message says what to change."""


def slug(item_id: str) -> str:
    """The anchor of an item: ``FR-001`` is ``fr-001``."""
    return re.sub(r"[^a-z0-9]+", "-", item_id.lower()).strip("-") or "item"


def _plain(text: Any) -> str:
    """Text for a heading or a table cell: on one line, with nothing in it read as markup."""
    line = " ".join(str(text or "").split()).replace("&", "&amp;").replace("<", "&lt;")
    return re.sub(r"([\\`*_\[\]{}|])", r"\\\1", line)


_FENCE = re.compile(r"\s*(`{3,}|~{3,})")


def _body(text: Any) -> str:
    """Markdown from an item, such as a diagram block, kept as it is. Only its headings change, to bold lines, so that
    the outline of the page holds items and nothing else."""
    out, fence = [], ""
    for line in str(text or "").strip().splitlines():
        mark = _FENCE.match(line)
        if mark and not fence:
            fence = mark[1]
        elif mark and mark[1].startswith(fence) and not line.strip().strip(fence[0]):
            fence = ""
        elif not fence:
            line = re.sub(r"^ {0,3}#{1,6}\s+(.+?)\s*#*$", r"**\1**", line)
        out.append(line)
    return "\n".join(out)


def _words(value: Any) -> str:
    return str(value or "").replace("_", " ").capitalize()


def choose_product(store: Store, product: Optional[str]) -> Optional[str]:
    """The product the pages are about. With several it has to be named: each fills in its modules its own way."""
    products = store.product_map()
    names = ", ".join(sorted(products))
    if product:
        if product not in products:
            raise PageError(f"there is no product '{product}'" + (f"; there is: {names}" if names else ""))
        return product
    if len(products) > 1:
        raise PageError(f"the repository has several products, so set 'product' to one of: {names}")
    return next(iter(products), None)


class Pages:
    """The pages of one product: ``render()`` gives ``{path: Markdown}``."""

    def __init__(self, store: Store, page: str, *, product: Optional[str] = None, variant: Optional[str] = None,
                 title: str = "Requirements", split: bool = False, fields: Iterable[str] = FIELDS,
                 test_table: bool = True) -> None:
        self.store, self.page, self.title, self.split, self.test_table = store, page, title, split, test_table
        self.fields = list(fields)
        unknown = [f for f in self.fields if f not in FIELDS]
        if unknown:
            raise PageError(f"unknown field '{unknown[0]}' in 'fields'; choose from: {', '.join(FIELDS)}")
        chosen = choose_product(store, product)
        self.items = {uid: r for uid, r in store.resolved_requirements(chosen, variant).items()
                      if not r.get("deleted") and layout.family(r.get("req_type"), store.hierarchy) == "requirement"}
        self.children: dict[Optional[str], list[dict[str, Any]]] = {}
        for item in self.items.values():
            parent = item.get("parentId")
            self.children.setdefault(parent if parent in self.items else None, []).append(item)
        for group in self.children.values():
            group.sort(key=self._order)
        # The needs first, each with its requirements; then what stands on its own, such as the items of a module.
        self.roots = sorted(self.children.get(None, []), key=lambda r: not self._is_need(r))
        self.page_of: dict[str, str] = {}
        for root in self.roots:
            path = f"{posixpath.splitext(page)[0]}/{slug(root.get('id', ''))}.md" if split else page
            for item, _level in self._walk(root):
                self.page_of[item["uid"]] = path

    @staticmethod
    def _is_need(item: dict[str, Any]) -> bool:
        return item.get("req_type") == "stakeholder_need"

    @staticmethod
    def _order(item: dict[str, Any]) -> list[tuple[int, int, str]]:
        """FR-2 before FR-10."""
        return [(0, int(part), "") if part.isdigit() else (1, 0, part)
                for part in re.split(r"(\d+)", str(item.get("id", ""))) if part]

    def _walk(self, item: dict[str, Any], level: int = 0, above: frozenset[str] = frozenset()
              ) -> Iterable[tuple[dict[str, Any], int]]:
        yield item, level
        above = above | {item["uid"]}
        for child in self.children.get(item["uid"], []):
            if child["uid"] not in above:      # a parent loop in the files
                yield from self._walk(child, level + 1, above)

    def _link(self, item: dict[str, Any], source: str) -> str:
        target, anchor = self.page_of[item["uid"]], f"#{slug(item.get('id', ''))}"
        where = anchor if target == source else posixpath.relpath(target, posixpath.dirname(source) or ".") + anchor
        return f"[{_plain(item.get('id'))}]({where})"

    @staticmethod
    def _url(link: dict[str, Any], name: Any) -> str:
        """``name`` as a link when the ref is a web address, else as text."""
        ref = str(link.get("ref") or "")
        return f"[{_plain(name)}](<{ref.replace('>', '%3E')}>)" if re.match(r"https?://\S+$", ref) else _plain(name)

    def _cases(self, criterion: dict[str, Any]) -> list[str]:
        cases = []
        for link in criterion.get("links") or []:
            ref = str(link.get("ref") or "")
            if link.get("type") == "test_case" and ref:
                cases.append(self._url(link, link.get("title") if "://" in ref and link.get("title") else ref))
        return cases

    def _links(self, item: dict[str, Any]) -> list[str]:
        """What the item is related to on these pages, then its links to anything else, such as design and decisions."""
        out = []
        for rel in item.get("relationships") or []:
            other = self.items.get(relationship_target(rel) or "")
            if other:
                out.append(f"- {_plain(_words(rel.get('type')))} {self._link(other, self.page_of[item['uid']])}: {_plain(other.get('title'))}")
        of_criteria = [link for ac in item.get("acceptance_criteria") or [] for link in ac.get("links") or []
                       if link.get("type") != "test_case"]
        for link in [*(item.get("links") or []), *of_criteria]:
            ref, title = str(link.get("ref") or ""), str(link.get("title") or "")
            if ref:
                where = "" if "://" in ref or title in ("", ref) else f" ({_plain(ref)})"
                out.append(f"- {_plain(_words(link.get('type') or 'link'))}: {self._url(link, title or ref)}{where}")
        return list(dict.fromkeys(out))

    def _criterion(self, criterion: dict[str, Any]) -> str:
        """One list item. A diagram or a second paragraph stays inside it, and the test cases go after it."""
        text, cases = _body(criterion.get("text")), ", ".join(self._cases(criterion))
        if "\n" not in text:
            return f"- {text}" + (f" ({cases})" if cases else "")
        if _FENCE.match(text):
            text = f"{_plain(criterion.get('id') or 'As drawn')}:\n\n{text}"
        if cases:
            text += f"\n\nTests: {cases}"
        return "- " + text.replace("\n", "\n    ") + "\n"

    def _facts(self, item: dict[str, Any]) -> str:
        facts = []
        for field in self.fields:
            if field == "priority" and item.get("priority"):
                facts.append(f"**Priority:** {_plain(_words(item['priority']))}")
            elif field == "status" and item.get("status"):
                workflow = get_workflow_for_type(self.store.hierarchy, item.get("req_type") or "")
                facts.append(f"**Status:** {_plain(state_label(workflow, item['status']))}")
            elif field == "verification" and item.get("verification_method"):
                result = (item.get("verification") or {}).get("status")
                facts.append(f"**Checked by:** {_plain(_words(item['verification_method']))}"
                             + (f" ({_plain(_words(result).lower())})" if result else ""))
        return " · ".join(facts)

    def _section(self, item: dict[str, Any], level: int) -> list[str]:
        content = item.get("content") or {}
        out = [f"{'#' * min(level, 6)} {_plain(item.get('id'))}: {_plain(item.get('title'))} {{#{slug(item.get('id', ''))}}}", ""]
        for field in self.fields:
            if field == "description" and content.get("description"):
                out += [_body(content["description"]), ""]
            elif field == "extended_description" and content.get("extended_description"):
                out += [_body(content["extended_description"]), ""]
            elif field == "links" and (links := self._links(item)):
                out += ["**Links**", "", *links, ""]
            elif field == "rationale" and content.get("rationale"):
                why = _body(content["rationale"])
                out += [f"**Why:**{chr(10) * 2 if _FENCE.match(why) else ' '}{why}", ""]
            elif field == "acceptance_criteria" and item.get("acceptance_criteria"):
                out += ["**Acceptance criteria**", "", *(self._criterion(c) for c in item["acceptance_criteria"]), ""]
        facts = self._facts(item)
        return out + ([facts, ""] if facts else [])

    def _tests(self) -> list[str]:
        out = ["## Requirements and tests {#requirements-and-tests}", "", "| Requirement | Title | Test cases |", "| --- | --- | --- |"]
        for root in self.roots:
            for item, _level in self._walk(root):
                cases = dict.fromkeys(case for ac in item.get("acceptance_criteria") or [] for case in self._cases(ac))
                if not cases and self._is_need(item):
                    continue                     # a need is tested through its requirements
                out.append(f"| {self._link(item, self.page)} | {_plain(item.get('title'))} | {', '.join(cases) or 'None'} |")
        return out + [""]

    def render(self) -> dict[str, str]:
        index = [f"# {_plain(self.title)}", ""]
        pages: dict[str, str] = {}
        if not self.roots:
            return {self.page: "\n".join(index + ["There are no requirements yet.", ""])}
        for root in self.roots:
            lines = [line for item, level in self._walk(root) for line in self._section(item, level + (1 if self.split else 2))]
            if self.split:
                path = self.page_of[root["uid"]]
                if path in pages:
                    raise PageError(f"two top-level items have an id that gives the page {path}; change one of them")
                pages[path] = "\n".join(lines)
                index.append(f"- {self._link(root, self.page)}: {_plain(root.get('title'))}")
            else:
                index += lines
        if self.split:
            index.append("")
        return {self.page: "\n".join(index + (self._tests() if self.test_table else [])), **pages}
