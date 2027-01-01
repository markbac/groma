"""The rest of the 0.9.0 UX review: change sets (#425), version step (#426), suggested criteria (#439), decision ids
(#442), filling a module (#443) and one count of requirements (#445)."""

import subprocess

import pytest

from groma.features import criteria
from groma.features.version_step import suggest


def _git(root, *args):
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(client, repo_root):
    """A client on a git repository with one commit."""
    _git(repo_root, "init", "-b", "main")
    _git(repo_root, "config", "user.email", "t@example.com")
    _git(repo_root, "config", "user.name", "T")
    (repo_root / "README.md").write_text("x")
    _git(repo_root, "add", "-A")
    _git(repo_root, "commit", "-m", "start")
    client.root = repo_root
    return client


def _commit(repo, message="x"):
    _git(repo.root, "add", "-A")
    _git(repo.root, "commit", "-m", message)


def _req(client, **fields):
    r = client.post("/requirements", json={"req_type": "functional", "title": "R", "content": {"description": "The system shall."}, **fields})
    assert r.status_code == 201, r.text
    return r.json()


# --- change sets (#425) -----------------------------------------------------------------------------

def test_a_change_set_name_may_have_spaces_and_the_status_says_which_one_you_are_on(repo):
    assert repo.get("/git/status").json()["changeset"] is None
    assert repo.post("/changesets", json={"name": " Release 1.0 "}).json()["name"] == "Release-1.0"
    assert repo.get("/git/status").json()["changeset"] == "Release-1.0"


def test_a_merged_change_set_says_so_and_can_then_be_deleted(repo):
    repo.post("/changesets", json={"name": "cs"})
    assert repo.get("/changesets").json()[0]["merged"] is False      # nothing in it yet: not merged
    _req(repo)
    _commit(repo)
    repo.post("/changesets/switch", json={"branch": "main"})
    refused = repo.delete("/changesets/cs")
    assert refused.status_code == 409 and "not merged" in refused.json()["detail"]["message"]
    assert repo.post("/changesets/cs/merge", json={"reviewed_by": "ann"}).status_code == 200
    assert repo.get("/changesets").json()[0]["merged"] is True
    assert repo.delete("/changesets/cs").json() == {"deleted": "cs"}
    assert repo.get("/changesets").json() == []
    assert len(repo.get("/requirements").json()) == 1


def test_the_change_set_you_are_on_cannot_be_deleted(repo):
    repo.post("/changesets", json={"name": "cs"})
    assert repo.delete("/changesets/cs").status_code == 409
    assert repo.delete("/changesets/nope").status_code == 409


# --- version step (#426) ----------------------------------------------------------------------------

BEFORE = {"req_type": "functional", "title": "A", "content": {"description": "One.", "rationale": "Why"},
          "acceptance_criteria": [{"uid": "1", "text": "ok"}]}


@pytest.mark.parametrize("change,step", [
    ({"title": "B", "owner": "ann"}, "patch"),
    ({"content": {"description": "One.", "rationale": "Because"}}, "minor"),
    ({"content": {"description": "One.", "rationale": "Why", "notes": ""}}, "patch"),      # an empty field is no change
    ({"acceptance_criteria": []}, "minor"),
    ({"content": {"description": "Two.", "rationale": "Why"}}, "major"),
    ({"req_type": "story", "content": {"description": "Two.", "rationale": "Why"}}, "minor"),      # a story has no shall statement
])
def test_the_step_follows_what_changed(change, step):
    assert suggest(BEFORE, {**BEFORE, **change})["step"] == step


def test_the_step_is_measured_from_the_last_commit_and_takes_the_largest(repo):
    a, b = _req(repo, title="A"), _req(repo, title="B")
    assert repo.post("/git/version-step", json={"uids": [a["uid"]]}).json()["reason"].startswith("New")
    _commit(repo)
    repo.put(f"/requirements/{a['uid']}", json={"owner": "ann"})
    repo.put(f"/requirements/{b['uid']}", json={"content": {**b["content"], "description": "The system shall stop."}})
    got = repo.post("/git/version-step", json={"uids": [a["uid"], b["uid"], "file:products/x"]}).json()
    assert (got["step"], got["reason"], got["id"]) == ("major", "Statement changed", b["id"])
    assert [i["step"] for i in got["items"]] == ["patch", "major"]
    draft = {"content": {**a["content"], "rationale": "New reason"}}      # typed, not saved yet
    assert repo.post("/git/version-step", json={"uids": [a["uid"]], "draft": draft}).json()["step"] == "minor"


# --- suggested acceptance criteria (#439) -----------------------------------------------------------

def _texts(description, req_type="functional", title="T"):
    return [s["text"] for s in criteria.suggest(title, description, req_type)]


def test_suggestions_use_the_statement_and_not_a_fixed_template(client):
    r = client.post("/analysis/generate-ac", json={"title": "Rear light", "description": "The rear light shall be visible at 200 m in daylight."})
    texts = [s["text"] for s in r.json()["scenarios"]]
    assert texts[0].splitlines() == ["Given the rear light is in normal use", "When [what starts it]", "Then the rear light is visible at 200 m in daylight"]
    assert any("at 200 m" in t and "measured" in t for t in texts)
    assert "authenticat" not in " ".join(texts).lower()


@pytest.mark.parametrize("statement,given,when,then", [
    ("When power is applied, the sensor shall send its first reading within 2 seconds.",
     "the sensor is in normal use", "power is applied", "the sensor sends its first reading within 2 seconds"),
    ("When the uplink is down the gateway shall buffer readings for at least 24 h.",
     "the gateway is in normal use", "the uplink is down", "the gateway buffers readings for at least 24 h"),
    ("While the battery is below 10 %, settings shall not be lost.",
     "the battery is below 10 %", "[what starts it]", "settings are not lost"),
    ("The heater shall switch off if the door is open.",
     "the heater is in normal use", "the door is open", "the heater switches off"),
])
def test_condition_subject_and_response_go_where_they_belong(statement, given, when, then):
    assert _texts(statement)[0] == f"Given {given}\nWhen {when}\nThen {then}"


def test_types_differ_and_a_story_uses_its_own_words():
    assert "it is inspected" in _texts("The enclosure shall be at most 60 mm wide.", "constraint")[0]
    assert any("fault or misuse" in t for t in _texts("The pump shall stop.", "safety"))
    assert _texts("As a user, I want to see the history so that I trust the graphs.", "story") == [
        "Given I am a user\nWhen I see the history\nThen I trust the graphs"]


@pytest.mark.parametrize("description", ["", "The system shall...", "Some notes without a statement."])
def test_without_a_statement_there_is_an_outline_to_fill_in(description):
    assert _texts(description) == ["Given [the starting state]\nWhen [what happens]\nThen [the result that can be checked]"]


# --- decision ids (#442) ----------------------------------------------------------------------------

def test_decisions_are_numbered_in_order_and_a_number_is_not_used_twice(client):
    ids = [client.post("/decisions", json={"title": t}).json() for t in ("a", "b")]
    assert [d["id"] for d in ids] == ["DEC-001", "DEC-002"]
    client.delete(f"/decisions/{ids[1]['uid']}")
    assert client.post("/decisions", json={"title": "c"}).json()["id"] == "DEC-003"


def test_clones_that_share_a_remote_get_ids_that_cannot_clash(repo_root):
    (repo_root / ".groma" / "config.yaml").write_text("ids:\n  strategy: provisional\n")
    from groma.store import Store
    s = Store(repo_root)
    s.load()
    made = s.create_decision({"title": "a"})
    assert made["id"] == f"DEC-{made['uid'].replace('-', '')[-8:]}"


# --- filling a module (#443) ------------------------------------------------------------------------

@pytest.fixture
def module(client):
    client.post("/products", json={"id": "p1", "title": "One"})
    client.post("/modules", json={"id": "power", "title": "Power"})
    return "/modules/power"


def test_a_requirement_is_created_in_a_module(client, module, repo_root):
    r = client.post(f"{module}/requirements", json={"title": "Runs a year", "content": {"description": "The battery shall last a year."}})
    assert r.status_code == 201, r.text
    uid = r.json()["uid"]
    assert (repo_root / "requirements/modules/power" / f"{uid}.yaml").exists()
    assert not (repo_root / "requirements" / f"{uid}.yaml").exists()
    assert [x["uid"] for x in client.get(module).json()["requirements"]] == [uid]
    assert client.post(f"{module}/requirements", json={"title": "No statement"}).status_code == 422
    assert client.post(f"{module}/requirements", json={"title": "x", "req_type": "story", "content": {"description": "y"}}).status_code == 422
    assert _req(client)["id"] != r.json()["id"]      # the number is taken


def test_requirements_move_with_what_is_under_them_and_stay_in_their_product(client, module):
    parent = _req(client, title="P", product="p1")
    child = _req(client, title="C", parentId=parent["uid"])
    refused = client.post(f"{module}/requirements", json={"uids": [child["uid"]]})
    assert refused.status_code == 422 and parent["id"] in refused.json()["detail"]["message"]
    moved = client.post(f"{module}/requirements", json={"uids": [parent["uid"]]}).json()["moved"]
    assert sorted(moved) == sorted([parent["uid"], child["uid"]])
    assert client.get("/requirements").json() == []
    group = next(n for n in client.get("/products/p1/tree").json() if n.get("_is_module_group"))
    assert group["children"][0]["id"] == parent["id"] and group["children"][0]["children"][0]["id"] == child["id"]


def test_what_a_module_does_not_take(client, module):
    story = client.post("/requirements", json={"title": "S", "req_type": "story"}).json()
    assert client.post(f"{module}/requirements", json={"uids": [story["uid"]]}).status_code == 422
    assert client.post(f"{module}/requirements", json={"uids": ["nope"]}).status_code == 422
    assert client.post("/modules/nope/requirements", json={"uids": [story["uid"]]}).status_code == 422


# --- one count of requirements (#445) ---------------------------------------------------------------

def test_overview_metrics_grid_matrix_and_principles_count_the_same_requirements(client, module):
    for t in ("functional", "constraint"):
        _req(client, title=t, req_type=t, product="p1")
    for t in ("epic", "story", "issue"):
        client.post("/requirements", json={"title": t, "req_type": t, "product": "p1"})
    p = {"product": "p1"}
    assert client.get("/overview", params=p).json()["counts"]["requirements"] == 2
    assert client.get("/metrics", params=p).json()["totals"]["requirements"] == 2
    assert client.get("/traceability/grid", params=p).json()["all_requirements"] == 2
    assert client.get("/views/principles", params=p).json()["requirements"] == 2
    assert len(client.get("/products/p1/matrix").json()["requirements"]) == 2
