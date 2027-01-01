"""#453: a Groma folder one or more levels below the top of its git repository."""
import subprocess

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from groma.api import create_app
from groma.cli import cli
from groma.git_ops import dirty_paths, git_diff_tree, git_show_file, git_status
from groma.identity import committed_copy
from groma.vcs import GitVcs
from tests.conftest import make_req


def git(root, *a):
    return subprocess.run(["git", *a], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def nested(tmp_path):
    """(git root, Groma root inside it)."""
    top, root = tmp_path / "product", tmp_path / "product" / "docs" / "groma"
    for d in ("requirements", "principles", "decisions", ".groma"):
        (root / d).mkdir(parents=True)
    (root / ".groma" / "config.yaml").write_text("schema_version: 1.0.0\n", encoding="utf-8")
    (top / "main.c").write_text("int main;\n", encoding="utf-8")
    git(top, "init", "-q", "-b", "main")
    git(top, "config", "user.email", "t@t")
    git(top, "config", "user.name", "t")
    git(top, "add", "-A")
    git(top, "commit", "-q", "-m", "seed")
    return top, root


def _run(*args):
    return CliRunner().invoke(cli, list(args))


def test_diff_between_refs_lists_added_and_changed_items(nested):
    top, root = nested
    c = TestClient(create_app(root))
    first = make_req(c, title="First")
    git(top, "add", "-A"), git(top, "commit", "-q", "-m", "one"), git(top, "tag", "-a", "baseline/t1", "-m", "t1")
    later = make_req(c, title="Later")
    c.put(f"/requirements/{first['uid']}", json={"title": "First, changed"})
    git(top, "add", "-A"), git(top, "commit", "-q", "-m", "two"), git(top, "tag", "-a", "baseline/t2", "-m", "t2")

    d = c.get("/baselines/field-diff", params={"baseline_a": "t1", "baseline_b": "t2"}).json()
    assert [i["uid"] for i in d["added"]] == [later["uid"]]
    assert [i["uid"] for i in d["modified"]] == [first["uid"]]
    assert {"field": "title", "old": "First", "new": "First, changed"} in d["modified"][0]["fields"]
    points = c.get("/trend").json()["points"]
    assert [p["requirements"] for p in points] == [1, 2] and points[1]["churn"] == {"added": 1, "removed": 0, "changed": 1}


def test_snapshot_of_a_baseline_has_a_page_per_requirement(nested, tmp_path):
    top, root = nested
    r = make_req(TestClient(create_app(root)), title="First")
    git(top, "add", "-A"), git(top, "commit", "-q", "-m", "one"), git(top, "tag", "-a", "baseline/t1", "-m", "t1")
    out = tmp_path / "site"
    res = _run("snapshot", "--repo", str(root), "--baseline", "t1", "--out", str(out))
    assert res.exit_code == 0, res.output
    assert (out / f"{r['uid']}.html").exists()


def test_uncommitted_files_are_found_relative_to_the_groma_folder(nested):
    top, root = nested
    (top / "main.c").write_text("changed;\n", encoding="utf-8")       # not Groma's business
    c = TestClient(create_app(root))
    r = make_req(c, title="First")
    rel = f"requirements/{r['uid']}.yaml"
    assert dirty_paths(root, ("requirements",)) == [rel]
    status = git_status(root)
    assert "requirements/" in status["untracked"] or rel in status["untracked"]
    assert not any("main.c" in f for files in status.values() for f in files)
    assert [i["uid"] for i in c.get("/git/status").json()["items"]] == [r["uid"]]

    res = c.post("/git/commit", json={"uids": [r["uid"]], "message": "add"})
    assert res.status_code == 200, res.text
    assert c.get("/git/status").json()["items"] == []
    assert git(top, "status", "--porcelain") == "M main.c"            # left alone


def test_committed_copies_are_read_from_the_groma_folder(nested):
    top, root = nested
    r = make_req(TestClient(create_app(root)), title="First")
    path = root / "requirements" / f"{r['uid']}.yaml"
    git(top, "add", "-A"), git(top, "commit", "-q", "-m", "one")
    assert committed_copy(root, path)["title"] == "First"
    assert "First" in GitVcs().committed_text(root, path)
    assert "First" in git_show_file(root, "HEAD", path)
    assert [f["path"] for f in git_diff_tree(root, "HEAD~1")] == [f"requirements/{r['uid']}.yaml"]
