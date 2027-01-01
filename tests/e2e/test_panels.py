"""The Insight panels reached from the header: overview, roadmap, decisions, modules, change sets, inbox, query,
baselines. Each is driven the way a person would and checked against what the server stored."""

import pytest
from playwright.sync_api import expect

from .helpers import (
    answer_confirm, answer_prompt, close_panel, field, go, open_app, open_menu_item, panel, seed_tree, wait_until,
)

JUNIT = """<testsuite name="s" tests="2"><testcase classname="tests.TestLogin" name="US-001 login"/>
<testcase classname="tests.TestLogin" name="US-001 logout"><failure message="boom"/></testcase></testsuite>"""


def commit_all(server, message="seed"):
    server.git("add", "-A")
    server.git("commit", "-q", "-m", message)


def tab(p, name):
    p.get_by_role("tab", name=name).click()


# --- overview, release gate, coverage, health, test results, trend ---------------------

def test_overview_counts_and_percentages(page):
    ids = seed_tree(page.server)
    # the Overview counts requirements, not the work items of seed_tree (#380)
    reqs = [page.server.req(title=f"Requirement {n}", req_type="functional", content={"description": "The system shall."})
            for n in (1, 2)]
    page.server.put("/products/p1", {"root_requirements": [{"uid": u} for u in (ids["theme"]["uid"], *(r["uid"] for r in reqs))]},
                    expect=None)
    open_app(page)
    open_menu_item(page, "◔ Overview & release gate")
    p = panel(page, "Overview")
    expect(p.locator(".ins-stat", has_text="Requirements")).to_contain_text("2")
    expect(p.get_by_text("By status")).to_be_visible()
    expect(page.get_by_text("No baselines yet")).to_be_visible()
    close_panel(page)


def test_release_gate_lists_findings_and_opens_the_item(page):
    ids = seed_tree(page.server)
    story = page.server.get(f"/requirements/{ids['story']['uid']}")
    page.server.put(f"/requirements/{ids['story']['uid']}", {**story, "safety_related": True})
    commit_all(page.server)  # uncommitted files are findings too: leave the substantive one
    open_app(page)
    go(page, "insights", "gate")  # each Insights view is its own tab of the page (#394)
    p = panel(page, "Release gate")
    expect(p.get_by_role("status").first).to_contain_text("1 finding(s) block the release")
    finding = p.locator(".ins-row", has_text="Safety not verified")
    expect(finding).to_contain_text("US-001")
    finding.click()  # opens the item and closes the panel
    expect(page.locator(".side-panel")).to_have_count(0)
    expect(field(page, "Title")).to_have_value("User story one")


def test_release_gate_is_ready_when_nothing_blocks(page):
    seed_tree(page.server)
    commit_all(page.server)
    open_app(page)
    go(page, "insights", "gate")  # each Insights view is its own tab of the page (#394)
    p = panel(page, "Release gate")
    expect(p.get_by_role("status").first).to_contain_text("Ready: no policy findings")


def test_coverage_tab_pairs_two_types(page):
    ids = seed_tree(page.server)
    open_app(page)
    go(page, "insights", "traceability")
    page.get_by_role("tab", name="Coverage by type").click()
    p = panel(page, "Coverage by type")
    p.get_by_label("Source type").select_option("epic")
    p.get_by_label("Target type").select_option("story")
    expect(p.get_by_text("1 of 1 Epic items have a Story")).to_be_visible()
    expect(p.locator(".ins-pill.green", has_text="US-001")).to_be_visible()


def test_health_tab_runs_the_doctor(page):
    seed_tree(page.server)
    open_app(page)
    go(page, "insights", "health")  # each Insights view is its own tab of the page (#394)
    p = panel(page, "Health")
    assert page.server.get("/doctor")["ok"] is True
    expect(p.locator(".ins-pill").first).to_be_visible()


def test_uploading_junit_results_sets_verification(page, tmp_path):
    ids = seed_tree(page.server)
    open_app(page)
    go(page, "insights", "tests")  # each Insights view is its own tab of the page (#394)
    p = panel(page, "Test results")
    f = tmp_path / "junit.xml"
    f.write_text(JUNIT)
    p.get_by_label("JUnit XML file").set_input_files(str(f))
    expect(p.get_by_role("status")).to_contain_text("2 test(s)")
    expect(p.get_by_role("status").locator(".ins-pill", has_text="failed")).to_be_visible()


@pytest.mark.expect_http(422)
def test_junit_with_an_entity_declaration_is_refused(page, tmp_path):
    seed_tree(page.server)
    open_app(page)
    go(page, "insights", "tests")  # each Insights view is its own tab of the page (#394)
    p = panel(page, "Test results")
    f = tmp_path / "evil.xml"
    f.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><testsuite><testcase name="US-001"/></testsuite>')
    p.get_by_label("JUnit XML file").set_input_files(str(f))
    expect(p.get_by_role("alert")).to_be_visible()


def test_trend_tab_after_two_baselines(page):
    ids = seed_tree(page.server)
    commit_all(page.server)
    page.server.post("/baselines", {"name": "v1"})
    story = page.server.get(f"/requirements/{ids['story']['uid']}")
    page.server.put(f"/requirements/{ids['story']['uid']}", {**story, "title": "User story one, changed"})
    commit_all(page.server, "change")
    page.server.post("/baselines", {"name": "v2"})
    open_app(page)
    go(page, "insights", "overview")      # the trend is part of Overview (#445)
    p = panel(page, "Trend")
    expect(p.locator("tbody tr")).to_have_count(2)
    expect(p.locator("tbody tr").last).to_contain_text("~1")  # one changed item


# --- roadmap ------------------------------------------------------------------------------

def test_roadmap_nests_theme_initiative_epic_and_opens_items(page):
    seed_tree(page.server)
    open_app(page)
    open_menu_item(page, "⇢ Roadmap")
    p = panel(page, "Roadmap")
    rows = p.locator(".ins-row")
    expect(rows).to_have_count(3)  # stories are delivery work, not roadmap items
    expect(rows.nth(0)).to_contain_text("TH-001")
    expect(rows.nth(2)).to_contain_text("EP-001")
    rows.nth(2).click()
    expect(field(page, "Title")).to_have_value("Epic one")


# --- decisions -----------------------------------------------------------------------------

def open_new_decision(page, title):
    open_app(page, product=None)
    open_menu_item(page, "⚖ Decisions & ADRs")
    page.get_by_role("button", name="+ New decision").click()
    answer_prompt(page, title)
    expect(field(page, "Title")).to_have_value(title)


def save_decision(page):
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator(".nt-toast-ok").last).to_be_visible()


def test_create_edit_and_export_a_decision(page):
    open_new_decision(page, "Use PostgreSQL")
    page.get_by_label("Options", exact=True).fill("PostgreSQL | + mature; relational | - heavier\nSQLite | + simple | - one writer")
    page.get_by_label("Chosen option").fill("PostgreSQL")
    save_decision(page)
    stored = wait_until(lambda: [d for d in page.server.get("/decisions") if d["content"].get("options")], what="the options")
    assert [d["title"] for d in stored] == ["Use PostgreSQL"]
    assert [o["name"] for o in stored[0]["content"]["options"]] == ["PostgreSQL", "SQLite"]
    assert stored[0]["content"]["chosen_option"] == "PostgreSQL"
    with page.expect_download() as dl:
        page.get_by_role("link", name="Export ADRs").click()
    assert dl.value.suggested_filename


def test_atam_fields_round_trip(page):
    open_new_decision(page, "Message broker")
    page.get_by_label("ATAM analysis").check()
    page.get_by_label("Quality attributes", exact=True).fill("latency, availability")
    page.get_by_label("Sensitivity points", exact=True).fill("latency: broker hop count")
    page.get_by_label("Trade-off points", exact=True).fill("latency+availability: replication adds delay")
    save_decision(page)
    atam = wait_until(lambda: page.server.get("/decisions")[0]["content"].get("atam"), what="the analysis")
    assert atam["quality_attributes"] == ["latency", "availability"]
    assert atam["tradeoff_points"][0]["attributes"] == ["latency", "availability"]


def test_the_old_decisions_address_opens_the_one_list(page):
    page.server.post("/decisions", {"title": "Pick a queue", "content": {"description": "Undecided"}})
    open_app(page, product=None, area="decisions/records")
    expect(page.locator(".list-item", has_text="Pick a queue")).to_be_visible()


# --- modules -------------------------------------------------------------------------------

def test_module_lifecycle_create_bump_clone_import(page):
    seed_tree(page.server)
    open_app(page)
    open_menu_item(page, "▦ Modules")
    p = panel(page, "Modules")
    p.get_by_role("button", name="+ New module").click()
    form = page.get_by_role("dialog", name="New module")
    form.get_by_label("Title").fill("Safety lib")
    expect(form.get_by_label("Id")).to_have_value("safety-lib")
    form.get_by_role("button", name="Create").click()
    expect(p.get_by_role("heading", name="Safety lib")).to_be_visible()
    assert [m["id"] for m in page.server.get("/modules")] == ["safety-lib"]

    before = page.server.get("/modules/safety-lib")["manifest"]["version"]
    p.get_by_role("button", name="Bump minor").click()
    expect(page.locator(".nt-toast-ok").last).to_contain_text("Version bumped (minor)")
    after = page.server.get("/modules/safety-lib")["manifest"]["version"]
    assert after != before and after.split(".")[1] == str(int(before.split(".")[1]) + 1)
    expect(p.get_by_role("heading", name="Safety lib")).to_contain_text(f"v{after}")

    p.get_by_role("button", name="Clone").click()
    answer_prompt(page, "safety-lib-copy")
    expect(page.locator(".nt-toast-ok").last).to_contain_text("cloned")
    assert sorted(m["id"] for m in page.server.get("/modules")) == ["safety-lib", "safety-lib-copy"]

    # a product must include a module before it can import it (the requirement tree does that)
    go(page, "requirements", "tree")
    page.get_by_role("button", name="⊕ Module").click()
    page.locator(".module-include-item", has_text="safety-lib").first.get_by_role("button", name="⊕ Include").click()
    expect(page.locator(".nt-toast-ok").last).to_contain_text("included")

    open_menu_item(page, "▦ Modules")
    p = panel(page, "Modules")
    p.locator(".ins-clickable", has_text="Safety lib").first.click()
    p.get_by_role("button", name="Import into p1").click()
    expect(page.locator(".nt-toast-ok").last).to_contain_text("Imported")
    expect(p.get_by_text("locked 1.", exact=False).first).to_be_visible()
    p.get_by_role("button", name="Verify").click()
    expect(p.get_by_text("verified", exact=True)).to_be_visible()


def test_a_module_is_filled_on_its_own_page(page):
    """#443: write a requirement in the module, and move one in from the product."""
    page.server.post("/products", {"id": "p1", "title": "Product One"})
    page.server.post("/modules", {"id": "power", "title": "Power"})
    page.server.req(title="Runs a year", req_type="functional", content={"description": "The battery shall last a year."}, product="p1")
    open_app(page, area="requirements/modules")
    p = panel(page, "Modules")
    p.locator(".ins-clickable", has_text="Power").click()
    p.get_by_role("button", name="+ New requirement").click()
    form = page.get_by_role("dialog", name="New requirement in this module")
    form.get_by_label("Title").fill("Warns when low")
    form.get_by_label("Statement").fill("The sensor shall warn when the battery is low.")
    form.get_by_role("button", name="Create").click()
    expect(p.locator(".ins-row", has_text="Warns when low")).to_be_visible()
    p.get_by_role("button", name="Move requirements here").click()
    form = page.get_by_role("dialog", name="Move requirements to Power")
    form.get_by_label("Requirement").fill("Runs")
    form.get_by_role("option", name="Runs a year").click()
    form.get_by_role("button", name="Move 1").click()
    expect(form).to_have_count(0)
    expect(p.locator(".ins-row", has_text="Runs a year")).to_be_visible()
    assert page.server.get("/requirements") == []
    assert len(page.server.get("/modules/power")["requirements"]) == 2


# --- change sets ---------------------------------------------------------------------------

def test_change_set_start_review_and_merge(page):
    ids = seed_tree(page.server)
    commit_all(page.server)
    open_app(page)
    open_menu_item(page, "⎇ Change sets")
    p = panel(page, "Change sets")
    p.get_by_role("button", name="+ Start change set").click()
    answer_prompt(page, "spring cleanup")          # a space is fine (#425)
    row = p.locator(".ins-row", has_text="spring-cleanup")
    expect(row).to_contain_text("current")
    assert page.server.git("branch", "--show-current").startswith("changeset/")

    story = page.server.get(f"/requirements/{ids['story']['uid']}")
    page.server.put(f"/requirements/{ids['story']['uid']}", {**story, "title": "Story, edited in a change set"})
    commit_all(page.server, "edit on the branch")

    go(page, "work", "tree")
    page.get_by_role("link", name="Change set: spring-cleanup").click()      # the header says where you are
    row.get_by_role("button", name="Review").click()
    diff = p.get_by_role("region", name="Change set diff")
    expect(diff).to_contain_text("1 modified")
    expect(diff).to_contain_text("title")

    row.get_by_role("button", name="Merge").click()
    answer_prompt(page, "alice")
    expect(page.locator(".nt-toast-ok").last).to_contain_text("Merged")
    assert page.server.git("branch", "--show-current") == "main"
    assert page.server.get(f"/requirements/{ids['story']['uid']}")["title"] == "Story, edited in a change set"

    expect(row).to_contain_text("merged")
    expect(row.get_by_role("button", name="Merge")).to_have_count(0)
    row.get_by_role("button", name="Delete").click()
    answer_confirm(page, "Delete spring-cleanup?", "Delete")
    expect(row).to_have_count(0)
    assert "changeset/" not in page.server.git("branch")


# --- inbox ---------------------------------------------------------------------------------

def test_inbox_preferences_persist(page):
    open_app(page, product=None)
    open_menu_item(page, "✉ Inbox")
    p = panel(page, "Inbox")
    box = p.get_by_label("status changed")
    expect(box).to_be_checked()
    box.click()  # the box follows the saved preference, so it flips once the server has answered
    expect(box).not_to_be_checked()
    assert "status_changed" not in page.server.get("/notifications/preferences/user")["events"]
    p.get_by_label("Mute all").click()
    expect(p.get_by_label("Mute all")).to_be_checked()
    assert page.server.get("/notifications/preferences/user")["muted"] is True


def test_a_mention_reaches_the_inbox(page):
    ids = seed_tree(page.server)
    page.server.post(f"/requirements/{ids['epic']['uid']}/comments", {"author": "bob", "text": "Over to you @user please"})
    open_app(page)
    open_menu_item(page, "✉ Inbox")
    p = panel(page, "Inbox")
    note = p.locator(".ins-row", has_text="bob")
    expect(note.first).to_be_visible()
    note.first.click()
    expect(field(page, "Title")).to_have_value("Epic one")


# --- query and saved views -----------------------------------------------------------------

def test_query_runs_saves_and_reapplies_a_view(page):
    seed_tree(page.server)
    open_app(page)
    open_menu_item(page, "⌕ Query & saved views")
    p = panel(page, "Query and saved views")
    p.get_by_label("Include work items").check()
    p.get_by_label("Query").fill("type:story")
    p.get_by_role("button", name="Run").click()
    expect(p.get_by_text("1 match(es)")).to_be_visible()
    p.get_by_role("button", name="Save view").click()
    answer_prompt(page, "My stories")
    expect(p.get_by_role("button", name="My stories", exact=True)).to_be_visible()

    page.reload()
    page.locator("select.header-select").first.select_option("p1")
    open_menu_item(page, "⌕ Query & saved views")
    p = panel(page, "Query and saved views")
    p.get_by_role("button", name="My stories", exact=True).click()
    expect(p.get_by_text("1 match(es)")).to_be_visible()              # a saved view includes work items
    p.get_by_label("Include work items").uncheck()
    expect(p.get_by_text("No requirement matches")).to_be_visible()   # the page is about requirements (#427)
    p.get_by_label("Delete My stories").click()
    expect(p.get_by_role("button", name="My stories", exact=True)).to_have_count(0)


@pytest.mark.expect_http(422)
def test_a_bad_query_shows_the_error(page):
    open_app(page, product=None)
    open_menu_item(page, "⌕ Query & saved views")
    p = panel(page, "Query and saved views")
    p.get_by_label("Query").fill("status:")
    p.get_by_role("button", name="Run").click()
    expect(p.get_by_role("alert")).to_be_visible()


def test_clicking_a_query_result_opens_the_item(page):
    seed_tree(page.server)
    open_app(page)
    open_menu_item(page, "⌕ Query & saved views")
    p = panel(page, "Query and saved views")
    p.get_by_label("Include work items").check()
    p.get_by_label("Query").fill("Epic")
    p.get_by_role("button", name="Run").click()
    p.locator(".ins-clickable", has_text="EP-001").click()
    expect(field(page, "Title")).to_have_value("Epic one")


# --- baselines -----------------------------------------------------------------------------

def test_baseline_create_and_field_level_diff(page):
    ids = seed_tree(page.server)
    commit_all(page.server)
    open_app(page)
    open_menu_item(page, "◎ Baselines")
    p = panel(page, "Baselines")
    p.get_by_role("button", name="+ Create baseline").click()
    page.get_by_placeholder("Name (e.g. v1.0-rc1)").fill("rel-1")
    page.get_by_role("button", name="Create", exact=True).click()
    expect(p.get_by_text("rel-1").first).to_be_visible()
    assert "baseline/rel-1" in page.server.git("tag", "--list")

    story = page.server.get(f"/requirements/{ids['story']['uid']}")
    page.server.put(f"/requirements/{ids['story']['uid']}", {**story, "title": "Story, changed after the baseline"})
    commit_all(page.server, "after")
    p.get_by_role("button", name="Diff vs now").click()
    fields = p.get_by_role("region", name="Field-level changes")
    expect(fields).to_contain_text("title")
    expect(fields).to_contain_text("Story, changed after the baseline")
