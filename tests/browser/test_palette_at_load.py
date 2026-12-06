"""Step 10f: the palette is painted at load from the day's header, with no request beyond the day read (Story 9.6; 6a3's rule "no second request at load"; 15a's "one note_shown is all the page sends"). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_palette_at_load.py

The palette is needed to paint, so it rides the page's one load read: the day's header carries `palette` (tests/service/test_header_palette.py). Pinned: with the Settings palette `sunrise` the page has `<html data-palette="sunrise">` and the
squares in the Sunrise to Sea stops once it has loaded, the only `/api/` requests at load are the day read (and the page's own `note_shown`, AD-21), and with the default `ember` nothing is set and the squares keep the Ember stops. At 390 and 1280.
"""

import json
import pathlib

import pytest
from support_page_steps import BROWSER, MONDAY, VIEWPORTS, Page, service

pytestmark = [pytest.mark.browser, BROWSER]

TOKENS = json.loads((pathlib.Path(__file__).resolve().parents[2] / "design" / "tokens.json").read_text())["colors"]
IU_SQUARE = '[data-view="overview"] [data-node="g-meals"]'  # an important and urgent Goal


def rgb(hexa):
    h = hexa.lstrip("#")
    return f"rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})"


def sunrise(store):
    store.query("MATCH (s:Settings {key: 'settings'}) SET s.palette = 'sunrise' RETURN s.key AS k")


def background(p):
    return p.page.eval_on_selector(IU_SQUARE, "e => getComputedStyle(e).backgroundColor")


def api_paths(p):
    from urllib.parse import urlsplit

    return [urlsplit(r.url).path for r in p.requests if urlsplit(r.url).path.startswith("/api/")]


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_with_sunrise_set_the_page_paints_sunrise_at_load_and_asks_for_nothing_but_the_day(browser, viewport):
    with service(clock=MONDAY, seed=sunrise) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.need(IU_SQUARE)
            assert p.poll(lambda: p.page.evaluate("document.documentElement.dataset.palette") == "sunrise"), (
                "the page did not apply the palette the day's header names"
            )
            assert p.poll(lambda: background(p) == rgb(TOKENS["sunrise-iu"])), (background(p), TOKENS["sunrise-iu"])
            p.settle()
            beyond = [
                x for x in api_paths(p) if x not in ("/api/day", "/api/ops/note_shown", "/api/signin-code")
            ]  # GR30: the one read of the sign-in code
            assert beyond == [], f"requests at load beyond the day read: {beyond}"
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_with_the_default_nothing_is_set_and_the_squares_keep_the_ember_stops_and_no_second_request_is_sent(
    browser, viewport
):
    with service(clock=MONDAY) as svc:  # the twin: no palette stored
        p = Page(browser, svc.url, viewport)
        try:
            p.need(IU_SQUARE)
            assert p.poll(lambda: background(p) == rgb(TOKENS["ember-iu"])), background(p)
            assert p.page.evaluate("document.documentElement.dataset.palette || ''") in ("", "ember")
            p.settle()
            beyond = [
                x for x in api_paths(p) if x not in ("/api/day", "/api/ops/note_shown", "/api/signin-code")
            ]  # GR30: the one read of the sign-in code
            assert beyond == [], f"requests at load beyond the day read: {beyond}"
        finally:
            p.close()
