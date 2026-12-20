"""#383, #384, #385: a save keeps the version, a commit sets it, the git state of every item is reported,
and saved items can be committed together."""
import subprocess

import yaml
from fastapi.testclient import TestClient

from reqtool.api import create_app
from tests.conftest import make_req


def _git(root, *a):
    return subprocess.run(["git", *a], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


def _repo(repo_root, commit=True):
    _git(repo_root, "init", "-q")
    _git(repo_root, "config", "user.email", "t@t")
    _git(repo_root, "config", "user.name", "t")
    c = TestClient(create_app(repo_root))
    a = make_req(c, title="A")["uid"]
    if commit:
        _git(repo_root, "add", "-A")
        _git(repo_root, "commit", "-q", "-m", "base")
    return c, a


def _items(c):
    return {i["uid"]: i for i in c.get("/git/status").json()["items"]}


def test_a_plain_save_keeps_the_version(repo_root):
    c, a = _repo(repo_root)
    r = c.put(f"/requirements/{a}", json={"title": "A2", "owner": "alice", "content": {"description": "The system shall A."}, "status": "in_review"})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == "1.0.0"
    c.put(f"/requirements/{a}", json={"title": "A3"})
    on_disk = yaml.safe_load((repo_root / "requirements" / f"{a}.yaml").read_text())
    assert on_disk["version"] == "1.0.0"


def test_commit_moves_the_version_once_for_several_saves(repo_root):
    c, a = _repo(repo_root)
    for title in ("A2", "A3", "A4"):
        c.put(f"/requirements/{a}", json={"title": title})
    r = c.post(f"/requirements/{a}/commit", json={"message": "retitle", "increment": "minor"})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == "1.1.0"
    hist = c.get(f"/requirements/{a}").json()["history"]
    assert hist[-1]["summary"] == "retitle" and hist[-1]["version"] == "1.1.0"
    assert _git(repo_root, "status", "--porcelain") == ""


def test_commit_with_no_content_change_keeps_the_version(repo_root):
    c, a = _repo(repo_root)
    r = c.post(f"/requirements/{a}/commit", json={"message": "marker"})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == "1.0.0"


def test_a_new_item_keeps_its_first_version_when_committed(repo_root):
    c, a = _repo(repo_root, commit=False)
    c.put(f"/requirements/{a}", json={"title": "A2"})
    r = c.post(f"/requirements/{a}/commit", json={"message": "first"})
    assert r.status_code == 200, r.text
    assert r.json()["version"] == "1.0.0"


def test_without_git_every_save_is_a_version(repo_root):
    c = TestClient(create_app(repo_root))
    a = make_req(c, title="A")["uid"]
    assert c.put(f"/requirements/{a}", json={"title": "A2"}).json()["version"] == "1.0.1"
    assert c.get("/git/status").json()["items"] == []


def test_status_reports_new_items_until_committed(repo_root):
    c, a = _repo(repo_root, commit=False)
    assert _items(c)[a]["state"] == "new"
    _git(repo_root, "add", "-A")
    _git(repo_root, "commit", "-q", "-m", "base")
    assert a not in _items(c)
    c.put(f"/requirements/{a}", json={"title": "A2"})
    item = _items(c)[a]
    assert item["state"] == "modified" and item["path"] == f"requirements/{a}.yaml" and item["title"] == "A2"


def test_status_lists_work_items_in_their_own_folder(repo_root):
    c, _ = _repo(repo_root)
    story = make_req(c, title="S", req_type="story")["uid"]
    assert _items(c)[story]["path"] == f"work/{story}.yaml"


def test_batch_commit_commits_the_ticked_items_and_sets_versions(repo_root):
    c, a = _repo(repo_root)
    b = make_req(c, title="B")["uid"]
    d = make_req(c, title="D")["uid"]
    c.put(f"/requirements/{a}", json={"title": "A2"})
    r = c.post("/git/commit", json={"message": "batch", "uids": [a, b], "increment": "minor"})
    assert r.status_code == 200, r.text
    assert sorted(r.json()["committed"]) == sorted([a, b])
    files = sorted(_git(repo_root, "show", "--name-only", "--pretty=format:", "HEAD").split())
    assert files == sorted([f"requirements/{a}.yaml", f"requirements/{b}.yaml"])
    assert c.get(f"/requirements/{a}").json()["version"] == "1.1.0"
    assert c.get(f"/requirements/{b}").json()["version"] == "1.0.0"
    assert set(_items(c)) == {d}


def test_batch_commit_needs_a_message(repo_root):
    c, a = _repo(repo_root)
    c.put(f"/requirements/{a}", json={"title": "A2"})
    assert c.post("/git/commit", json={"message": "  ", "uids": [a]}).status_code == 422
