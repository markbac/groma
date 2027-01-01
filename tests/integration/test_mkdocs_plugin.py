"""Requirements as pages of a documentation site (#454)."""
import re
import tomllib
from pathlib import Path

import pytest

pytest.importorskip("mkdocs")
from mkdocs.commands.build import build
from mkdocs.config import load_config
from mkdocs.exceptions import Abort

from groma.fileio import save_yaml
from groma.mkdocs_plugin import GromaPlugin
from groma.site_pages import PageError, Pages
from groma.store import Store


def item(root, uid, item_id, title, folder="requirements", **kw):
    data = {"uid": uid, "id": item_id, "title": title, "req_type": "functional", "status": "draft", "priority": "high",
            "parentId": None, "verification_method": "test", "content": {"description": f"Text of {item_id}."}, **kw}
    (root / folder).mkdir(parents=True, exist_ok=True)
    save_yaml(root / folder / f"{uid}.yaml", data)


@pytest.fixture
def repo(repo_root):
    item(repo_root, "n1", "SN-1", "Be seen", req_type="stakeholder_need", content={"description": "Seen.", "rationale": "Safety."})
    item(repo_root, "r10", "FR-10", "Last", parentId="n1")
    item(repo_root, "r2", "FR-2", "Flash [fast] *now* <b> {x}", parentId="n1", status="in_review", acceptance_criteria=[
        {"text": "At 200 m", "links": [{"type": "test_case", "ref": "TC-1"}, {"type": "test_case", "ref": "https://t.example/2", "title": "Night"}]}])
    item(repo_root, "r3", "FR-2-1", "Deeper", parentId="r2")
    item(repo_root, "gone", "FR-3", "Removed item", parentId="n1", deleted=True)
    item(repo_root, "us", "US-1", "A story", folder="work", req_type="story", status="backlog")
    return repo_root


def pages(root, page="reference/requirements.md", **kw):
    store = Store(root)
    store.load()
    return Pages(store, page, **kw).render()


def site(tmp_path_factory, repo, options="", extra="", index="# Home\n\n[one](reference/requirements.md#fr-2)\n"):
    """Build a strict site beside the repository and return its folder."""
    docs = tmp_path_factory.mktemp("site")
    (docs / "docs").mkdir()
    (docs / "docs" / "index.md").write_text(index, encoding="utf-8")
    (docs / "mkdocs.yml").write_text(
        "site_name: Test\nstrict: true\nvalidation: {links: {anchors: warn}}\nplugins:\n"
        f"  - groma:\n      repo: {repo.as_posix()}\n      page: reference/requirements.md\n{options}{extra}", encoding="utf-8")
    config = load_config(str(docs / "mkdocs.yml"))
    config.plugins.on_startup(command="build", dirty=False)
    build(config)
    return docs / "site"


def test_the_page_follows_the_tree_in_number_order(repo):
    text = pages(repo)["reference/requirements.md"]
    assert re.findall(r"^(#+) (\S+?):", text, re.M) == [("##", "SN-1"), ("###", "FR-2"), ("####", "FR-2-1"), ("###", "FR-10")]
    assert "Removed item" not in text and "US-1" not in text
    assert "**Why:** Safety." in text
    assert "- At 200 m (TC-1, [Night](<https://t.example/2>))" in text
    assert "**Priority:** High · **Checked by:** Test · **Status:** In Review" in text


def test_the_table_lists_every_requirement_and_its_tests(repo):
    text = pages(repo)["reference/requirements.md"]
    assert "| TC-1, [Night](<https://t.example/2>) |" in text
    assert "| [FR-10](#fr-10) | Last | None |" in text
    assert "Requirements and tests" not in pages(repo, test_table=False)["reference/requirements.md"]


def test_fields_can_be_chosen_and_a_wrong_one_is_named(repo):
    text = pages(repo, fields=["status"])["reference/requirements.md"]
    assert "**Status:** Draft" in text and "Text of" not in text and "Priority" not in text
    with pytest.raises(PageError, match="'owner'"):
        pages(repo, fields=["owner"])


def test_a_page_for_each_top_level_item(repo):
    item(repo, "n2", "SN-2", "Last all day", req_type="stakeholder_need")
    made = pages(repo, split=True)
    assert list(made) == ["reference/requirements.md", "reference/requirements/sn-1.md", "reference/requirements/sn-2.md"]
    assert "- [SN-1](requirements/sn-1.md#sn-1): Be seen" in made["reference/requirements.md"]
    assert "[FR-10](requirements/sn-1.md#fr-10)" in made["reference/requirements.md"]
    assert made["reference/requirements/sn-1.md"].startswith("# SN-1: Be seen {#sn-1}")


DRAWING = "```mermaid\nflowchart LR\n  a --> b\n# not a heading\n```"


def test_diagrams_keep_their_own_lines_wherever_they_are(repo):
    item(repo, "d1", "FR-20", "Drawn", parentId="n1", content={"description": f"Before.\n\n{DRAWING}\n\nAfter.", "rationale": DRAWING},
         acceptance_criteria=[{"id": "AC-1", "text": DRAWING, "links": [{"type": "test_case", "ref": "TC-9"}]},
                              {"text": f"As here:\n\n{DRAWING}"}])
    text = pages(repo)["reference/requirements.md"]
    nested = DRAWING.replace("\n", "\n    ")
    assert f"Before.\n\n{DRAWING}\n\nAfter." in text
    assert f"**Why:**\n\n{DRAWING}\n" in text
    assert f"- AC-1:\n    \n    {nested}\n    \n    Tests: TC-9\n" in text
    assert f"- As here:\n    \n    {nested}\n" in text


def test_extended_description_and_links(repo):
    item(repo, "x1", "FR-30", "Linked", parentId="n1",
         content={"description": "Short.", "extended_description": DRAWING},
         relationships=[{"type": "depends_on", "target": {"uid": "r2"}}, {"type": "depends_on", "target": {"uid": "us"}}],
         links=[{"system": "github", "type": "references", "ref": "https://g.example/a.md#b", "title": "Design: [B]"},
                {"system": "adr", "type": "decision", "ref": "docs/adr/0001.md", "title": "Use Thread"},
                {"system": "x", "type": "references", "ref": "javascript:alert(1)", "title": "Bad"}])
    text = pages(repo)["reference/requirements.md"]
    assert f"Short.\n\n{DRAWING}\n" in text
    assert "- Depends on [FR-2](#fr-2): Flash" in text and "A story" not in text      # work items have no page here
    assert "- References: [Design: \\[B\\]](<https://g.example/a.md#b>)\n" in text
    assert "- Decision: Use Thread (docs/adr/0001.md)\n" in text
    assert "](<javascript" not in text
    assert "(sn-1.md#" not in text
    assert "[FR-2](#fr-2)" in pages(repo, split=True)["reference/requirements/sn-1.md"]
    assert "**Links**" not in pages(repo, fields=["description"])["reference/requirements.md"]


def test_headings_in_the_text_do_not_join_the_outline(repo):
    item(repo, "h1", "FR-21", "Headed", parentId="n1", content={"description": "## Background\nText."})
    text = pages(repo)["reference/requirements.md"]
    assert "**Background**\nText." in text and "## Background" not in text


def test_needs_come_first_and_are_not_reported_as_untested(repo):
    item(repo, "a1", "AA-1", "On its own")
    text = pages(repo)["reference/requirements.md"]
    assert text.index("## SN-1:") < text.index("## AA-1:")
    assert "| [SN-1]" not in text and "| [AA-1](#aa-1) | On its own | None |" in text


def test_modules_are_filled_in_for_the_product_and_several_products_need_a_choice(repo_root):
    item(repo_root, "m1", "MOD-1", "Runs at {{volts}} V", folder="requirements/modules/power", content={"description": "{{volts}} V"})
    save_yaml(repo_root / "requirements/modules/power/_module.yaml", {"id": "power", "title": "Power"})
    for pid, volts in (("lite", 3), ("pro", 5)):
        (repo_root / "products" / pid).mkdir(parents=True)
        save_yaml(repo_root / "products" / pid / "_product.yaml",
                  {"id": pid, "title": pid, "modules": [{"id": "power", "variables": {"volts": volts}}]})
    assert "MOD-1: Runs at 5 V" in pages(repo_root, product="pro")["reference/requirements.md"]
    assert "MOD-1: Runs at 3 V" in pages(repo_root, product="lite")["reference/requirements.md"]
    with pytest.raises(PageError, match="lite, pro"):
        pages(repo_root)
    with pytest.raises(PageError, match="no product 'max'"):
        pages(repo_root, product="max")


def test_a_strict_site_builds_and_its_anchors_work(repo, tmp_path_factory):
    html = (site(tmp_path_factory, repo) / "reference/requirements/index.html").read_text(encoding="utf-8")
    assert '<h3 id="fr-2">FR-2: Flash [fast] *now* &lt;b&gt; {x}' in html
    assert 'href="#fr-10"' in html


def test_a_strict_site_builds_with_split_pages(repo, tmp_path_factory):
    made = site(tmp_path_factory, repo, "      split: true\n", index="# Home\n")
    assert 'id="fr-2"' in (made / "reference/requirements/sn-1/index.html").read_text(encoding="utf-8")


def test_an_empty_repository_still_gives_a_page(repo_root):
    assert "no requirements yet" in pages(repo_root)["reference/requirements.md"]


@pytest.mark.parametrize("break_it, says", [
    (lambda r: (r / "requirements" / "r2.yaml").write_text("id: [", encoding="utf-8"), "requirements/r2.yaml"),
    (lambda r: (r / ".groma" / "config.yaml").write_text("id: [", encoding="utf-8"), "settings cannot be read"),
    (lambda r: (r / ".groma").rename(r / "other"), "no .groma folder"),
])
def test_a_repository_that_cannot_be_read_stops_the_build(repo, tmp_path_factory, break_it, says):
    break_it(repo)
    with pytest.raises(Abort) as stopped:
        site(tmp_path_factory, repo, index="# Home\n")
    assert says in str(stopped.value.__context__)


def test_it_never_replaces_a_page_of_the_site(repo, tmp_path_factory):
    with pytest.raises(Abort) as stopped:
        site(tmp_path_factory, repo, extra="  - groma:\n      repo: " + repo.as_posix() + "\n      page: index.md\n")
    assert "already has a page index.md" in str(stopped.value.__context__)


def test_serve_watches_the_requirements_but_not_what_groma_writes(repo, tmp_path):
    save_yaml(repo / ".groma" / "config.yaml", {})
    watched = []
    plugin = GromaPlugin()
    plugin.repo = repo
    plugin.on_serve(type("Server", (), {"watch": lambda self, path: watched.append(Path(path).relative_to(repo).as_posix())})(),
                    config=None, builder=None)
    assert watched == ["requirements", ".groma/config.yaml"]


def test_mkdocs_is_optional():
    project = tomllib.loads((Path(__file__).parents[2] / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["entry-points"]["mkdocs.plugins"] == {"groma": "groma.mkdocs_plugin:GromaPlugin"}
    assert not any(d.startswith("mkdocs") for d in project["dependencies"])
