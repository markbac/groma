"""Groma was called reqtool until 0.7.0: the old names keep working for one release (groma/legacy.py)."""
import os
import subprocess
import sys
import warnings

import pytest
from fastapi.testclient import TestClient

from groma.api import create_app
from groma.confdir import config_dir, legacy_home

PW = "correct-horse-battery"


def test_old_imports_give_the_same_modules():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        import reqtool
        import reqtool.cli
        from reqtool.store import Store as OldStore
    import groma
    import groma.cli
    from groma.store import Store
    assert reqtool is groma and reqtool.cli is groma.cli and OldStore is Store


def test_reqtool_settings_are_copied_to_groma_names():
    env = {**os.environ, "REQTOOL_MAX_UPLOAD_MB": "7", "REQTOOL_MODE": "server", "GROMA_MODE": "local"}
    env.pop("GROMA_MAX_UPLOAD_MB", None)
    out = subprocess.run([sys.executable, "-c",
                          "import os, groma; print(os.environ['GROMA_MAX_UPLOAD_MB'], os.environ['GROMA_MODE'])"],
                         env=env, capture_output=True, text=True, check=True).stdout.split()
    assert out == ["7", "local"]          # copied across, but never over a GROMA_ value that is set


def test_config_folder_falls_back_to_reqtool_until_groma_exists(tmp_path):
    assert config_dir(tmp_path) == tmp_path / ".groma"            # a new repository
    (tmp_path / ".reqtool").mkdir()
    assert config_dir(tmp_path) == tmp_path / ".reqtool"          # made before the rename
    (tmp_path / ".groma").mkdir()
    assert config_dir(tmp_path) == tmp_path / ".groma"            # moved over


def test_home_folder_falls_back(tmp_path, monkeypatch):
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    assert legacy_home() == tmp_path / ".groma"
    (tmp_path / ".reqtool").mkdir()
    assert legacy_home() == tmp_path / ".reqtool"


def test_a_repository_made_before_the_rename_still_loads(repo_root):
    """The test repository is a new one (.groma): move its settings to .reqtool and the app must still read them."""
    new = repo_root / ".groma"
    if not new.is_dir():
        pytest.skip("fixture has no settings folder")
    new.rename(repo_root / ".reqtool")
    c = TestClient(create_app(repo_root))
    r = c.get("/config")
    assert r.status_code == 200
    assert not (repo_root / ".groma").exists()     # nothing created beside the old folder


@pytest.fixture
def secured(repo_root):
    from groma.auth import UserStore
    UserStore(repo_root).create_user("root", PW, role="admin")
    return TestClient(create_app(repo_root, auth_mode="required"))


def test_old_session_cookie_and_csrf_header_still_work(secured):
    r = secured.post("/auth/login", json={"username": "root", "password": PW})
    token = r.cookies.get("groma_session")
    assert token
    secured.cookies.clear()
    secured.cookies.set("reqtool_session", token)
    assert secured.get("/requirements").status_code == 200
    # A cookie session must send the CSRF header on writes; the old header name is accepted.
    no_header = secured.post("/requirements", json={})
    assert no_header.status_code == 403
    old_header = secured.post("/requirements", json={}, headers={"X-Reqtool-CSRF": "1"})
    assert old_header.status_code != 403


def test_tokens_issued_before_the_rename_are_still_accepted(repo_root):
    import time
    import jwt
    from groma.auth import _get_secret_key, verify_token
    now = int(time.time())
    claims = {"sub": "root", "iat": now, "exp": now + 60, "typ": "access"}
    key = _get_secret_key(repo_root)
    old = jwt.encode({**claims, "iss": "reqtool", "aud": "reqtool-api"}, key, algorithm="HS256")
    mixed = jwt.encode({**claims, "iss": "reqtool", "aud": "groma-api"}, key, algorithm="HS256")
    other = jwt.encode({**claims, "iss": "someone-else", "aud": "reqtool-api"}, key, algorithm="HS256")
    assert verify_token(old, repo_root)["sub"] == "root"
    assert verify_token(mixed, repo_root) is None and verify_token(other, repo_root) is None
