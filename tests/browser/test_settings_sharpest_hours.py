"""Excellence brief 5, page half: Settings gains the row `Sharpest hours`, right after `The time I can give each day`, with a choice of five.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -p no:cacheprovider tests/browser/test_settings_sharpest_hours.py

The DOM contract fixed here (it mirrors the daily-time row of slice 10f, `features/settings_rest.js`: a `choiceKey` and a `pick` sheet):
    the row        a key (role button) whose accessible name starts with the title `Sharpest hours` followed by its value, the server's
                   `sharpest_hours_label` (`Not set` until one is chosen); it is the button right after the daily-time key in document order
    the sheet      tapping the key opens a dialog whose options are tiles (role radio, named exactly by the server's label), in the order of
                   the server's `sharpest_hours_choices`: Morning, Midday, Afternoon, Evening, It varies; the current one has aria-checked="true",
                   the others "false"; there is no sixth tile (no clear/none): the daily-time sheet has none, so none is invented (derived)
    a choice       tapping a tile closes the sheet and sends exactly ONE POST /api/ops/set_settings with the body {"sharpest_hours": "<id>"} and
                   nothing else in it; tapping the tile that is already current sends nothing; the key then shows the new label with no reload
    the words      every word but the title comes from the served screen (`sharpest_hours_label`, `sharpest_hours_choices`), none is hard-coded
    the touch      the key and each of the five tiles are at least 44 px tall at 390 and 1280
"""

import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
import support_setup_app
from support_setup_app import (
    BROWSER,
    DESKTOP,
    PHONE,
    clean,
    eventually,
    settings_of,
)

from conftest import DEMO, mod

pytestmark = [pytest.mark.browser, BROWSER]

service = support_setup_app.service  # the fixtures, by name
pages = support_setup_app.pages

TZ = ZoneInfo("Europe/Lisbon")
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
TITLE = "Sharpest hours"
DAILY = "The time I can give each day"
CHOICES = [
    ("morning", "Morning"),
    ("midday", "Midday"),
    ("afternoon", "Afternoon"),
    ("evening", "Evening"),
    ("it varies", "It varies"),
]


def build(path):
    store = mod("store").open_store(str(path))
    mod("loader").load_grid(store, json.loads(DEMO.read_text()), now=NOW)
    mod("schema").ensure(store)
    return store


@pytest.fixture
def world(service):
    def make():
        url, store, _ = service(build, now=NOW)
        return url, store

    return make


def settled(p):
    p.page.wait_for_function("() => document.getAnimations().length === 0")


def open_settings(p):
    p.tap(p.button("Menu"))
    p.tap(
        p.page.get_by_role("button", name="Settings", exact=True)
        .or_(p.page.get_by_role("link", name="Settings", exact=True))
        .or_(p.page.get_by_role("menuitem", name="Settings", exact=True))
    )
    p.expect(p.page.get_by_role("heading", name="Settings", exact=True)).to_be_visible()
    settled(p)


def key_of(p, label):
    return p.page.get_by_role("button", name=re.compile(rf"^{re.escape(label)}(\s|$)"))


def open_sheet(p, label):
    p.tap(key_of(p, label).first)
    p.expect(p.page.get_by_role("radio").first).to_be_visible()
    settled(p)


def tile_names(p):
    return [t.strip() for t in p.page.get_by_role("radio").all_inner_texts()]


def tile(p, label):
    return p.page.get_by_role("radio", name=label, exact=True)


def sent(p):
    """Every set_settings body, less the page's own idempotency_key."""
    return [{k: v for k, v in w.items() if k != "idempotency_key"} for w in p.writes("set_settings")]


def sharpest_writes(p):
    return [w for w in sent(p) if "sharpest_hours" in w]


def stored(store):
    return (settings_of(store) or {}).get("sharpest_hours")


# ---------------------------------------------------------------- the row, where it sits, what it says first
@pytest.mark.parametrize("size", SIZES)
def test_the_sharpest_hours_row_sits_right_after_the_daily_time_row_and_says_not_set(world, pages, size):
    url, store = world()
    p = pages(url, size=size)
    open_settings(p)
    p.expect(key_of(p, TITLE).first).to_be_visible()
    p.expect(key_of(p, TITLE).first).to_contain_text("Not set")
    names = [n.strip() for n in p.page.get_by_role("button").all_inner_texts()]
    daily = next(i for i, n in enumerate(names) if n.startswith(DAILY))
    assert names[daily + 1].startswith(TITLE), names[daily : daily + 3]
    assert stored(store) is None
    assert sharpest_writes(p) == [], "opening the screen writes nothing"
    clean(p)


# ---------------------------------------------------------------- the sheet offers exactly the five, in order, the current one marked
@pytest.mark.parametrize("size", SIZES)
def test_the_sheet_offers_exactly_the_five_choices_in_order_with_none_marked_at_first(world, pages, size):
    url, _store = world()
    p = pages(url, size=size)
    open_settings(p)
    open_sheet(p, TITLE)
    assert tile_names(p)[-5:] == [label for _id, label in CHOICES], tile_names(p)
    group = p.page.get_by_role("radiogroup", name=TITLE)
    p.expect(group.get_by_role("radio")).to_have_count(5)
    p.expect(group.locator('[role=radio][aria-checked="true"]')).to_have_count(0)
    assert sharpest_writes(p) == [], "opening the sheet writes nothing"


def test_the_current_choice_is_the_one_marked_when_the_sheet_is_opened_again(world, pages):
    url, _store = world()
    p = pages(url)
    open_settings(p)
    open_sheet(p, TITLE)
    p.tap(tile(p, "Evening"))
    p.expect(key_of(p, TITLE).first).to_contain_text("Evening")
    settled(p)
    open_sheet(p, TITLE)
    marked = p.page.locator('[role=radio][aria-checked="true"]')
    p.expect(marked).to_have_count(1)
    p.expect(marked.first).to_have_text("Evening")


# ---------------------------------------------------------------- a choice saves at once, once, with nothing else
@pytest.mark.parametrize(("id_", "label"), CHOICES, ids=[c[0] for c in CHOICES])
def test_choosing_one_sends_exactly_one_set_settings_and_the_row_shows_it_without_reload_and_after_one(
    world, pages, id_, label
):
    url, store = world()
    p = pages(url)
    open_settings(p)
    open_sheet(p, TITLE)
    p.tap(tile(p, label))
    p.expect(key_of(p, TITLE).first).to_contain_text(label)
    assert eventually(lambda: stored(store) == id_), settings_of(store)
    assert sent(p) == [{"sharpest_hours": id_}], sent(p)
    assert p.page.get_by_role("button", name=re.compile(r"^Save\b")).count() == 0
    p.page.reload()
    p.page.wait_for_load_state("networkidle")
    open_settings(p)
    p.expect(key_of(p, TITLE).first).to_contain_text(label)
    clean(p)


def test_tapping_the_choice_already_made_sends_nothing_while_a_different_one_sends_one(world, pages):
    url, store = world()
    p = pages(url)
    open_settings(p)
    open_sheet(p, TITLE)
    p.tap(tile(p, "Morning"))
    assert eventually(lambda: stored(store) == "morning")
    settled(p)
    open_sheet(p, TITLE)
    p.tap(tile(p, "Morning"))
    settled(p)
    assert len(sharpest_writes(p)) == 1, sharpest_writes(p)
    open_sheet(p, TITLE)
    p.tap(tile(p, "Afternoon"))
    assert eventually(lambda: stored(store) == "afternoon")
    assert [w["sharpest_hours"] for w in sharpest_writes(p)] == ["morning", "afternoon"]


# ---------------------------------------------------------------- the words come from the server
def test_the_words_on_the_row_and_in_the_sheet_are_the_ones_the_server_serves(world, pages):
    url, _store = world()
    p = pages(url)

    def reword(route):
        response = route.fetch()
        body = response.json()
        screen = body.get("screen", body)
        screen["sharpest_hours_label"] = "Nothing chosen yet"
        screen["sharpest_hours_choices"] = [{"id": i, "label": f"Zz {label}"} for i, label in CHOICES]
        route.fulfill(
            response=response, body=json.dumps(body), headers={**response.headers, "content-type": "application/json"}
        )

    p.page.route("**/api/settings/screen", reword)
    open_settings(p)
    p.expect(key_of(p, TITLE).first).to_contain_text("Nothing chosen yet")
    open_sheet(p, TITLE)
    assert tile_names(p)[-5:] == [f"Zz {label}" for _i, label in CHOICES], tile_names(p)


# ---------------------------------------------------------------- the touch
@pytest.mark.parametrize("size", SIZES)
def test_the_key_and_the_five_tiles_are_at_least_44_px_tall(world, pages, size):
    url, _store = world()
    p = pages(url, size=size)
    open_settings(p)
    key_height = key_of(p, TITLE).first.evaluate("(e) => e.getBoundingClientRect().height")
    assert key_height >= 44, key_height
    open_sheet(p, TITLE)
    heights = (
        p.page.get_by_role("radiogroup", name=TITLE)
        .get_by_role("radio")
        .evaluate_all("(els) => els.map(e => e.getBoundingClientRect().height)")
    )
    assert len(heights) == 5 and all(h >= 44 for h in heights), heights


# ---------------------------------------------------------------- must-allow: the daily time row is unchanged and still works
def test_the_daily_time_row_still_offers_its_own_choices_and_saves_alone(world, pages):
    url, store = world()
    p = pages(url)
    open_settings(p)
    p.expect(key_of(p, DAILY).first).to_be_visible()
    open_sheet(p, DAILY)
    names = tile_names(p)
    assert "1 hour" in names and not set(names) & {label for _i, label in CHOICES}, names
    p.tap(tile(p, "1 hour"))
    p.expect(key_of(p, DAILY).first).to_contain_text("1 hour")
    assert eventually(lambda: (settings_of(store) or {}).get("daily_time") not in (None, ""))
    assert [list(w) for w in sent(p)] == [["daily_time"]], sent(p)
    assert stored(store) is None


def test_choosing_a_sharpest_hours_leaves_the_daily_time_as_it_was(world, pages):
    url, store = world()
    p = pages(url)
    open_settings(p)
    before = (settings_of(store) or {}).get("daily_time")
    open_sheet(p, TITLE)
    p.tap(tile(p, "Midday"))
    assert eventually(lambda: stored(store) == "midday")
    assert (settings_of(store) or {}).get("daily_time") == before
    p.expect(key_of(p, DAILY).first).to_be_visible()
