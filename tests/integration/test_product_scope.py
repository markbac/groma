"""#387: an item belongs to one product (or none), and the tree, board, issues, backlog, roadmap and Insights
show only that product's items. Also #389/#390 (per-type layout and verification) and #386 (In Review guard)."""
from tests.conftest import make_req


def _product(c, pid):
    r = c.post("/products", json={"id": pid, "title": pid.title()})
    assert r.status_code == 201, r.text


def _tree_ids(c, pid):
    def walk(nodes):
        for n in nodes:
            yield n["id"]
            yield from walk(n.get("children") or [])
    return set(walk(c.get(f"/products/{pid}/tree").json()))


def _two_products(c):
    _product(c, "gateway")
    _product(c, "app")
    gw = make_req(c, title="Gateway need", req_type="stakeholder_need", product="gateway")
    app = make_req(c, title="App need", req_type="stakeholder_need", product="app")
    gw_child = make_req(c, title="Gateway child", req_type="functional", parentId=gw["uid"])
    loose = make_req(c, title="Loose need", req_type="stakeholder_need")
    return gw, app, gw_child, loose


def test_each_product_tree_shows_only_its_items_and_an_unassigned_group(client):
    gw, app, gw_child, loose = _two_products(client)
    gw_ids = _tree_ids(client, "gateway")
    assert {gw["id"], gw_child["id"]} <= gw_ids
    assert app["id"] not in gw_ids
    app_ids = _tree_ids(client, "app")
    assert app["id"] in app_ids and gw["id"] not in app_ids and gw_child["id"] not in app_ids
    # the item no product claims is shown once, in its own group, not as part of either product
    tree = client.get("/products/gateway/tree").json()
    group = [n for n in tree if n.get("_is_unassigned_group")]
    assert len(group) == 1 and [ch["id"] for ch in group[0]["children"]] == [loose["id"]]
    assert group[0]["children"][0]["unassigned"] is True


def test_counts_and_queues_follow_the_product(client):
    gw, app, gw_child, loose = _two_products(client)
    issue = make_req(client, title="LED stays red", req_type="issue", product="gateway")
    gw_reqs = client.get("/overview?product=gateway").json()["counts"]["requirements"]
    app_reqs = client.get("/overview?product=app").json()["counts"]["requirements"]
    assert (gw_reqs, app_reqs) == (2, 1)
    assert client.get("/metrics?product=app").json()["totals"]["requirements"] == 1
    gw_issues = [i["id"] for i in client.get("/work/issues?product=gateway").json()["issues"]]
    app_issues = [i["id"] for i in client.get("/work/issues?product=app").json()["issues"]]
    assert gw_issues == [issue["id"]] and app_issues == []


def test_the_board_and_roadmap_follow_the_product(client):
    _product(client, "gateway")
    _product(client, "app")
    th_gw = make_req(client, title="Gateway theme", req_type="theme", product="gateway")
    th_app = make_req(client, title="App theme", req_type="theme", product="app")
    story = make_req(client, title="Gateway story", req_type="story", product="gateway")
    road = [n["id"] for n in client.get("/roadmap?product=app").json()]
    assert road == [th_app["id"]]
    assert th_gw["id"] not in road

    def cards(pid):
        board = client.get(f"/kanban?product={pid}").json()
        return {c["id"] for cards in board["columns"].values() for c in cards}
    assert story["id"] in cards("gateway")
    assert story["id"] not in cards("app")


def test_an_unassigned_item_can_be_added_to_a_product_and_leaves_the_other(client):
    gw, app, gw_child, loose = _two_products(client)
    r = client.post("/products/app/items", json={"uid": loose["uid"]})
    assert r.status_code == 200, r.text
    assert loose["id"] in _tree_ids(client, "app")
    # moving a child moves the branch it sits in: its top-level item changes product
    client.post("/products/app/items", json={"uid": gw_child["uid"]})
    assert gw["id"] in _tree_ids(client, "app")
    assert gw["id"] not in _tree_ids(client, "gateway")
    assert client.post("/products/nope/items", json={"uid": loose["uid"]}).status_code == 404


def test_one_product_still_sees_everything(client):
    _product(client, "only")
    a = make_req(client, title="A")
    assert a["id"] in _tree_ids(client, "only")
    assert not [n for n in client.get("/products/only/tree").json() if n.get("_is_unassigned_group")]


def test_creating_with_an_unknown_product_is_refused(client):
    r = client.post("/requirements", json={"title": "X", "product": "nope"})
    assert r.status_code == 422


# --- #389 / #390 -----------------------------------------------------------------------

def test_work_items_are_not_verified_and_say_so(client):
    theme = make_req(client, title="A theme", req_type="theme")
    assert theme["verification_method"] is None
    func = make_req(client, title="A requirement", req_type="functional")
    assert func["verification_method"] == "test"
    pres = client.get("/hierarchy").json()["presentation"]
    assert "verification" not in pres["theme"]["sections"]
    assert "verification" in pres["functional"]["sections"]
    assert pres["story"]["description_label"] == "Story"
    issues = client.get(f"/requirements/{theme['uid']}/validate").json()
    codes = {i.get("code") for i in (issues.get("issues") if isinstance(issues, dict) else issues) or []}
    assert "missing_test_ref" not in codes


# --- #386 ----------------------------------------------------------------------------------

def test_moving_to_in_review_needs_a_description_and_an_owner(client):
    r = make_req(client, title="Bare", req_type="functional", content={"description": ""})
    refused = client.put(f"/requirements/{r['uid']}", json={"status": "in_review"})
    assert refused.status_code in (409, 422), refused.text
    assert "shall statement" in refused.text and "owner" in refused.text
    ok = client.put(f"/requirements/{r['uid']}", json={
        "status": "in_review", "owner": "alice",
        "content": {"description": "The system shall log in.", "rationale": "", "extended_description": ""}})
    assert ok.status_code == 200, ok.text
