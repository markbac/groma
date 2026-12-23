"""A requirement kept in a shared module can be opened from the product tree (read-only) and by short link."""
from fastapi.testclient import TestClient

from groma.api import create_app

UID = "01a2a36e-c20f-77b5-a5c8-c894f65181b6"


def _client_with_module(repo_root):
    mod = repo_root / "requirements" / "modules" / "comms-security"
    mod.mkdir(parents=True)
    (mod / "_module.yaml").write_text("id: comms-security\ntitle: Communications Security Baseline\nversion: 1.0.0\n",
                                      encoding="utf-8")
    (mod / f"{UID}.yaml").write_text(
        f"uid: {UID}\nid: MOD-SEC-001\ntitle: TLS 1.2+ for all network transport\nreq_type: security\n"
        "status: approved\nversion: 1.0.0\ncontent:\n  description: All network communication shall use TLS 1.2.\n",
        encoding="utf-8")
    return TestClient(create_app(repo_root))


def test_a_module_requirement_opens_by_uid_and_by_id_marked_with_its_module(repo_root):
    c = _client_with_module(repo_root)
    for key in (UID, "MOD-SEC-001"):
        r = c.get(f"/requirements/{key}")
        assert r.status_code == 200, r.text
        assert r.json()["uid"] == UID and r.json()["_module"] == "comms-security"


def test_ordinary_requirements_are_not_marked(client):
    uid = client.post("/requirements", json={"title": "Plain", "req_type": "functional"}).json()["uid"]
    assert "_module" not in client.get(f"/requirements/{uid}").json()
    assert client.get("/requirements/NOPE-1").status_code == 404


def test_short_links_find_module_requirements(repo_root):
    c = _client_with_module(repo_root)
    found = c.get("/lookup/mod-sec-001").json()
    assert found["uid"] == UID and found["area"] == "requirements"


def test_with_a_product_a_module_requirement_is_that_products_copy(repo_root):
    c = _client_with_module(repo_root)
    (repo_root / "requirements" / "modules" / "comms-security" / f"{UID}.yaml").write_text(
        f"uid: {UID}\nid: MOD-SEC-001\ntitle: TLS {{{{tls_min}}}}+\nreq_type: security\nstatus: approved\n"
        "version: 1.0.0\ncontent:\n  description: All traffic shall use TLS {{tls_min}} or later.\n", encoding="utf-8")
    prod = repo_root / "products" / "hub"
    prod.mkdir(parents=True)
    (prod / "_product.yaml").write_text("id: hub\ntitle: Hub\nvariables:\n  tls_min: '1.3'\nmodules:\n"
                                        "- id: comms-security\n  version: 1.0.0\n", encoding="utf-8")
    c = TestClient(create_app(repo_root))
    plain = c.get(f"/requirements/{UID}").json()
    mine = c.get(f"/requirements/{UID}", params={"product": "hub"}).json()
    assert "{{tls_min}}" in plain["content"]["description"]
    assert mine["content"]["description"] == "All traffic shall use TLS 1.3 or later." and mine["_module"] == "comms-security"
