"""The application shell: it loads cleanly offline, and the header actions, theme, help and search work."""

from playwright.sync_api import expect

from .helpers import close_panel, open_app, open_menu_item, panel, seed_tree


def test_loads_cleanly_and_lists_products(page):
    page.server.post("/products", {"id": "p1", "title": "Product One"})
    page.server.post("/products", {"id": "p2", "title": "Product Two"})
    open_app(page, product=None)
    expect(page.locator(".header-brand-name")).to_have_text("Groma")
    expect(page.locator("select.header-select").first.locator("option")).to_have_text(
        ["Choose a product", "E2E", "Product One", "Product Two"])
    expect(page.locator("select.header-select").first).to_have_value("e2e")
    expect(page.get_by_text("QUICK CREATE")).to_be_visible()


def test_a_single_product_is_selected_automatically(page):
    open_app(page, product=None)
    expect(page.locator("select.header-select").first).to_have_value("e2e")


def test_selecting_a_product_shows_its_tree(page):
    seed_tree(page.server)
    open_app(page)
    expect(page.locator(".tree-node", has_text="TH-001")).to_be_visible()
    expect(page.locator(".sidebar-empty", has_text="Choose a product")).to_have_count(0)


def test_appearance_switches_theme_and_persists_across_reload(page):
    # Light/dark is the Neutralino UI kit's Appearance panel (nt.js), not groma's own toggle.
    open_app(page, product=None)
    html = page.locator("html")
    expect(html).to_have_attribute("data-app-type", "tool")
    for mode in ("dark", "light"):
        page.get_by_role("button", name="Appearance").click()
        page.locator(f"[data-key='mode'][data-value='{mode}']").click()
        expect(html).to_have_attribute("data-theme", mode)
        page.keyboard.press("Escape")
    page.reload()
    expect(html).to_have_attribute("data-theme", "light")


def test_about_shows_the_groma_version(page):
    open_app(page, product=None)
    page.get_by_role("button", name="About").click()
    about = page.get_by_role("dialog", name="About")
    expect(about.get_by_text("Groma", exact=True)).to_be_visible()
    expect(about.get_by_text("Version ")).to_be_visible()


def test_help_opens_and_closes(page):
    open_app(page, product=None)
    page.get_by_role("button", name="Help").click()
    expect(page.locator(".help-panel-tab--active")).to_contain_text("Help")      # not About, which has its own button
    page.keyboard.press("Escape")


def test_validate_and_export_open_as_drawers_and_metrics_is_on_insights(page):
    seed_tree(page.server)
    open_app(page, area="requirements")
    page.get_by_role("button", name="Validate").click()
    panel(page, "Validation")
    close_panel(page)
    page.get_by_role("button", name="Export").click()
    p = panel(page, "Export")
    expect(p.get_by_text("Audit Package").first).to_be_visible()
    close_panel(page)
    open_menu_item(page, "◔ Overview & release gate")
    expect(page.get_by_text("Quality gaps", exact=True)).to_be_visible()


def test_filter_tree_narrows_the_visible_items(page):
    ids = seed_tree(page.server)
    open_app(page)
    page.get_by_label("Filter the tree").fill("Epic one")
    expect(page.locator(".tree-node", has_text=ids["epic"]["id"])).to_be_visible()
    page.get_by_label("Filter the tree").fill("zzz-no-such-item")
    expect(page.locator(".tree-node")).to_have_count(0)


def test_command_palette_finds_an_item_and_a_page(page):
    ids = seed_tree(page.server)
    open_app(page)
    page.keyboard.press("Control+k")
    box = page.get_by_placeholder("Search", exact=False).last
    box.fill("Epic one")
    page.get_by_text(ids["epic"]["id"]).last.click()
    expect(page.get_by_role("button", name="Save & Commit")).to_be_visible()
    page.keyboard.press("Control+k")
    page.get_by_placeholder("Search", exact=False).last.fill("templ")
    page.get_by_text("Settings: templates").click()
    expect(page).to_have_url(f"{page.server.url}/#/settings/templates?product=p1")


def test_the_menu_reaches_every_area_and_back_returns(page):
    open_app(page, product=None, area="")
    expect(page.locator("select.header-select").first).to_have_value("e2e")
    nav = page.get_by_role("navigation", name="Main")
    for name, path in (("Work", "work"), ("Decisions", "decisions"), ("Principles", "principles"),
                       ("Insights", "insights"), ("Settings", "settings"), ("Requirements", "requirements")):
        nav.get_by_role("link", name=name).first.click()
        expect(page.locator("h1.page-title")).to_have_text(name)
        expect(page).to_have_url(f"{page.server.url}/#/{path}?product=e2e")
    page.go_back()
    expect(page.locator("h1.page-title")).to_have_text("Settings")
    page.reload()
    expect(page.locator("h1.page-title")).to_have_text("Settings")
    expect(page.get_by_role("button", name="⋯ More")).to_have_count(0)


def test_the_product_is_remembered_and_an_old_link_still_opens_the_item(page):
    ids = seed_tree(page.server)
    open_app(page)
    page.goto(page.server.url)
    expect(page.locator("select.header-select").first).to_have_value("p1")
    page.goto(f"{page.server.url}/?uid={ids['story']['uid']}&type=requirement")
    expect(page.locator(".editor-id")).to_contain_text(ids["story"]["id"])
    expect(page).to_have_url(f"{page.server.url}/#/requirements?item={ids['story']['uid']}&product=p1")
