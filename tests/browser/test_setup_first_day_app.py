# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Slice 13d2: Session 7 (the optional help part) and the first day (Session 8) in the `/app` shell: the help questions, then the overview with `Suggested next`, a first Done and
the chain shown once. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_first_day_app.py

Story 7.9, the criteria a browser can see. The hooks of `support_setup_app.py` and the opener of 12b7 / 12e hold (`Menu` > `Setup questions` > the row `[data-part="<part id>"]` > `Do this now`);
every question text is read from the served script (`/api/setup/script?session=<part>`), never typed, and compared with the words of the story. The panel and the notice are
slice 7a2's (`[role=dialog]` with `button[data-action="done"]`, `#notice` reading `Recorded. Undo`); nothing of them is asked again.

THE DOM CONTRACT (derived: the plan gives no hooks; every word in backticks is product copy)
    help (Session 7)   the part id `help`; it needs only the centre kept. One visible `[data-question]` at a time: `7.1`, `7.2`, `7.3` (a text field each, then a row of tiles, one per served choice,
                       buttons with aria-pressed, one pressed at most). The drafts are `centre|7.1|0`, `centre|7.2|0` and `centre|7.3|0` (the tile's words verbatim).
                       The row of the optional part in the list carries a second key `Not now` beside `Do this now` (no other part's row has it): one `skip_session` for `help`, nothing recorded
                       (no draft, no `#keep`, no `Keep these answers`). Answered, the part ends on `#keep` with `Keep these answers`; kept, `help` is in `Settings.setup_kept`, the centre holds
                       the first answer as `look_back_json.help_needed`, the second is a Step owned by the person and the third is `Settings.agent_company` (`daily_question`, `weekly_review`
                       or `nothing`).
    the first day      the part id `first-day` (needs the routine kept). `Do this now` sends one `open_session` for it, closes the list and shows `#first-day` ABOVE the grid, never over it
                       (its bottom is at or above the top of `.board`), holding: the sentence `Tap a square to open it, then tap what you want to do.` once, the thumb sentence, and, when no
                       square has a target today, `Nothing scheduled today` (never otherwise). The grid below it is the overview: exactly one square carries `data-suggested="true"` (the one
                       the day names) and the words `Suggested next` in its label; a parked related Goal is drawn flat (class `flat`), a live one is not. Before the part is opened there is no
                       `#first-day` and none of its words.
    the first Done     the panel's `Done` on a square: one `record_event` kind `done`; a refused write is no Done (no chain, no `Recorded`, no event in the store); recorded, the square changes,
                       `#notice` reads `Recorded. Undo` and `#chain` (derived) shows INSIDE `#first-day`: from the thing done through its Milestone and related Goal to the centre Goal, each title and
                       each hop's reason, and `[data-role="why"]` (derived) holding the centre Goal's why (any of its purposes, as `goal_chain` gives them). Once: a second Done does not show a chain for
                       its square, and a reload shows none.
    nothing is due     `Nothing scheduled today` in `#first-day`; the person taps a square and `Plan for today` (the panel's `data-action="plan_for_today"`) sends one `record_event` kind `planned_today`.
    the last question  `[data-question="8.5"]` in `#first-day` once the first Done (or `Plan for today`) is recorded, its words the served ones; a field named by them (role textbox); the draft
                       goes as `save_draft` {session `first-day`, question `8.5`, item `0`, scope `centre`, value as typed} and `Settings.grid_time_and_place` holds the words as typed; no `Keep these
                       answers`, no `keep_session`; the status, in the words of a setting saved straight (`Saved.`, never `Saved as a draft.`), or `Offline · this answer is not saved yet` with `Retry`). Left empty it saves nothing.
    Remind me then     a button `Remind me then` under the answer once it shows (not before), 44 px tall at least; the app sets no reminder before it is tapped (no request for one); tapped, a link
                       `Add to my calendar` (an `a` with `download`, derived) gives a calendar file holding `Your grid` and the words the person typed (before 10 Dec it is a file, not a notification).
    where              the chain and the sentences sit above the grid, never over it; every key of `#first-day` is 44 px tall at least; no sideways overflow at 390 px.
Must-refuse beside must-allow in every test below: `Not now` on the optional part beside none on another; a refused Done (no chain) beside a recorded one; one square suggested, never two; `Nothing scheduled today`
only where nothing is due; the reminder not set until it is tapped; an answer not saved while offline beside the same answer saved once the connection is back.
"""

import json
import re

import pytest
from support_polling import poll_until, watch_for
from support_record_and_patch import LOADED_AT
from support_setup_app import (
    BROWSER,
    KEEP_BUTTON,
    NEXT,
    NOW_MON,
    OFFLINE,
    PHONE,
    all_drafts,
    centre_kept,
    clean,
    draft,
    eventually,
    pages,  # noqa: F401
    question_text,
    served,
    service,  # noqa: F401
    settings_of,
    squash,
)
from support_setup_drafts_and_tools import set_setting

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

SENTENCE = "Tap a square to open it, then tap what you want to do."
THUMB = "Put Intendora where your thumb goes first: on the first screen, in place of the app you open without thinking."
NOTHING = "Nothing scheduled today"
RECORDED = "Recorded. Undo"
HELP = {
    "7.1": "What help will you need: information, advice, someone to check in?",
    "7.2": "Who could give it?",
    "7.3": "Which of your AI agents should keep you company on this, and how: one question a day, a weekly review, or nothing?",
}
LAST = "When will you look at your grid tomorrow, and where?"
TYPED = "At 7:30, at the kitchen table."  # the words as typed: a colon, a comma and a full stop must survive

CENTRE_TITLE, HULL_TITLE, MILESTONE_TITLE, STEP_TITLE = (
    "Sail across the Sound",
    "Rebuild the hull",
    "Old varnish gone",
    "Strip the varnish from one plank",
)
REASONS = [
    "It moves bare wood forward.",
    "Bare wood first.",
    "The hull is the boat.",
]  # the hops of the path through the Milestone
WHY = [
    "I will have done the thing I dreamt of.",
    "By next summer I sail across.",
]  # the centre's purposes; the page shows at least one


# ---------------------------------------------------------------- stores
def first_day_grid(due=True):
    """A centre, a live related Goal with a Milestone, a Step that serves both (its only position is under the Goal), a second Step, a Habit, and a parked Goal.

    On Monday 7 December 2026 the Habit and both Steps have a target today, the first Step is the one to do next (important and urgent). With `due=False` the
    only square with a schedule is a Habit of Thursdays: nothing has a target today.
    """
    base = {"important": False, "urgent": False, "owner": "person"}
    nodes = [
        {"id": "g-c", "type": "Goal", "title": CENTRE_TITLE, "centre": True, "live": True, "test_of_done": "On the far beach.",
         "purposes": {"for_me_counted": WHY[0], "sentence_by_date": WHY[1]}, **base},
        {"id": "g-hull", "type": "Goal", "title": HULL_TITLE, "live": True, "test_of_done": "The hull keeps the water out.", **base},
        {"id": "g-park", "type": "Goal", "title": "Learn rope work", "live": False, "test_of_done": "Every knot without looking.", **base},
    ]  # fmt: skip
    links = [
        {"type": "SUPPORTS", "from": "g-hull", "to": "g-c", "reason": REASONS[2], "position": 1, "rank": 1},
        {"type": "SUPPORTS", "from": "g-park", "to": "g-c", "reason": "Ropes come later.", "position": 2, "rank": 2},
    ]
    if due:
        nodes += [
            {"id": "m-hull", "type": "Milestone", "title": MILESTONE_TITLE, "test_of_done": "Bare wood.", "target_date": "2026-12-20", **base},
            {"id": "s-first", "type": "Step", "title": STEP_TITLE, "important": True, "urgent": True, "owner": "person"},
            {"id": "s-second", "type": "Step", "title": "Order the new planks", **base},
            {"id": "h-day", "type": "Habit", "title": "Sand for ten minutes", "minimum": "One plank.", "daily_target": 1, "mode": "count",
             "time_slots": [], "schedule": {"kind": "daily"}, **base},
        ]  # fmt: skip
        links += [
            {"type": "SUPPORTS", "from": "m-hull", "to": "g-hull", "reason": REASONS[1], "position": 1, "rank": 1},
            {"type": "SUPPORTS", "from": "s-first", "to": "g-hull", "reason": "One plank shows what the rest costs.", "position": 2, "rank": 1},
            {"type": "SUPPORTS", "from": "s-first", "to": "m-hull", "reason": REASONS[0], "position": None, "rank": 1},
            {"type": "SUPPORTS", "from": "s-second", "to": "g-hull", "reason": "Planks first.", "position": 3, "rank": 2},
            {"type": "SUPPORTS", "from": "h-day", "to": "g-hull", "reason": "A little each day.", "position": 4, "rank": 3},
        ]  # fmt: skip
    elif due is False:
        nodes.append(
            {"id": "h-thu", "type": "Habit", "title": "Oil the tools", "minimum": "One tool.", "daily_target": 1, "mode": "count",
             "time_slots": [], "schedule": {"kind": "weekdays", "weekdays": ["thursday"]}, **base}
        )  # fmt: skip
        links.append(
            {"type": "SUPPORTS", "from": "h-thu", "to": "g-hull", "reason": "Tools last.", "position": 1, "rank": 1}
        )
    return {
        "format": "intendora-grid/1",
        "settings": {"time_zone": "Europe/Paris", "day_start": "04:00"},
        "nodes": nodes,
        "links": links,
    }


def first_day_store(due=True):
    """`build(path)`: the first sitting kept up to the routine of the hull, the part `first-day` not opened."""

    def build(path):
        store = mod("store").open_store(str(path))
        mod("loader").load_grid(store, first_day_grid(due), now=LOADED_AT)
        mod("schema").ensure(store)
        set_setting(store, "setup_kept", ["centre", "ring", "start", "block:g-hull", "routine:g-hull"])
        return store

    return build


# ---------------------------------------------------------------- the page
def role_named(p, name):
    page = p.page
    return (
        page.get_by_role("button", name=name, exact=True)
        .or_(page.get_by_role("link", name=name, exact=True))
        .or_(page.get_by_role("menuitem", name=name, exact=True))
    )


def open_list(p):
    p.tap(p.page.get_by_role("button", name=re.compile(r"^Menu\b")))
    p.tap(role_named(p, "Setup questions"))


def row_of(p, part):
    return p.page.locator(f'[data-part="{part}"]')


def open_part(p, part):
    open_list(p)
    row = row_of(p, part)
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.shown.first).to_be_visible()


def open_first_day(p):
    open_list(p)
    row = row_of(p, "first-day")
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.page.locator("#first-day")).to_be_visible()


def at(p, qid):
    p.expect(p.q(qid)).to_be_visible()
    return p.q(qid)


def wait_until(p, check, seconds=5.0):
    """Poll `check()` making a Playwright call each round, so a request the page makes meanwhile is seen (a bare sleep would starve the page's events)."""
    return poll_until(lambda: (p.page.evaluate("true"), check())[1], seconds, 0.1)


SCREEN = """() => {
  const box = (e) => { if (!e) return null; const r = e.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, height: r.height }; };
  const day = document.querySelector('#first-day');
  const chain = document.querySelector('#chain');
  const board = document.querySelector('.board');
  const shown = (e) => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const keys = day ? [...day.querySelectorAll('button, a[href], [role=button]')].filter(shown).map((e) => ({ name: (e.textContent || '').trim(), height: e.getBoundingClientRect().height })) : [];
  return {
    day: day ? { text: day.innerText, box: box(day) } : null,
    chain: chain ? { text: chain.innerText, box: box(chain), inside: !!day && day.contains(chain), why: [...chain.querySelectorAll('[data-role="why"]')].map((e) => e.innerText) } : null,
    chains: document.querySelectorAll('#chain').length,
    board: box(board),
    scrollW: document.documentElement.scrollWidth,
    innerW: window.innerWidth,
    keys,
    body: document.body.innerText,
  };
}"""


def screen(p):
    """The first-day screen read in one go (it may change between two reads)."""
    return p.page.evaluate(SCREEN)


def suggested(p):
    return p.page.evaluate(
        "() => [...document.querySelectorAll('.board [data-suggested=\"true\"]')].map((e) => e.dataset.node)"
    )


def snap(p, node_id):
    return p.page.evaluate(
        """(id) => { const e = document.querySelector(`.board [data-node="${id}"]`);
        return { label: e.getAttribute('aria-label'), cls: [...e.classList].sort(), cell: e.dataset.cell || null, html: e.innerHTML }; }""",
        node_id,
    )


def square(p, node_id):
    return p.page.locator(f'.board [data-node="{node_id}"]').first


def press(p, node_id, action):
    """Tap a square, then the key `action` of its panel."""
    p.tap(square(p, node_id))
    dialog = p.page.locator('[role="dialog"]')
    p.expect(dialog).to_be_visible()
    key = dialog.locator(f'button[data-action="{action}"]')
    p.expect(key).to_have_count(1)
    p.tap(key)


def done_events(store, node_id, kind="done"):
    return store.query(
        "MATCH (e:Event {kind: $k})-[:ON]->(n:Node {id: $id}) RETURN count(e) AS n", {"k": kind, "id": node_id}
    )[0]["n"]


def in_order(text, parts):
    at_ = 0
    for part in parts:
        found = text.find(part, at_)
        assert found >= 0, (part, "is not after the words before it", text)
        at_ = found + len(part)


def fits(p):
    s = screen(p)
    assert s["scrollW"] <= s["innerW"], ("sideways overflow", s["scrollW"], s["innerW"])
    return s


# ================================================================ Session 7: the help part
def test_the_three_help_questions_come_one_per_screen_in_the_words_of_the_story(service, pages):
    url, store, _ = service(centre_kept)
    for qid, words in HELP.items():
        assert question_text(url, "help", qid) == words, qid
    assert served(url, "help")["questions"][2]["choices"] == ["one question a day", "a weekly review", "nothing"]
    p = pages(url)
    open_part(p, "help")
    one = at(p, "7.1")
    assert HELP["7.1"] in squash(one.inner_text())
    assert p.shown.count() == 1, "one question on the screen"
    assert not p.q("7.2").is_visible() and not p.q("7.3").is_visible(), "the next questions wait"
    assert "Second weekly review · 2 of 3" in p.text(), "the only progress mark is the part's label"
    p.field(one).first.fill("Advice on steaming planks.")
    assert eventually(lambda: draft(store, "centre|7.1|0")), "the answer is saved when the typing pauses"
    p.tap(p.button(NEXT))
    two = at(p, "7.2")
    assert HELP["7.2"] in squash(two.inner_text()) and p.shown.count() == 1
    assert not p.q("7.1").is_visible(), "the question before is gone"
    p.field(two).first.fill("Tom, on the first Sunday of January.")
    assert eventually(lambda: draft(store, "centre|7.2|0"))
    p.tap(p.button(NEXT))
    three = at(p, "7.3")
    assert HELP["7.3"] in squash(three.inner_text()) and p.shown.count() == 1
    tiles = {c: p.button(c, three) for c in ("one question a day", "a weekly review", "nothing")}
    assert all(t.count() == 1 and t.get_attribute("aria-pressed") == "false" for t in tiles.values()), (
        "a row of tiles, none pressed"
    )
    p.tap(tiles["a weekly review"])
    p.expect(tiles["a weekly review"]).to_have_attribute("aria-pressed", "true")
    p.tap(tiles["nothing"])
    p.expect(tiles["nothing"]).to_have_attribute("aria-pressed", "true")
    p.expect(tiles["a weekly review"]).to_have_attribute("aria-pressed", "false")  # one at most
    got = eventually(lambda: (draft(store, "centre|7.3|0") or {}).get("value") == "nothing")
    assert got, "the tile's own words are the draft"
    clean(p)


def test_passing_the_help_part_records_nothing_and_shows_no_keep_screen_beside_a_part_that_cannot_be_passed(
    service, pages
):
    url, store, _ = service(centre_kept)
    p = pages(url)
    open_list(p)
    help_row, ring_row = row_of(p, "help"), row_of(p, "ring")
    p.expect(help_row).to_be_visible()
    p.expect(ring_row).to_be_visible()
    assert p.button("Not now", ring_row).count() == 0, "a part that is not optional cannot be passed"
    p.tap(p.button("Not now", help_row))
    assert wait_until(p, lambda: len(p.writes("skip_session")) == 1), "one skip_session"
    assert p.writes("skip_session")[0]["session"] == "help"
    assert eventually(lambda: [str(x) for x in (settings_of(store).get("setup_skipped") or [])] == ["help"])
    assert all_drafts(store) == {}, "nothing is recorded"
    assert not [k for k in (settings_of(store).get("setup_kept") or []) if str(k).startswith("help")]
    assert p.writes("save_draft") == [] and p.writes("keep_session") == [] and p.writes("open_session") == []
    assert p.page.locator("#keep").count() == 0 and p.button(KEEP_BUTTON).count() == 0
    assert "Keep these answers" not in p.text()
    clean(p)


def test_answered_the_help_part_ends_on_keep_and_the_keep_writes_the_three_answers(service, pages):
    url, store, _ = service(centre_kept)
    typed = ["Advice on steaming planks.", "Ask Tom to look at my plank list on the first Sunday in January."]
    p = pages(url)
    open_part(p, "help")
    p.field(at(p, "7.1")).first.fill(typed[0])
    assert eventually(lambda: draft(store, "centre|7.1|0"))
    p.tap(p.button(NEXT))
    p.field(at(p, "7.2")).first.fill(typed[1])
    assert eventually(lambda: draft(store, "centre|7.2|0"))
    p.tap(p.button(NEXT))
    p.tap(p.button("one question a day", at(p, "7.3")))
    assert eventually(lambda: (draft(store, "centre|7.3|0") or {}).get("value") == "one question a day")
    assert p.page.locator("#keep").count() == 0, "no Keep screen before the last answer"
    p.tap(p.button(NEXT))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.expect(p.button(KEEP_BUTTON)).to_have_count(1)
    assert [k for k in (settings_of(store).get("setup_kept") or []) if str(k).startswith("help")] == [], (
        "nothing kept before the key"
    )
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.").first).to_be_visible()
    real = [w for w in p.writes("keep_session") if not w.get("dry_run")]
    assert len(real) == 1 and real[0]["session"] == "help", "Keep sends a dry run first, then one real keep"
    assert eventually(lambda: [k for k in (settings_of(store).get("setup_kept") or []) if str(k).startswith("help")])
    assert settings_of(store)["agent_company"] == "daily_question", "the tile's words, mapped by the script"
    steps = [r["t"] for r in store.query("MATCH (n:Step) WHERE n.owner = 'person' RETURN n.title AS t")]
    assert any(typed[1] in t for t in steps), ("a request to a person is a Step owned by the person", steps)
    centre = store.query("MATCH (n:Goal) WHERE n.centre = true RETURN n.look_back_json AS j")[0]["j"]
    held = json.loads(centre) if isinstance(centre, str) else centre
    assert held["help_needed"] == typed[0]
    clean(p)


# ================================================================ Session 8: the first day
def test_the_first_day_opens_on_the_overview_with_one_suggested_square_and_the_two_sentences_above_the_grid(
    service, pages
):
    url, store, _ = service(first_day_store(due=True), now=NOW_MON)
    p = pages(url)
    before = screen(p)
    assert before["day"] is None, "no first-day area before the part is opened"
    assert SENTENCE not in before["body"] and THUMB not in before["body"] and NOTHING not in before["body"]
    open_first_day(p)
    assert wait_until(p, lambda: len(p.writes("open_session")) == 1)
    assert p.writes("open_session")[0]["session"] == "first-day"
    s = fits(p)
    assert squash(s["day"]["text"]).count(SENTENCE) == 1, "one sentence for the two taps"
    assert THUMB in squash(s["day"]["text"])
    assert NOTHING not in s["body"], "something is due, so nothing says otherwise"
    assert s["day"]["box"]["bottom"] <= s["board"]["top"] + 1, (
        "above the grid, never over it",
        s["day"]["box"],
        s["board"],
    )
    day = json.loads(p.page.eval_on_selector("#day", "e => e.textContent"))
    named = [n["node_id"] for n in day["nodes"] if n.get("suggested_next")]
    assert named == ["s-first"] and suggested(p) == named, "exactly one square, the one the day names"
    assert "Suggested next" in snap(p, "s-first")["label"]
    assert all("Suggested next" not in (snap(p, i)["label"] or "") for i in ("s-second", "h-day", "g-hull", "g-park"))
    assert "flat" in snap(p, "g-park")["cls"] and "flat" not in snap(p, "g-hull")["cls"], (
        "parked is quiet, live is coloured"
    )
    assert eventually(lambda: str(settings_of(store).get("setup_complete_on"))[:10] == "2026-12-07"), (
        "the setup is complete"
    )
    assert all(k["height"] >= 44 for k in s["keys"]), s["keys"]
    clean(p)


def test_a_first_done_through_the_panel_shows_the_chain_to_the_centre_once(service, pages):
    url, store, _ = service(first_day_store(due=True), now=NOW_MON)
    p = pages(url, size=PHONE)
    open_first_day(p)
    assert screen(p)["chain"] is None, "no chain before a Done"
    before = snap(p, "s-first")
    # a refused write is not a Done
    p.page.route(
        "**/api/ops/record_event",
        lambda r: r.fulfill(
            status=409,
            content_type="application/json",
            body=json.dumps({"ok": False, "error": {"code": "refused", "message": "No."}}),
        ),
    )
    press(p, "s-first", "done")
    assert wait_until(p, lambda: len(p.writes("record_event")) == 1)
    p.page.wait_for_load_state("networkidle")  # the refusal has been answered and painted
    s = screen(p)
    assert s["chain"] is None and RECORDED not in s["body"], "a refused Done shows no chain and nothing called recorded"
    assert done_events(store, "s-first") == 0, "and nothing is stored"
    assert snap(p, "s-first") == before, "the square is unchanged"
    p.page.unroute("**/api/ops/record_event")
    # a person retrying a refused Done taps the Done key still in front of them (the open panel rests over the square's place now, so the square is no longer what they tap)
    again = p.page.locator('[role="dialog"] button[data-action="done"]')
    if again.count() == 1 and again.is_visible():
        p.tap(again)
    else:  # the panel closed on its own: open it again from the square
        press(p, "s-first", "done")
    assert wait_until(p, lambda: len(p.writes("record_event")) == 2)
    sent = p.writes("record_event")[1]
    assert sent["kind"] == "done" and sent["node_id"] == "s-first" and sent["idempotency_key"]
    # a first Done ever may carry the reward line of 7e (decision 0010): the notice starts with `Recorded.` and holds its Undo key; its further words are not pinned here
    p.expect(p.page.locator("#notice")).to_have_text(re.compile(r"^Recorded\."))
    p.expect(p.page.locator('#notice button[data-action="undo"]')).to_have_count(1)
    p.expect(p.page.locator("#first-day #chain")).to_be_visible()
    assert eventually(lambda: done_events(store, "s-first") == 1)
    after = snap(p, "s-first")
    assert (after["label"], after["cls"], after["html"]) != (before["label"], before["cls"], before["html"]), (
        "the square changes"
    )
    s = fits(p)
    assert s["chain"]["inside"], "the chain is shown in the first-day area"
    text = squash(s["chain"]["text"])
    in_order(text, [STEP_TITLE, MILESTONE_TITLE, HULL_TITLE, CENTRE_TITLE])
    for reason in REASONS:
        assert reason in text, ("the reason on each hop", reason)
    assert any(w in squash(" ".join(s["chain"]["why"])) for w in WHY), ("the centre Goal's why", s["chain"]["why"])
    assert s["chain"]["box"]["bottom"] <= s["board"]["top"] + 1, (
        "the chain is above the grid, never over it",
        s["chain"],
        s["board"],
    )
    assert all(k["height"] >= 44 for k in s["keys"]), s["keys"]
    # once: a second Done shows no chain of its own, and a reload shows none
    press(p, "s-second", "done")
    assert wait_until(p, lambda: len(p.writes("record_event")) == 3)
    assert eventually(lambda: done_events(store, "s-second") == 1)
    p.page.wait_for_load_state("networkidle")  # the second Done has been answered and painted
    again = screen(p)
    assert again["chains"] <= 1 and "Order the new planks" not in squash((again["chain"] or {"text": ""})["text"]), (
        "shown once"
    )
    p.load()
    assert screen(p)["chains"] == 0, "not again after a reload"
    clean(p, allowed=1)


def test_with_nothing_due_the_screen_says_so_and_plan_for_today_is_offered_on_a_square_the_person_chooses(
    service, pages
):
    url, store, _ = service(first_day_store(due=False), now=NOW_MON)
    p = pages(url)
    open_first_day(p)
    s = fits(p)
    assert NOTHING in squash(s["day"]["text"]), "the first-day screen says it"
    assert SENTENCE in squash(s["day"]["text"])
    assert s["day"]["box"]["bottom"] <= s["board"]["top"] + 1
    p.tap(square(p, "h-thu"))
    dialog = p.page.locator('[role="dialog"]')
    p.expect(dialog).to_be_visible()
    p.expect(dialog.locator('button[data-action="plan_for_today"]')).to_have_count(1)
    assert "Plan for today" in squash(dialog.inner_text())
    assert dialog.locator('button[data-action="done"]').count() == 0, "nothing to do today is not a Done"
    p.tap(dialog.locator('button[data-action="plan_for_today"]'))
    assert wait_until(p, lambda: len(p.writes("record_event")) == 1)
    sent = p.writes("record_event")[0]
    assert sent["kind"] == "planned_today" and sent["node_id"] == "h-thu"
    p.expect(p.page.locator("#notice")).to_have_text(RECORDED)
    assert eventually(lambda: done_events(store, "h-thu", "planned_today") == 1)
    assert done_events(store, "h-thu") == 0, "planning is not doing"
    clean(p)


def to_the_last_question(p):
    """The first Done is recorded; the last question shows."""
    open_first_day(p)
    press(p, "s-first", "done")
    p.expect(p.page.locator('#first-day [data-question="8.5"]')).to_be_visible()


def test_the_last_answer_is_saved_as_typed_with_no_keep_screen_and_the_reminder_is_set_only_by_a_tap(service, pages):
    url, store, _ = service(first_day_store(due=True), now=NOW_MON)
    words = question_text(url, "first-day", "8.5")
    assert words == LAST
    p = pages(url)
    to_the_last_question(p)
    box = p.page.locator('#first-day [data-question="8.5"]')
    assert LAST in squash(box.inner_text())
    field = box.get_by_role("textbox", name=LAST)
    p.expect(field).to_have_count(1)
    assert box.get_by_role("button", name="Remind me then", exact=True).count() == 0, "offered once there is an answer"
    # the window is the test's subject: nothing may happen in it (left empty it saves nothing)
    watch_for(p.page, lambda: p.writes("save_draft") != [], 0.7)
    assert p.writes("save_draft") == [], "left empty it saves nothing"
    assert settings_of(store).get("grid_time_and_place") in (None, "")
    p.saving(lambda: field.fill(TYPED))
    sent = p.writes("save_draft")[-1]
    assert {k: sent[k] for k in ("session", "question", "item", "scope", "value")} == {
        "session": "first-day",
        "question": "8.5",
        "item": "0",
        "scope": "centre",
        "value": TYPED,
    }
    assert sent["idempotency_key"]
    assert eventually(lambda: settings_of(store).get("grid_time_and_place") == TYPED), "saved as typed"
    p.expect(p.page.get_by_role("status").get_by_text("Saved.", exact=True).first).to_be_visible()
    assert p.page.locator("#keep").count() == 0 and p.button(KEEP_BUTTON).count() == 0
    assert "Keep these answers" not in p.text() and p.writes("keep_session") == []
    remind = p.page.locator("#first-day").get_by_role("button", name="Remind me then", exact=True)
    p.expect(remind).to_have_count(1)
    shape = remind.bounding_box()
    assert shape["height"] >= 44 and shape["y"] > field.bounding_box()["y"], ("under the answer, a key of 44 px", shape)
    asked = [r for r in p.requests if re.search(r"remind|calendar|\.ics|notif", r[1], re.I)]
    assert asked == [], "the app sets no reminder before it is tapped"
    assert {w[0] for w in p.write_requests()} <= {
        "/api/ops/record_event",
        "/api/ops/save_draft",
        "/api/ops/open_session",
        "/api/ops/note_shown",  # the morning strip's own note that it was painted, not a reminder
    }
    p.tap(remind)
    link = p.page.get_by_role("link", name="Add to my calendar", exact=True)
    p.expect(link).to_have_count(1)
    with p.page.expect_download() as taken:
        p.tap(link)
    from pathlib import Path

    content = Path(taken.value.path()).read_text(encoding="utf-8", errors="replace")
    assert "Your grid" in content and TYPED in content.replace("\\,", ",").replace("\\;", ";"), content
    fits(p)
    clean(p)


def test_an_answer_typed_offline_is_not_saved_and_is_saved_once_the_connection_is_back(service, pages):
    url, store, _ = service(first_day_store(due=True), now=NOW_MON)
    p = pages(url)
    to_the_last_question(p)
    box = p.page.locator('#first-day [data-question="8.5"]')
    field = box.get_by_role("textbox", name=LAST)
    p.offline(True)
    field.fill(TYPED)
    p.expect(box.get_by_text(OFFLINE)).to_be_visible()
    assert field.input_value() == TYPED, "the text stays in the field"
    assert settings_of(store).get("grid_time_and_place") in (None, ""), "nothing is saved while the save has no answer"
    assert "Saved." not in squash(box.inner_text()) and "Saved as a draft." not in squash(box.inner_text())
    p.offline(False)
    p.saving(lambda: p.tap(p.button("Retry", box)))
    assert eventually(lambda: settings_of(store).get("grid_time_and_place") == TYPED)
    p.expect(p.page.get_by_role("status").get_by_text("Saved.", exact=True).first).to_be_visible()
    assert [e for e in p.console_errors if not e.startswith("Failed to load resource")] == [], (
        p.console_errors
    )  # the lost connection is logged by the browser


def test_a_first_day_with_nothing_due_today_completes_the_setup_when_squares_have_targets_on_their_own_days(
    service, pages
):
    url, store, _ = service(
        first_day_store(due=False), now=NOW_MON
    )  # a Habit of Thursdays: a target on its own day, none today
    p = pages(url)
    assert settings_of(store).get("setup_complete_on") is None
    open_first_day(p)
    assert NOTHING in squash(screen(p)["day"]["text"])
    assert eventually(lambda: str(settings_of(store).get("setup_complete_on"))[:10] == "2026-12-07"), (
        "declining is fine"
    )
    clean(p)


def test_a_first_day_where_no_square_has_a_target_on_any_day_does_not_complete_the_setup(service, pages):
    url, store, _ = service(first_day_store(due=None), now=NOW_MON)  # the twin: no scheduled square at all
    p = pages(url)
    open_first_day(p)
    assert NOTHING in squash(screen(p)["day"]["text"])
    # the window is the test's subject: nothing may happen in it (the setup is not completed)
    watch_for(p.page, lambda: settings_of(store).get("setup_complete_on") is not None, 0.7)
    assert settings_of(store).get("setup_complete_on") is None
    assert "first-day" in {str(k) for k in (settings_of(store).get("setup_opened") or [])}, (
        "opened, and still not complete"
    )
    clean(p)
