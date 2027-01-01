"""The layout on a phone (360 px wide): everything in the header can be reached, one pane shows at a time, and no
page scrolls sideways."""

import pytest
from playwright.sync_api import expect

from .helpers import open_app, seed_tree, tree_node

PAGES = ["requirements/tree", "requirements/query", "requirements/baselines", "work/issues", "work/backlog", "work/board",
         "decisions", "principles/library", "insights/overview", "insights/traceability", "settings/workflows",
         "settings/users", "settings/repository"]


@pytest.fixture
def phone(page):
    page.set_viewport_size({"width": 360, "height": 740})
    return page


def test_every_header_control_is_on_screen_and_works(phone):
    open_app(phone, product=None)
    phone.server.req(title="Uncommitted")            # the header then also shows what is not committed
    expect(phone.locator(".header-staged-badge").first).to_be_visible(timeout=15000)
    for control in phone.locator("header.header").locator("button, select, a").all():
        if control.is_visible():
            box = control.bounding_box()
            assert box["x"] >= 0 and box["x"] + box["width"] <= 360, control.evaluate("e => e.outerHTML.slice(0, 120)")
    phone.get_by_role("button", name="Appearance").click()
    expect(phone.get_by_role("dialog", name="Appearance")).to_be_visible()
    phone.keyboard.press("Escape")
    phone.get_by_role("button", name="About").click()
    expect(phone.get_by_role("dialog", name="About")).to_be_visible()


def test_the_menu_slides_over_and_holds_help_inbox_and_account(phone):
    open_app(phone, product=None)
    nav = phone.get_by_role("navigation", name="Main")
    expect(nav).to_have_count(0)                      # hidden, so not reachable by keyboard either
    phone.get_by_role("button", name="Menu").click()
    expect(nav.get_by_role("button", name="Account")).to_be_visible()
    phone.keyboard.press("Escape")
    expect(nav).to_have_count(0)
    expect(phone.get_by_role("button", name="Menu")).to_be_focused()
    phone.get_by_role("button", name="Menu").click()
    nav.get_by_role("link", name="Insights").click()
    expect(phone.locator("h1.page-title")).to_have_text("Insights")
    expect(nav).to_have_count(0)


def test_choosing_an_item_shows_the_editor_and_the_switcher_goes_back(phone):
    seed_tree(phone.server)
    open_app(phone)
    panes = phone.get_by_role("navigation", name="Panes")
    tree_node(phone, "TH-001").click()
    expect(phone.get_by_role("button", name="Save & Commit")).to_be_visible()
    expect(tree_node(phone, "TH-001")).to_be_hidden()
    box = phone.get_by_role("button", name="Save & Commit").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 360
    panes.get_by_role("button", name="Work tree").click()
    expect(tree_node(phone, "TH-001")).to_be_visible()


@pytest.mark.expect_http(401)      # Settings > Users asks for the user list, and nobody is signed in
def test_no_page_scrolls_sideways(phone):
    seed_tree(phone.server)
    open_app(phone)
    for area in PAGES:
        phone.goto(f"{phone.server.url}/#/{area}")
        expect(phone.locator("h1.page-title")).to_be_visible()
        phone.wait_for_timeout(300)
        assert phone.evaluate("document.documentElement.scrollWidth") <= 360, area
        wide = phone.evaluate("""() => [...document.querySelectorAll('.page-head, .page-panel, .page-panel-body, .work-filters')]
            .filter(e => e.offsetParent && e.scrollWidth > e.clientWidth + 1).map(e => e.className)""")
        assert not wide, f"{area}: {wide}"
