"""The ``req init demo`` data: a product family that uses every feature, not a thin sample."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
from click.testing import CliRunner
from fastapi.testclient import TestClient

from groma.api import create_app
from groma.cli import cli
from groma.features import visuals
from groma.store import Store

DELIVERY = ("theme", "initiative", "epic", "feature", "story", "task", "bug", "spike", "issue")
TRIAGE_OUTCOMES = {"reported", "in_triage", "needs_info", "user_error", "duplicate", "not_reproducible", "closed"}


@pytest.fixture(scope="module")
def root(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("family")
    result = CliRunner().invoke(cli, ["init", "demo", "--repo", str(path)])
    assert result.exit_code == 0, result.output
    return path


@pytest.fixture(scope="module")
def store(root) -> Store:
    s = Store(root)
    s.load()
    return s


@pytest.fixture(scope="module")
def client(root) -> TestClient:
    return TestClient(create_app(root))


def test_it_is_a_family_with_plenty_of_every_kind_of_item(store):
    kinds = Counter(r["req_type"] for r in store.requirement_map().values())
    assert len(store.product_map()) >= 7
    assert kinds["theme"] >= 3 and kinds["initiative"] >= 8 and kinds["epic"] >= 12 and kinds["feature"] >= 8
    assert kinds["story"] >= 60 and kinds["task"] >= 30 and kinds["bug"] >= 5 and kinds["spike"] >= 4 and kinds["issue"] >= 8
    assert sum(n for t, n in kinds.items() if t not in DELIVERY) >= 240
    assert len([d for d in store.decision_map().values() if d.get("status") != "proposed"]) >= 12
    assert len(store.pending_decisions()) >= 12
    assert not [d for d in store.decision_map().values() if d.get("type") == "tbd"]


def test_the_repository_validates_cleanly_with_and_without_the_rules(root):
    for args in (["validate"], ["validate", "--rules"]):
        result = CliRunner().invoke(cli, [*args, "--repo", str(root)])
        assert result.exit_code == 0, result.output
        assert "Errors" not in result.output


def test_every_status_move_is_a_legal_step_and_dates_run_forward(store):
    for r in store.requirement_map().values():
        # An issue converted by triage followed the triage workflow, then its new type's (#379).
        workflow = store.get_workflow_for_type("issue" if r.get("converted_from") else r["req_type"])
        current, dates = workflow.initial, [h["date"] for h in r["history"]]
        assert dates == sorted(dates), r["id"]
        for h in r["history"]:
            if h.get("summary", "").startswith("Converted from issue"):
                workflow = store.get_workflow_for_type(r["req_type"])
                current = workflow.initial
                continue
            if h.get("status_to"):
                assert h["status_from"] == current, r["id"]
                assert h["status_to"] in workflow.transitions[current], (r["id"], current, h["status_to"])
                current = h["status_to"]
        assert current == r["status"], r["id"]


def test_issues_cover_every_triage_outcome_and_defects_come_from_issues(store):
    issues = [r for r in store.requirement_map().values() if r["req_type"] == "issue"]
    assert {i["status"] for i in issues} >= TRIAGE_OUTCOMES
    converted = [r for r in store.requirement_map().values() if (r.get("converted_from") or {}).get("type") == "issue"]
    defects = [r for r in converted if r["req_type"] == "bug"]
    assert len(defects) >= 3 and all(r.get("parentId") for r in defects)
    assert all(r["converted_from"]["id"] in r["aliases"] for r in converted)
    assert any(r["req_type"] == "story" for r in converted)


def test_sprints_gates_and_the_planned_work_line_up(store):
    from groma.iterations import IterationStore
    iterations = {i["id"]: i for i in IterationStore(store.root).load_iterations()}
    assert [iterations[f"sprint-0{n}"]["status"] for n in range(1, 6)] == ["completed"] * 3 + ["active", "planned"]
    assert any(i["methodology"] == "waterfall" for i in iterations.values())
    used = {r["iteration"] for r in store.requirement_map().values() if r.get("iteration")}
    assert used and used <= set(iterations)


def test_a_story_was_forced_closed_with_a_reason(store):
    forced = [r for r in store.requirement_map().values() if (r.get("attributes") or {}).get("forced")]
    assert forced and forced[0]["attributes"]["forced"]["reason"]


def test_decisions_have_lineage_and_no_open_questions_are_left_as_tbds(store):
    decisions = store.decision_map()
    assert any(d.get("superseded_by") for d in decisions.values())
    assert any(d.get("in_progress") for d in decisions.values() if d.get("status") == "proposed")
    assert {d["status"] for d in decisions.values()} == {"accepted", "proposed", "rejected", "superseded"}
    assert not any(str(d.get("id", "")).startswith("TBD-") or d.get("aliases") for d in decisions.values())
    # Requirement text names decisions by their DEC id; every marker resolves.
    markers = [m for r in store.requirement_map().values() for m in store.decision_markers(r)]
    assert len(markers) >= 10 and all(m in decisions for m in markers)


def test_principles_are_placed_and_cited(store):
    heat = visuals.principle_heatmap(store)
    assert heat["principles"] >= 100 and 0 < heat["uncited"] < heat["principles"]
    assert len(heat["areas"]) >= 5


def test_collaboration_data_exists(store, root):
    from groma.automation import AutomationEngine
    from groma.features import reviews
    assert len(list((root / "comments").glob("*/*.yaml"))) >= 8
    assert len(reviews.list_requests(store)) >= 8
    assert len(store.list_filter_presets()) >= 4
    assert len(AutomationEngine(root).load_rules(include_defaults=False)) >= 3
    assert any(store.list_attachments(uid) for uid in store.requirement_map())


@pytest.mark.parametrize("path", [
    "/views/hierarchy", "/views/type-structure", "/views/coverage", "/views/flow", "/views/decisions",
    "/views/principles", "/traceability/grid?columns=tests", "/traceability/grid?columns=modules", "/roadmap/board",
    "/kanban", "/iterations",
])
def test_the_views_answer_with_data(client, path):
    response = client.get(path)
    assert response.status_code == 200, response.text


def test_the_completed_sprints_burn_up_to_done_and_the_flow_shows_stuck_work(client):
    for n in (1, 2, 3):
        body = client.get(f"/views/burnup/sprint-0{n}").json()
        assert body["items"] >= 5 and body["done"] >= body["scope"] * 0.8
    flow = client.get("/views/flow").json()
    stuck = sum(s["stuck_count"] for w in flow["workflows"] for s in w["states"])
    assert stuck >= 3


def test_each_product_scopes_to_its_own_part_of_the_family(client):
    totals = {p: client.get(f"/views/hierarchy?product={p}").json()["total"]
              for p in ("env-sensor-v1", "thread_gateway", "cloud_platform", "companion_app")}
    assert all(t >= 30 for t in totals.values())
    assert totals["env-sensor-v1"] > totals["thread_gateway"]


# --- representative of what Groma does (requirement depth, variants, modules, evidence, history) -----------------

def _depths(store: Store, product: str) -> Counter:
    depths: Counter = Counter()

    def walk(node: dict, d: int) -> None:
        if not node.get("_is_module_group") and node.get("req_type") not in DELIVERY:
            depths[d] += 1
        for c in node.get("children", []):
            walk(c, d + (0 if node.get("_is_module_group") else 1))
    for n in store.build_tree(product):
        walk(n, 0)
    return depths


@pytest.mark.parametrize("product", ["env-sensor-v1", "thread_gateway", "cloud_platform", "companion_app"])
def test_every_product_breaks_requirements_down_at_least_three_levels_below_its_need(store, product):
    assert max(_depths(store, product)) >= 3, _depths(store, product)


@pytest.mark.parametrize("product", ["sensor_lite", "sensor_pro", "sensor_industrial"])
def test_variants_have_requirements_of_their_own_as_well_as_modules(store, product):
    tree = store.build_tree(product)
    own = [n for n in tree if not n.get("_is_module_group")]
    modules = [n for n in tree if n.get("_is_module_group")]
    assert own and own[0]["children"] and any(c["children"] for c in own[0]["children"])
    assert modules and all(m["children"] for m in modules), "every included module has requirements"


def test_modules_are_trees_and_products_fill_in_their_placeholders(store):
    for mod_id, reqs in store.module_requirements.items():
        assert reqs, mod_id
        assert any(r.get("parentId") for r in reqs.values()), f"{mod_id} has no child requirements"
    by_id = lambda p: {r["id"]: r for r in store.resolved_requirements(p).values()}  # noqa: E731
    lite, ind = by_id("sensor_lite"), by_id("sensor_industrial")
    assert "0.5" in lite["MOD-SNS-001-1"]["content"]["description"]
    assert "0.2" in ind["MOD-SNS-001-1"]["content"]["description"]
    assert not any("{{" in r["content"]["description"] for p in ("sensor_lite", "sensor_pro", "sensor_industrial")
                   for r in by_id(p).values())
    assert ind["MOD-SEC-004"]["priority"] == "critical"                         # an override
    assert lite["MOD-SNS-003"]["priority"] == "low"                             # an overlay


def test_evidence_looks_like_a_running_project(store):
    reqs = [r for r in store.requirement_map().values() if r["req_type"] not in DELIVERY]
    verification = Counter(r["verification"]["status"] for r in reqs)
    assert verification["passed"] >= 40 and verification["failed"] >= 3 and verification["in_progress"] >= 3
    assert all(r["safety_related"] and r.get("safety_classification") for r in reqs if r["req_type"] == "safety")
    work = Counter(r["implementation"]["status"] for r in store.requirement_map().values() if r["req_type"] in DELIVERY)
    assert work["implemented"] >= 20 and work["in_progress"] >= 5
    assert sum(1 for r in store.requirement_map().values() if r.get("tags")) >= 100


def test_in_a_git_repository_the_demo_has_a_baseline_a_later_change_and_an_open_change_set(tmp_path):
    import subprocess
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    result = CliRunner().invoke(cli, ["init", "demo", "--repo", str(tmp_path)])
    assert result.exit_code == 0, result.output
    git = lambda *a: subprocess.run(["git", *a], cwd=tmp_path, capture_output=True, text=True).stdout  # noqa: E731
    assert git("tag", "--list", "baseline/*").split() == ["baseline/R1.0-requirements-freeze"]
    assert git("branch", "--list", "changeset/*").strip().endswith("changeset/gateway-capacity-100")
    assert git("status", "--porcelain") == "" and git("rev-list", "--count", "HEAD").strip() == "2"
    assert git("diff", "--name-only", "baseline/R1.0-requirements-freeze", "HEAD").strip()   # the change after it
