"""The server side of the bugs found in the December UX review (#421 to #448)."""
import subprocess

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from groma.api import create_app
from groma.cli import cli
from groma.fileio import load_yaml, save_yaml
from tests.conftest import make_req, make_tbd

TEXT = {"description": "The light shall be seen from 200 m.", "rationale": "Safety."}


@pytest.fixture
def c(repo_root):
    return TestClient(create_app(repo_root))


def reviewed(c, **kw):
    """A functional requirement one move away from Approved."""
    r = make_req(c, **{"title": "Seen from afar", "content": dict(TEXT), "owner": "dana",
                       "acceptance_criteria": [{"text": "Seen at 200 m"}], **kw})
    for state in ("in_review", "reviewed"):
        assert c.post(f"/requirements/{r['uid']}/transition", json={"to_state": state}).status_code == 200
    return r["uid"]


def move(c, uid, state):
    return c.post(f"/requirements/{uid}/transition", json={"to_state": state})


def gate(c, **params):
    return c.get("/gate", params=params).json()


def codes(result):
    return {f["code"] for f in result["findings"]}


# --- #423 one approval state --------------------------------------------------------

@pytest.mark.parametrize("how", ["transition", "save", "bulk"])
def test_moving_to_approved_records_the_approval(c, how):
    uid = reviewed(c)
    if how == "transition":
        assert move(c, uid, "approved").status_code == 200
    elif how == "save":     # the editor sends the whole item back, with its draft approval
        item = c.get(f"/requirements/{uid}").json()
        assert c.put(f"/requirements/{uid}", json={"status": "approved", "approval": item["approval"]}).status_code == 200
    else:
        assert c.post("/requirements/bulk", json={"uids": [uid], "fields": {"status": "approved"}}).json()["updated"] == [uid]
    item = c.get(f"/requirements/{uid}").json()
    assert item["status"] == "approved" and item["approval"]["status"] == "approved"
    assert item["approval"]["approved_by"] and item["approval"]["signature"]
    assert "approval_signature_invalid" not in {e["code"] for e in c.get("/validate").json()["errors"]}


def test_sending_an_approved_item_back_takes_its_approval_away(c):
    uid = reviewed(c)
    move(c, uid, "approved")
    item = c.get(f"/requirements/{uid}").json()
    assert c.put(f"/requirements/{uid}", json={"status": "in_review", "approval": item["approval"]}).status_code == 200
    item = c.get(f"/requirements/{uid}").json()
    assert item["status"] == "in_review" and item["approval"]["status"] == "draft"
    assert not item["approval"].get("signature")


def test_a_deprecated_item_keeps_the_approval_it_had(c):
    uid = reviewed(c)
    move(c, uid, "approved"), move(c, uid, "deprecated")
    assert c.get(f"/requirements/{uid}").json()["approval"]["status"] == "approved"


def test_the_tree_says_when_an_approval_is_out_of_date(c):
    c.post("/products", json={"id": "p", "title": "P"})
    uid = reviewed(c)
    move(c, uid, "approved")
    assert c.get("/products/p/tree").json()[0]["approval_stale"] is False
    c.put(f"/requirements/{uid}", json={"content": {"description": "The light shall be seen from 50 m."}})
    assert c.get("/products/p/tree").json()[0]["approval_stale"] is True


def test_a_pending_decision_blocks_the_move_as_it_blocks_the_button(repo_root):
    save_yaml(repo_root / ".groma" / "config.yaml", {"validation": {"block_approval_on_pending_decisions": True}})
    c = TestClient(create_app(repo_root))
    d = make_tbd(c)
    uid = reviewed(c, links=[{"type": "decision", "ref": d["uid"], "system": "tbd"}])
    assert move(c, uid, "approved").status_code == 409
    assert c.get(f"/requirements/{uid}").json()["status"] == "reviewed"


# --- #421 release gate --------------------------------------------------------------

def test_the_gate_stops_on_a_changed_approval_and_on_validation_errors(c, repo_root):
    top = make_req(c, title="Top", content=dict(TEXT))
    uid = reviewed(c, parentId=top["uid"])
    move(c, uid, "approved")
    assert gate(c)["ready"]
    c.put(f"/requirements/{uid}", json={"content": {"description": "The light shall be seen from 50 m."}})
    assert codes(gate(c)) == {"approval_stale"}
    story = make_req(c, title="No text", req_type="story")
    result = gate(c)
    assert codes(result) == {"approval_stale", "validation_error"}
    assert [f["title"] for f in result["findings"] if f["uid"] == story["uid"]] == ["No text"]
    res = CliRunner().invoke(cli, ["gate", "--repo", str(repo_root)])
    assert res.exit_code == 1 and "approval_stale" in res.output


def test_a_pass_says_what_was_checked_and_what_was_not(c, repo_root):
    make_req(c, title="Draft", content=dict(TEXT))
    result = gate(c)
    assert result["ready"]
    assert "0 of 1 requirements verified (not required)" in [x["detail"] for x in result["checks"]]
    res = CliRunner().invoke(cli, ["gate", "--repo", str(repo_root)])
    assert res.exit_code == 0 and "0 of 1 requirements approved (not required)" in res.output


def test_approval_and_verification_can_be_required(repo_root):
    save_yaml(repo_root / ".groma" / "config.yaml", {"gate": {"require_approved": True, "require_verified": True}})
    c = TestClient(create_app(repo_root))
    make_req(c, title="Draft", content=dict(TEXT))
    assert codes(gate(c)) == {"not_approved", "not_verified"}


def test_another_products_problems_do_not_fail_the_gate(c):
    for p in ("a", "b"):
        c.post("/products", json={"id": p, "title": p.upper()})
    make_req(c, title="Fine", content=dict(TEXT), product="a")
    make_req(c, title="No text", product="b")
    assert gate(c, product="a")["ready"] and codes(gate(c, product="b")) == {"validation_error"}


# --- #428 one progress figure ---------------------------------------------------------

def test_an_item_has_the_same_progress_on_backlog_tree_and_roadmap(c):
    c.post("/products", json={"id": "p", "title": "P"})
    theme = make_req(c, title="T", req_type="theme")["uid"]
    epic = make_req(c, title="E", req_type="epic", parentId=make_req(c, title="I", req_type="initiative", parentId=theme)["uid"])["uid"]
    feature = make_req(c, title="F", req_type="feature", parentId=epic)["uid"]
    for est, status in ((3, "done"), (5, "backlog"), (8, "cancelled"), (None, "done")):
        s = make_req(c, title="S", req_type="story", parentId=feature, estimate=est)
        c.app.state.store.requirements[s["uid"]]["status"] = status

    def find(nodes, uid):
        return next((n for n in nodes if n["uid"] == uid), None) or next(
            (hit for n in nodes if (hit := find(n.get("children", []), uid))), None)
    for uid in (theme, epic):
        seen = {find(src, uid)["progress_pct"] for src in (
            c.get("/work/backlog").json()["items"], c.get("/products/p/tree").json(), c.get("/roadmap").json())}
        assert seen == {37.5}
    assert find(c.get("/roadmap").json(), epic)["health_reason"] == "2 of 3 items done"


# --- #429, #430, #431 iterations -------------------------------------------------------

def test_a_blank_repository_has_no_iterations(c, repo_root):
    assert c.get("/iterations").json() == []
    c.post("/iterations", json={"id": "s1", "title": "S1"})
    assert [i["id"] for i in load_yaml(repo_root / ".groma" / "iterations.yaml")] == ["s1"]


def test_an_iteration_cannot_end_before_it_starts(c):
    bad = {"id": "s1", "title": "S1", "start_date": "2026-12-28", "end_date": "2026-12-20"}
    r = c.post("/iterations", json=bad)
    assert r.status_code == 400 and "before it starts" in r.json()["detail"]
    assert c.post("/iterations", json={**bad, "end_date": "2026-12-28"}).status_code == 201
    assert c.post("/iterations", json={"id": "s1", "end_date": "2026-12-01"}).status_code == 400     # against the saved start


def test_iteration_progress_counts_finished_work(c):
    c.post("/iterations", json={"id": "s1", "title": "S1", "capacity_story_points": 20})
    ids = [make_req(c, title="S", req_type="story", iteration="s1", estimate=e)["uid"] for e in (3, 5, 8)]
    reqs = c.app.state.store.requirements
    for uid, status in zip(ids, ("done", "done", "cancelled")):
        reqs[uid]["status"] = status
    m = c.get("/iterations/s1/metrics").json()
    assert (m["completion_percentage"], m["done"], m["cancelled"], m["done_points"], m["total_points"]) == (100, 2, 1, 8, 8)
    reqs[ids[0]]["status"], reqs[ids[1]]["status"] = "in_progress", "ready"
    m = c.get("/iterations/s1/metrics").json()
    assert (m["completion_percentage"], m["in_progress"], m["not_started"]) == (0, 1, 1)


# --- #435 board -------------------------------------------------------------------------

def test_an_empty_board_has_work_columns(c):
    assert c.get("/kanban").json()["states"] == ["backlog", "ready", "in_progress", "in_review", "done", "cancelled"]


# --- #444 query -------------------------------------------------------------------------

def test_a_mistyped_field_is_an_error_that_names_it(c, repo_root):
    make_req(c, title="One")
    for q in ("stats:draft", "no:stats", "-has:stats"):
        r = c.get("/query", params={"q": q})
        assert r.status_code == 422, q
        assert r.json()["detail"]["message"] == "Unknown field 'stats'. Did you mean 'status'?"
    res = CliRunner().invoke(cli, ["query", "stats:draft", "--repo", str(repo_root)])
    assert res.exit_code != 0 and "Did you mean 'status'" in res.output


def test_every_stored_field_custom_field_and_plain_text_still_work(c):
    c.put("/custom-fields", json=[{"key": "Supplier", "type": "string"}])
    parent = make_req(c, title="Meets at 10:30")
    make_req(c, title="Two", parentId=parent["uid"], custom_fields={"Supplier": "ACME"})
    count = lambda q: c.get("/query", params={"q": q}).json()["count"]  # noqa: E731
    assert count("supplier:acme") == 1 and count("no:supplier") == 1
    assert count(f"parentId:{parent['uid']}") == 1 and count("10:30") == 1
    assert count("status:draft") == 2 and count("verification:not_started") == 2
    fields = c.get("/query/fields").json()
    assert fields["status"] == ["draft"] and fields["Supplier"] == ["ACME"]


# --- #447 wording -----------------------------------------------------------------------

def test_a_refused_move_says_what_is_allowed(c):
    story = make_req(c, title="S", req_type="story")
    r = move(c, story["uid"], "done")
    assert r.status_code == 409
    assert "A story in Backlog can move to Ready, In Progress or Cancelled, not to Done." in r.text
    req = make_req(c, title="R")
    assert "A functional requirement in Draft can move to In Review, not to Approved." in move(c, req["uid"], "approved").text


def test_findings_name_their_item(c):
    r = make_req(c, title="No text")
    for report in (c.get("/validate").json(), c.get(f"/validate/{r['uid']}").json()):
        assert {(e["id"], e["title"]) for e in report["errors"]} == {(r["id"], "No text")}


# --- #448 needs and work items ------------------------------------------------------------

def test_a_new_need_opens_without_a_test_warning(c):
    need = make_req(c, title="New need", req_type="stakeholder_need")
    assert need["verification_method"] == "demonstration"
    blank = make_req(c, title="New requirement")
    assert "missing_test_ref" not in {w["code"] for w in c.get("/validate").json()["warnings"]}
    c.put(f"/requirements/{blank['uid']}", json={"content": dict(TEXT)})
    assert "missing_test_ref" in {w["code"] for w in c.get("/validate").json()["warnings"]}


# --- #427 the chosen product ----------------------------------------------------------------

def test_lists_keep_to_the_chosen_product(c):
    for p in ("a", "b"):
        c.post("/products", json={"id": p, "title": p.upper()})
    d, loose = make_tbd(c, title="Which battery?"), make_tbd(c, title="Not linked yet")
    need = make_req(c, title="Need A", req_type="stakeholder_need", product="a")
    mine = make_req(c, title="Mine", product="a", links=[{"type": "decision", "ref": d["uid"], "system": "tbd"}],
                    relationships=[{"type": "satisfies", "target": {"uid": need["uid"]}}])
    theirs = make_req(c, title="Theirs", product="b")
    make_req(c, title="Their theme", req_type="theme", product="b")

    def uids(path, **params):
        return {i["uid"] for i in c.get(path, params=params).json()}
    assert uids("/decisions", product="a") == {d["uid"], loose["uid"]}
    assert uids("/decisions", product="b") == {loose["uid"]} and len(uids("/decisions")) == 2
    found = c.get("/query", params={"q": "status:draft", "product": "b", "family": "requirement"}).json()["results"]
    assert [r["uid"] for r in found] == [theirs["uid"]]
    assert c.get("/roadmap/board", params={"product": "a"}).json()["lanes"] == []
    assert len(c.get("/roadmap/board", params={"product": "b"}).json()["lanes"]) == 1
    assert c.get("/traceability/matrix", params={"product": "a"}).json()["total_sources"] == 1
    assert c.get("/traceability/matrix", params={"product": "b"}).json()["total_sources"] == 0
    assert c.get("/views/principles", params={"product": "a"}).json()["requirements"] == 2
    assert mine["uid"]


def test_gaps_flow_and_decision_ageing_keep_to_the_chosen_product(c):
    for pid in ("p1", "p2"):
        c.post("/products", json={"id": pid, "title": pid})
    mine, other = (make_req(c, title=f"Item of {pid}", product=pid) for pid in ("p1", "p2"))
    for pid, r in (("p1", mine), ("p2", other)):
        c.put(f"/products/{pid}", json={"root_requirements": [{"uid": r["uid"]}]})
    for path in ("/traceability/gaps", "/views/flow"):
        everything, one = c.get(path).text, c.get(path, params={"product": "p1"}).text
        assert everything != one, path
    gaps = c.get("/traceability/gaps", params={"product": "p1"}).text
    assert mine["id"] in gaps and other["id"] not in gaps
    assert c.get("/views/decisions", params={"product": "p1"}).status_code == 200
