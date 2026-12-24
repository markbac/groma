"""#354: a server and people with clones share one branch through a git remote."""
import subprocess

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from groma.api import create_app
from groma.auth import UserStore
from groma.cli import cli
from groma.fileio import load_yaml, save_yaml
from groma.store import Store

PASSWORD = "correct horse battery"


@pytest.fixture(autouse=True)
def machine(monkeypatch, tmp_path):
    monkeypatch.delenv("GROMA_MODE", raising=False)
    monkeypatch.delenv("GROMA_AUTH", raising=False)      # `req serve` sets both in the process
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GROMA_KEY_DIR", str(tmp_path / "keys"))


def git(root, *args):
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout.strip()


class Team:
    """A bare remote, Ann's clone, and a server's checkout with its admin and an editor."""

    def __init__(self, tmp_path, monkeypatch, push):
        self.remote, self.ann, self.root = tmp_path / "remote.git", tmp_path / "ann", tmp_path / "server"
        assert CliRunner().invoke(cli, ["init", "--repo", str(self.ann), "--id", "r", "--title", "R",
                                        "--mode", "shared-repo"]).exit_code == 0
        git(self.ann, "branch", "-M", "main")
        git(self.ann, "config", "user.name", "Ann")
        git(self.ann, "config", "user.email", "ann@example.com")
        path = self.ann / ".groma" / "config.yaml"
        save_yaml(path, {**load_yaml(path), "server": {"upstream": {"remote": "origin", "branch": "main", "push": push}}})
        self.uid = self.create("Pay by card")
        self.other = self.create("Pay by phone")
        self.commit("start")
        git(tmp_path, "init", "-q", "--bare", "-b", "main", str(self.remote))
        git(self.ann, "remote", "add", "origin", str(self.remote))
        git(self.ann, "push", "-qu", "origin", "main")
        git(tmp_path, "clone", "-q", str(self.remote), "server")
        monkeypatch.setenv("GROMA_MODE", "server")
        users = UserStore(self.root)
        users.create_user("root", PASSWORD, role="admin")
        users.create_user("carol", PASSWORD, full_name="Carol", email="carol@example.com", role="editor")
        self.app = create_app(self.root, enable_watcher=False)     # its thread starts with the server, not here
        self.admin, self.carol = self.login("root"), self.login("carol")

    def login(self, name):
        c = TestClient(self.app)
        c.headers["Authorization"] = "Bearer " + c.post(
            "/auth/login", json={"username": name, "password": PASSWORD}).json()["access_token"]
        return c

    def create(self, title):
        s = Store(self.ann)
        s.load()
        return s.create_requirement({"title": title, "req_type": "functional"})["uid"]

    def edit(self, uid, **fields):
        s = Store(self.ann)
        s.load()
        s.update_requirement(uid, fields)

    def commit(self, message):
        git(self.ann, "add", "-A")
        git(self.ann, "commit", "-qm", message)

    def push(self, message):
        self.commit(message)
        git(self.ann, "push", "-q")

    def tick(self):
        return self.app.state.upstream.tick()

    def save(self, uid, commit=True, **fields):
        r = self.carol.put(f"/requirements/{uid}", json=fields)
        assert r.status_code == 200, r.text
        if commit:
            r = self.carol.post(f"/requirements/{uid}/commit", json={"message": f"change {', '.join(fields)}"})
            assert r.status_code == 200, r.text

    def title(self, uid):
        return self.carol.get(f"/requirements/{uid}").json()["title"]


@pytest.fixture
def team(tmp_path, monkeypatch):
    return Team(tmp_path, monkeypatch, "direct")


@pytest.fixture
def pr_team(tmp_path, monkeypatch):
    monkeypatch.setattr("groma.upstream.Upstream._open_pull_request", lambda self, cfg, head: "")     # no gh
    return Team(tmp_path, monkeypatch, "branch")


def test_edits_travel_both_ways(team):
    team.edit(team.uid, title="Pay by any card")
    team.push("ann")
    assert team.tick()["level"] == "ok"
    assert team.title(team.uid) == "Pay by any card"            # no restart
    team.save(team.other, title="Pay by app")
    assert team.tick()["level"] == "ok"
    git(team.ann, "pull", "-q", "--ff-only")
    s = Store(team.ann)
    s.load()
    assert s.get_requirement(team.other)["title"] == "Pay by app"
    assert git(team.ann, "log", "-1", "--format=%an <%ae>") == "Carol <carol@example.com>"
    assert team.carol.get("/git/status").json()["upstream"]["paused"] is False


def test_new_commits_on_both_sides_pause_changes_until_an_administrator_syncs(team):
    team.save(team.other, title="Pay by app")
    team.edit(team.uid, title="Pay by any card")
    team.push("ann")
    state = team.tick()
    assert state["paused"] and "1 here, 1 there" in state["message"]
    r = team.carol.put(f"/requirements/{team.uid}", json={"title": "No"})
    assert r.status_code == 409 and r.json()["detail"]["error"] == "upstream_diverged"
    assert team.carol.post("/git/sync").status_code == 403
    assert team.title(team.uid) == "Pay by card"                # nothing was merged by itself
    r = team.admin.post("/git/sync")
    assert r.status_code == 200, r.text
    assert team.title(team.uid) == "Pay by any card" and team.title(team.other) == "Pay by app"
    assert git(team.remote, "rev-parse", "main") == git(team.root, "rev-parse", "HEAD")
    team.save(team.uid, title="Yes")


def test_uncommitted_work_on_the_server_is_kept(team):
    team.save(team.uid, commit=False, title="Unfinished")
    team.edit(team.other, title="Pay by app")
    team.push("another item")
    assert team.tick()["level"] == "ok"
    assert team.title(team.uid) == "Unfinished" and team.title(team.other) == "Pay by app"
    git(team.ann, "pull", "-q", "--ff-only")        # the server gave the committed items their final IDs
    team.edit(team.uid, title="Ann's title")
    team.push("the same item")
    state = team.tick()
    assert state["level"] == "warning" and not state["paused"] and "uncommitted" in state["message"]
    assert team.title(team.uid) == "Unfinished"


def test_with_a_pull_request_branch_the_remote_branch_is_left_alone(pr_team):
    t = pr_team
    before = git(t.remote, "rev-parse", "main")
    t.save(t.other, title="Pay by app")
    state = t.tick()
    assert state["level"] == "ok" and "server/main" in state["message"]
    assert git(t.remote, "rev-parse", "main") == before
    assert git(t.remote, "rev-parse", "server/main") == git(t.root, "rev-parse", "HEAD")
    # Others' pull requests go in meanwhile: merged without conflicts, and nothing stops.
    t.edit(t.uid, title="Pay by any card")
    t.push("ann")
    assert t.tick()["paused"] is False
    assert t.title(t.uid) == "Pay by any card" and t.title(t.other) == "Pay by app"
    # The server's pull request is squashed: the server ends up exactly on main.
    git(t.ann, "fetch", "-q")
    git(t.ann, "merge", "-q", "--squash", "origin/server/main")
    t.push("squashed")
    assert t.tick()["message"] == ""
    assert git(t.root, "rev-parse", "HEAD") == git(t.remote, "rev-parse", "main")
    t.save(t.other, title="Pay by watch")
    assert t.tick()["level"] == "ok"


def test_a_conflict_with_the_remote_pauses_and_changes_nothing(pr_team):
    t = pr_team
    t.save(t.uid, title="Carol's title")
    t.edit(t.uid, title="Ann's title")
    t.push("ann")
    state = t.tick()
    assert state["paused"] and "conflict" in state["message"]
    assert t.title(t.uid) == "Carol's title" and git(t.root, "status", "--porcelain", "-uno") == ""


def test_commits_others_add_to_the_pull_request_are_not_overwritten(pr_team):
    t = pr_team
    t.save(t.other, title="Pay by app")
    t.tick()
    git(t.ann, "fetch", "-q")
    git(t.ann, "checkout", "-q", "-b", "server/main", "origin/server/main")
    git(t.ann, "commit", "-q", "--allow-empty", "-m", "review")
    git(t.ann, "push", "-q")
    theirs = git(t.remote, "rev-parse", "server/main")
    t.save(t.uid, title="More")
    state = t.tick()
    assert state["level"] == "error" and "Somebody else" in state["message"] and not state["paused"]
    assert git(t.remote, "rev-parse", "server/main") == theirs


def test_new_items_get_ids_no_clone_also_picks(team):
    r = team.carol.post("/requirements", json={"title": "New", "req_type": "functional"})
    uid = r.json()["uid"]
    assert "~" in r.json()["id"]
    assert team.carol.post(f"/requirements/{uid}/commit", json={"message": "new"}).status_code == 200
    assert team.tick()["level"] == "ok"
    assert "~" not in team.carol.get(f"/requirements/{uid}").json()["id"]
    assert git(team.remote, "rev-parse", "main") == git(team.root, "rev-parse", "HEAD")


def test_problems_are_reported_and_do_not_stop_work(team):
    git(team.root, "remote", "set-url", "origin", str(team.remote) + "-gone")
    state = team.tick()
    assert state["level"] == "error" and not state["paused"]
    team.save(team.uid, title="Still working")
    git(team.root, "checkout", "-q", "-b", "changeset/x")
    assert "changeset/x" in team.tick()["message"]
    git(team.root, "remote", "remove", "origin")
    assert "does not have" in team.tick()["message"]


def test_nothing_happens_without_the_setting_or_outside_server_mode(team, monkeypatch):
    monkeypatch.setenv("GROMA_MODE", "local")
    assert team.tick() == {}
    monkeypatch.setenv("GROMA_MODE", "server")
    team.app.state.store.config.server.upstream = None
    assert team.tick() == {} and not team.app.state.upstream.paused


def test_the_thread_runs_with_the_server(team):
    import time
    team.edit(team.uid, title="Pay by any card")
    team.push("ann")
    with TestClient(team.app):
        deadline = time.time() + 30
        while team.title(team.uid) != "Pay by any card" and time.time() < deadline:
            time.sleep(0.2)
    assert team.title(team.uid) == "Pay by any card"
    assert not team.app.state.upstream._thread.is_alive()


@pytest.mark.parametrize("upstream", [{"remote": "--upload-pack=x"}, {"branch": "a..b"}, {"branch": "-x"}, {"interval": 0}])
def test_settings_that_git_would_read_as_options_are_refused(team, upstream):
    r = team.admin.put("/config", json={"server": {"upstream": upstream}})
    assert r.status_code == 422
