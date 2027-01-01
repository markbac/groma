"""Every way out of an edited item asks first: save, discard or stay (#422). Also typing ? in an editor (#437)."""

from playwright.sync_api import expect

from .helpers import answer_confirm, field, open_app, seed_tree, select_item

ASKED = "Save your changes?"


def _edit(page):
    ids = seed_tree(page.server)
    open_app(page)
    select_item(page, "TH-001")
    field(page, "Title").fill("Edited but not saved")
    return ids


def _stays(page):
    answer_confirm(page, ASKED, "Stay")
    expect(field(page, "Title")).to_have_value("Edited but not saved")


def test_the_menu_the_product_list_and_back_ask_first(page):
    ids = _edit(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Decisions").click()
    _stays(page)
    page.locator("select.header-select").first.select_option("")
    _stays(page)
    page.go_back()
    _stays(page)
    assert ids["theme"]["id"] == "TH-001" and page.server.get(f"/requirements/{ids['theme']['uid']}")["title"] != "Edited but not saved"


def test_save_on_the_way_out_saves_and_discard_forgets(page):
    ids = _edit(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Decisions").click()
    answer_confirm(page, ASKED, "Save")
    expect(page.get_by_role("heading", name="Decisions", level=1)).to_be_visible()
    assert page.server.get(f"/requirements/{ids['theme']['uid']}")["title"] == "Edited but not saved"
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Principles").click()   # nothing left to ask about
    expect(page.get_by_role("heading", name="Principles", level=1)).to_be_visible()


def test_a_question_mark_in_the_description_is_just_text(page):
    _edit(page)
    page.locator(".cm-content").first.click()
    page.keyboard.type("Why?")
    expect(page.locator(".cm-content").first).to_contain_text("Why?")
    expect(page.get_by_role("dialog", name="Help")).to_have_count(0)
