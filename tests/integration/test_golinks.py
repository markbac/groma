"""Short links by human ID: /go/{ref} sends the browser to the UI, /lookup/{ref} finds the item."""
import pytest
from fastapi.testclient import TestClient

from reqtool.api import create_app
from tests.conftest import make_principle, make_req, make_tbd


def test_go_redirects_to_the_ui_without_looking_anything_up(client):
    r = client.get("/go/CL-FR-1", follow_redirects=False)
    assert r.status_code == 302
    # Relative, so it works under a sub-path behind a reverse proxy; the same for an ID that does not exist.
    assert r.headers["location"] == "../#/go/CL-FR-1"


def test_go_encodes_the_ref(client):
    r = client.get("/go/a b#c", follow_redirects=False)
    assert r.headers["location"] == "../#/go/a%20b"   # '#' ends the path; the rest never reaches the server


def test_lookup_finds_a_requirement_by_id_in_any_case_and_by_uid(client):
    req = make_req(client, title="Telemetry ingestion", id="FR-101")
    for ref in ("FR-101", "fr-101", req["uid"], req["uid"].upper()):
        r = client.get(f"/lookup/{ref}")
        assert r.status_code == 200, ref
        body = r.json()
        assert body["uid"] == req["uid"] and body["kind"] == "requirement"
        assert body["area"] == "requirements" and body["type"] == "requirement"
        assert body["title"] == "Telemetry ingestion"


def test_lookup_sends_work_items_to_the_work_area(client):
    task = make_req(client, title="Wire up the broker", id="TASK-9", req_type="task")
    assert client.get("/lookup/TASK-9").json() == {
        "kind": "requirement", "uid": task["uid"], "id": "TASK-9", "title": "Wire up the broker",
        "area": "work", "type": "requirement"}


def test_lookup_finds_principles_and_decisions(client):
    principle = make_principle(client)
    decision = make_tbd(client)
    p = client.get(f"/lookup/{principle['id']}").json()
    assert (p["kind"], p["uid"], p["area"], p["type"]) == ("principle", principle["uid"], "principles", "principle")
    d = client.get(f"/lookup/{decision['id']}").json()
    assert (d["kind"], d["uid"], d["area"], d["type"]) == ("decision", decision["uid"], "decisions", "decision")


def test_lookup_404s_for_unknown_and_deleted_items(client):
    assert client.get("/lookup/NOPE-1").status_code == 404
    req = make_req(client, id="FR-404")
    assert client.delete(f"/requirements/{req['uid']}").status_code in (200, 204)
    assert client.get("/lookup/FR-404").status_code == 404
    assert client.get("/lookup/" + "X" * 200).status_code == 404


@pytest.fixture
def secured(repo_root):
    from reqtool.auth import UserStore
    UserStore(repo_root).create_user("root", "correct-horse-battery", role="admin")
    return TestClient(create_app(repo_root, auth_mode="required"))


def test_go_needs_no_login_but_lookup_does(secured):
    r = secured.get("/go/FR-1", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "../#/go/FR-1"
    assert secured.get("/lookup/FR-1").status_code == 401
