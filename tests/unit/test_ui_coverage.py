"""QA-04: every API operation is classified in ui-coverage.yaml, and the classification matches the UI source."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import check_ui_coverage as cov  # noqa: E402


def test_every_operation_is_classified_and_classifications_are_current():
    assert cov.problems() == []


def test_an_unclassified_operation_is_reported(monkeypatch):
    real = cov.load_coverage()
    trimmed = {k: v for k, v in real.items() if k != "GET /requirements"}
    monkeypatch.setattr(cov, "load_coverage", lambda: trimmed)
    assert "unclassified operation: GET /requirements" in cov.problems()


def test_a_stale_entry_is_reported(monkeypatch):
    real = dict(cov.load_coverage())
    real["GET /no/such/route"] = {"status": "backend-only", "reason": "x"}
    monkeypatch.setattr(cov, "load_coverage", lambda: real)
    assert any("does not exist" in p for p in cov.problems())


def test_a_method_only_defined_in_api_js_is_not_a_call(tmp_path, monkeypatch):
    """#392: a method in api.js counts only when a component uses it."""
    (tmp_path / "api.js").write_text(
        "const get = (p) => request('GET', p);\n"
        "export const api = {\n"
        "  things: {\n"
        "    list: () => get('/things'),\n"
        "    gaps: () => get('/things/gaps'),\n"
        "  },\n"
        "  health: () => get('/health'),\n"
        "};\n", encoding="utf-8")
    (tmp_path / "Comp.jsx").write_text("api.things.list().then(show);\n", encoding="utf-8")
    monkeypatch.setattr(cov, "UI_SRC", tmp_path)
    assert cov.ui_calls() == {("GET", "/things")}

