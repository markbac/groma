"""GitHub issues and pull requests that mention a requirement are linked to it, and kept up to date."""
import hashlib
import hmac
import json

import pytest

from tests.conftest import make_req

SECRET = "s3cret"


@pytest.fixture(autouse=True)
def _secret(monkeypatch):
    monkeypatch.setenv("REQTOOL_GITHUB_WEBHOOK_SECRET", SECRET)


def _send(client, event, payload, secret=SECRET):
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/webhooks/github", content=body, headers={
        "X-GitHub-Event": event, "X-Hub-Signature-256": sig, "Content-Type": "application/json"})


def _issue(client, action="opened", number=7, title="Broker drops messages", body="Breaks FR-001", state="open", **extra):
    issue = {"number": number, "title": title, "body": body, "state": state, "user": {"login": "dev"},
             "html_url": f"https://github.com/org/dev/issues/{number}", "updated_at": "2026-12-23T10:00:00Z", **extra}
    r = _send(client, "issues", {"action": action, "issue": issue, "repository": {"full_name": "org/dev"}})
    assert r.status_code == 200, r.text
    return r.json()


def _pr(client, action="opened", number=12, body="Implements FR-001", state="open", merged=False, draft=False):
    pr = {"number": number, "title": "Add retry", "body": body, "state": state, "merged": merged, "draft": draft,
          "user": {"login": "dev"}, "html_url": f"https://github.com/org/dev/pull/{number}",
          "updated_at": "2026-12-23T11:00:00Z"}
    r = _send(client, "pull_request", {"action": action, "pull_request": pr, "repository": {"full_name": "org/dev"}})
    assert r.status_code == 200, r.text
    return r.json()


def _links(client, uid):
    return client.get(f"/requirements/{uid}/github-links").json()


def test_an_issue_that_mentions_a_requirement_is_linked_without_a_new_version(client):
    req = make_req(client, title="t", id="FR-001")
    before = client.get(f"/requirements/{req['uid']}").json()
    out = _issue(client)
    assert out["processed_links"] == 1 and out["details"][0]["uid"] == req["uid"]
    links = _links(client, req["uid"])
    assert len(links) == 1
    link = links[0]
    assert (link["kind"], link["repo"], link["number"], link["state"]) == ("issue", "org/dev", 7, "open")
    assert link["url"] == "https://github.com/org/dev/issues/7" and link["title"] == "Broker drops messages"
    after = client.get(f"/requirements/{req['uid']}").json()
    assert after["version"] == before["version"] and after["content_hash"] == before["content_hash"]


def test_mentions_in_the_title_and_several_requirements(client):
    a = make_req(client, title="a", id="FR-001")
    b = make_req(client, title="b", id="FR-002")
    _issue(client, title="FR-002: wrong unit", body="see also fr-001 and UTF-8")
    assert len(_links(client, a["uid"])) == 1 and len(_links(client, b["uid"])) == 1


def test_editing_closing_and_deleting_keep_the_link_up_to_date(client):
    req = make_req(client, title="t", id="FR-001")
    _issue(client)
    _issue(client, action="edited", title="Broker drops QoS 1 messages")
    links = _links(client, req["uid"])
    assert len(links) == 1 and links[0]["title"] == "Broker drops QoS 1 messages"
    _issue(client, action="closed", state="closed")
    assert _links(client, req["uid"])[0]["state"] == "closed"
    _issue(client, action="edited", body="Not related after all", state="closed")
    assert _links(client, req["uid"]) == []                 # the mention was taken out
    _issue(client, action="edited", body="FR-001 again")
    assert len(_links(client, req["uid"])) == 1
    _issue(client, action="deleted", body="FR-001 again")
    assert _links(client, req["uid"]) == []


def test_pull_request_states(client):
    req = make_req(client, title="t", id="FR-001")
    _pr(client, draft=True)
    assert _links(client, req["uid"])[0]["state"] == "draft"
    _pr(client, action="ready_for_review")
    assert _links(client, req["uid"])[0]["state"] == "open"
    _pr(client, action="closed", state="closed", merged=True)
    link = _links(client, req["uid"])[0]
    assert (link["kind"], link["state"], link["url"]) == ("pull_request", "merged", "https://github.com/org/dev/pull/12")


def test_an_issue_and_a_pull_request_with_the_same_number_are_kept_apart(client):
    req = make_req(client, title="t", id="FR-001")
    _issue(client, number=5)
    _pr(client, number=5)
    assert sorted(l["kind"] for l in _links(client, req["uid"])) == ["issue", "pull_request"]


def test_lookalikes_and_unknown_ids_link_nothing(client):
    make_req(client, title="t", id="FR-001")
    assert _issue(client, body="Use UTF-8, see ISO-26262 and FR-999")["processed_links"] == 0


def test_a_bad_signature_is_refused(client):
    payload = {"action": "opened", "issue": {"number": 1, "title": "FR-001"}, "repository": {"full_name": "o/r"}}
    assert _send(client, "issues", payload, secret="wrong").status_code == 401


def test_unknown_requirement_404s(client):
    assert client.get("/requirements/nope/github-links").status_code == 404
