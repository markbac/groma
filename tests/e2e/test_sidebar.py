"""The sidebar: the tree's context menu, the child-type menu, the unsaved-changes prompt and the other lists."""

from playwright.sync_api import expect

from .helpers import (
    answer_confirm, answer_prompt, drag_and_drop, expand, field, new_item, open_app,
    seed_tree, select_item, tree_node, wait_until,
)


def right_click(page, text: str):
    tree_node(page, text).click(button="right")
    expect(page.locator(".ctx-menu")).to_be_visible()


def ctx(page, label: str):
    page.locator(".ctx-menu .ctx-item", has_text=label).click()


def requirement_ids(server) -> list[str]:
    return sorted(r["id"] for r in server.get("/requirements"))


def test_context_menu_offers_the_six_actions(page):
    seed_tree(page.server)
    open_app(page)
    right_click(page, "TH-001")
    items = page.locator(".ctx-menu .ctx-item")
    assert [i.strip() for i in items.all_inner_texts()] == [
        "+ Add child", "+ Add sibling", "⧉ Clone", "⇄ Move to...", "⟳ History", "✕ Delete"]
    page.locator("body").click(position={"x": 5, "y": 5})
    expect(page.locator(".ctx-menu")).to_have_count(0)


def test_the_add_child_button_opens_the_parent_and_shows_the_new_item(page):
    ids = seed_tree(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001")
    expect(tree_node(page, "EP-001")).to_have_attribute("aria-expanded", "false")
    page.get_by_role("button", name="Add child to EP-001").click()
    form = page.get_by_role("dialog", name="New item")
    allowed = page.server.get("/hierarchy/children/epic")["allowed_children"]
    expect(form.get_by_label("Type").locator("option")).to_have_count(len(allowed))
    assert sorted(o.get_attribute("value") for o in form.get_by_label("Type").locator("option").all()) == sorted(allowed)
    new_item(page, "A second story", "story")
    new = tree_node(page, "A second story")                       # the closed parent opened (#434)
    expect(new).to_be_in_viewport()
    expect(new).to_have_attribute("aria-selected", "true")
    made = [r for r in page.server.get("/requirements") if r["title"] == "A second story"][0]
    assert made["req_type"] == "story" and page.server.get(f"/requirements/{made['uid']}")["parentId"] == ids["epic"]["uid"]
    expect(page.get_by_role("button", name="Save & Commit")).to_be_visible()


def test_cancelling_the_new_item_form_leaves_nothing_behind(page):
    seed_tree(page.server)
    open_app(page)
    right_click(page, "TH-001")
    ctx(page, "Add child")
    page.get_by_role("dialog", name="New item").get_by_role("button", name="Cancel").click()
    expect(page.get_by_role("dialog", name="New item")).to_have_count(0)
    assert len(requirement_ids(page.server)) == 4


def test_add_sibling_shares_the_parent_and_type(page):
    ids = seed_tree(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    right_click(page, "US-001")
    ctx(page, "Add sibling")
    new_item(page, "Its sibling")
    wait_until(lambda: len(requirement_ids(page.server)) == 5, what="the sibling")
    new = [r for r in page.server.get("/requirements") if r["title"] == "Its sibling"][0]
    assert new["req_type"] == "story"
    assert page.server.get(f"/requirements/{new['uid']}")["parentId"] == ids["epic"]["uid"]


def test_clone_creates_a_copy_and_announces_it(page):
    seed_tree(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    right_click(page, "US-001")
    ctx(page, "Clone")
    expect(page.locator(".nt-toast", has_text="Cloned as")).to_be_visible()
    stories = [r for r in page.server.get("/requirements") if r["req_type"] == "story"]
    assert len(stories) == 2


def test_history_overlay_opens_and_closes(page):
    seed_tree(page.server)
    open_app(page)
    right_click(page, "TH-001")
    ctx(page, "History")
    overlay = page.get_by_role("dialog", name="History: TH-001")
    expect(overlay).to_contain_text("History: TH-001")
    overlay.get_by_role("button", name="Close").click()
    expect(overlay).to_have_count(0)


def test_delete_asks_first_and_cancel_keeps_the_item(page):
    ids = seed_tree(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    right_click(page, "US-001")
    ctx(page, "Delete")
    answer_confirm(page, "Delete US-001?", "Cancel")
    assert page.server.get(f"/requirements/{ids['story']['uid']}", expect=200)
    expect(tree_node(page, "US-001")).to_be_visible()


def test_delete_removes_the_item_from_the_tree_and_the_store(page):
    ids = seed_tree(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    right_click(page, "US-001")
    ctx(page, "Delete")
    answer_confirm(page, "Delete US-001?", "Delete")
    expect(page.locator(".tree-node", has_text="US-001")).to_have_count(0)
    assert ids["story"]["uid"] not in [r["uid"] for r in page.server.get("/requirements")]


def test_switching_items_with_unsaved_changes_asks_first(page):
    seed_tree(page.server)
    open_app(page)
    select_item(page, "TH-001")
    expand(page, "TH-001")
    field(page, "Title").fill("Edited but not saved")
    tree_node(page, "IN-001").click()
    assert "TH-001 has changes" in answer_confirm(page, "Save your changes?", "Stay")
    assert field(page, "Title").input_value() == "Edited but not saved"
    tree_node(page, "IN-001").click()
    answer_confirm(page, "Save your changes?", "Discard")
    expect(field(page, "Title")).to_have_value("Initiative one")


def test_new_button_creates_a_requirement_and_opens_it(page):
    open_app(page, area="requirements")
    page.get_by_role("button", name="+ New", exact=True).first.click()
    new_item(page, "Report an empty room", "functional")
    expect(field(page, "Title")).to_have_value("Report an empty room")
    assert [r["title"] for r in page.server.get("/requirements")] == ["Report an empty room"]


def test_expand_all_toggle_opens_every_level(page):
    seed_tree(page.server)
    open_app(page)
    page.get_by_title("Expand all").click()
    expect(page.locator(".tree-node", has_text="US-001")).to_be_visible()
    page.get_by_title("Collapse all").click()


def test_principles_list_creates_and_filters(page):
    open_app(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Principles").click()
    page.get_by_role("button", name="+ New", exact=True).click()
    answer_prompt(page, "Fail safe")
    wait_until(lambda: page.server.get("/principles"), what="the new principle")
    expect(field(page, "Title")).to_have_value("Fail safe")
    search = page.get_by_placeholder("Search principles...")
    search.fill("zzz-nothing")
    expect(page.locator(".list-item")).to_have_count(0)
    search.fill("")
    expect(page.locator(".list-item")).to_have_count(1)


def test_decisions_list_creates_a_needed_decision_filters_by_status_and_accepts(page):
    open_app(page)
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Decisions").click()
    page.get_by_role("button", name="+ New decision").click()
    answer_prompt(page, "Which radio")
    wait_until(lambda: page.server.get("/decisions?status=proposed"), what="the new decision")
    expect(page.locator(".list-item", has_text="Which radio")).to_be_visible()
    expect(page.get_by_test_id("decision-status")).to_have_text("Pending")       # the editor opens on it

    made = page.server.post("/decisions", {"title": "Use REST", "content": {"description": "REST."}})
    page.server.post(f"/decisions/{made['uid']}/accept", {"decision": "REST", "resolved_by": "a"}, expect=200)
    page.reload()
    page.get_by_role("navigation", name="Main").get_by_role("link", name="Decisions").click()
    expect(page.locator(".list-item")).to_have_count(1)                            # Pending is the first tab
    page.get_by_role("tab", name="Accepted").click()
    expect(page.locator(".list-item", has_text="Use REST")).to_have_count(1)

    page.get_by_role("tab", name="Pending").click()
    page.locator(".list-item").get_by_role("button", name="Accept").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Decision", exact=True).fill("Yes")
    dialog.get_by_role("button", name="Accept decision").click()
    wait_until(lambda: not page.server.get("/decisions?status=proposed"), what="the accepted decision")


def test_a_decision_named_in_requirement_text_shows_as_a_chip_and_asks_for_a_wording_check(page):
    d = page.server.post("/decisions", {"id": "DEC-050", "title": "Unit cost", "content": {"description": "Cost?"}})
    req = page.server.post("/requirements", {"title": "Unit cost target",
                                             "content": {"description": "Cost shall meet [DEC-050]."}})
    page.server.post(f"/decisions/{d['uid']}/accept", {"decision": "17 GBP at 10 000 units", "resolved_by": "a"},
                     expect=200)
    page.goto(f"{page.server.url}/?uid={req['uid']}")
    markers = page.get_by_test_id("decision-markers")
    expect(markers.locator(".decision-chip--accepted")).to_contain_text("DEC-050")
    expect(markers).to_contain_text("Decision accepted: check the wording")
    markers.get_by_role("button", name="Wording is fine").click()
    expect(markers.locator(".decision-note")).to_have_count(0)
    assert d["uid"] in page.server.get(f"/requirements/{req['uid']}")["decision_wording_checked"]


# --- Re-parenting from the tree (#320) --------------------------------------------------------------

def seed_two_epics(server) -> dict:
    """The seeded tree plus a second epic under the same initiative, so a story has somewhere to go."""
    ids = seed_tree(server)
    ids["epic2"] = server.req(title="Epic two", req_type="epic", parentId=ids["initiative"]["uid"],
                              content={"description": "A second epic."})
    return ids


def parent_of(server, item) -> str | None:
    return server.get(f"/requirements/{item['uid']}")["parentId"]


def picker_option(dialog, item_id: str):
    """The picker row for ``item_id`` (matched on its ID cell, since a reason may name another item)."""
    return dialog.get_by_role("option").filter(has=dialog.page.locator(".move-id", has_text=item_id))


def open_move_picker(page, node_id: str):
    right_click(page, node_id)
    ctx(page, "Move to")
    dialog = page.get_by_role("dialog", name=f"Move {node_id}")
    expect(dialog).to_be_visible()
    return dialog


def test_move_to_offers_only_the_parents_the_hierarchy_allows(page):
    seed_two_epics(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    dialog = open_move_picker(page, "US-001")
    expect(picker_option(dialog, "EP-002")).to_be_enabled()
    expect(picker_option(dialog, "EP-001")).to_be_disabled()        # its parent already
    expect(picker_option(dialog, "TH-001")).to_be_disabled()        # a story cannot sit under a theme
    expect(picker_option(dialog, "US-001")).to_be_disabled()        # itself
    assert "cannot go under" in picker_option(dialog, "TH-001").get_attribute("title")


def test_move_to_changes_the_parent_and_refreshes_the_tree(page):
    ids = seed_two_epics(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    dialog = open_move_picker(page, "US-001")
    picker_option(dialog, "EP-002").click()
    wait_until(lambda: parent_of(page.server, ids["story"]) == ids["epic2"]["uid"], what="the new parent")
    expect(page.locator(".nt-toast-ok").last).to_contain_text("Moved US-001 under EP-002")
    expect(page.get_by_role("dialog")).to_have_count(0)
    expand(page, "EP-002")
    expect(tree_node(page, "US-001")).to_be_visible()


def test_picker_can_filter_and_move_to_the_top_level(page):
    ids = seed_two_epics(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    dialog = open_move_picker(page, "US-001")
    dialog.get_by_label("Search parents").fill("two")
    expect(dialog.get_by_role("option")).to_have_count(1)
    dialog.get_by_label("Search parents").fill("")
    dialog.get_by_role("button", name="(top level)").click()
    wait_until(lambda: parent_of(page.server, ids["story"]) is None, what="the item at the top level")
    expect(tree_node(page, "US-001")).to_be_visible()


def test_picker_disables_the_item_and_everything_below_it(page):
    seed_two_epics(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001")
    dialog = open_move_picker(page, "EP-001")
    for item_id in ("EP-001", "US-001"):
        expect(picker_option(dialog, item_id)).to_be_disabled()
    assert "descendants" in picker_option(dialog, "US-001").get_attribute("title")
    expect(picker_option(dialog, "EP-002")).to_be_disabled()      # an epic cannot sit under an epic


def test_dragging_onto_an_allowed_parent_moves_the_item(page):
    ids = seed_two_epics(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    drag_and_drop(page, tree_node(page, "US-001"), tree_node(page, "EP-002"))
    wait_until(lambda: parent_of(page.server, ids["story"]) == ids["epic2"]["uid"], what="the dropped item's parent")
    expect(page.locator(".nt-toast-ok").last).to_contain_text("Moved US-001 under EP-002")


def test_dropping_where_the_hierarchy_forbids_is_refused_with_the_reason(page):
    ids = seed_two_epics(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001")
    drag_and_drop(page, tree_node(page, "EP-001"), tree_node(page, "TH-001"))
    expect(page.locator(".nt-toast-bad").last).to_contain_text("epic cannot go under a theme")
    assert parent_of(page.server, ids["epic"]) == ids["initiative"]["uid"]


def test_dropping_an_item_on_its_own_descendant_is_refused(page):
    ids = seed_two_epics(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    drag_and_drop(page, tree_node(page, "EP-001"), tree_node(page, "US-001"))
    expect(page.locator(".nt-toast-bad").last).to_contain_text("descendants")
    assert parent_of(page.server, ids["epic"]) == ids["initiative"]["uid"]
    assert parent_of(page.server, ids["story"]) == ids["epic"]["uid"]


def test_moving_the_open_item_updates_its_editor(page):
    ids = seed_two_epics(page.server)
    open_app(page)
    expand(page, "TH-001", "IN-001", "EP-001")
    select_item(page, "US-001")
    drag_and_drop(page, tree_node(page, "US-001"), tree_node(page, "EP-002"))
    wait_until(lambda: parent_of(page.server, ids["story"]) == ids["epic2"]["uid"], what="the move")
    expect(page.locator(".editor-breadcrumb")).to_contain_text("EP-002")


def test_an_old_deep_link_with_type_tbd_opens_the_decision_editor(page):
    q = page.server.post("/tbds", {"title": "Which queue?", "content": {"description": "Pick one."}})
    page.goto(f"{page.server.url}/?uid={q['uid']}&type=tbd")
    expect(page.get_by_test_id("decision-status")).to_have_text("Pending")
    expect(page.locator(".editor-id")).to_contain_text(q["id"])
