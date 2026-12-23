"""Settings > Updates: the server leaves a request for the host's update helper and reports what it says."""
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from groma.api import create_app
from groma.auth import UserStore

PW = "correct-horse-battery"
HELPER = Path(__file__).resolve().parents[2] / "scripts" / "update_helper.py"


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def test_off_without_an_update_folder(client, monkeypatch):
    monkeypatch.delenv("GROMA_UPDATE_DIR", raising=False)
    assert client.get("/server/update").json()["enabled"] is False
    r = client.post("/server/update", json={"action": "update"})
    assert r.status_code == 409 and r.json()["detail"]["error"] == "disabled"


def test_a_request_is_left_for_the_helper_and_shown_until_it_runs(client, tmp_path, monkeypatch):
    folder = tmp_path / "updates"
    folder.mkdir()
    monkeypatch.setenv("GROMA_UPDATE_DIR", str(folder))
    (folder / "status.json").write_text(json.dumps({"state": "idle", "behind": 2, "checked_at": _now(),
                                                    "current": {"commit": "abc1234", "subject": "old"}}))
    s = client.get("/server/update").json()
    assert s["enabled"] and s["state"] == "idle" and s["behind"] == 2 and s["helper_running"]

    r = client.post("/server/update", json={"action": "update"})
    assert r.status_code == 202 and r.json()["state"] == "requested"
    request = json.loads((folder / "request.json").read_text())
    assert request["action"] == "update" and request["requested_at"]

    again = client.post("/server/update", json={"action": "check"})          # one at a time
    assert again.status_code == 409 and again.json()["detail"]["error"] == "busy"
    assert client.post("/server/update", json={"action": "rm -rf"}).status_code in (400, 409)


def test_a_bad_action_is_refused(client, tmp_path, monkeypatch):
    monkeypatch.setenv("GROMA_UPDATE_DIR", str(tmp_path))
    r = client.post("/server/update", json={"action": "shell"})
    assert r.status_code == 400 and not (tmp_path / "request.json").exists()


def test_a_silent_helper_is_reported(client, tmp_path, monkeypatch):
    monkeypatch.setenv("GROMA_UPDATE_DIR", str(tmp_path))
    (tmp_path / "status.json").write_text(json.dumps({"state": "idle", "checked_at": "2020-01-01T00:00:00+00:00"}))
    assert client.get("/server/update").json()["helper_running"] is False


def test_only_admins_may_update(repo_root, tmp_path, monkeypatch):
    monkeypatch.setenv("GROMA_UPDATE_DIR", str(tmp_path))
    us = UserStore(repo_root)
    us.create_user("root", PW, role="admin")
    us.create_user("ed", PW, role="editor")
    c = TestClient(create_app(repo_root, auth_mode="required"))

    def headers(name):
        t = c.post("/auth/login", json={"username": name, "password": PW}).json()["access_token"]
        return {"Authorization": f"Bearer {t}"}
    assert c.post("/server/update", json={"action": "check"}).status_code == 401
    assert c.post("/server/update", json={"action": "check"}, headers=headers("ed")).status_code == 403
    assert c.get("/server/update", headers=headers("ed")).status_code == 403
    assert c.post("/server/update", json={"action": "check"}, headers=headers("root")).status_code == 202


# --- the helper on the host ---------------------------------------------------------------------------------

def _git(cwd, *args):
    return subprocess.run(["git", "-c", "user.email=a@b", "-c", "user.name=a", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


@pytest.mark.skipif(sys.platform == "win32", reason="the helper runs on the Linux host (fcntl)")
def test_helper_checks_and_updates_from_the_upstream(tmp_path):
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    _git(upstream, "init", "-q", "-b", "main")
    (upstream / "a.txt").write_text("1")
    _git(upstream, "add", "-A")
    _git(upstream, "commit", "-qm", "first")
    stack = tmp_path / "stack"
    stack.mkdir()
    _git(stack, "clone", "-q", str(upstream), "src")
    (upstream / "a.txt").write_text("2")
    _git(upstream, "commit", "-qam", "second")
    # a stand-in for docker on PATH, so the rebuild step is recorded rather than run
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text("#!/bin/sh\necho docker \"$@\" >> \"$(dirname \"$0\")/calls\"\n")
    (bin_dir / "docker").chmod(0o755)
    env = {"PATH": f"{bin_dir}:/usr/bin:/bin", "HOME": str(tmp_path)}
    run = lambda: subprocess.run([sys.executable, str(HELPER), str(stack)], env=env, check=True)  # noqa: E731

    run()
    status = json.loads((stack / "updates" / "status.json").read_text())
    assert status["behind"] == 1 and status["latest"]["subject"] == "second" and status["state"] == "idle"

    (stack / "updates" / "request.json").write_text(json.dumps({"action": "update", "requested_by": "root"}))
    run()
    status = json.loads((stack / "updates" / "status.json").read_text())
    assert status["state"] == "succeeded" and status["behind"] == 0 and status["requested_by"] == "root"
    assert (stack / "src" / "a.txt").read_text() == "2"
    assert "compose up -d --build" in (bin_dir / "calls").read_text()
    assert not (stack / "updates" / "request.json").exists()
