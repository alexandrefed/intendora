# ruff: noqa: F811  (the fixtures come from other test modules and are used by name)
"""Node `weight-palette-page` (part 2 of 2, load is test_weight_palette_at_load.py): Settings offers "Weight Lifts" and choosing it repaints.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.
Two files because the `browser` fixture of support_page_steps and the `pages` fixture of support_setup_app each start Playwright's sync API and cannot share a process.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_weight_palette_settings.py

DOM contract (the page only; the server half is in): the palette choice offers THREE options, role radio, named exactly `Ember to Meadow`,
`Sunrise to Sea`, `Weight Lifts`; the current one is aria-checked="true", the others "false"; tapping `Weight Lifts` sends exactly ONE
set_settings {palette: "weight"}, sets `<html data-palette="weight">` and repaints every square at once with no reload; choosing another palette
after it repaints to that one. Colours: design/tokens.json `weight-*`. The load behaviour is in the sibling file.
"""

import json
from pathlib import Path

import pytest
from support_page_steps import BROWSER
from support_setup_app import clean, eventually, pages, service, settings_of  # noqa: F401
from test_settings_rest import (  # noqa: F401
    SIZES,
    changed_on_settings,
    choose,
    key_of,
    open_settings,
    rgb,
    settled,
    squares,
    world,
)

pytestmark = [pytest.mark.browser, BROWSER]

TOKENS = json.loads((Path(__file__).resolve().parents[2] / "design" / "tokens.json").read_text())["colors"]
OPTIONS = ("Ember to Meadow", "Sunrise to Sea", "Weight Lifts")
KINDS = ("iu", "i", "u", "n")


def stored(palette):
    def seed(store):
        store.query("MATCH (s:Settings {key: 'settings'}) SET s.palette = $p RETURN s.key AS k", {"p": palette})

    return seed


def radios(p):
    return p.page.get_by_role("radio")


def open_palette(p):
    key = key_of(p, "Palette")
    if key.count():
        p.tap(key.first)
    settled(p)


@pytest.mark.parametrize("size", SIZES)
def test_settings_offers_three_palettes_named_as_the_server_names_them_with_the_current_one_marked(world, pages, size):
    url, _store, _ = world()
    p = pages(url, size=size)
    open_settings(p)
    open_palette(p)
    for name in OPTIONS:  # the must-allow twins (the two the page already offers) sit beside the new one
        p.expect(p.page.get_by_role("radio", name=name, exact=True).first).to_be_visible()
    marked = {n: p.page.get_by_role("radio", name=n, exact=True).first.get_attribute("aria-checked") for n in OPTIONS}
    assert marked == {"Ember to Meadow": "true", "Sunrise to Sea": "false", "Weight Lifts": "false"}, marked
    palette_options = [n for n in OPTIONS if p.page.get_by_role("radio", name=n, exact=True).count()]
    assert palette_options == list(OPTIONS)
    clean(p)


def test_the_current_mark_follows_a_stored_weight_palette(world, pages):
    url, store, _ = world()
    stored("weight")(store)
    p = pages(url)
    open_settings(p)
    open_palette(p)
    marked = {n: p.page.get_by_role("radio", name=n, exact=True).first.get_attribute("aria-checked") for n in OPTIONS}
    assert marked == {"Ember to Meadow": "false", "Sunrise to Sea": "false", "Weight Lifts": "true"}, marked


@pytest.mark.parametrize("size", SIZES)
def test_choosing_weight_lifts_sends_one_save_and_repaints_every_square_without_a_reload(world, pages, size):
    url, store, _ = world()
    ember = {k: rgb(TOKENS[f"ember-{k}"]) for k in KINDS}
    weight = {k: rgb(TOKENS[f"weight-{k}"]) for k in KINDS}
    sunrise = {k: rgb(TOKENS[f"sunrise-{k}"]) for k in KINDS}
    to_weight = {ember[k]: weight[k] for k in KINDS}
    p = pages(url, size=size)
    settled(p)
    before = squares(p)
    assert any(face in (ember["iu"], ember["i"], ember["u"]) for _, face in before), before
    p.page.evaluate("window.__same_document = true")
    events = changed_on_settings(store)
    open_settings(p)
    choose(p, "Palette", "Weight Lifts")
    assert eventually(lambda: str((settings_of(store) or {}).get("palette", "")) == "weight"), settings_of(store)
    assert [w["palette"] for w in p.writes("set_settings") if "palette" in w] == ["weight"], p.writes("set_settings")
    assert changed_on_settings(store) == events + 1
    assert p.page.evaluate("document.documentElement.dataset.palette") == "weight"
    p.tap(p.button("Back"))
    p.expect(p.page.get_by_role("heading", name="Settings", exact=True)).to_have_count(0)
    settled(p)
    assert p.page.evaluate("window.__same_document === true"), "the page was reloaded"
    after = squares(p)
    assert [n for n, _ in after] == [n for n, _ in before]
    changed = 0
    for (name, was), (_, now) in zip(before, after, strict=True):
        want = to_weight.get(was, was)
        assert now == want, (name, was, now, want)
        assert now not in sunrise.values() or now in ember.values(), (
            "a weight square drawn in a sunrise stop",
            name,
            now,
        )
        changed += now != was
    assert changed >= 1, "at least one square really repainted"
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    settled(p)
    assert squares(p) == after, "the choice survives a reload"
    clean(p)


def test_choosing_another_palette_after_weight_lifts_repaints_to_that_one_and_back_to_ember_clears_the_mark(
    world, pages
):
    url, store, _ = world()
    ember = {k: rgb(TOKENS[f"ember-{k}"]) for k in KINDS}
    sunrise = {k: rgb(TOKENS[f"sunrise-{k}"]) for k in KINDS}
    p = pages(url)
    settled(p)
    before = squares(p)
    open_settings(p)
    choose(p, "Palette", "Weight Lifts")
    choose(p, "Palette", "Sunrise to Sea")
    assert eventually(lambda: str((settings_of(store) or {}).get("palette", "")) == "sunrise"), settings_of(store)
    assert p.page.evaluate("document.documentElement.dataset.palette") == "sunrise"
    p.tap(p.button("Back"))
    settled(p)
    faces = {face for _, face in squares(p)}
    assert faces & set(sunrise.values()) and not faces & {rgb(TOKENS["weight-iu"])}, faces
    open_settings(p)
    choose(p, "Palette", "Ember to Meadow")
    assert eventually(lambda: str((settings_of(store) or {}).get("palette", "ember")) == "ember"), settings_of(store)
    assert p.page.evaluate("document.documentElement.dataset.palette || ''") in ("", "ember")
    p.tap(p.button("Back"))
    settled(p)
    assert squares(p) == before, "ember again: the first faces come back"
    assert ember["iu"] in {face for _, face in before}
