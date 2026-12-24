"""#353: approvals that verify in every clone, by a signature on the item and by a signed commit."""
import io
import json
import shutil
import subprocess
import zipfile

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from groma import evidence, signing
from groma.api import create_app
from groma.auth import UserStore, check_approval
from groma.cli import cli
from groma.fileio import load_yaml, save_yaml
from groma.store import Store
from groma.validation import validate_all


@pytest.fixture(autouse=True)
def machine(monkeypatch, tmp_path):
    monkeypatch.delenv("GROMA_MODE", raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GROMA_KEY_DIR", str(tmp_path / "ann-home"))


def git(root, *args):
    r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout.strip()


def person(root, name):
    git(root, "config", "user.name", name)
    git(root, "config", "user.email", f"{name.lower()}@example.com")


def configure(root, **changes):
    path = root / ".groma" / "config.yaml"
    cfg = load_yaml(path)
    for key, value in changes.items():
        section, _, name = key.partition("__")
        if name:
            cfg.setdefault(section, {})[name] = value
        else:
            cfg[key] = value
    save_yaml(path, cfg)


def opened(root):
    s = Store(root)
    s.load()
    return s


def run(*args):
    return CliRunner().invoke(cli, list(args), catch_exceptions=False)


@pytest.fixture
def ann(tmp_path):
    """Ann's clone, in shared-repo mode, with one item that can be approved."""
    root = tmp_path / "ann"
    assert run("init", "--repo", str(root), "--id", "r", "--title", "R", "--mode", "shared-repo").exit_code == 0
    person(root, "Ann")
    s = opened(root)
    uid = s.create_requirement({"title": "Pay by card", "req_type": "functional", "id": "FR-001", "status": "reviewed",
                                "content": {"description": "The shop shall take cards.", "rationale": "Sales."}})["uid"]
    git(root, "add", "-A")
    git(root, "commit", "-qm", "start")
    return root, uid


def approve(root, uid):
    return TestClient(create_app(root, auth_mode="local", enable_watcher=False)).post(
        f"/requirements/{uid}/approve", json={"approved_by": "somebody else"})


def approved(ann):
    root, uid = ann
    assert run("key", "init", "--repo", str(root)).exit_code == 0
    r = approve(root, uid)
    assert r.status_code == 200, r.text
    return r.json()


def codes(root, level="errors"):
    return {e["code"] for e in validate_all(opened(root))[level] if e["code"].startswith("approval")}


def test_an_approval_needs_a_key_and_names_the_person_working_here(ann):
    root, uid = ann
    r = approve(root, uid)
    assert r.status_code == 409 and r.json()["detail"]["error"] == "no_signing_key"
    assert opened(root).get_requirement(uid)["status"] == "reviewed"
    approval = approved(ann)["approval"]
    assert approval["approved_by"] == "Ann" and approval["signature"].startswith("SIG-v3-")
    assert git(root, "status", "--porcelain", "--", ".groma/keys") == ""      # key init committed the public half
    assert "PRIVATE" not in "".join(p.read_text() for p in (root / ".groma" / "keys").iterdir())
    assert "Ann  SHA256:" in run("key", "list", "--repo", str(root)).output


def test_it_verifies_in_another_clone_and_with_no_secrets_at_all(ann, tmp_path, monkeypatch):
    root, uid = ann
    approved(ann)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "approve")
    git(tmp_path, "clone", "-q", str(root), "bob")
    monkeypatch.setenv("GROMA_KEY_DIR", str(tmp_path / "bob-home"))
    bob = tmp_path / "bob"
    assert check_approval(opened(bob).get_requirement(uid), bob) == "valid"
    assert not codes(bob) and not codes(bob, "warnings")
    path = opened(bob).req_path(uid)
    data = load_yaml(path)
    data["content_hash"] = "changed"
    assert check_approval(data, bob) == "stale"


@pytest.mark.parametrize("change", [{"approved_by": "Bob"}, {"approved_date": "2020-01-01T00:00:00Z"},
                                    {"signed_hash": "x"}, {"signer": "server"}, {"identity_verified": True},
                                    {"signature": "SIG-v3-AAAA"}, {"signature": "SIG-v3-é!"}])
def test_a_changed_approval_is_invalid(ann, change):
    root, uid = ann
    approved(ann)
    run("key", "init", "--name", "Bob", "--repo", str(root))
    path = opened(root).req_path(uid)
    data = load_yaml(path)
    data["approval"].update(change)
    save_yaml(path, data)
    assert codes(root) == {"approval_signature_invalid"}


def test_signing_as_somebody_else_with_your_own_key_is_invalid(ann, tmp_path, monkeypatch):
    root, uid = ann
    run("key", "init", "--name", "Ann", "--repo", str(root))
    monkeypatch.setenv("GROMA_KEY_DIR", str(tmp_path / "mallory-home"))
    signing.create(signing.private_path("Ann"))
    assert not signing.can_sign(root, "Ann")
    assert approve(root, uid).status_code == 409
    monkeypatch.setattr(signing, "can_sign", lambda root, user: True)       # forge it past the check
    s = opened(root)
    s.approve_requirement(uid, "Ann")
    assert codes(root) == {"approval_signature_invalid"}


def test_a_new_key_leaves_old_approvals_valid(ann, tmp_path, monkeypatch):
    root, uid = ann
    approved(ann)
    monkeypatch.setenv("GROMA_KEY_DIR", str(tmp_path / "new-laptop"))
    assert run("key", "init", "--repo", str(root)).exit_code == 0
    assert len(signing.public_keys(root, "Ann")) == 2
    assert not codes(root)


def test_an_approval_from_before_the_keys_is_a_warning_in_other_clones(ann, tmp_path):
    root, uid = ann
    opened(root).approve_requirement(uid, "Ann")        # no key: the old kind, made with this clone's secret
    assert not codes(root) and not codes(root, "warnings")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "approve")
    git(tmp_path, "clone", "-q", str(root), "ci")
    assert not codes(tmp_path / "ci")
    assert codes(tmp_path / "ci", "warnings") == {"approval_signature_unverifiable"}
    configure(tmp_path / "ci", validation__approval_evidence="item_signature")
    assert codes(tmp_path / "ci") == {"approval_evidence_missing"}


def test_a_server_signs_for_the_person_who_is_logged_in(ann, tmp_path, monkeypatch):
    root, uid = ann
    configure(root, mode="server")
    git(root, "commit", "-qam", "server")
    UserStore(root).create_user("carol", "correct horse battery", role="editor")
    c = TestClient(create_app(root, auth_mode="required", enable_watcher=False))
    token = c.post("/auth/login", json={"username": "carol", "password": "correct horse battery"}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {token}"
    r = c.post(f"/requirements/{uid}/approve", json={"approved_by": "carol"})
    assert r.status_code == 200, r.text
    assert r.json()["approval"]["signer"] == "server"
    assert c.post(f"/requirements/{uid}/commit", json={"message": "approve"}).status_code == 200
    assert ".signing_key" not in git(root, "ls-files") and "_server.pub" in git(root, "ls-files")
    git(tmp_path, "clone", "-q", str(root), "bob")
    assert check_approval(opened(tmp_path / "bob").get_requirement(uid), tmp_path / "bob") == "valid"


needs_ssh = pytest.mark.skipif(not shutil.which("ssh-keygen"), reason="git signs with ssh-keygen")


@needs_ssh
def test_signed_commits_are_evidence_too(ann, tmp_path):
    root, uid = ann
    configure(root, git__sign_commits=True, validation__approval_evidence="both")
    git(root, "commit", "-qam", "policy")
    approved(ann)
    assert codes(root, "warnings") == {"approval_not_committed"} and not codes(root)
    c = TestClient(create_app(root, auth_mode="local", enable_watcher=False))
    r = c.post(f"/requirements/{uid}/commit", json={"message": "approve"})
    assert r.status_code == 200, r.text
    git(tmp_path, "clone", "-q", str(root), "ci")
    ci = tmp_path / "ci"
    assert not codes(ci) and not codes(ci, "warnings")
    out = run("verify", "--approvals", "--repo", str(ci))
    assert out.exit_code == 0 and "item signature valid" in out.output and " signed" in out.output, out.output
    # Later edits by somebody without a key do not matter: the approval came in with Ann's commit.
    person(ci, "Bob")
    path = opened(ci).req_path(uid)
    save_yaml(path, {**load_yaml(path), "owner": "bob"})
    git(ci, "commit", "-qam", "unsigned edit")
    assert evidence.report(opened(ci))[0]["commit_signature"] == "signed"


@needs_ssh
def test_an_unsigned_commit_or_the_wrong_key_is_reported(ann, tmp_path, monkeypatch):
    root, uid = ann
    configure(root, validation__approval_evidence="signed_commit")
    approved(ann)
    git(root, "commit", "-qam", "unsigned")
    assert codes(root) == {"approval_evidence_missing"}
    assert run("verify", "--approvals", "--repo", str(root)).exit_code == 1
    assert evidence.report(opened(root))[0]["commit_signature"] == "unsigned"
    monkeypatch.setenv("GROMA_KEY_DIR", str(tmp_path / "bob-home"))
    run("key", "init", "--name", "Bob", "--repo", str(root))
    git(root, "reset", "-q", "--soft", "HEAD~2")
    key = signing.private_path("Bob").as_posix()
    git(root, "-c", "gpg.format=ssh", "-c", f"user.signingkey={key}", "commit", "-q", "-S", "-m", "signed by Bob")
    assert evidence.report(opened(root))[0]["commit_signature"] == "wrong_key"


def test_the_audit_package_has_the_evidence_and_the_keys(ann):
    root, uid = ann
    approved(ann)
    from groma.intelligence.audit import generate_audit_package
    z = zipfile.ZipFile(io.BytesIO(generate_audit_package(opened(root))))
    entry, = json.loads(z.read("cryptographic_signatures.json"))
    assert entry["item_signature"] == "valid" and entry["commit_signature"] == "uncommitted" and entry["approved_by"] == "Ann"
    assert any(n.startswith("public_keys/") for n in z.namelist())


def test_doctor_asks_for_a_key(ann):
    root, _ = ann
    assert "no_signing_key" in run("doctor", "--repo", str(root)).output
    run("key", "init", "--repo", str(root))
    assert "no_signing_key" not in run("doctor", "--repo", str(root)).output
