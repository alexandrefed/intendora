# ruff: noqa: F811  (the fixture `browser` comes from support_page_steps and is used by name)
"""Node `weight-palette-page` (part 1 of 2, Settings is test_weight_palette_settings.py): the page paints "Weight Lifts" (palette id `weight`) at load like `sunrise`.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -p no:cacheprovider -n 2 tests/browser/test_weight_palette_at_load.py

The server half (branch fix/weight-and-icons) is in: PALETTES gains "weight": "Weight Lifts", set_settings accepts it, the day's header carries it.
The colour tokens exist (design/tokens.json `weight-*`, css/tokens.css `--weight-iu/-i/-u/-n/-end`, light and dark).

The DOM contract the builder implements, in the page only:
    at load        header.palette == "weight" -> `<html data-palette="weight">`; the squares are painted with the --weight-* tokens (the
                   stylesheet maps --ember-* onto --weight-* under :root[data-palette="weight"], as it does for "sunrise"), in dark too
    sunrise        unchanged: data-palette="sunrise", --sunrise-* stops; a stored palette the page does not know leaves nothing set (ember)
    Settings       the palette choice offers THREE options, role radio, named exactly `Ember to Meadow`, `Sunrise to Sea`, `Weight Lifts`
                   (the names the server sends in /api/settings/screen); the current one is aria-checked="true", the others "false"
    choosing       tapping `Weight Lifts` sends exactly ONE set_settings {palette: "weight"}, sets data-palette="weight" and repaints every
                   square at once with no reload (a marker set on `window` survives); choosing another palette after it repaints to that one
Criterion 3 (scripts/check_colours.py covers `weight`, light and dark, and passes) is already pinned by tests/unit/test_check_colours.py
(PALETTES includes weight; its weight cases pass on the current tokens), so it is not repeated here.
"""

import json
from pathlib import Path

import pytest
from support_page_steps import BROWSER, MONDAY, VIEWPORTS, Page, browser  # noqa: F401
from support_page_steps import service as served

pytestmark = [pytest.mark.browser, BROWSER]

TOKENS = json.loads((Path(__file__).resolve().parents[2] / "design" / "tokens.json").read_text())["colors"]
IU_SQUARE = '[data-view="overview"] [data-node="g-meals"]'  # an important and urgent Goal
OPTIONS = ("Ember to Meadow", "Sunrise to Sea", "Weight Lifts")
KINDS = ("iu", "i", "u", "n")


def rgb(hexa):
    h = hexa.lstrip("#")
    return f"rgb({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)})"


def stored(palette):
    def seed(store):
        store.query("MATCH (s:Settings {key: 'settings'}) SET s.palette = $p RETURN s.key AS k", {"p": palette})

    return seed


def background(p):
    return p.page.eval_on_selector(IU_SQUARE, "e => getComputedStyle(e).backgroundColor")


def attribute(p):
    return p.page.evaluate("document.documentElement.dataset.palette || ''")


# ================================================================ at load
@pytest.mark.parametrize("palette", ["sunrise", "weight"])
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_stored_palette_paints_at_load_with_its_own_stops(browser, viewport, palette):
    # `sunrise` is the must-allow twin of `weight`: a page that paints every palette in one colour set passes neither
    other = "weight" if palette == "sunrise" else "sunrise"
    with served(clock=MONDAY, seed=stored(palette)) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.need(IU_SQUARE)
            assert p.poll(lambda: attribute(p) == palette), attribute(p)
            assert p.poll(lambda: background(p) == rgb(TOKENS[f"{palette}-iu"])), (background(p), palette)
            assert background(p) != rgb(TOKENS[f"{other}-iu"])
        finally:
            p.close()


def test_the_weight_stops_are_painted_in_dark_too(browser):
    with served(clock=MONDAY, seed=stored("weight")) as svc:
        p = Page(browser, svc.url)
        try:
            p.page.emulate_media(color_scheme="dark")
            p.page.reload()
            p.need(IU_SQUARE)
            assert p.poll(lambda: background(p) == rgb(TOKENS["weight-iu-dark"])), (
                background(p),
                TOKENS["weight-iu-dark"],
            )
        finally:
            p.close()


def test_a_palette_the_page_does_not_know_sets_nothing_and_the_ember_stops_stay(browser):
    with served(clock=MONDAY, seed=stored("weights")) as svc:
        p = Page(browser, svc.url)
        try:
            p.need(IU_SQUARE)
            assert p.poll(lambda: background(p) == rgb(TOKENS["ember-iu"])), background(p)
            assert attribute(p) in ("", "ember"), attribute(p)
        finally:
            p.close()
