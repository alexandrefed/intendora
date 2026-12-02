# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""The month's re-choice of the live goals (4.9, kind `pick_and_swap`, part `month-choice`) in the `/app` shell, and the idea placed from the later list. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_month_choice_picker_app.py

The gap: `pick_and_swap` appears in no file under src/intendora/web/static/, so 4.9 has no screen. The tiles come from the list the SERVICE gives (`offered`, `foundations` on the served
4.9; the server half is tests/service/test_month_choice_offered.py): the page never works out which goals may be chosen. The moment is the one the later-ideas tests make: the first sitting
kept (`seeded(path, "start")`) at the Monday of the first monthly revision (the default clock of the setup service, 7 Dec 2026), the part opened from `Menu` > `Setup questions` > `Do this now`.

THE SCRIPT'S OWN WORDS for 4.9 (sessions-v2.json, copied here; the tests read the question text from the served script and type none):
    answer_shape: one call, item `"0"`: {"moved_most": a live related Goal's id or null, "make_live": a parked related Goal's id or null, "park": a live related Goal's id or null, "reason": text or null};
        `make_live` and `park` are given together or both null, which means `No change`; with a swap, Keep sets the two `live` marks and writes `reason` as the newly parked goal's `parked_reason`,
        so 4.8 is not asked of it
    note: `No change` is an ordinary answer. Beside each live goal: its leverage line (4.7) if it has one; beside each waiting goal: its `For now I will say no` line (4.8); and, once, the
        foundations the person's past successes leaned on (3.2).      accepts_not_yet_known: true.

THE DOM CONTRACT (derived: the plan gives no hooks; every word in backticks is product copy exactly as served; a hook below is the tester's, to be followed by the builder)
    `[data-question="4.9"]` holds three groups, each `[data-group="<name>"]` (role group) of tiles, every goal tile a `button[data-goal="<goal id>"]` with `aria-pressed`, holding the goal's own words:
        `moved-most`  one tile per LIVE goal of the served `offered` (live: true), in the served order; each holds its leverage line (the served `leverage`) when it has one
        `make-live`   one tile per WAITING goal (live: false), in the served order; each holds its `say_no` line when it has one
        `park`        one tile per LIVE goal again (the goal that goes to wait)
        at most ONE tile of a group is pressed at a time (tapping another moves the press, tapping the pressed one takes it back); a goal never shows a line that is not its own.
    two more tiles in the question (buttons with aria-pressed, named exactly): `No change` (the ordinary answer: no swap) and `Not yet known` (the question's marker). Pressing either takes the
        press off `make-live` and `park`; pressing a tile of `make-live` or `park` takes it off `No change` and `Not yet known`.
    the foundations (the served `foundations`, the person's own words) are said once, in one element `[data-line="foundations"]` of the question holding each of them; absent when the service gives none.
    a text field (role textbox) for the reason of the swap, shown once a swap is complete (a goal in `make-live` AND one in `park` pressed); its text is `reason`, empty means null.
    `Next` (the primary key): with nothing pressed saves nothing and the screen stays; with only one side of a swap pressed saves nothing and the screen stays (Keep would refuse it); with a complete swap,
        `No change` or `Not yet known` pressed, sends `save_draft` {session `month-choice`, scope `centre`, question `4.9`, item `0`, value <the shape above>}: `No change` is
        {moved_most: <the pressed goal or null>, make_live: null, park: null, reason: null}, a swap {moved_most: <pressed or null>, make_live: <id>, park: <id>, reason: <text or null>},
        `Not yet known` is {"not_yet_known": true}. The page never sends a `note_shown` for this screen.
    Keep (`Keep these answers`) makes the pressed make-live goal live and the pressed park goal wait (`GET /api/day`: a waiting goal's cell is `parked`), and the reason is the parked goal's `parked_reason`.
    the page never offers a goal the service left out of `offered` (the tiles follow the served list in flight).
    at 390x844 with touch: every key and every tile 44 px tall at least, `Next` 56 px at least, no sideways overflow, no native select, checkbox or radio; the whole screen is read in ONE
        `page.evaluate` after every animation has ended (`document.getAnimations()` empty) and with no `aria-busy` box; no fixed sleep beyond a 150 ms poll step.

THE PLACED IDEA: `Place it now` opens the Add form; after `Add` and the part's Keep, the person opens their grid again (a fresh load of `/app`) and the placed square is there with the idea's words, and
the idea is no longer set aside. What the page offers after `Kept.` and whether it reloads are not pinned. (The dispatch of `intendora:idea-placed` is then dead code.)

Must-refuse beside must-allow in every test: Next with nothing picked, or half a swap, beside a complete one; a goal the service left out beside the goals it offered; the line shown beside
the goal that has it and absent from the goal that has none.
"""

import json
import re

import pytest
from support_keepv2 import CENTRE, HULL, LEARN, SAILS, SAND, TITLES, seeded
from support_setup_app import (
    BROWSER,
    KEEP_BUTTON,
    NEXT,
    NOT_BUSY,
    NOT_YET,
    PHONE,
    body,
    clean,
    draft,
    eventually,
    get_json,
    pages,  # noqa: F401
    save,
    served,
    service,  # noqa: F401
)
from test_setup_sitting_b_app import open_part
from test_setup_sitting_c1_app import stays_on, wait_until
from test_setup_sitting_c_more_app import primary

pytestmark = [pytest.mark.browser, BROWSER]

NO_CHANGE = "No change"
TRAILER, PEOPLE = "g-e", "g-f"
SAY_NO = "Not this year, so that the boat gets my winter."
SUCCESSES = [
    {"what": "My library qualification at 40.", "area": "habits and environment"},
    {"what": "Learning to swim at 44.", "area": "mind"},
]
REASON = "Nobody sails a dinghy in January. I will pick it up again in April."
LATER_WORDS = "Learn to weld"
EMPTY = {"moved_most": None, "make_live": None, "park": None, "reason": None}


# ---------------------------------------------------------------- the store
def month(path):
    """The first sitting kept: the hull and learning to sail live; sailing alone finished and waiting; the others waiting, one with its say-no line. A look back names two foundations."""
    store, who = seeded(path, "start")
    done = "n.test_of_done = 'Done when it is done.', n.unfinished = false"
    store.query(f"MATCH (n:Node {{id: $i}}) SET {done}, n.live = true RETURN n.id AS i", {"i": LEARN})
    store.query(f"MATCH (n:Node {{id: $i}}) SET {done}, n.live = false RETURN n.id AS i", {"i": SAILS})
    store.query("MATCH (n:Node {id: $i}) SET n.parked_reason = $r RETURN n.id AS i", {"i": SAND, "r": SAY_NO})
    store.query(
        "MATCH (c:Goal {centre: true}) SET c.look_back_json = $j RETURN c.id AS i",
        {"j": json.dumps({"successes": SUCCESSES})},
    )
    return store, who


def month_with_an_idea(path):
    """The same, 4.9 answered `No change`, and one idea set aside for later (the walk of the later-ideas file)."""
    store, who = month(path)
    save(store, body("4.9", EMPTY))
    save(store, {"question": "L.0", "scope": "centre", "item": "1", "value": LATER_WORDS})
    return store, who


# ---------------------------------------------------------------- the page
SCREEN = """() => {
  const box = [...document.querySelectorAll('[data-question]')].find((e) => e.offsetParent !== null);
  const setup = document.querySelector('#setup');
  if (!box) return { qid: null, keep: !!document.querySelector('#keep') && document.querySelector('#keep').offsetParent !== null };
  const squash = (t) => t.replace(/\\s+/g, ' ').trim();
  const rect = (e) => { const r = e.getBoundingClientRect(); return { h: r.height, w: r.width }; };
  const groups = {};
  for (const g of box.querySelectorAll('[data-group]')) {
    groups[g.dataset.group] = [...g.querySelectorAll('button[data-goal]')].map((b) => ({
      id: b.dataset.goal, text: squash(b.innerText), pressed: b.getAttribute('aria-pressed'), ...rect(b),
    }));
  }
  const named = [...box.querySelectorAll('button[aria-pressed]')].filter((b) => !b.dataset.goal)
    .map((b) => ({ text: squash(b.innerText), pressed: b.getAttribute('aria-pressed'), ...rect(b) }));
  const found = box.querySelectorAll('[data-line="foundations"]');
  const keys = [...setup.querySelectorAll('button')].filter((b) => b.offsetParent !== null).map((b) => ({ text: squash(b.innerText), h: b.getBoundingClientRect().height }));
  return {
    qid: box.dataset.question, keep: false, groups, named,
    foundations: found.length ? [...found].map((e) => squash(e.innerText)) : [],
    fields: [...box.querySelectorAll('input:not([type=hidden]), textarea')].filter((e) => e.offsetParent !== null).length,
    native: setup.querySelectorAll('select, input[type=checkbox], input[type=radio]').length,
    overflow: document.documentElement.scrollWidth - window.innerWidth,
    busy: !!setup.querySelector('[aria-busy="true"]'),
    keys, boxText: squash(box.innerText), text: squash(setup.innerText),
  };
}"""


def screen(p):
    """The whole screen in one read, after every animation has ended and the page has stopped building the next question."""
    p.page.wait_for_function(
        "() => document.getAnimations().length === 0 && !document.querySelector('#setup [aria-busy=\"true\"]')"
    )
    return p.page.evaluate(SCREEN)


def at_4_9(service, pages, build=month, size=PHONE, **kw):
    url, store, _ = service(build)
    p = pages(url, size=size, **kw)
    open_part(p, "month-choice")
    p.expect(p.q("4.9")).to_be_visible()
    return url, store, p


def tile(p, group, goal_id):
    return p.page.locator(f'[data-question="4.9"]{NOT_BUSY} [data-group="{group}"] button[data-goal="{goal_id}"]')


def named(p, name):
    return p.page.locator(f'[data-question="4.9"]{NOT_BUSY} button[aria-pressed]').filter(
        has_text=re.compile(rf"^\s*{re.escape(name)}\s*$")
    )


def pressed(p):
    s = screen(p)
    out = {g: [t["id"] for t in ts if t["pressed"] == "true"] for g, ts in s["groups"].items()}
    out["named"] = [t["text"] for t in s["named"] if t["pressed"] == "true"]
    return out


def press_next(p):
    """Tap the primary key if it can be tapped: a key that refuses by being disabled is a refusal too."""
    try:
        primary(p).first.tap(timeout=1500)
    except Exception as gone:  # noqa: BLE001 (a disabled or covered key times out: that is the refusal)
        if "Timeout" not in type(gone).__name__ and "Timeout" not in str(gone):
            raise


def drafts_of(p, qid="4.9"):
    return [w for w in p.writes("save_draft") if w.get("question") == qid]


def states(url):
    """`{goal id: state}` of the day's cells that name a node."""
    found = {}

    def walk(o):
        if isinstance(o, dict):
            if "node_id" in o and "state" in o:
                found[o["node_id"]] = o["state"]
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(get_json(url, "/api/day"))
    return found


def serve_offered_without(p, title):
    """Change the served script in flight: 4.9 loses the goal named `title` from its `offered`."""

    def handler(route):
        response = route.fetch()
        data = response.json()
        for q in data.get("questions", []):
            if q["id"] == "4.9" and isinstance(q.get("offered"), list):
                q["offered"] = [o for o in q["offered"] if o["title"] != title]
        route.fulfill(
            response=response, body=json.dumps(data), headers={**response.headers, "content-type": "application/json"}
        )

    p.page.route("**/api/setup/script**", handler)


def complete_swap(p):
    p.tap(tile(p, "moved-most", HULL))
    p.tap(tile(p, "make-live", SAILS))
    p.tap(tile(p, "park", LEARN))


# ================================================================ the screen
def test_4_9_draws_the_live_goals_and_the_waiting_goals_in_their_own_words_with_their_lines_and_the_foundations_once(
    service, pages
):
    url, store, p = at_4_9(service, pages)
    s = screen(p)
    offered = next(q for q in served(url, "month-choice")["questions"] if q["id"] == "4.9")["offered"]
    live = [o for o in offered if o["live"] is True]
    waiting = [o for o in offered if o["live"] is False]
    assert {o["id"] for o in live} == {HULL, LEARN} and {o["id"] for o in waiting} == {SAND, SAILS, TRAILER, PEOPLE}, (
        "the served list is what the page draws from"
    )
    assert [t["id"] for t in s["groups"]["moved-most"]] == [o["id"] for o in live], (
        "the live goals, in the served order"
    )
    assert [t["id"] for t in s["groups"]["park"]] == [o["id"] for o in live]
    assert [t["id"] for t in s["groups"]["make-live"]] == [o["id"] for o in waiting], (
        "the waiting goals, in the served order"
    )
    for group, goals in (("moved-most", live), ("make-live", waiting), ("park", live)):
        for t, o in zip(s["groups"][group], goals, strict=True):
            assert o["title"] in t["text"], (group, t["text"])
            assert t["pressed"] == "false", "nothing is pressed before the person picks"
    hull = next(t for t in s["groups"]["moved-most"] if t["id"] == HULL)
    leverage = next(o for o in live if o["id"] == HULL)["leverage"]
    assert leverage and leverage in hull["text"], "the live hull shows the line it was chosen with at 4.7"
    sand = next(t for t in s["groups"]["make-live"] if t["id"] == SAND)
    assert SAY_NO in sand["text"], "the waiting goal shows its say-no line"
    assert SAY_NO not in next(t for t in s["groups"]["make-live"] if t["id"] == SAILS)["text"], (
        "a goal with none shows none (must-refuse beside the goal that has one)"
    )
    assert SAY_NO not in hull["text"] and leverage not in sand["text"], "a line is beside its own goal only"
    assert s["foundations"] and len(s["foundations"]) == 1, "the foundations are said once"
    assert all(area in s["foundations"][0] for area in ("habits and environment", "mind"))
    assert s["text"].count("habits and environment") == 1, "never again beside each goal"
    assert sorted(t["text"] for t in s["named"]) == sorted([NO_CHANGE, NOT_YET]), s["named"]
    assert [t["pressed"] for t in s["named"]] == ["false", "false"]
    assert s["native"] == 0, "tiles are buttons, never a native select, checkbox or radio"
    assert CENTRE not in {t["id"] for ts in s["groups"].values() for t in ts}
    clean(p)


def test_no_foundations_line_when_the_service_gives_none(service, pages):
    def bare(path):
        store, who = month(path)
        store.query("MATCH (c:Goal {centre: true}) SET c.look_back_json = null RETURN c.id AS i")
        return store, who

    _url, _store, p = at_4_9(service, pages, bare)
    assert screen(p)["foundations"] == [], "nothing recorded, nothing said"


def test_one_tile_of_a_group_is_pressed_at_most_and_a_second_press_moves_it(service, pages):
    _url, _store, p = at_4_9(service, pages)
    p.tap(tile(p, "make-live", SAILS))
    assert pressed(p)["make-live"] == [SAILS]
    p.tap(tile(p, "make-live", TRAILER))
    assert pressed(p)["make-live"] == [TRAILER], "tapping another waiting goal moves the press"
    p.tap(tile(p, "make-live", TRAILER))
    assert pressed(p)["make-live"] == [], "a second tap on the pressed goal takes the pick back"
    p.tap(tile(p, "moved-most", HULL))
    p.tap(tile(p, "moved-most", LEARN))
    assert pressed(p)["moved-most"] == [LEARN]


def test_no_change_and_not_yet_known_take_the_press_off_the_swap_and_a_swap_takes_it_off_them(service, pages):
    _url, _store, p = at_4_9(service, pages)
    complete_swap(p)
    p.tap(named(p, NO_CHANGE))
    got = pressed(p)
    assert got["named"] == [NO_CHANGE] and got["make-live"] == [] and got["park"] == [], got
    p.tap(named(p, NOT_YET))
    assert pressed(p)["named"] == [NOT_YET], "one of the two answers at a time"
    p.tap(tile(p, "make-live", SAILS))
    assert pressed(p)["named"] == [], "a swap takes the press off the two answers"


# ================================================================ Next and what it saves
def test_next_with_nothing_picked_or_half_a_swap_saves_nothing_beside_a_complete_swap_that_saves_and_goes_on(
    service, pages
):
    _url, _store, p = at_4_9(service, pages)
    press_next(p)
    stays_on(p, "4.9")
    assert drafts_of(p) == [], "nothing picked, nothing saved"
    p.tap(tile(p, "make-live", SAILS))
    press_next(p)
    stays_on(p, "4.9")
    assert drafts_of(p) == [], "one side of a swap alone is not saved (Keep would refuse it)"
    p.tap(tile(p, "park", LEARN))
    p.saving(lambda: press_next(p))
    assert drafts_of(p), "with both sides the same key saves"
    assert wait_until(p, lambda: p.page.evaluate(SCREEN)["qid"] != "4.9"), "and the screen moves on"
    clean(p)


def test_a_swap_is_saved_in_the_shape_of_the_script_and_keep_makes_the_two_marks_and_writes_the_reason(service, pages):
    url, store, p = at_4_9(service, pages)
    complete_swap(p)
    p.page.locator('[data-question="4.9"] textarea, [data-question="4.9"] input[type=text]').first.fill(REASON)
    p.saving(lambda: press_next(p))
    last = drafts_of(p)[-1]
    assert (last["session"], last["scope"], last["question"], last["item"]) == ("month-choice", "centre", "4.9", "0"), (
        last
    )
    assert last["value"] == {"moved_most": HULL, "make_live": SAILS, "park": LEARN, "reason": REASON}, last["value"]
    assert last.get("idempotency_key")
    before = states(url)
    assert before[SAILS] == "parked" and before[LEARN] != "parked", "before Keep: the day is as it was"
    wait_until(p, lambda: p.page.locator("#keep:visible").count() > 0)
    p.expect(p.page.get_by_role("button", name=KEEP_BUTTON, exact=True)).to_be_visible()
    p.tap(p.page.get_by_role("button", name=KEEP_BUTTON, exact=True))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert eventually(lambda: states(url).get(SAILS) not in (None, "parked")), (
        "the goal made live is no longer parked on the day"
    )
    after = states(url)
    assert after[LEARN] == "parked", "the goal parked waits"
    assert after[HULL] != "parked", "a goal not in the swap keeps its mark"
    assert store.query("MATCH (n:Node {id: $i}) RETURN n.parked_reason AS r", {"i": LEARN})[0]["r"] == REASON
    assert store.query("MATCH (n:Node {id: $i}) RETURN n.live AS l", {"i": SAILS})[0]["l"] is True
    assert [
        str(d) for d in store.query("MATCH (n:Node {id: $i}) RETURN n.moved_most_on AS d", {"i": HULL})[0]["d"]
    ] == ["2026-12-07"]
    ops = {path for path, _body, _headers in p.write_requests()}
    assert ops <= {"/api/ops/save_draft", "/api/ops/keep_session", "/api/ops/open_session"}, (
        ops
    )  # the person's writes only: `note_shown` is the page's own and is never counted
    clean(p)


def test_no_change_is_saved_as_all_null_with_the_goal_that_moved_the_centre_most_and_keep_changes_no_live_mark(
    service, pages
):
    url, store, p = at_4_9(service, pages)
    p.tap(tile(p, "moved-most", HULL))
    p.tap(named(p, NO_CHANGE))
    p.saving(lambda: press_next(p))
    assert drafts_of(p)[-1]["value"] == {"moved_most": HULL, "make_live": None, "park": None, "reason": None}, (
        drafts_of(p)[-1]
    )
    live_before = states(url)
    wait_until(p, lambda: p.page.locator("#keep:visible").count() > 0)
    p.tap(p.page.get_by_role("button", name=KEEP_BUTTON, exact=True))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert states(url) == live_before, "No change moved no goal"
    assert store.query("MATCH (n:Node {id: $i}) RETURN n.parked_reason AS r", {"i": LEARN})[0]["r"] is None


def test_not_yet_known_is_saved_as_the_marker_and_the_screen_goes_on(service, pages):
    _url, _store, p = at_4_9(service, pages)
    p.tap(named(p, NOT_YET))
    p.saving(lambda: press_next(p))
    assert drafts_of(p)[-1]["value"] == {"not_yet_known": True}, drafts_of(p)[-1]
    assert wait_until(p, lambda: p.page.evaluate(SCREEN)["qid"] != "4.9")


def test_a_goal_the_service_left_out_is_never_drawn_and_the_others_still_are(service, pages):
    """The page never works out the list: one goal removed from the served `offered` in flight leaves every group; a goal the real service refuses (archived) is absent too."""
    url, store, _ = service(month)
    store.query("MATCH (g:Node {id: $i}) SET g.archived_at = datetime() RETURN g.id AS i", {"i": PEOPLE})
    p = pages(url, size=PHONE, load=False)
    serve_offered_without(p, TITLES["new:4.1.3"])  # the waiting `SAILS`
    p.load()
    open_part(p, "month-choice")
    p.expect(p.q("4.9")).to_be_visible()
    s = screen(p)
    seen = {t["id"] for ts in s["groups"].values() for t in ts}
    assert SAILS not in seen, "the service left that goal out: the page may not put it back"
    assert PEOPLE not in seen, "an archived goal is one Keep refuses: the service does not offer it, so no tile"
    assert {HULL, LEARN, SAND, TRAILER} <= seen, "the goals the service offered are all drawn"
    assert TITLES["new:4.1.3"] not in s["boxText"]
    assert any(
        o["id"] == SAILS
        for o in next(q for q in served(url, "month-choice")["questions"] if q["id"] == "4.9")["offered"]
    ), "the real service still lists it: only the in-flight copy lost it"


# ================================================================ phone
def test_the_screen_reads_in_one_page_keys_and_tiles_44_px_next_56_and_no_sideways_overflow_at_390(service, pages):
    _url, _store, p = at_4_9(service, pages)
    s = screen(p)
    assert s["overflow"] <= 0, f"sideways overflow of {s['overflow']}px at 390"
    assert [k for k in s["keys"] if k["h"] < 44 - 0.5] == [], [k for k in s["keys"] if k["h"] < 44 - 0.5]
    tiles = [t for ts in s["groups"].values() for t in ts] + s["named"]
    assert len(tiles) >= 8 and [t for t in tiles if t["h"] < 44 - 0.5] == [], "every tile at least 44 px"
    primary_keys = [k for k in s["keys"] if k["text"] == NEXT]
    assert len(primary_keys) == 1 and primary_keys[0]["h"] >= 56 - 0.5, "one primary key, 56 px"
    assert s["native"] == 0 and s["busy"] is False
    clean(p)


# ================================================================ the idea placed from the later list
def node_ids_titled(store, title):
    return [r["i"] for r in store.query("MATCH (n:Node {title: $t}) RETURN n.id AS i", {"t": title})]


def test_an_idea_placed_now_shows_on_the_grid_without_a_reload_and_without_another_read_of_the_day(service, pages):
    """`intendora:idea-placed` is dispatched when the idea is placed and nobody listens. What the person must see: the placed square on the grid straight after `Add`.
    Green means the write's own answer paints it (the dispatch is dead code); red means the grid needs the listener."""
    url, store, _ = service(month_with_an_idea)
    p = pages(url, size=PHONE)
    open_part(p, "month-choice")
    p.expect(p.q("L.1")).to_be_visible()
    p.tap(p.button("Place it now", p.q("L.1")))
    form = p.page.locator('[role="dialog"]')
    p.expect(form).to_be_visible()
    assert form.get_by_label(re.compile(r"^Title$")).input_value() == LATER_WORDS
    goal_title = TITLES["new:4.1.1"]
    form.get_by_role("button", name=goal_title, exact=True).tap()
    form.get_by_label(re.compile(rf"^How does this help {re.escape(goal_title)}\?$")).fill(
        "A thing the boat will need."
    )
    assert node_ids_titled(store, LATER_WORDS) == [], "nothing is placed before Add"
    form.get_by_role("button", name="Add", exact=True).tap()
    assert eventually(lambda: p.writes("create_node")), "Add sent no create_node"
    (call,) = p.writes("create_node")
    assert call["later_idea"] == "centre|L.0|1", call
    (new_id,) = eventually(lambda: node_ids_titled(store, LATER_WORDS))
    finish_part(p)
    p.load()  # the person opens their grid again: neither the key after Keep nor a reload is pinned
    square = p.page.locator(f'[role="gridcell"][data-node="{new_id}"]')
    assert wait_until(p, lambda: square.count() >= 1), "the grid shows no square for the placed idea"
    assert LATER_WORDS in square.first.inner_text() or LATER_WORDS in (
        square.first.get_attribute("aria-label") or ""
    ), "the square carries the idea's words"
    assert draft(store, "centre|L.0|1") is None, "the idea is no longer set aside"
    clean(p)


def finish_part(p):
    """The part ends: Next past the idea, then Keep. What the page offers after `Kept.` is not pinned."""
    p.expect(p.q("L.1")).to_be_visible()
    p.tap(p.button(NEXT))
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()


def test_an_idea_not_placed_leaves_no_square_on_the_grid(service, pages):
    """The must-refuse beside the one above: `Keep it for later` places nothing, and the draft stays parked."""
    url, store, _ = service(month_with_an_idea)
    p = pages(url, size=PHONE)
    open_part(p, "month-choice")
    p.expect(p.q("L.1")).to_be_visible()
    p.tap(p.button("Keep it for later", p.q("L.1")))
    assert eventually(lambda: [w for w in p.writes("save_draft") if w.get("question") == "L.1"])
    assert node_ids_titled(store, LATER_WORDS) == [] and p.writes("create_node") == []
    assert draft(store, "centre|L.0|1")["status"] == "parked"
