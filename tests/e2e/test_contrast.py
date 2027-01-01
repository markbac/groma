"""Badges, filter counts and status buttons can be read in light and dark mode: at least 4.5:1 (#449)."""

import pytest

from .helpers import open_app, seed_tree, select_item

WORST = """() => {
  const ctx = Object.assign(document.createElement('canvas'), { width: 1, height: 1 }).getContext('2d', { willReadFrequently: true });
  const rgba = (c) => { ctx.clearRect(0, 0, 1, 1); ctx.fillStyle = c; ctx.fillRect(0, 0, 1, 1); const d = ctx.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3]));
  const lum = (c) => { const [r, g, b] = c.map(v => (v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const found = [...document.querySelectorAll('.badge, .nav-badge, .tbds-filter-tab, .wf-transition-btn, .wf-current-state, .ins-pill')]
    .filter(e => e.offsetWidth && e.textContent.trim());
  return found.map(e => {
    const layers = []; for (let n = e; n; n = n.parentElement) layers.push(rgba(getComputedStyle(n).backgroundColor));
    const back = layers.reverse().reduce((under, c) => over(c, under), [255, 255, 255]);
    const [x, y] = [lum(over(rgba(getComputedStyle(e).color), back)), lum(back)];
    return [Math.round(100 * (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05)) / 100, e.className, e.textContent.trim()];
  }).sort((a, b) => a[0] - b[0]);
}"""


@pytest.mark.parametrize("mode", ["light", "dark"])
def test_small_coloured_text_is_readable(page, mode):
    seed_tree(page.server)
    page.server.post("/decisions", {"title": "Which radio?", "product": "p1"}, expect=None)
    open_app(page)
    page.evaluate("mode => NT.set({ mode })", mode)
    select_item(page, "TH-001")
    page.locator(".wf-transition-btn").first.wait_for()
    for scheme in ("blue", "lavender", "seafoam", "chalk"):
        page.evaluate("scheme => NT.set({ scheme })", scheme)
        page.wait_for_timeout(250)     # colours fade in
        measured = page.evaluate(WORST)
        assert len(measured) > 3
        assert measured[0][0] >= 4.5, (scheme, measured[:4])
