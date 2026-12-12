"""Step 6c: every square shows its marks and its state, and its accessible name says them too.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_square_marks.py

Source: Story 5.1 (marks and states), DESIGN.md 1.1.0 (the marks, the states, accessibility), and the review of step 6.
Every check runs at 390 and 1280 px, in light and dark. The fixture is `support_look.look_grid()`: one square per mark and
state, built through the loader and the service's own operations. The day is Monday 2026-12-07.

DOM contract the builder implements (derived):
  * A mark is a descendant of its square with `data-mark="<name>"`, drawn (non-zero box, visible, inside its square) and named:
      (no mark for important or urgent: the colour and the words say it), count (text = the node's `badge`, for a Habit, Step or Quest with a target above 0 that
      is below target), check (at or over target; the Phosphor `check` icon), over (text = `badge` when it ends in "+"),
      diamond (ready; an outline, never the `check` icon), hourglass (agent work awaiting acknowledgement; the Phosphor
      `hourglass-medium` icon), underline (the one suggested next square).
    A square that does not have the state has no mark of that name.
  * The accessible name is the square's `aria-label`; it starts with the node's title and, only when true, says:
      `Important`, `Urgent`, `Resting`, `Parked`, `Waiting for your harvest`, `Ready to confirm`, `Suggested next`.
    A Goal's or Milestone's name has no "of 0 today" in it.
  * Milestone: its face is one neutral colour whatever its priority (never the palette face), it has a solid contour and a folded corner (a
    `fold` mark in its top right), no kind icon in the default Plain style (the flag glyph is Illustrated's), and `--h` of 1.5px.
  * Resting: flush (`--h` 0px), its kind's contour in the resting line colour, the `moon` icon, no palette face.
  * Parked: flush, its type icon with an effective opacity of 0.6 or less, and its kind's contour at reduced opacity (no dotted one).
  * Empty position: a dotted contour (1px or more), the `plus` icon, no palette face, no marks, no `data-node`.
  * `Loading` skeleton: the served shell holds, before any script runs, 81 elements with `data-skeleton` laid out as the 9x9 and the
    word `Loading`; once painted none is left. A day with nothing scheduled shows `Nothing scheduled` and keeps the 81 squares.
"""

import json
import os
import re
import urllib.request

import pytest
from support_look import (
    COMBOS,
    MARKS,
    VIEWPORTS,
    day_of,
    hex_rgb,
    look_grid,
    open_page,
    projection,
    record_look_day,
    rgb_of,
    serve,
)

from conftest import ROOT, mod

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

NO_FLAGS = (
    "Important",
    "Urgent",
    "Resting",
    "Parked",
    "Waiting for your harvest",
    "Ready to confirm",
    "Suggested next",
)

# node -> (marks it must show, marks it must not show, words its name must hold, words its name must not hold)
EXPECT = {
    "h-count": (
        {"count"},
        {"notch", "ticks", "check", "over", "diamond", "hourglass"},
        ["Important", "Urgent"],
        ["Resting", "Parked"],
    ),
    "h-target": ({"check"}, {"notch", "ticks", "over", "diamond", "hourglass"}, ["Important"], ["Urgent"]),
    "h-over": ({"over"}, {"notch", "ticks", "count", "diamond", "hourglass"}, ["Urgent"], ["Important"]),
    "h-plain": ({"count"}, {"notch", "ticks", "check", "over", "diamond", "hourglass"}, [], list(NO_FLAGS)),
    "h-rest": (
        set(),
        {"notch", "ticks", "check", "over", "diamond", "hourglass"},
        ["Important", "Resting"],
        ["Urgent", "Parked"],
    ),
    "h-wait": (
        {"hourglass"},
        {"notch", "ticks", "check", "over", "diamond"},
        ["Waiting for your harvest"],
        ["Resting", "Ready to confirm"],
    ),
    "m-ready": (
        {
            "diamond",
            "check",
        },  # GR37: its Steps were done today, so its square shows done for today beside Ready to confirm
        {"notch", "ticks", "over", "count", "hourglass"},
        ["Ready to confirm"],
        ["Important", "Urgent", "Resting"],
    ),
    "m-plain": (
        {"count"},  # GR37: a Milestone with a Step to do counts it, 0/1, as a Quest does
        {"notch", "ticks", "check", "over", "diamond", "hourglass"},
        ["Important", "Urgent"],
        ["Ready to confirm"],
    ),
    "g-guests": (set(), {"check", "over", "diamond", "hourglass"}, ["Parked"], ["Ready to confirm", "Resting"]),
}

SQUARE_INFO = """(id) => {
  const el = document.querySelector(`[role="gridcell"][data-node="${id}"]`);
  if (!el) return null;
  const cell = el.getBoundingClientRect();
  const lift = /matrix\\(([^)]+)\\)/.exec(getComputedStyle(el, '::before').transform || '');
  const [lx, ly] = lift ? lift[1].split(',').slice(4).map(parseFloat) : [0, 0];
  const box = {left: cell.left + lx, right: cell.right + lx, top: cell.top + ly, bottom: cell.bottom + ly};  // the raised face carries the marks
  const marks = [...el.querySelectorAll('[data-mark]')].map(m => {
    const r = m.getBoundingClientRect(), cs = getComputedStyle(m);
    return {name: m.dataset.mark, text: m.textContent.trim(), w: r.width, h: r.height,
            inside: r.left >= box.left - 4 && r.top >= box.top - 4 && r.right <= box.right + 4 && r.bottom <= box.bottom + 4,
            visible: cs.display !== 'none' && cs.visibility !== 'hidden' && Number(cs.opacity) > 0,
            paths: [...m.querySelectorAll('path')].map(p => p.getAttribute('d'))};
  });
  return {label: el.getAttribute('aria-label'), marks, tag: el.tagName, side: cell.width};
}"""

LOOK = """(sel) => {
  const el = document.querySelector(sel);
  if (!el) return null;
  const cs = getComputedStyle(el);
  const side = (node, pseudo) => {
    const s = getComputedStyle(node, pseudo || null);
    const out = [];
    for (const [style, width] of [['border-top-style', 'border-top-width'], ['outline-style', 'outline-width']]) {
      if (s.getPropertyValue(style) !== 'none') out.push({style: s.getPropertyValue(style), width: parseFloat(s.getPropertyValue(width))});
    }
    return out;
  };
  const contours = [...side(el), ...side(el, '::before'), ...side(el, '::after')];
  for (const kid of el.children) {
    if (kid.tagName.toLowerCase() === 'svg') continue;
    contours.push(...side(kid), ...side(kid, '::before'), ...side(kid, '::after'));
  }
  const icons = [...el.querySelectorAll('svg')].map(svg => {
    let opacity = 1, n = svg;
    while (n) { opacity *= Number(getComputedStyle(n).opacity); if (n === el) break; n = n.parentElement; }
    return {paths: [...svg.querySelectorAll('path')].map(p => p.getAttribute('d')), opacity};
  });
  return {background: cs.backgroundColor, h: cs.getPropertyValue('--h').trim(), contours, icons, folds: el.querySelectorAll('[data-mark="fold"]').length, after: {style: getComputedStyle(el, '::after').borderTopStyle, colour: getComputedStyle(el, '::after').borderTopColor, opacity: Number(getComputedStyle(el, '::after').opacity)}};
}"""


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    with serve(tmp_path_factory.mktemp("look"), look_grid(), record=record_look_day) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(params=COMBOS, ids=[f"{v}-{s}" for v, s in COMBOS])
def look(request, browser, base_url):
    viewport, scheme = request.param
    context, page = open_page(browser, base_url, viewport, scheme)
    try:
        day = projection(page)
        yield page, day, {n["node_id"]: n for n in day["nodes"]}, scheme
    finally:
        context.close()


def icon_paths(page, name):
    bodies = page.evaluate("async () => { const m = await import('/static/js/icons.js'); return m.ICONS; }")
    assert name in bodies, f"icons.js has no {name}"
    return re.findall(r' d="([^"]+)"', bodies[name])


def has_icon(info, page, name):
    want = icon_paths(page, name)
    assert want, f"icons.js has no path for {name}"
    return [i for i in info["icons"] if i["paths"] == want]


def look_resting_line(page):
    text = page.evaluate(
        "() => getComputedStyle(document.documentElement).getPropertyValue('--square-resting-line').trim()"
    )
    return tuple(int(text[i : i + 2], 16) for i in (1, 3, 5))


def test_the_fixture_has_every_state(look):
    page, day, nodes, _ = look
    assert nodes["h-count"]["badge"] == "1/3" and nodes["h-over"]["badge"] == "1+"
    assert nodes["h-rest"]["state"] == "resting" and nodes["g-guests"]["state"] == "parked"
    assert (
        nodes["h-wait"]["waiting_ack"] is True
        and nodes["m-ready"]["ready"] is True
        and nodes["m-plain"]["ready"] is False
    )
    assert [n for n, v in nodes.items() if v["suggested_next"]] == ["h-count"]
    assert any(c["node_id"] is None for c in day["cells"]), "the fixture has no empty position"


def test_every_mark_is_drawn_on_the_squares_that_have_it_and_on_no_other(look):
    page, _, nodes, _ = look
    line = page.evaluate("async () => (await import('/static/js/square.js')).ICON_LINE_PX")
    bodies = page.evaluate("async () => { const m = await import('/static/js/icons.js'); return m.ICONS; }")
    for node_id, (must, never, _, _) in EXPECT.items():
        info = page.evaluate(SQUARE_INFO, node_id)
        assert info, f"{node_id} has no square"
        got = {m["name"]: m for m in info["marks"]}
        assert not set(got) - set(MARKS), (node_id, "marks outside the contract", set(got) - set(MARKS))
        for name in must:
            m = got.get(name)
            assert m, f"{node_id} shows no {name}; it shows {sorted(got)}"
            if info["side"] < line and name != "fold":
                assert not m["visible"], (
                    node_id,
                    name,
                    "a square under the icon line draws no mark: its panel and its Today key say it",
                    m,
                )
                continue
            assert m["w"] > 0 and m["h"] > 0 and m["visible"] and m["inside"], (node_id, name, info["side"], m)
        for name in never:
            assert name not in got, f"{node_id} must not show {name}"
        if "count" in must or "over" in must:
            badge = nodes[node_id]["badge"]
            assert got["count" if "count" in must else "over"]["text"] == badge, (node_id, got, badge)
        if "check" in must:
            assert got["check"]["paths"] == re.findall(r' d="([^"]+)"', bodies["check"]), node_id
        if "hourglass" in must:
            assert got["hourglass"]["paths"] == re.findall(r' d="([^"]+)"', bodies["hourglass-medium"]), node_id
        if "diamond" in must:
            assert got["diamond"]["paths"] != re.findall(r' d="([^"]+)"', bodies["check"]), (
                "the ready mark is never a check"
            )


def test_exactly_one_square_is_underlined_and_it_is_the_suggested_next(look):
    page, _, nodes, _ = look
    underlined = page.evaluate(
        "() => [...document.querySelectorAll('[role=gridcell]')].filter(e => e.querySelector('[data-mark=underline]')).map(e => e.dataset.node)"
    )
    assert underlined == ["h-count"], underlined
    named = page.evaluate(
        "() => [...document.querySelectorAll('[role=gridcell]')].filter(e => (e.getAttribute('aria-label')||'').includes('Suggested next')).map(e => e.dataset.node)"
    )
    assert named == ["h-count"], named
    assert [n for n, v in nodes.items() if v["suggested_next"]] == underlined


def test_each_accessible_name_says_the_states_the_look_carries(look):
    page, _, nodes, _ = look
    for node_id, (_, _, words, absent) in EXPECT.items():
        label = page.evaluate(SQUARE_INFO, node_id)["label"] or ""
        assert label.startswith(nodes[node_id]["title"]), (node_id, label)
        for word in words:
            assert word in label, f"{node_id}: {word!r} is missing from {label!r}"
        for word in absent:
            assert word not in label, f"{node_id}: {word!r} must not be in {label!r}"
    for container in ("m-ready", "m-plain", "g-guests"):
        assert " of 0 today" not in page.evaluate(SQUARE_INFO, container)["label"], container
    assert "Suggested next" in page.evaluate(SQUARE_INFO, "h-count")["label"]
    plain = page.evaluate(SQUARE_INFO, "h-plain")["label"]
    assert "Suggested next" not in plain, "only one square is suggested"
    labels = page.evaluate(
        "() => [...document.querySelectorAll('[role=gridcell]')].map(e => e.getAttribute('aria-label'))"
    )
    assert len(labels) == 81 and all(labels), "every one of the 81 squares has a name"
    empties = page.evaluate(
        "() => [...document.querySelectorAll('[role=gridcell]:not([data-node])')].map(e => e.getAttribute('aria-label'))"
    )
    assert empties and all("Empty" in label for label in empties), empties


def test_the_milestone_has_its_own_colour_its_fold_and_its_flag(look):
    page, _, _, scheme = look
    ready = page.evaluate(LOOK, '[role=gridcell][data-node="m-ready"]')
    plain = page.evaluate(LOOK, '[role=gridcell][data-node="m-plain"]')
    # GR37: a Milestone with a count today takes the ramp like a Quest: its one Step done is green, an open important-and-urgent one is ramp-0
    suffix = "-dark" if scheme == "dark" else ""
    colors = json.loads((ROOT / "design" / "tokens.json").read_text())["colors"]
    for look_, stop in ((ready, "ramp-4"), (plain, "ramp-0")):
        got = rgb_of(look_["background"])
        assert max(abs(a - b) for a, b in zip(got, hex_rgb(colors[f"{stop}{suffix}"]), strict=True)) <= 2, (got, stop)
    for look_ in (ready, plain):
        assert abs(float(look_["h"].removesuffix("px")) - 1.5) < 0.11, look_["h"]
        assert [c for c in look_["contours"] if c["style"] == "solid" and c["width"] > 0], (
            "the solid contour is missing"
        )
        assert look_["folds"] == 1, "a Milestone has one folded corner"
        # the flag icon belongs to the Illustrated style (a hand-made flag glyph, tested in test_drawings_inside.py); Plain draws none
        assert has_icon(look_, page, "flag-pennant"), "Plain: the Milestone always draws the icon of its kind"
    # must-allow: an ordinary Habit of the same priority as m-plain is painted with its palette face, not the neutral one
    count = page.evaluate(LOOK, '[role=gridcell][data-node="h-count"]')
    assert count["background"] != plain["background"]


def test_resting_parked_and_empty_squares_each_have_their_own_look(look):
    page, _, _, scheme = look
    colour = mod("colour")
    rest = page.evaluate(LOOK, '[role=gridcell][data-node="h-rest"]')
    assert rest["h"] == "0px"
    line = look_resting_line(page)
    assert rest["after"]["style"] == "dashed" and rgb_of(rest["after"]["colour"]) == line, rest["after"]
    assert has_icon(rest, page, "moon"), "a resting square shows the moon"
    face_i = hex_rgb(colour.face("i", 0, scheme))
    assert max(abs(a - b) for a, b in zip(rgb_of(rest["background"]), face_i, strict=True)) > 12, (
        "no palette face when resting"
    )

    parked = page.evaluate(LOOK, '[role=gridcell][data-node="g-guests"]')
    assert parked["h"] == "0px"
    assert parked["after"]["style"] == "solid", ("a parked Goal keeps its own inner line", parked["after"])
    assert not [c for c in parked["contours"] if c["style"] == "dotted"], "parked is not empty"
    low = has_icon(parked, page, "compass")  # a pillar with no icon of its own shows the neutral one, never the target
    assert low and max(i["opacity"] for i in low) <= 0.6, "the parked icon is at low contrast"
    live = page.evaluate(LOOK, '[role=gridcell][data-node="g-health"]')  # a live Goal: a Habit draws no icon in Plain
    assert max(i["opacity"] for i in live["icons"]) >= 0.9, "must-allow: a live square's icon is not dimmed"

    page.evaluate("() => document.querySelector('[role=gridcell]:not([data-node])').setAttribute('data-probe', '1')")
    empty = page.evaluate(LOOK, "[role=gridcell][data-probe]")
    assert empty["h"] == "0px"
    assert [c for c in empty["contours"] if c["style"] == "dotted" and c["width"] >= 1], empty["contours"]
    assert not [c for c in empty["contours"] if c["style"] == "dashed"], "empty is not resting"
    assert has_icon(empty, page, "plus"), "an empty position shows plus"
    assert page.evaluate("() => document.querySelector('[data-probe]').querySelectorAll('[data-mark]').length") == 0
    assert not [c for c in rest["contours"] if c["style"] == "dotted"], "resting is not empty"


# ---------------------------------------------------------------- the skeleton and the empty day
def slot_html(url):
    with urllib.request.urlopen(url + "/app") as r:
        return r.read().decode()


def test_the_served_shell_holds_the_loading_skeleton_before_any_script_runs(base_url, browser):
    html = slot_html(base_url)
    assert len(re.findall(r"data-skeleton", html)) >= 81, "81 skeleton squares are in the served shell"
    assert "Loading" in html
    assert 'role="gridcell"' not in html.split('<script type="application/json"')[0], (
        "a skeleton square is not a gridcell"
    )
    for viewport, (w, h) in VIEWPORTS.items():
        context = browser.new_context(viewport={"width": w, "height": h}, java_script_enabled=False)
        try:
            page = context.new_page()
            page.goto(base_url + "/app", wait_until="load")
            assert page.get_by_text("Loading").first.is_visible(), viewport
            boxes = [b for b in (e.bounding_box() for e in page.locator("[data-skeleton]").all()) if b]
            assert len(boxes) == 81 and all(b["width"] > 10 and b["height"] > 10 for b in boxes), (viewport, len(boxes))
            tops = sorted({round(b["y"] / 3) for b in boxes})
            lefts = sorted({round(b["x"] / 3) for b in boxes})
            assert len(tops) == 9 and len(lefts) == 9, (
                viewport,
                "the skeleton keeps the 9x9 positions",
                len(tops),
                len(lefts),
            )
            assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth"), "no horizontal scroll"
        finally:
            context.close()


def test_once_painted_the_skeleton_and_the_word_loading_are_gone(look):
    page, _, _, _ = look
    assert page.locator("[data-skeleton]").count() == 0
    assert "Loading" not in page.evaluate("() => document.body.innerText")
    assert "Nothing scheduled" not in page.evaluate("() => document.body.innerText"), (
        "must-allow: a busy day does not say it"
    )


def quiet_grid():
    """The centre Goal and one Habit scheduled on Tuesdays: nothing is due on the Monday of the clock."""
    data = look_grid()
    centre = next(n for n in data["nodes"] if n["id"] == "g-kitchen")
    walk = {
        "id": "h-late",
        "type": "Habit",
        "title": "Late walk",
        "important": False,
        "urgent": False,
        "owner": "person",
        "minimum": "One minute.",
        "daily_target": 1,
        "mode": "count",
        "time_slots": [],
        "schedule": {"kind": "weekdays", "weekdays": ["tuesday"]},
    }
    data["nodes"] = [centre, walk]
    data["links"] = [
        {"type": "SUPPORTS", "from": "h-late", "to": "g-kitchen", "reason": "A walk helps.", "position": 1, "rank": 1}
    ]
    data["settings"]["worst_day"] = []
    return data


@pytest.mark.parametrize("viewport", list(VIEWPORTS))
def test_a_day_with_nothing_scheduled_says_so_and_keeps_the_grid(tmp_path, browser, viewport):
    with serve(tmp_path, quiet_grid()) as url:
        assert day_of(url)["header"]["nothing_scheduled"] is True, "the fixture day is not empty"
        context, page = open_page(browser, url, viewport, "light")
        try:
            assert (
                page.locator('[data-view="overview"] [role="gridcell"]').count() == 81
            )  # the board is kept; with no pillar the page starts in the main goal's 3x3
            assert page.get_by_text("Nothing scheduled").first.is_visible()
            assert page.locator("[data-skeleton]").count() == 0
        finally:
            context.close()
