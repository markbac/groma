#!/usr/bin/env python3
"""Check that every CSS custom property the UI uses is defined (#396).

A ``var(--name)`` with no ``--name:`` anywhere in the UI's CSS falls back to nothing (or to a colour that
only suits one theme), so a panel loses its border or background. Uses with a fallback,
``var(--name, #fff)``, are allowed. Properties set at run time from JavaScript (``style.setProperty``
or a ``'--name':`` style key) count as defined.

    python scripts/check_css_vars.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UI_SRC = ROOT / "src" / "reqtool" / "ui" / "src"
# The Neutralino UI kit, loaded from index.html: it defines the --nt-* tokens the app's aliases point at.
UI_KIT_CSS = ROOT / "src" / "reqtool" / "ui" / "public" / "nt" / "nt.css"

_USE = re.compile(r"var\(\s*(--[A-Za-z0-9_-]+)\s*(,)?")
_CSS_DEF = re.compile(r"(--[A-Za-z0-9_-]+)\s*:")
_JS_DEF = re.compile(r"""(?:setProperty\(\s*['"]|['"])(--[A-Za-z0-9_-]+)['"]\s*[,:]""")


def defined() -> set[str]:
    names: set[str] = set()
    for path in [*UI_SRC.rglob("*.css"), *([UI_KIT_CSS] if UI_KIT_CSS.exists() else [])]:
        names.update(_CSS_DEF.findall(path.read_text(encoding="utf-8")))
    for path in list(UI_SRC.rglob("*.js")) + list(UI_SRC.rglob("*.jsx")):
        names.update(_JS_DEF.findall(path.read_text(encoding="utf-8")))
    return names


def undefined_uses() -> dict[str, list[str]]:
    """``{"--name": ["file:line", ...]}`` for every use without a definition or a fallback."""
    known = defined()
    found: dict[str, list[str]] = {}
    for path in sorted(list(UI_SRC.rglob("*.css")) + list(UI_SRC.rglob("*.js")) + list(UI_SRC.rglob("*.jsx"))):
        if "test" in path.relative_to(UI_SRC).parts:
            continue
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for m in _USE.finditer(line):
                name, has_fallback = m.group(1), m.group(2)
                if name not in known:  # a fallback is usually a colour for one theme only
                    found.setdefault(name, []).append(f"{path.relative_to(ROOT).as_posix()}:{n}")
    return found


if __name__ == "__main__":
    missing = undefined_uses()
    for name, places in sorted(missing.items()):
        print(f"{name} is not defined; used at {', '.join(places[:5])}{' ...' if len(places) > 5 else ''}")
    print("css-vars: OK" if not missing else f"css-vars: {len(missing)} undefined variable(s)")
    sys.exit(1 if missing else 0)
