"""No neighbour card ever covers any part of the main card, and the card's one key and its More key are whole, in view and the topmost thing at their centre, at 390x844 (touch), 1280x800 and 1440x900.
BROWSER TEST MACHINE ONLY. Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_card_keys_never_covered.py
The cards are opened on the project's own demo grid (it has long words in its Milestones), one of each kind that carries a key."""

import pytest
import support_visual_walk as vw
from support_page_steps import BROWSER

pytestmark = [pytest.mark.browser, BROWSER]
SIZES = {"phone": vw.PHONE, "desktop-1280": vw.DESKTOP, "desktop-1440": {"width": 1440, "height": 900}}
NODES = ["g-released", "g-store", "m-load", "m-walk", "q-step1", "s-mockups", "h-record"]

MEASURE = """() => {
  const d = document.querySelector('[role="dialog"]');
  const r = d.getBoundingClientRect();
  const inner = d.querySelector('.in').getBoundingClientRect();
  const out = {covered: [], keys: []};
  for (const n of document.querySelectorAll('.cardlayer .nbr')) {
    const b = n.getBoundingClientRect();
    if (b.width && b.height && b.left < r.right - 0.5 && b.right > r.left + 0.5 && b.top < r.bottom - 0.5 && b.bottom > r.top + 0.5) out.covered.push(n.dataset.area || 'inside');
  }
  for (const sel of ['[data-primary]', '[data-more]']) {
    const k = d.querySelector(sel);
    if (!k) continue;
    const b = k.getBoundingClientRect();
    const at = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
    const whole = b.top >= inner.top - 0.5 && b.bottom <= inner.bottom + 0.5 && b.top >= -0.5 && b.bottom <= innerHeight + 0.5;
    out.keys.push({sel, whole, top: Math.round(b.top), bottom: Math.round(b.bottom), inTop: Math.round(inner.top), inBottom: Math.round(inner.bottom), hit: !!at && (at === k || k.contains(at))});
  }
  return out;
}"""


@pytest.fixture(scope="module")
def browser():
    from playwright import sync_api

    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.mark.parametrize("size", list(SIZES))
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_neighbour_covers_the_card_and_its_keys_are_whole(browser, size, scheme):
    bad = []
    with vw.demo_service("build") as url:
        p = vw.WalkPage(browser, url, SIZES[size], scheme)
        for node in NODES:
            vw.go_home(p)
            p.open_panel(node)
            p.page.wait_for_timeout(700)
            got = p.page.evaluate(MEASURE)
            if got["covered"]:
                bad.append(f"{node}: neighbour cards over the card: {got['covered']}")
            for k in got["keys"]:
                if not (k["whole"] and k["hit"]):
                    bad.append(f"{node}: {k}")
        p.close()
    assert not bad, "\n".join(bad)
