"""#396: every CSS custom property the UI uses is defined, so no panel loses its colours in either theme."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import check_css_vars as css  # noqa: E402


def test_every_css_variable_used_by_the_ui_is_defined():
    assert css.undefined_uses() == {}


def test_an_undefined_variable_is_reported(tmp_path, monkeypatch):
    (tmp_path / "a.css").write_text(":root { --known: red; }\n.x { color: var(--known); border-color: var(--nope, #000); }\n")
    monkeypatch.setattr(css, "UI_SRC", tmp_path)
    monkeypatch.setattr(css, "ROOT", tmp_path)
    assert list(css.undefined_uses()) == ["--nope"]
