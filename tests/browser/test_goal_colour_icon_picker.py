"""A Goal's colour and icon are chosen from its panel. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_goal_colour_icon_picker.py

Source: DESIGN.md (Red, and goal colours: "A Goal keeps its own colour wherever it appears"; Icons: "an icon the person picks during setup,
proposed from its title ... The person can always pick another goal icon"), the server's `edit_node` (it stores `colour` as #RRGGBB and `icon`
as a name, and clears either with null), the research note on common goals (69 goal titles, each with one icon of the 85).

The DOM contract (chosen here, derived; the words are the key's):
  * In a Goal's panel one key `[role="dialog"] button[data-action="colour_icon"]` reads `Colour and icon`. No other type's panel
    (Milestone, Quest, Step, Habit) has it. It opens the picker.
  * The picker is one element `[data-picker="colour-icon"]` that is a `[role="dialog"]` or sits inside one (it may replace the panel's
    rows or be a second sheet). It holds, as `button`s each with a non-empty `aria-label`:
      - swatches `button[data-colour="#RRGGBB"]`, exactly the eight #7A1E64 #1E4F75 #0E7C6B #B5442C #6B4FA3 #2F6E3A #A8326E #33506B, and
        one `button[data-colour="default"]` (its `aria-label` says "default") for the goal-default colour;
      - one `button[data-icon="<name>"]` for each of the 85 goal icons of `icons.js` (the nine type icons are not offered), its `aria-label`
        the icon's name in words;
      - `button[data-action="cancel_colour_icon"]` reading `Cancel`.
    The current choice carries `aria-pressed="true"` (a Goal with no colour: the default key; a Goal with no icon: no icon key).
  * The icon suggested from the Goal's title is the one icon button with `data-suggested="true"`, and its `aria-label` contains the word
    `suggested`. A title that is exactly one of the research note's 69 goal titles (any case) is suggested that goal's icon ("Cook at home"
    is `cooking-pot`, "Sleep 7 to 8 hours" is `bed`); any other title has at most one suggested icon. Suggesting writes nothing.
  * A press on a swatch or an icon sends exactly ONE `edit_node` for the Goal: `node_id`, an integer `version`, a string `idempotency_key`
    and `fields` holding only `colour` (`#RRGGBB`, upper or lower case) or only `icon` (the name); the default key sends `{"colour": null}`.
    Nothing else is written by opening, cancelling or pressing Escape. The press may close the picker or leave it open: the tests do not say.
  * The Goal's squares repaint at once, all of them (a related Goal has two: its ring square and its block's centre): the square's
    `--goal` custom property is the colour (as square.js sets it today) and the icon paints the icon's `icons.js` paths.
  * Room for a later slice: the picker may also hold a `button[data-action="use_photo"]`; no test counts the picker's other buttons.
  * Every key of the picker, and the panel's key, is at least 44 by 44 px.
"""

import copy
import json
import re

import pytest
from support_edit_and_reason_pages import back_to_overview, expect_write
from support_grid_pages import browser_only, chromium, dialogs, tap, wait_until
from support_look import day_of, look_grid, open_page, serve
from support_panel_and_notice_pages import Writes, open_panel_of, press_key
from support_polling import let_the_page_idle

from conftest import ROOT

pytestmark = browser_only

STATIC = ROOT / "src" / "intendora" / "web" / "static"
TYPE_ICONS = [
    "repeat",
    "arrow-fat-line-right",
    "list-numbers",
    "flag-pennant",
    "target",
    "moon",
    "plus",
    "hourglass-medium",
    "check",
]
SWATCHES = ["#7A1E64", "#1E4F75", "#0E7C6B", "#B5442C", "#6B4FA3", "#2F6E3A", "#A8326E", "#33506B"]
RING = [
    "4-4",
    "4-5",
    "4-6",
    "5-6",
    "6-6",
    "6-5",
    "6-4",
    "5-4",
]  # the places around the main goal, in the order of the eight pillar colours
PILLARS = [
    c.lower()
    for k, c in json.loads((ROOT / "design" / "tokens.json").read_text())["colors"].items()
    if k.startswith("pillar-") and not k.endswith("-dark")
]
PICKER = '[role="dialog"] [data-picker="colour-icon"], [role="dialog"][data-picker="colour-icon"]'
OVER = '[data-view="overview"]'
OWN = "#445566"  # the colour g-health already has in the fixture; not one of the eight swatches
VIEWS = [pytest.param("phone", id="390"), pytest.param("desktop", id="1280")]
NOT_GOALS = [
    ("q-knife", "Quest"),
    ("s-clean-out", "Step"),
    ("h-cook-supper", "Habit"),
    ("m-dinner-party", "Milestone"),
]
PAINT = """(id) => [...document.querySelectorAll(`[role="gridcell"][data-node="${id}"]`)].map(el => ({
  cell: el.dataset.cell,
  goal: el.style.getPropertyValue('--goal').trim().toLowerCase(),
  icons: [...el.querySelectorAll('svg')].map(svg => [...svg.querySelectorAll('path')].map(p => p.getAttribute('d'))),
}))"""


def icons_js():
    text = (STATIC / "js" / "icons.js").read_text()
    return {
        name: re.findall(r' d="([^"]+)"', body) for name, body in re.findall(r"'([a-z0-9-]+)':\s*'(.*?)',?\n", text)
    }


def fixture_grid():
    """The look grid with titles the suggestion can read: g-meals `Cook at home`, g-health `Sleep 7 to 8 hours` (it has its own colour)."""
    data = copy.deepcopy(look_grid())
    for node in data["nodes"]:
        if node["id"] == "g-meals":
            node["title"] = "Cook at home"
        if node["id"] == "g-health":
            node["title"] = "Sleep 7 to 8 hours"
            node["colour"] = OWN
    return data


@pytest.fixture
def base_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("pickers"), fixture_grid()) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture
def opened(browser, base_url):
    """`open(viewport)` gives (page, phone); every page it opens is closed after the test."""
    contexts = []

    def open_(viewport):
        context, page = open_page(browser, base_url, viewport, "light")
        contexts.append(context)
        return page, viewport == "phone"

    yield open_
    for context in contexts:
        context.close()


def painted(page, node_id):
    return page.evaluate(PAINT, node_id)


def goal_panel(page, node_id, phone):
    open_panel_of(page, f'{OVER} [data-node="{node_id}"]', phone)


def open_picker(page, node_id, phone):
    goal_panel(page, node_id, phone)
    return press_picker_key(page, node_id, phone)


def press_picker_key(page, node_id, phone):
    key = page.locator('[role="dialog"] button[data-action="colour_icon"]')
    assert key.count() == 1, f"{node_id}'s panel has no `Colour and icon` key"
    press_key(page, "colour_icon", phone)
    assert wait_until(lambda: page.locator(PICKER).count() == 1 and page.locator(PICKER).first.is_visible()), (
        "no picker opened"
    )
    return page.locator(PICKER)


def close_everything(page):
    for _ in range(4):
        if dialogs(page) == 0:
            return
        page.keyboard.press("Escape")
        wait_until(lambda: dialogs(page) == 0, 1.0)
    assert dialogs(page) == 0


def written(page, node_id, phone, pick, operation="edit_node"):
    """Press `pick` (a locator inside the picker); return the one body sent. Fails with what was sent when it was not exactly one write."""
    seen = Writes(page)
    expect_write(page, operation, lambda: tap(page, pick.first, phone))
    let_the_page_idle(page)
    assert len(seen.items) == 1, f"expected ONE write, the page sent {[op for op, _ in seen.items]}"
    body = seen.of(operation)[0]
    assert body["node_id"] == node_id
    assert isinstance(body["version"], int) and not isinstance(body["version"], bool)
    assert isinstance(body["idempotency_key"], str) and body["idempotency_key"]
    return body


def every_square_is(page, node_id, want_colour=None, want_icon=None, seconds=3.0):
    """All the squares of `node_id` now in the page show the colour / icon; returns the squares (at least one)."""
    held = icons_js()

    def ok():
        squares = painted(page, node_id)
        if not squares:
            return False
        for sq in squares:
            if want_colour is not None and sq["goal"] != want_colour.lower():
                return False
            if want_icon is not None and (held[want_icon] not in sq["icons"] or held["target"] in sq["icons"]):
                return False
        return True

    assert wait_until(ok, seconds), f"{node_id} did not repaint to {want_colour or want_icon}: {painted(page, node_id)}"
    return painted(page, node_id)


def both_squares(page, node_id, phone, **want):
    """Repainted where the page is, then in the overview where a related Goal has its two squares."""
    every_square_is(page, node_id, **want)
    close_everything(page)
    back_to_overview(page, phone)
    squares = every_square_is(page, node_id, **want)
    assert len(squares) == 2, f"{node_id} should have its two squares in the overview: {squares}"


# ------------------------------------------------------------------------------------------------ the key


@pytest.mark.parametrize("viewport", VIEWS)
def test_only_a_goals_panel_has_the_key(opened, viewport):
    page, phone = opened(viewport)
    goal_panel(page, "g-meals", phone)
    key = page.locator('[role="dialog"] button[data-action="colour_icon"]')
    assert key.count() == 1, "a Goal's panel has no `Colour and icon` key"
    assert re.fullmatch(r"\s*Colour and icon\s*", key.first.inner_text())
    close_everything(page)
    for node_id, kind in NOT_GOALS:
        back_to_overview(page, phone)
        goal_panel(page, node_id, phone)
        assert dialogs(page) == 1, f"the {kind}'s panel did not open"
        assert page.locator('[role="dialog"] button[data-action="colour_icon"]').count() == 0, f"a {kind} has the key"
        assert "Colour and icon" not in page.locator('[role="dialog"]').inner_text(), f"a {kind}'s panel says it"
        close_everything(page)


# ------------------------------------------------------------------------------------------------ what the picker offers


@pytest.mark.parametrize("viewport", VIEWS)
def test_the_picker_offers_eight_swatches_the_default_85_icons_and_cancel(opened, viewport):
    page, phone = opened(viewport)
    picker = open_picker(page, "g-meals", phone)
    swatches = picker.locator("button[data-colour]")
    shown = [s.get_attribute("data-colour") for s in swatches.all()]
    assert [c.upper() for c in shown if c != "default"] == SWATCHES, shown
    assert shown.count("default") == 1, "the goal-default colour has no key"
    for s in swatches.all():
        assert (s.get_attribute("aria-label") or "").strip(), f"a swatch has no name: {s.get_attribute('data-colour')}"
    assert "default" in picker.locator('button[data-colour="default"]').get_attribute("aria-label").lower()
    held = icons_js()
    goal_icons = set(held) - set(TYPE_ICONS)
    offered = {i.get_attribute("data-icon") for i in picker.locator("button[data-icon]").all()}
    assert offered == goal_icons and len(offered) == 85, (len(offered), sorted(goal_icons ^ offered)[:8])
    for i in picker.locator("button[data-icon]").all():
        assert (i.get_attribute("aria-label") or "").strip(), f"an icon has no name: {i.get_attribute('data-icon')}"
    cancel = picker.locator('button[data-action="cancel_colour_icon"]')
    assert cancel.count() == 1 and re.fullmatch(r"\s*Cancel\s*", cancel.inner_text())


@pytest.mark.parametrize("viewport", VIEWS)
@pytest.mark.parametrize(
    ("node_id", "icon"),
    [pytest.param("g-meals", "cooking-pot", id="cook"), pytest.param("g-health", "bed", id="sleep")],
)
def test_the_icon_suggested_from_the_title_is_marked(opened, viewport, node_id, icon):
    page, phone = opened(viewport)
    seen = Writes(page)
    picker = open_picker(page, node_id, phone)
    marked = picker.locator('button[data-suggested="true"]')
    assert marked.count() == 1, f"{marked.count()} icons are marked suggested"
    assert marked.get_attribute("data-icon") == icon, marked.get_attribute("data-icon")
    assert "suggested" in marked.get_attribute("aria-label").lower()
    others = [i for i in picker.locator("button[data-icon]").all() if i.get_attribute("data-icon") != icon]
    assert all("suggested" not in (i.get_attribute("aria-label") or "").lower() for i in others)
    let_the_page_idle(page)
    assert seen.items == [], "suggesting an icon wrote something"


def test_a_title_the_list_does_not_know_marks_at_most_one_icon(opened):
    page, phone = opened("desktop")
    picker = open_picker(page, "g-pantry", phone)  # `Pantry in order`
    assert picker.locator("button[data-icon]").count() == 85, "must-allow: the icons are still offered"
    assert picker.locator('button[data-suggested="true"]').count() <= 1


# ------------------------------------------------------------------------------------------------ choosing


@pytest.mark.parametrize("viewport", VIEWS)
def test_picking_a_swatch_sends_one_edit_and_both_squares_repaint(opened, base_url, viewport):
    page, phone = opened(viewport)
    picker = open_picker(page, "g-meals", phone)
    body = written(page, "g-meals", phone, picker.locator('button[data-colour="#7A1E64" i]'))
    assert list(body["fields"]) == ["colour"] and body["fields"]["colour"].upper() == "#7A1E64", body["fields"]
    both_squares(page, "g-meals", phone, want_colour="#7A1E64")
    server = next(n for n in day_of(base_url)["nodes"] if n["node_id"] == "g-meals")
    assert server["goal_colour"].upper() == "#7A1E64", "the server did not keep it"


@pytest.mark.parametrize("viewport", VIEWS)
def test_picking_an_icon_sends_one_edit_and_both_squares_repaint(opened, base_url, viewport):
    page, phone = opened(viewport)
    picker = open_picker(page, "g-pantry", phone)
    body = written(page, "g-pantry", phone, picker.locator('button[data-icon="barbell"]'))
    assert body["fields"] == {"icon": "barbell"}, body["fields"]
    both_squares(page, "g-pantry", phone, want_icon="barbell")
    server = next(n for n in day_of(base_url)["nodes"] if n["node_id"] == "g-pantry")
    assert server["icon"] == "barbell", "the server did not keep it"


@pytest.mark.parametrize("viewport", VIEWS)
def test_the_default_key_clears_a_goals_own_colour(opened, base_url, viewport):
    page, phone = opened(viewport)
    own = every_square_is(page, "g-health", want_colour=OWN)
    ring = [sq["cell"] for sq in painted(page, "g-health") if sq["cell"] in RING]
    assert len(ring) == 1, "g-health stands once in the ring around the main goal"
    default = PILLARS[RING.index(ring[0])]  # with no colour of its own it wears the colour of its place
    picker = open_picker(page, "g-health", phone)
    assert picker.locator('button[data-colour="#445566" i]').count() == 0 and own, (
        "g-health's own colour is not a swatch"
    )
    body = written(page, "g-health", phone, picker.locator('button[data-colour="default"]'))
    assert body["fields"] == {"colour": None}, body["fields"]
    both_squares(page, "g-health", phone, want_colour=default)
    server = next(n for n in day_of(base_url)["nodes"] if n["node_id"] == "g-health")
    assert not server["goal_colour"], "the server still has the colour"


# ------------------------------------------------------------------------------------------------ writing nothing


@pytest.mark.parametrize("viewport", VIEWS)
@pytest.mark.parametrize("how", ["cancel", "escape"])
def test_cancel_and_escape_write_nothing(opened, viewport, how):
    page, phone = opened(viewport)
    seen = Writes(page)
    goal_panel(page, "g-meals", phone)  # opens the Goal's own 3x3, which adds a square: take the snapshot here
    before = painted(page, "g-meals")
    picker = press_picker_key(page, "g-meals", phone)
    assert picker.locator("button[data-colour]").count() == 9, (
        "must-allow: the picker offers its choices before it is closed"
    )
    if how == "cancel":
        tap(page, picker.locator('button[data-action="cancel_colour_icon"]').first, phone)
    else:
        page.keyboard.press("Escape")
    assert wait_until(lambda: page.locator(PICKER).count() == 0 or not page.locator(PICKER).first.is_visible()), (
        f"the picker stayed open after {how}"
    )
    let_the_page_idle(page)
    assert seen.items == [], f"{how} wrote {[op for op, _ in seen.items]}"
    assert painted(page, "g-meals") == before


# ------------------------------------------------------------------------------------------------ size


@pytest.mark.parametrize("viewport", VIEWS)
def test_every_key_is_at_least_44_px(opened, viewport):
    page, phone = opened(viewport)
    goal_panel(page, "g-meals", phone)
    key = page.locator('[role="dialog"] button[data-action="colour_icon"]')
    assert key.count() == 1, "the panel has no `Colour and icon` key"
    from support_grid_pages import reveal

    reveal(page, key)  # it stands behind `More`
    box = key.first.bounding_box()
    assert box["width"] >= 44 and box["height"] >= 44, f"the panel key is {box['width']:.0f}x{box['height']:.0f}"
    press_key(page, "colour_icon", phone)
    assert wait_until(lambda: page.locator(PICKER).count() == 1)
    small = []
    for b in page.locator(PICKER).first.locator("button").all():
        box = b.bounding_box()
        if box is None or box["width"] < 44 or box["height"] < 44:
            name = b.get_attribute("data-colour") or b.get_attribute("data-icon") or b.get_attribute("data-action")
            small.append((name, None if box is None else (round(box["width"]), round(box["height"]))))
    assert not small, f"{len(small)} keys under 44 px: {small[:6]}"


# ------------------------------------------------------------------------------------------------ must-allow: as today


@pytest.mark.parametrize("viewport", VIEWS)
def test_a_goal_without_a_colour_shows_the_default_and_one_with_a_colour_its_own(opened, viewport):
    page, _ = opened(viewport)
    # a Goal with no colour of its own wears the colour of its place around the main goal, and the same one in both of its squares
    plain = set()
    for node in ("g-meals", "g-pantry", "g-guests"):
        seen = {sq["goal"] for sq in painted(page, node)}
        assert len(seen) == 1 and seen <= set(PILLARS), (node, seen)
        plain |= seen
    own = painted(page, "g-health")
    assert len(own) == 2 and {sq["goal"] for sq in own} == {OWN.lower()}, own
    assert OWN.lower() not in plain
    held = icons_js()
    for node in ("g-meals", "g-pantry"):
        assert all(held["compass"] in sq["icons"] for sq in painted(page, node)), (
            f"{node} lost its icon"
        )  # the neutral one: only the main goal carries the target
