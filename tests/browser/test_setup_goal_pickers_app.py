# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""The two goal pickers of the first sitting in the `/app` shell (4.7 and 4.11). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_goal_pickers_app.py

What the walk of the whole setup in the app found (findings 1 and 2): 4.7 shows no goal to choose, 4.11 shows nothing at all, not even `Go to my grid`.
The breakdown screens' lines (5.2, 5.r) and the 4.4 screens between items are another file's. The words of the questions are the served ones; the
tests read them from the served script and type none.

THE DOM CONTRACT (derived: the plan gives no hooks; every word in backticks is product copy exactly as served; a hook below is the tester's, to be followed by the builder)
    4.7  `[data-question="4.7"]` holds ONE tile per goal in the service's `offered` list (see tests/service/test_setup_goal_offers.py), each a `button` with `aria-pressed`,
         the goal's own words in it, in the order served; then the tile `Not yet known` (the question's own marker, a button with aria-pressed); at most ONE of all these tiles
         is pressed at a time (tapping another moves the press; tapping a pressed goal tile takes it back); and one text field (role textbox) for the reason (`because`).
         `Next` with nothing pressed saves nothing and the screen stays. With a goal pressed, the reason typed and `Next`, the page sends `save_draft`
         {session `start`, scope `centre`, question `4.7`, item `0`, value {"item": <the goal's id>, "because": <the text as typed>}}; with `Not yet known` pressed the value is
         {"not_yet_known": true}. After the part's Keep the goal is live and `Continue your setup` opens its block (5.1).
    4.11 `[data-question="4.11"]` holds one tile per goal in the service's `offered` list (never a goal already broken down), then, BELOW them, the tile `Go to my grid`
         (all buttons with aria-pressed, the goal tiles in the served order); one pressed at most. `Next` with nothing pressed saves nothing. A goal pressed and `Next` sends
         `save_draft` {session `another-goal`, scope `centre`, question `4.11`, item `1`, value {"item": <the goal's id>}} and opens that goal's block: its 4.4 first when the goal has no test
         of done (the service puts 4.4 first for such a goal), never a 4.4 for a goal that has one. `Go to my grid` sends value {"choice": "Go to my grid"} and shows `#first-day`.
         The advice `Few at a time works better; it is your choice.` shows once, in `[data-question="4.11"]`, when the service's question carries `say_once: "few_at_a_time"` (and nowhere else).
    at 390x844 with touch: every key 44 px tall at least, the primary key (`Next`) 56 px at least, no sideways overflow, tiles are buttons (never a native select, checkbox or radio),
         the whole screen is read in ONE `page.evaluate` after every animation has ended (`document.getAnimations()` empty), no fixed sleep beyond a 150 ms poll step.
    the service gives the lists   the page never works out `kept` or `not broken down` itself: when the served `offered` is changed in flight (one goal removed), the tiles follow it.
Must-refuse beside must-allow in every test: Next with nothing picked beside Next with a pick; a goal already broken down not offered beside the others offered; `Go to my grid` beside
the goals; the advice line shown when due beside absent when not due or already said; the unfinished goal's block opens on 4.4.
"""

import json
import re

import pytest
import test_setup_sitting_c1_app as c1
import test_setup_sitting_c_more_app as c13
from support_keepv2 import TITLES, Sitting
from support_setup_app import (
    BROWSER,
    KEEP_BUTTON,
    NEXT,
    NOT_YET,
    PHONE,
    clean,
    eventually,
    pages,  # noqa: F401
    served,
    service,  # noqa: F401
)
from support_setup_drafts_and_tools import set_setting

pytestmark = [pytest.mark.browser, BROWSER]

HULL, LEARN = "new:4.1.1", "new:4.1.4"
GRID = "Go to my grid"
ADVICE = "Few at a time works better; it is your choice."
BECAUSE = "It frees my weekends for the rest."
HANDLES = [*(f"new:4.1.{n}" for n in range(1, 6)), "new:4.2.1"]


# ---------------------------------------------------------------- stores (real runs of the parts, from an empty store)
def ring_kept(path):
    """The centre and the ring kept for real; the part `start` is next and nothing of it is answered."""
    s = Sitting(path)
    s.centre()
    s.save("ring")
    s.keep("ring")
    return s.store, s


def ring_kept_and_hulls_test_of_done_held(path):
    """The same, with the hull's 4.4 already answered, so after 4.7 only the Keep screen is left."""
    store, s = ring_kept(path)
    s.save("start", qids={"4.4"})
    return store, s


def hull_done(path):
    """The first goal's block and routine kept for real: the offer of another goal (4.11) is next."""
    s = Sitting(path)
    s.through("routine:new:4.1.1")
    return s.store, s


def both_done(path):
    s = Sitting(path)
    s.through("routine:new:4.1.4")
    return s.store, s


def three_live(path):
    store, s = hull_done(path)
    for handle in ("new:4.1.2", "new:4.1.4"):
        store.query("MATCH (n:Node {id: $i}) SET n.live = true RETURN n.id AS i", {"i": s.ids[handle]})
    return store, s


def three_live_and_said(path):
    store, s = three_live(path)
    set_setting(store, "few_at_a_time_said_on", "2026-12-07")
    return store, s


# ---------------------------------------------------------------- the page
SCREEN = """() => {
  const box = [...document.querySelectorAll('[data-question]')].find((e) => e.offsetParent !== null);
  const setup = document.querySelector('#setup');
  if (!box) return { qid: null, keep: !!document.querySelector('#keep') && document.querySelector('#keep').offsetParent !== null };
  const rect = (e) => { const r = e.getBoundingClientRect(); return { top: r.top + window.scrollY, h: r.height, w: r.width }; };
  const tiles = [...box.querySelectorAll('button[aria-pressed]')].map((b) => ({ text: b.innerText.trim(), pressed: b.getAttribute('aria-pressed'), ...rect(b) }));
  const keys = [...setup.querySelectorAll('button')].filter((b) => b.offsetParent !== null).map((b) => ({ text: b.innerText.trim(), h: b.getBoundingClientRect().height }));
  const fields = [...box.querySelectorAll('input:not([type=hidden]), textarea')].filter((e) => e.offsetParent !== null);
  const copy = setup.cloneNode(true);
  copy.querySelectorAll('[role=status]').forEach((e) => e.remove());
  const label = copy.querySelector('.spart');
  const bq = copy.querySelector(`[data-question="${box.dataset.question}"]`);
  const q = bq ? bq.querySelector('.stext') : null;
  const squash = (t) => t.replace(/\\s+/g, ' ').trim();
  const all = squash(copy.innerText);
  const qtext = q ? squash(q.innerText) : '';
  let lead = '';
  if (qtext) {
    const at = all.indexOf(qtext);
    lead = squash(all.slice(0, at < 0 ? 0 : at));
    if (label) lead = squash(lead.replace(squash(label.innerText), ''));
  }
  return {
    qid: box.dataset.question,
    keep: false,
    tiles,
    keys,
    lead,
    qtext,
    text: all,
    fields: fields.length,
    native: setup.querySelectorAll('select, input[type=checkbox], input[type=radio]').length,
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    boxText: squash(box.innerText),
  };
}"""


def screen(p):
    """The whole screen in one read, after every animation has ended and the page has stopped building the next question."""
    p.page.wait_for_function(
        "() => document.getAnimations().length === 0 && !document.querySelector('#setup [aria-busy=\"true\"]')"
    )
    return p.page.evaluate(SCREEN)


def continue_setup(p, qid, scope=None):
    """`Menu` > `Setup questions` > the row of the part that asks `qid` > `Do this now` (the hooks of the other setup files); waits for the question."""
    part = {"4.7": "start", "4.11": "another-goal", "5.1": "block"}[qid]
    p.tap(p.page.get_by_role("button", name=re.compile(r"^Menu\b")))
    p.tap(c1.role_named(p, "Setup questions"))
    row = p.page.locator(f'[data-part="{part}"]' + (f'[data-scope="{scope}"]' if scope else ""))
    p.expect(row.first).to_be_visible()
    p.tap(p.button("Do this now", row.first))
    p.expect(p.q(qid)).to_be_visible()


def tile(p, name):
    return p.page.locator("#setup button[aria-pressed]").filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$"))


def pressed(p, qid):  # noqa: ARG001
    return [t["text"] for t in screen(p)["tiles"] if t["pressed"] == "true"]


def press_next(p):
    """Tap the primary key if it can be tapped: a key that refuses by being disabled is a refusal too."""
    key = c13.primary(p).first
    try:
        key.tap(timeout=1500)
    except Exception as gone:  # noqa: BLE001 (a disabled or covered key times out: that is the refusal)
        if "Timeout" not in type(gone).__name__ and "Timeout" not in str(gone):
            raise


def drafts_of(p, qid):
    return [w for w in p.writes("save_draft") if w.get("question") == qid]


def offered_titles(url, part, qid, scope=None):
    out = next(q for q in served(url, part, scope)["questions"] if q["id"] == qid)
    assert isinstance(out.get("offered"), list), (
        "the service gives no `offered` list (see tests/service/test_setup_goal_offers.py)"
    )
    return [o["title"] for o in out["offered"]]


def serve_offered_without(p, qid, title):
    """Change the served script in flight: the question `qid` loses the goal named `title` from its `offered`."""

    def handler(route):
        response = route.fetch()
        data = response.json()
        for q in data.get("questions", []):
            if q["id"] == qid and isinstance(q.get("offered"), list):
                q["offered"] = [o for o in q["offered"] if o["title"] != title]
        route.fulfill(
            response=response, body=json.dumps(data), headers={**response.headers, "content-type": "application/json"}
        )

    p.page.route("**/api/setup/script**", handler)


# ================================================================ 4.7: which goal to start with
def test_4_7_shows_one_tile_per_kept_goal_and_not_yet_known_and_a_line_for_the_reason(service, pages):
    url, _store, _ = service(ring_kept)
    p = pages(url, size=PHONE)
    continue_setup(p, "4.7")
    s = screen(p)
    names = [t["text"] for t in s["tiles"]]
    assert sorted(names) == sorted([*(TITLES[h] for h in HANDLES), NOT_YET]), names
    assert names[-1] == NOT_YET, "the marker tile comes after the goals"
    assert [t["pressed"] for t in s["tiles"]] == ["false"] * len(names), "nothing is pressed before the person picks"
    assert s["fields"] == 1, "one line for the reason"
    assert "Sail the Wren alone to Cawsand" not in names, (
        "the centre goal is not a goal to start with"
    )  # the must-refuse beside the tiles
    assert s["native"] == 0, "tiles are buttons, never a native select, checkbox or radio"
    clean(p)


def test_4_7_has_one_tile_pressed_at_most_and_a_second_press_moves_it(service, pages):
    url, _store, _ = service(ring_kept)
    p = pages(url, size=PHONE)
    continue_setup(p, "4.7")
    p.tap(tile(p, TITLES[HULL]))
    assert pressed(p, "4.7") == [TITLES[HULL]]
    p.tap(tile(p, TITLES[LEARN]))
    assert pressed(p, "4.7") == [TITLES[LEARN]], "tapping another goal moves the press"
    p.tap(tile(p, NOT_YET))
    assert pressed(p, "4.7") == [NOT_YET], "the marker takes the press from the goal"
    p.tap(tile(p, TITLES[HULL]))
    assert pressed(p, "4.7") == [TITLES[HULL]], "and a goal takes it back"
    p.tap(tile(p, TITLES[HULL]))
    assert pressed(p, "4.7") == [], "a second tap on the pressed goal takes the pick back"


def test_next_with_nothing_picked_at_4_7_saves_nothing_and_the_screen_stays_beside_a_pick_that_goes_on(service, pages):
    url, _store, _ = service(ring_kept)
    p = pages(url, size=PHONE)
    continue_setup(p, "4.7")
    press_next(p)
    c1.stays_on(p, "4.7")
    assert drafts_of(p, "4.7") == [], "nothing picked, nothing saved"
    p.tap(tile(p, TITLES[HULL]))
    p.saving(lambda: press_next(p))
    assert drafts_of(p, "4.7"), "with a goal picked the same key saves"
    c1.wait_until(p, lambda: p.page.evaluate(SCREEN)["qid"] != "4.7")
    assert p.page.evaluate(SCREEN)["qid"] != "4.7", "and the screen moves on"


def test_a_pick_with_its_reason_is_saved_as_one_draft_and_keep_makes_the_goal_live_and_opens_its_block(service, pages):
    url, store, sitting = service(ring_kept_and_hulls_test_of_done_held)
    hull = sitting[1].ids[HULL]
    p = pages(url, size=PHONE)
    continue_setup(p, "4.7")
    p.tap(tile(p, TITLES[HULL]))
    p.field(p.q("4.7")).first.fill(BECAUSE)
    p.saving(lambda: press_next(p))
    last = drafts_of(p, "4.7")[-1]
    assert (last["session"], last["scope"], last["question"], last["item"]) == ("start", "centre", "4.7", "0"), last
    assert last["value"] == {"item": hull, "because": BECAUSE}, last["value"]
    for _ in range(6):  # the screens that are left (the hull's 4.4, held already) are passed to the Keep screen
        if p.page.locator("#keep:visible").count():
            break
        c1.wait_until(
            p, lambda: p.page.evaluate(SCREEN)["qid"] is not None or p.page.locator("#keep:visible").count() > 0
        )
        if p.page.locator("#keep:visible").count():
            break
        qid_before = p.page.evaluate(SCREEN)["qid"]
        press_next(p)
        c1.wait_until(  # the screen moved on (or the Keep screen is up) before the next look
            p,
            lambda qid_before=qid_before: (
                p.page.evaluate(SCREEN)["qid"] != qid_before or p.page.locator("#keep:visible").count() > 0
            ),
        )
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert eventually(lambda: store.query("MATCH (n:Node {id: $i}) RETURN n.live AS l", {"i": hull})[0]["l"] is True), (
        "Keep made the picked goal live"
    )
    live = store.query("MATCH (n:Goal) WHERE n.live = true AND coalesce(n.centre, false) = false RETURN n.id AS i")
    assert [r["i"] for r in live] == [hull], "and no other goal"
    p.load()
    continue_setup(p, "5.1", hull)  # the first block opens on the picked goal
    assert served(url, "block", hull)["position"]["scope"] == hull
    clean(p)


def test_not_yet_known_at_4_7_saves_the_marker_and_lets_next_go_on(service, pages):
    url, _store, _ = service(ring_kept)
    p = pages(url, size=PHONE)
    continue_setup(p, "4.7")
    p.tap(tile(p, NOT_YET))
    p.saving(lambda: press_next(p))
    assert drafts_of(p, "4.7")[-1]["value"] == {"not_yet_known": True}


def test_4_7_tiles_follow_the_served_list_not_a_list_the_page_works_out(service, pages):
    url, _store, _ = service(ring_kept)
    p = pages(url, size=PHONE, load=False)
    serve_offered_without(p, "4.7", TITLES[LEARN])
    p.load()
    continue_setup(p, "4.7")
    names = [t["text"] for t in screen(p)["tiles"]]
    assert TITLES[LEARN] not in names, "the service left that goal out: the page may not put it back"
    assert sorted(names) == sorted([*(TITLES[h] for h in HANDLES if h != LEARN), NOT_YET]), names
    assert offered_titles(url, "start", "4.7") and TITLES[LEARN] in offered_titles(url, "start", "4.7"), (
        "the real service still lists it: only the in-flight copy lost it"
    )


# ================================================================ 4.11: break down another goal, or go to the grid
def test_4_11_offers_the_goals_not_broken_down_yet_then_go_to_my_grid_below_them(service, pages):
    url, _store, _ = service(hull_done)
    p = pages(url, size=PHONE)
    continue_setup(p, "4.11")
    s = screen(p)
    names = [t["text"] for t in s["tiles"]]
    others = [TITLES[h] for h in HANDLES if h != HULL]
    assert sorted(names[:-1]) == sorted(others), names
    assert names[-1] == GRID, "Go to my grid stands below the goals"
    assert TITLES[HULL] not in names, "the goal just broken down is never offered again"
    ys = [t["top"] for t in s["tiles"]]
    assert ys == sorted(ys) and ys[-1] > ys[-2], "it is drawn below them, not beside or above"
    assert [t["pressed"] for t in s["tiles"]] == ["false"] * len(names)
    assert s["native"] == 0
    clean(p)


def test_4_11_after_a_second_goal_offers_neither_of_the_two_broken_down(service, pages):
    url, _store, _ = service(both_done)
    p = pages(url, size=PHONE)
    continue_setup(p, "4.11")
    names = [t["text"] for t in screen(p)["tiles"]]
    assert sorted(names[:-1]) == sorted(TITLES[h] for h in HANDLES if h not in (HULL, LEARN)), names
    assert names[-1] == GRID
    assert TITLES[HULL] not in names and TITLES[LEARN] not in names


def test_next_with_nothing_picked_at_4_11_saves_nothing_beside_a_goal_that_opens_its_block_with_4_4_first(
    service, pages
):
    url, _store, sitting = service(hull_done)
    learn = sitting[1].ids[LEARN]
    p = pages(url, size=PHONE)
    continue_setup(p, "4.11")
    press_next(p)
    c1.stays_on(p, "4.11")
    assert drafts_of(p, "4.11") == []
    p.tap(tile(p, TITLES[LEARN]))
    assert pressed(p, "4.11") == [TITLES[LEARN]]
    p.tap(tile(p, TITLES["new:4.1.2"]))
    assert pressed(p, "4.11") == [TITLES["new:4.1.2"]], "one pressed at most"
    p.tap(tile(p, TITLES[LEARN]))
    p.saving(lambda: press_next(p))
    last = drafts_of(p, "4.11")[-1]
    assert (last["session"], last["scope"], last["question"], last["item"]) == (
        "another-goal",
        "centre",
        "4.11",
        "1",
    ), last
    assert last["value"] == {"item": learn}, last["value"]
    p.expect(p.q("4.4")).to_be_visible()  # the unfinished goal has no test of done: its 4.4 comes first
    assert screen(p)["qid"] == "4.4"


def test_go_to_my_grid_saves_the_choice_and_opens_the_first_day(service, pages):
    url, _store, _ = service(hull_done)
    p = pages(url, size=PHONE)
    continue_setup(p, "4.11")
    p.tap(tile(p, GRID))
    assert pressed(p, "4.11") == [GRID]
    p.saving(lambda: press_next(p))
    last = drafts_of(p, "4.11")[-1]
    assert (last["session"], last["question"], last["item"], last["value"]) == (
        "another-goal",
        "4.11",
        "1",
        {"choice": GRID},
    ), last
    p.expect(p.page.locator("#first-day")).to_be_visible()
    clean(p)


def test_4_11_tiles_follow_the_served_list_not_a_list_the_page_works_out(service, pages):
    url, _store, _ = service(hull_done)
    p = pages(url, size=PHONE, load=False)
    serve_offered_without(p, "4.11", TITLES["new:4.1.2"])
    p.load()
    continue_setup(p, "4.11")
    names = [t["text"] for t in screen(p)["tiles"]]
    assert TITLES["new:4.1.2"] not in names
    assert sorted(names[:-1]) == sorted(TITLES[h] for h in HANDLES if h not in (HULL, "new:4.1.2")), names
    assert names[-1] == GRID
    assert TITLES["new:4.1.2"] in offered_titles(url, "another-goal", "4.11")


@pytest.mark.parametrize(
    ("build", "shows"),
    [(three_live, True), (hull_done, False), (three_live_and_said, False)],
    ids=["three live, not said yet", "one live", "three live, already said"],
)
def test_the_advice_line_shows_once_beside_the_choice_only_when_a_pick_would_pass_three_live(
    service, pages, build, shows
):
    url, _store, _ = service(build)
    p = pages(url, size=PHONE)
    continue_setup(p, "4.11")
    s = screen(p)
    assert s["boxText"].count(ADVICE) == (1 if shows else 0), s["boxText"]
    assert s["text"].count(ADVICE) == (1 if shows else 0), "never anywhere else on the screen"


# ================================================================ phone
@pytest.mark.parametrize("which", ["4.7", "4.11"])
def test_the_pickers_read_in_one_page_keys_44_px_and_no_sideways_overflow_at_390(service, pages, which):
    url, _store, _ = service(ring_kept if which == "4.7" else hull_done)
    p = pages(url, size=PHONE)
    continue_setup(p, which)
    s = screen(p)
    assert s["overflow"] <= 0, f"sideways overflow of {s['overflow']}px at 390"
    small = [(k["text"], k["h"]) for k in s["keys"] if k["h"] < 44 - 0.5]
    assert small == [], f"every key at least 44 px tall: {small}"
    assert [t for t in s["tiles"] if t["h"] < 44 - 0.5] == []
    primary = [k for k in s["keys"] if k["text"] == NEXT]
    assert len(primary) == 1 and primary[0]["h"] >= 56 - 0.5, "one primary key, 56 px"
    assert s["native"] == 0
    assert len(s["tiles"]) >= 2, "there is something to choose on the screen"
    clean(p)
