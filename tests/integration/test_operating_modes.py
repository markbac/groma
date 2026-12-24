"""#346: the operating mode comes from config, can be overridden per machine, and sets the default auth."""
import subprocess

import pytest
import yaml
from click.testing import CliRunner
from fastapi.testclient import TestClient

from groma.api import create_app
from groma.cli import cli
from groma.features.doctor import run_doctor
from groma.modes import default_auth, resolve_mode
from groma.store import Store


@pytest.fixture(autouse=True)
def _no_env(monkeypatch):
    monkeypatch.delenv("GROMA_MODE", raising=False)
    monkeypatch.delenv("GROMA_AUTH", raising=False)


def _set_mode(root, mode):
    (root / ".groma" / "config.yaml").write_text(yaml.safe_dump({"mode": mode}))


def test_resolve_order_explicit_env_config_default(monkeypatch):
    assert resolve_mode() == "local"
    assert resolve_mode("shared-repo") == "shared-repo"
    monkeypatch.setenv("GROMA_MODE", "server")
    assert resolve_mode("shared-repo") == "server"
    assert resolve_mode("shared-repo", "local") == "local"
    monkeypatch.delenv("GROMA_MODE")
    with pytest.raises(ValueError):
        resolve_mode("cluster")


def test_default_auth_follows_mode():
    assert default_auth("server") == "required"
    assert default_auth("local") == default_auth("shared-repo") == "local"


def test_existing_repository_without_mode_is_local(repo_root):
    c = TestClient(create_app(repo_root))
    assert c.get("/health").json()["operating_mode"] == "local"
    body = c.get("/permissions").json()
    assert body["mode"] == "local" and body["operating_mode"] == "local"


def test_shared_repo_mode_is_reported_and_stays_local_auth(repo_root):
    _set_mode(repo_root, "shared-repo")
    c = TestClient(create_app(repo_root))
    body = c.get("/permissions").json()
    assert body["operating_mode"] == "shared-repo" and body["mode"] == "local"


def test_server_mode_requires_login_by_default(repo_root):
    _set_mode(repo_root, "server")
    c = TestClient(create_app(repo_root))
    assert c.get("/health").json()["operating_mode"] == "server"
    assert c.get("/requirements").status_code == 401


def test_env_override_wins_over_config(repo_root, monkeypatch):
    _set_mode(repo_root, "shared-repo")
    monkeypatch.setenv("GROMA_MODE", "local")
    assert TestClient(create_app(repo_root)).get("/health").json()["operating_mode"] == "local"


def test_req_mode_sets_and_shows(repo_root):
    runner = CliRunner()
    r = runner.invoke(cli, ["mode", "shared-repo", "--repo", str(repo_root)])
    assert r.exit_code == 0, r.output
    assert yaml.safe_load((repo_root / ".groma" / "config.yaml").read_text())["mode"] == "shared-repo"
    r = runner.invoke(cli, ["mode", "--repo", str(repo_root)])
    assert "Operating mode: shared-repo" in r.output


def test_doctor_flags_shared_repo_without_remote(repo_root):
    _set_mode(repo_root, "shared-repo")
    s = Store(repo_root)
    s.load()
    assert "not_git_repo" in {c["code"] for c in run_doctor(s)["checks"]}
    subprocess.run(["git", "init", "-q"], cwd=repo_root, check=True)
    assert "no_remote" in {c["code"] for c in run_doctor(s)["checks"]}
    subprocess.run(["git", "remote", "add", "origin", "https://example.com/r.git"], cwd=repo_root, check=True)
    codes = {c["code"] for c in run_doctor(s)["checks"]}
    assert not codes & {"not_git_repo", "no_remote"}


def test_the_api_says_what_the_mode_cannot_do(repo_root):
    assert TestClient(create_app(repo_root)).get("/permissions").json()["unavailable"] == []
    _set_mode(repo_root, "shared-repo")
    assert set(TestClient(create_app(repo_root)).get("/permissions").json()["unavailable"]) == {"presence", "locks", "webhooks"}


@pytest.mark.parametrize("mode, sent", [("local", 1), ("shared-repo", 0)])
def test_webhooks_are_not_sent_from_a_clone(repo_root, monkeypatch, mode, sent):
    from groma.routers import deps
    calls = []
    monkeypatch.setattr(deps._webhook_executor, "submit", lambda *a, **k: calls.append(a))
    (repo_root / ".groma" / "config.yaml").write_text(yaml.safe_dump(
        {"mode": mode, "webhooks": [{"url": "https://hooks.example.com/x", "events": ["requirement_created"]}]}))
    s = Store(repo_root)
    s.load()
    deps._webhook_subscriber(s, "requirement_created", {"uid": "u"})
    assert len(calls) == sent
    assert ("webhooks_not_sent" in {c["code"] for c in run_doctor(s)["checks"]}) == (not sent)


@pytest.mark.parametrize("variant", [[], ["defaults"], ["demo"], ["agile"], ["systems"]])
def test_init_sets_the_mode_and_prepares_the_repository_for_sharing(tmp_path, variant):
    root = tmp_path / "r"
    names = [] if variant == ["demo"] else ["--id", "r", "--title", "R"]
    r = CliRunner().invoke(cli, ["init", *variant, "--repo", str(root), *names, "--mode", "shared-repo"])
    assert r.exit_code == 0, r.output
    assert yaml.safe_load((root / ".groma" / "config.yaml").read_text(encoding="utf-8"))["mode"] == "shared-repo"
    assert "git remote add origin" in r.output
    s = Store(root)
    s.load()
    assert not {c["code"] for c in run_doctor(s)["checks"]} & {"merge_attributes_missing", "merge_driver_missing"}
    assert not any("~" in i["id"] for i in s.requirement_map().values())
    committed = subprocess.run(["git", "show", "HEAD:.gitattributes"], cwd=root, capture_output=True, text=True).stdout
    assert "merge=reqtool" in committed


def test_init_without_a_mode_writes_none(tmp_path):
    root = tmp_path / "r"
    assert CliRunner().invoke(cli, ["init", "--repo", str(root), "--id", "r", "--title", "R"]).exit_code == 0
    assert "mode" not in yaml.safe_load((root / ".groma" / "config.yaml").read_text(encoding="utf-8"))


def test_init_mode_before_the_variant_is_refused_not_ignored(tmp_path):
    r = CliRunner().invoke(cli, ["init", "--mode", "shared-repo", "demo", "--repo", str(tmp_path / "r")])
    assert r.exit_code == 2 and "after the variant" in r.output
