"""#392: user management, the content-hash check, commit links and the gap list are reachable through the API
the UI uses."""
from unittest import mock

import pytest
import yaml
from fastapi.testclient import TestClient

from reqtool.api import create_app
from reqtool.auth import UserStore
from tests.conftest import make_req

PW = "correct-horse-battery"


@pytest.fixture
def secured(repo_root):
    us = UserStore(repo_root)
    us.create_user("root", PW, role="admin")
    us.create_user("ed", PW, role="editor")
    return TestClient(create_app(repo_root, auth_mode="required"))


def _h(c, name, password=PW):
    t = c.post("/auth/login", json={"username": name, "password": password}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def test_an_admin_changes_a_role_and_resets_a_password(secured):
    h = _h(secured, "root")
    r = secured.patch("/auth/users/ed", json={"role": "viewer"}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "viewer"
    assert secured.patch("/auth/users/ed", json={"password": "short"}, headers=h).status_code == 422
    assert secured.patch("/auth/users/ed", json={"password": "a-new-long-password"}, headers=h).status_code == 200
    secured.cookies.clear()
    assert secured.post("/auth/login", json={"username": "ed", "password": "a-new-long-password"}).status_code == 200


def test_an_editor_cannot_change_roles_but_can_change_their_own_password(secured):
    h = _h(secured, "ed")
    assert secured.patch("/auth/users/root", json={"role": "viewer"}, headers=h).status_code == 403
    assert secured.patch("/auth/users/ed", json={"role": "admin"}, headers=h).status_code == 403
    assert secured.patch("/auth/users/ed", json={"password": "my-own-new-password"}, headers=h).status_code == 200


def test_the_last_admin_cannot_be_demoted(secured):
    h = _h(secured, "root")
    r = secured.patch("/auth/users/root", json={"role": "editor"}, headers=h)
    assert r.status_code == 409
    assert secured.patch("/auth/users/nobody", json={"role": "editor"}, headers=h).status_code == 404


def test_integrity_reports_an_item_edited_outside_reqtool(client, repo_root):
    a = make_req(client, title="A")
    assert client.get("/integrity").json()["ok"] is True
    path = repo_root / "requirements" / f"{a['uid']}.yaml"
    data = yaml.safe_load(path.read_text())
    data["title"] = "Edited by hand"
    path.write_text(yaml.safe_dump(data))
    client.post("/reload")
    report = TestClient(create_app(repo_root)).get("/integrity").json()
    assert report["ok"] is False
    assert [m["id"] for m in report["mismatches"]] == [a["id"]]


def test_git_log_entries_link_to_the_commit_page(repo_root):
    from reqtool import git_ops
    with mock.patch.object(git_ops, "run_git", side_effect=[
            (0, "abc123|Ann|a@x|2026-01-01 10:00:00 +0000|Add A", ""),
            (0, "git@github.com:acme/reqs.git", "")]):
        entries = git_ops.git_log(repo_root, repo_root / "requirements" / "x.yaml")
    assert entries[0]["url"] == "https://github.com/acme/reqs/commit/abc123"


def test_the_gap_list_leaves_out_work_items(client):
    need = make_req(client, title="A requirement", req_type="functional")
    make_req(client, title="A story", req_type="story")
    gaps = client.get("/traceability/gaps").json()
    listed = {g["id"] for key in ("missing_acceptance_criteria", "missing_verification", "missing_upstream_derivation")
              for g in gaps[key]}
    assert need["id"] in listed
    assert not any(i.startswith("US-") for i in listed)
