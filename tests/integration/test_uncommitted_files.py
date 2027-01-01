"""#420: every file Groma writes is offered for commit, with a readable name."""
import subprocess

import pytest
from fastapi.testclient import TestClient

from groma.api import create_app
from groma.repo_init import finish_init, write_base_repo
from tests.conftest import make_req


def git(root, *a):
    return subprocess.run(["git", *a], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def blank(tmp_path, monkeypatch):
    """A repository as ``req init`` leaves it, committed."""
    for k, v in {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}.items():
        monkeypatch.setenv(k, v)
    write_base_repo(tmp_path, "blank", "Bike light")
    git(tmp_path, "config", "user.name", "t")
    git(tmp_path, "config", "user.email", "t@t")
    finish_init(tmp_path, "blank", "Bike light")
    return tmp_path


def _items(c):
    return c.get("/git/status").json()["items"]


def _commit_all(c):
    r = c.post("/git/commit", json={"uids": [i["uid"] for i in _items(c)], "message": "everything"})
    assert r.status_code == 200, r.text
    return r


def test_products_modules_and_iterations_are_listed_by_name_and_committed(blank):
    c = TestClient(create_app(blank))
    assert _items(c) == []
    assert c.post("/products", json={"id": "second", "title": "Second product"}).status_code == 201
    make_req(c, title="First", product="second")
    assert c.post("/modules", json={"id": "charging", "title": "Charging"}).status_code == 201
    assert c.post("/iterations", json={"id": "s1", "title": "S1"}).status_code == 201
    names = {i["title"] for i in _items(c) if i["kind"] == "file"}
    assert {"Product: Second product", "Module: Charging", "Iterations"} <= names

    refused = c.post("/changesets", json={"name": "x"})
    assert refused.status_code == 409 and "Product: Second product" in refused.json()["detail"]["message"]
    dirty = [f for f in c.get("/gate").json()["findings"] if f["code"] == "dirty_baseline"]
    assert dirty and not any(".yaml" in f["id"] + f["message"] for f in dirty)

    _commit_all(c)
    assert git(blank, "status", "--porcelain") == ""
    assert "dirty_baseline" not in {f["code"] for f in c.get("/gate").json()["findings"]}
    assert c.post("/changesets", json={"name": "x"}).status_code == 201


def test_a_removed_file_is_offered_too(blank):
    c = TestClient(create_app(blank))
    assert c.put("/filter-presets/mine", json={"id": "mine", "label": "Mine", "filters": {}}).status_code == 200
    _commit_all(c)
    assert c.delete("/filter-presets/mine").status_code == 200
    assert {i["state"] for i in _items(c)} <= {"deleted", "modified"} and _items(c)
    _commit_all(c)
    assert git(blank, "status", "--porcelain") == ""


def test_only_listed_files_can_be_committed(blank):
    c = TestClient(create_app(blank))
    (blank / "notes.txt").write_text("mine", encoding="utf-8")
    assert _items(c) == []
    assert c.post("/git/commit", json={"uids": ["file:notes.txt", "file:../x"], "message": "m"}).status_code == 409
