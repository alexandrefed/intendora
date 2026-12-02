# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Slice 13b2: Sitting C part 1 continued in the `/app` shell: what I start this week (5.9), this week's Quest and my research question (5.7 to 5.8c), a block whose
eight positions are full, an ongoing goal (no 5.3 to 5.5, one offer of a checkable Milestone) and a live goal that is not broken down yet. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_sitting_c_more_app.py

Story 7.7, the criteria a browser can see. It builds on the hooks of 13a2 (`test_setup_sitting_c1_app.py`: its opener, its `block_before` store, its keys) and of
`support_setup_app.py`; it imports them, it defines no second copy. Every question id and word is read from the served script, or is the story's own words.

THE DOM CONTRACT (derived: the plan gives no hooks; every word in backticks is product copy; a hook below is the tester's, to be followed by the builder)
    5.9 picks      the question word for word, and never `This question is not answered on this screen yet.` One tile per 5.1 item that is `once` at 5.2 and not crossed
                   out at 5.1b, in the order of the list: `[data-pick="<handle>"]` (a button with aria-pressed, the item's words in it). A repeated or crossed-out item has no tile.
                   Tapping a tile picks it (aria-pressed true) and adds a row `[data-picked="<handle>"]` holding the item's words and one `input[type=date]`; the rows stand in the
                   order the tiles were tapped (that order is the rank); tapping a picked tile takes the pick back (the row goes). The draft `<goal id>|5.9|0` is
                   `[{"item": <handle>, "due_date": "YYYY-MM-DD"}, ...]` in that order, saved when every picked row has its date (never before: the service refuses a pick without
                   a date); `Next` with a picked row that has no date does not go on. `Not yet known` (a toggle) saves the marker and lets `Next` go on.
    5.7 the Quest  one screen: `[data-field="title"]` (a textbox), `[data-field="result"]` (a textbox: the one-line result) and `[data-field="steps"]` (one textbox, ONE STEP PER LINE,
                   blank lines dropped). The draft `<goal id>|5.7|0` is `{"title": ..., "result": ..., "steps": [...]}` in the order typed, saved when all three are filled (the service
                   refuses less); `Next` with one of them empty does not go on. `Not yet known` saves the marker and lets `Next` go on.
    5.8a/5.8b/5.8c the research question: three screens, one question each, in that order: a textbox, a date (`input[type=date]`), a textbox (the yes or no it decides). Drafts
                   `<goal id>|5.8a|0` (text), `|5.8b|0` (`YYYY-MM-DD`), `|5.8c|0` (text). `Next` on 5.8b with no date does not go on.
    5.r            asks per new node of the session; the Quest's reason screen names the Quest's title and the research reason screen names the research question's words.
    a full block   on 5.6, when every one of the eight positions around the related Goal already holds a node: the words `Some of these belong under a new middle Goal.` and three keys
                   (buttons, aria-pressed): `Group some under a new middle Goal`, `Keep it off the grid until a position frees`, `Swap it with one already placed`. `Keep it off ...`
                   saves `{"title": <the Step>, "waiting": true}` (no position) and lets `Next` go on. `Swap it ...` shows the eight placed nodes as tiles `[data-swap="<1 to 8>"]`
                   (aria-pressed, the placed node's title in it); tapping one saves `{"title": <the Step>, "position": <n>, "swap": true}`. A position that is taken is never saved as
                   the Step's position by tapping its tile. With a free position left, none of this shows and the free tile saves as in 13a2. What `Group some ...` does after the
                   tap is not pinned (no screen is designed for it).
    ongoing goal   Session 5 for a goal that is ongoing: no screen of 5.3 or 5.4, no 5.5 (it is not offered `after-this-goal` in `Setup questions`) and no 5.o1: that question belongs to
                   the first monthly revision (the `ongoing-target` part, decision 0012), not to Session 5. Keep makes no Milestone.
    not broken down  a live Goal with no Milestone and no Step: the accessible name of every one of its squares on the grid carries `Not broken down yet`, its block view (`Open block`)
                   reads `Not broken down yet`, and its panel offers the key `Break this goal down`, which opens Session 5 for that goal; a Step's panel offers no such key.
    the end        `#keep` with `Keep these answers`; Keep sends a dry run first; then `Kept.`.
Must-refuse beside must-allow in every test: no tile for a repeated item beside the tiles of the once items; no date, no move on, beside a date; the Quest refused with no step beside
accepted with one; a full block offers three choices beside a block with a free position that offers none; an ongoing goal skips 5.3 beside a goal that is not ongoing and is asked it;
5.5 offered for a goal with an end beside none for an ongoing one; the label on the empty live goal beside none on a broken-down one, on a parked one and on a Step.
"""

import re
from unittest import mock

import pytest
import support_keepv2 as keepv2
import test_setup_sitting_c1_app as c1
from support_keep_session import inner, keep
from support_keepv2 import HULL, HULL_SCOPE, LEARN, SEED_IDS, TITLES, block_items, fx, seeded
from support_panel_and_notice_pages import open_panel_of as fix7_open_panel_of
from support_polling import poll_until, watch_for
from support_setup_app import (
    BROWSER,
    KEEP_BUTTON,
    NEXT,
    NOT_YET,
    PHONE,
    QUESTION,
    clean,
    draft,
    entries,
    eventually,
    pages,  # noqa: F401
    save_entries,
    served,
    service,  # noqa: F401
    squash,
)

pytestmark = [pytest.mark.browser, BROWSER]

SCOPE = c1.SCOPE  # the fixture's own name for the hull's block, `new:4.1.1`
LEARN_HANDLE = "new:4.1.4"
HULL_TITLE, LEARN_TITLE = TITLES[SCOPE], TITLES[LEARN_HANDLE]
ELSEWHERE = "This question is not answered on this screen yet."
FULL = "Some of these belong under a new middle Goal."
GROUP, WAIT, SWAP = (
    "Group some under a new middle Goal",
    "Keep it off the grid until a position frees",
    "Swap it with one already placed",
)
POSITIONS, POSITION_GROUP = c1.POSITIONS, c1.GROUP
BREAK, NOT_BROKEN = "Break this goal down", "Not broken down yet"
ITEMS = block_items(HULL_SCOPE)
D1, D5 = "2026-12-10", "2026-12-12"  # two dates after the clock's Monday 7 December 2026
STEP_TEXT = "Clear the bench and plug in the heat gun."
QUEST = {
    "title": "Replace the planks",
    "result": "Two new larch planks riveted in on the port side.",
    "steps": ["Order the larch", "Steam and fit the first plank", "Rivet it"],
}
key = c1.key
at = c1.at
stays_on = c1.stays_on
wait_until = c1.wait_until


def filled(text, title):
    """The served text with the related goal's title put in (the service keeps the placeholder)."""
    return text.replace("[related goal]", title).replace("..", ".")


def question(url, part, scope, qid):
    return next(q for q in served(url, part, scope)["questions"] if q["id"] == qid)


# ---------------------------------------------------------------- the page
def open_part(p, part, scope):
    """`Menu` > `Setup questions` > the row of the part for the goal > `Do this now`; waits for a question or `#keep`."""
    p.tap(p.page.get_by_role("button", name=re.compile(r"^Menu\b")))
    p.tap(c1.role_named(p, "Setup questions"))
    row = p.page.locator(f'[data-part="{part}"][data-scope="{scope}"]')
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.page.locator(f"{QUESTION}:visible, #keep:visible").first).to_be_visible()


def the_field(p, box, name):
    return p.field(box.locator(f'[data-field="{name}"]')).first


def primary(p):
    return p.page.locator("#setup .sprimary button")


def on_screen(p):
    return squash(p.page.locator("#setup").inner_text())


def qid_now(p):
    p.page.locator(f"{QUESTION}:visible, #keep:visible").first.wait_for()
    if p.page.locator("#keep:visible").count():
        return "#keep"
    return p.page.locator(f"{QUESTION}:visible").first.get_attribute("data-question")


SIGNATURE = """() => {
  const box = [...document.querySelectorAll('[data-question]:not([aria-busy="true"])')].find((e) => e.offsetParent !== null);
  if (!box) return document.querySelector('#keep') ? '#keep' : '';
  const copy = box.cloneNode(true);
  copy.querySelectorAll('[role=status]').forEach((e) => e.remove());
  return box.dataset.question + '|' + copy.innerText.replace(/\\s+/g, ' ').trim();
}"""

# The screen in ONE read: its question, what it names, and the value of its first field (null when it has none, as a screen that is going away).
STATE = """() => {
  const box = [...document.querySelectorAll('[data-question]:not([aria-busy="true"])')].find((e) => e.offsetParent !== null);
  if (!box) return { keep: !!document.querySelector('#keep'), qid: null, sig: '', value: null };
  const field = [...box.querySelectorAll('input:not([type=hidden]), textarea')].find((e) => e.offsetParent !== null);
  const copy = box.cloneNode(true);
  copy.querySelectorAll('[role=status]').forEach((e) => e.remove());
  return {
    keep: false,
    qid: box.dataset.question,
    sig: box.dataset.question + '|' + copy.innerText.replace(/\\s+/g, ' ').trim(),
    value: field ? field.value : null,
  };
}"""


def signature(p):
    """The screen on show by its question and what it names (the node's title), never by the `Saved as a draft.` line that comes and goes."""
    return p.page.evaluate(SIGNATURE)


def walk(p, store, scope, *, limit=45):
    """Press the one primary key through the part, up to the Keep screen; every answer is held already, so each screen is only passed.
    The first Step (5.6) and a reason (5.r) are answered when they are empty. A screen whose field has gone is moving on (the last question
    stays up while the Keep screen builds): it is read again, never filled.
    Returns `(question ids in the order shown, their screen texts)`: one entry for each screen, however long it showed."""
    seen, texts = [], []
    for _ in range(limit * 4):
        if len(seen) >= limit:
            break
        state = p.page.evaluate(STATE)
        if state["keep"]:
            return seen, texts
        qid, before, value = state["qid"], state["sig"], state["value"]
        if qid is None or (qid in ("5.6", "5.r") and value is None):  # moving on: look again
            poll_until(
                lambda: (lambda s: s["qid"] is not None and not (s["qid"] in ("5.6", "5.r") and s["value"] is None))(
                    p.page.evaluate(STATE)
                ),
                3,
                0.15,
            )
            continue
        box = p.q(qid)
        if qid == "5.6" and not value:
            p.field(box).first.fill(STEP_TEXT)
            p.tap(p.button("Top left", box.get_by_role("group", name=POSITION_GROUP)))
            assert eventually(lambda: draft(store, f"{scope}|5.6|0"))
        if qid == "5.r" and not value:
            p.field(box).first.fill("Because it moves the goal forward.")
            assert wait_until(
                p, lambda: bool(p.page.get_by_role("status").filter(has_text="Saved as a draft.").count())
            )
        p.page.wait_for_load_state("networkidle")  # the screen paints its saved answer before it holds still
        if p.page.evaluate(STATE)["sig"] != before and not p.page.evaluate(STATE)["keep"]:
            continue  # it moved while we waited
        seen.append(qid)
        texts.append(on_screen(p))
        p.tap(primary(p).first)
        assert wait_until(p, lambda b=before: p.page.evaluate(STATE)["sig"] != b), f"stuck on {qid}: {before}"
    raise AssertionError(f"no Keep screen after {limit} screens: {seen}")


# ---------------------------------------------------------------- stores
def picks_store(*, crossed=(), all_but_9=False):
    """The hull with every answer of `block` before 5.9 saved (`all_but_9`: after it too, so only 5.9 is left); `crossed` are 5.1 handles crossed out at 5.1b."""

    def build(path):
        store, who = c1.block_before("no-such-question" if all_but_9 else "5.9", leave_out={("5.9", "0")})(path)
        if crossed:
            save_entries(
                store,
                [{"id": "5.1b", "part": "block", "scope": f"<id:{SCOPE}>", "draft_item": "0", "value": list(crossed)}],
                SEED_IDS,
                who,
            )
        return store, who

    return build


def later_before(part, qid, scope=SCOPE, without=None, no_reasons=False):
    """The hull with the invented person's answers of a later part saved before `qid` (or every one but `without`)."""

    def build(path):
        store, who = seeded(path, "start")
        ents = entries(part, scope=scope)
        if (
            no_reasons
        ):  # the reasons are asked by the page, so no 5.r draft is held (the service asks one for each new node)
            ents = [e for e in ents if e["id"] != "5.r"]
        if without:  # the 5.r that names a thing of the left-out question is left out with it
            kept = [
                e
                for e in ents
                if e["id"] != without and not (e["id"] == "5.r" and str(e["draft_item"]).startswith(f"new:{without}."))
            ]
        else:
            cut = next((i for i, e in enumerate(ents) if e["id"] == qid), len(ents))
            kept = ents[:cut]
        save_entries(store, kept, SEED_IDS, who)
        return store, who

    return build


def make_ongoing(store, goal=LEARN):
    store.query(
        "MATCH (n:Node {id: $id}) SET n.ongoing = true, n.unfinished = false, n.live = true REMOVE n.test_of_done RETURN n.id AS id",
        {"id": goal},
    )


def ongoing_store(*, upto=None, leave_out=()):
    """Learning to sail, an ongoing live goal (no test of done), with its answers of `block` saved but for 5.3, 5.4 and what hangs on them: `upto` cuts at that question, `leave_out` are ids left unsaved."""

    def build(path):
        store, who = seeded(path, "start")
        make_ongoing(store)
        ents = [
            e
            for e in entries("block", scope=LEARN_HANDLE)
            if e["id"] not in ("4.4", "5.3", "5.4", *leave_out)
            and not (e["id"] == "5.r" and str(e["draft_item"]).startswith("new:5.3."))
            and not (
                e["id"] == "5.r" and e["draft_item"] == "new:5.6.0" and "5.6" in leave_out
            )  # a reason for a Step that is not there is refused
        ]
        if upto:
            ents = ents[: next((i for i, e in enumerate(ents) if e["id"] == upto), len(ents))]
        save_entries(store, ents, SEED_IDS, who)
        return store, who

    return build


def hull_not_ongoing_upto(qid):
    return c1.block_before(qid)


def with_children(n, parent=HULL, titled="Existing step {i}"):
    """`support_keepv2._related_grid` with `n` Steps already placed (positions 1 to n) under the goal: the seeded store then holds a block whose places are taken."""
    real = keepv2._related_grid

    def grid():
        data = real()
        base = {"important": False, "urgent": False, "owner": "person"}
        data["nodes"] += [{"id": f"f{i}", "type": "Step", "title": titled.format(i=i), **base} for i in range(1, n + 1)]
        data["links"] += [
            {"type": "SUPPORTS", "from": f"f{i}", "to": parent, "reason": f"Step {i} helps", "position": i, "rank": i}
            for i in range(1, n + 1)
        ]
        return data

    return grid


def block_with(n, upto="5.6"):
    def build(path):
        with mock.patch.object(keepv2, "_related_grid", with_children(n)):
            return c1.block_before(upto)(path)

    return build


def broken_down(path):
    """The hull broken down for real: a Milestone and Steps under it."""
    store, who = c1.all_answered(path)
    assert inner(keep(store, "block", scope=HULL))["kept"] is True
    return store, who


def with_a_step(path):
    """The hull live with one Step under it and no Milestone."""
    with mock.patch.object(keepv2, "_related_grid", with_children(1)):
        return seeded(path, "start")


# ================================================================ 5.9 what I start this week
def test_5_9_has_its_own_screen_not_the_elsewhere_line_with_a_tile_for_each_once_item_and_none_for_a_repeated_one(
    service, pages
):
    url, _store, _ = service(picks_store())
    said = question(url, "block", HULL, "5.9")["text"]
    assert said == "Which of these will you start this week, and by when will each be done?", said
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.9")
    assert said in squash(box.inner_text()), "the question word for word"
    assert ELSEWHERE not in on_screen(p), "5.9 is answered on this screen now"
    tiles = box.locator("[data-pick]")
    handles = [t.get_attribute("data-pick") for t in tiles.all()]
    assert handles == [f"new:5.1.{n}" for n in ("1", "2", "5", "6")], (
        f"the once items, in the list's order, the repeated 3 and 4 not among them: {handles}"
    )
    for h in handles:
        tile = box.locator(f'[data-pick="{h}"]')
        assert ITEMS[h.rsplit(".", 1)[1]] in tile.inner_text() and tile.get_attribute("aria-pressed") == "false", h
    assert box.locator("[data-picked]").count() == 0, "nothing is picked yet: no date field"
    clean(p)


def test_a_crossed_out_item_has_no_tile_beside_the_ones_that_are_not_crossed(service, pages):
    url, _store, _ = service(picks_store(crossed=["new:5.1.2"]))
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.9")
    handles = [t.get_attribute("data-pick") for t in box.locator("[data-pick]").all()]
    assert handles == ["new:5.1.1", "new:5.1.5", "new:5.1.6"], handles
    clean(p)


def test_picking_gives_each_a_date_and_the_order_tapped_is_the_order_saved_and_no_date_no_move(service, pages):
    url, store, _ = service(picks_store())
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.9")
    p.tap(box.locator('[data-pick="new:5.1.5"]'))
    p.tap(box.locator('[data-pick="new:5.1.1"]'))
    assert box.locator('[data-pick="new:5.1.5"]').get_attribute("aria-pressed") == "true"
    assert box.locator('[data-pick="new:5.1.2"]').get_attribute("aria-pressed") == "false", "only the ones tapped"
    rows = box.locator("[data-picked]")
    assert [r.get_attribute("data-picked") for r in rows.all()] == ["new:5.1.5", "new:5.1.1"], "the order tapped"
    assert ITEMS["5"] in rows.nth(0).inner_text() and ITEMS["1"] in rows.nth(1).inner_text()
    assert rows.nth(0).locator("input[type=date]").count() == 1 and rows.nth(1).locator("input[type=date]").count() == 1
    p.tap(key(p, NEXT))  # no date at all: refused
    stays_on(p, "5.9")
    rows.nth(0).locator("input[type=date]").fill(D5)
    p.tap(key(p, NEXT))  # one date of two: refused
    stays_on(p, "5.9")
    # the window is the test's subject: nothing may happen in it (a pick without its date is not saved)
    watch_for(p.page, lambda: draft(store, f"{HULL}|5.9|0") is not None, 0.7)
    assert draft(store, f"{HULL}|5.9|0") is None, "a pick without its date is not saved: the service would refuse it"
    rows.nth(1).locator("input[type=date]").fill(D1)  # beside it: every pick dated
    got = eventually(lambda: draft(store, f"{HULL}|5.9|0"))
    assert got and got["value"] == [{"item": "new:5.1.5", "due_date": D5}, {"item": "new:5.1.1", "due_date": D1}], got
    p.tap(key(p, NEXT))
    p.expect(p.q("5.9")).to_have_count(0)
    clean(p)


def test_tapping_a_picked_item_takes_the_pick_back_and_its_date_with_it(service, pages):
    url, store, _ = service(picks_store())
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.9")
    p.tap(box.locator('[data-pick="new:5.1.5"]'))
    p.tap(box.locator('[data-pick="new:5.1.1"]'))
    p.tap(box.locator('[data-pick="new:5.1.5"]'))
    assert [r.get_attribute("data-picked") for r in box.locator("[data-picked]").all()] == ["new:5.1.1"]
    assert box.locator('[data-pick="new:5.1.5"]').get_attribute("aria-pressed") == "false"
    box.locator('[data-picked="new:5.1.1"] input[type=date]').fill(D1)
    got = eventually(lambda: draft(store, f"{HULL}|5.9|0"))
    assert got and got["value"] == [{"item": "new:5.1.1", "due_date": D1}], got
    clean(p)


def test_5_9_may_be_not_yet_known_and_goes_on(service, pages):
    url, store, _ = service(picks_store())
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.9")
    p.tap(p.button(NOT_YET, box))
    assert p.button(NOT_YET, box).get_attribute("aria-pressed") == "true"
    got = eventually(lambda: draft(store, f"{HULL}|5.9|0"))
    assert got and got["value"] == {"not_yet_known": True}, got
    p.tap(key(p, NEXT))
    p.expect(p.q("5.9")).to_have_count(0)
    clean(p)


def test_the_picks_are_kept_as_steps_with_their_dates_and_ranks_in_the_order_given_and_the_part_ends_on_keep(
    service, pages
):
    url, store, _ = service(picks_store(all_but_9=True))
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.9")
    p.tap(box.locator('[data-pick="new:5.1.5"]'))
    p.tap(box.locator('[data-pick="new:5.1.1"]'))
    box.locator('[data-picked="new:5.1.5"] input[type=date]').fill(D5)
    box.locator('[data-picked="new:5.1.1"] input[type=date]').fill(D1)
    assert eventually(lambda: draft(store, f"{HULL}|5.9|0"))
    walk(p, store, HULL)
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()
    dry = p.writes("keep_session")
    assert dry and dry[0].get("dry_run") is True and dry[0].get("scope") == HULL, dry
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    rows = store.query(
        "MATCH (s:Step)-[r:SUPPORTS]->(:Node {id: $g}) WHERE s.title IN $t RETURN s.title AS t, toString(s.due_date) AS d, r.rank AS rank ORDER BY r.rank",
        {"g": HULL, "t": [ITEMS["5"], ITEMS["1"]]},
    )
    assert [(r["t"], r["d"][:10], r["rank"]) for r in rows] == [(ITEMS["5"], D5, 1), (ITEMS["1"], D1, 2)], rows
    clean(p)


# ================================================================ this week's Quest, the research question
def test_5_7_asks_for_the_quests_title_result_and_steps_in_order_and_nothing_less_is_saved_or_goes_on(service, pages):
    url, store, _ = service(later_before("next-step-unclear", "5.7"))
    said = question(url, "next-step-unclear", HULL, "5.7")["text"]
    assert said == "Is any of this a series that ends with one result? What is the result, in one line?", said
    p = pages(url)
    open_part(p, "next-step-unclear", HULL)
    box = at(p, "5.7")
    assert said in squash(box.inner_text()), "the question word for word"
    for name in ("title", "result", "steps"):
        assert p.field(box.locator(f'[data-field="{name}"]')).count() == 1, f"one textbox for the Quest's {name}"
    the_field(p, box, "title").fill(QUEST["title"])
    the_field(p, box, "result").fill(QUEST["result"])
    p.tap(key(p, NEXT))  # no Step yet: refused
    stays_on(p, "5.7")
    # the window is the test's subject: nothing may happen in it (less than title, result and a Step is not saved)
    watch_for(p.page, lambda: draft(store, f"{HULL}|5.7|0") is not None, 0.7)
    assert draft(store, f"{HULL}|5.7|0") is None, (
        "less than title, result and a Step is not saved: the service refuses it"
    )
    the_field(p, box, "steps").fill(
        "\n".join([QUEST["steps"][0], "", QUEST["steps"][1], QUEST["steps"][2]])
    )  # beside it: all three, a blank line between
    got = eventually(lambda: draft(store, f"{HULL}|5.7|0"))
    assert got and got["value"] == QUEST, "title, result and the Steps in the order typed, the blank line dropped"
    p.tap(key(p, NEXT))
    at(p, "5.8a")
    clean(p)


def test_5_7_may_be_not_yet_known_and_goes_on(service, pages):
    url, store, _ = service(later_before("next-step-unclear", "5.7"))
    p = pages(url)
    open_part(p, "next-step-unclear", HULL)
    box = at(p, "5.7")
    p.tap(p.button(NOT_YET, box))
    got = eventually(lambda: draft(store, f"{HULL}|5.7|0"))
    assert got and got["value"] == {"not_yet_known": True}, got
    p.tap(key(p, NEXT))
    at(p, "5.8a")
    clean(p)


def test_5_8a_5_8b_5_8c_are_three_screens_in_that_order_and_5_8b_needs_a_date(service, pages):
    url, store, _ = service(later_before("next-step-unclear", "5.8a"))
    asked = {q: question(url, "next-step-unclear", HULL, q)["text"] for q in ("5.8a", "5.8b", "5.8c")}
    assert asked == {
        "5.8a": "What do you not know yet that blocks the next step?",
        "5.8b": "How long will you give yourself to find out?",
        "5.8c": "What yes or no will the answer let you decide?",
    }
    p = pages(url)
    open_part(p, "next-step-unclear", HULL)
    box = at(p, "5.8a")
    assert asked["5.8a"] in squash(box.inner_text())
    p.expect(p.shown).to_have_count(1)
    p.field(box).first.fill("Whether the transom's oak is rotten inside.")
    assert eventually(lambda: draft(store, f"{HULL}|5.8a|0"))
    p.tap(key(p, NEXT))
    box = at(p, "5.8b")
    assert asked["5.8b"] in squash(box.inner_text())
    p.expect(p.shown).to_have_count(1)
    p.tap(key(p, NEXT))  # no date: refused
    stays_on(p, "5.8b")
    assert draft(store, f"{HULL}|5.8b|0") is None
    box.locator("input[type=date]").fill("2026-12-20")  # beside it
    got = eventually(lambda: draft(store, f"{HULL}|5.8b|0"))
    assert got and got["value"] == "2026-12-20", "the time limit is a date"
    p.tap(key(p, NEXT))
    box = at(p, "5.8c")
    assert asked["5.8c"] in squash(box.inner_text())
    p.expect(p.shown).to_have_count(1)
    p.field(box).first.fill("Whether I replace the transom or treat it.")
    got = eventually(lambda: draft(store, f"{HULL}|5.8c|0"))
    assert got and got["value"] == "Whether I replace the transom or treat it."
    clean(p)


def test_the_quest_and_the_research_step_are_kept_with_their_steps_time_limit_and_decision_and_each_reason_names_its_node(
    service, pages
):
    url, store, _ = service(later_before("next-step-unclear", None, without="5.7", no_reasons=True))
    p = pages(url)
    open_part(p, "next-step-unclear", HULL)
    box = at(p, "5.7")
    the_field(p, box, "title").fill(QUEST["title"])
    the_field(p, box, "result").fill(QUEST["result"])
    the_field(p, box, "steps").fill("\n".join(QUEST["steps"]))
    assert eventually(lambda: draft(store, f"{HULL}|5.7|0"))
    seen, texts = walk(p, store, HULL)
    reasons = [t for q, t in zip(seen, texts, strict=True) if q == "5.r"]
    assert len(reasons) == 2, seen
    assert any(QUEST["title"] in t for t in reasons), "the Quest's reason names the Quest"
    research_words = fx("5.8a", "0", HULL_SCOPE)
    assert any(research_words in t for t in reasons), "the research Step's reason names the research question"
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()
    dry = p.writes("keep_session")
    assert dry and dry[0].get("dry_run") is True and dry[0].get("session") == "next-step-unclear", dry
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    quests = store.query("MATCH (q:Quest) RETURN q.id AS id, q.title AS title, q.result AS result")
    assert [(q["title"], q["result"]) for q in quests] == [(QUEST["title"], QUEST["result"])]
    steps = store.query(
        "MATCH (s:Step)-[r:STEP_OF]->(:Quest {id: $q}) WHERE r.ended_at IS NULL RETURN s.title AS t, r.pos AS pos ORDER BY r.pos",
        {"q": quests[0]["id"]},
    )
    assert [(r["t"], r["pos"]) for r in steps] == [(t, i) for i, t in enumerate(QUEST["steps"], 1)], (
        "the Steps in the order given"
    )
    research = store.query(
        "MATCH (s:Step {title: $t}) RETURN toString(s.due_date) AS d, s.decision AS decision", {"t": research_words}
    )
    assert len(research) == 1 and research[0]["d"][:10] == fx("5.8b", "0", HULL_SCOPE), (
        "the research Step keeps its time limit"
    )
    assert research[0]["decision"] == fx("5.8c", "0", HULL_SCOPE), "and the yes or no it decides"
    clean(p)


# ================================================================ a block whose eight positions are full
def test_a_ninth_node_in_a_full_block_offers_group_wait_or_swap_and_a_block_with_a_free_place_offers_none(
    service, pages
):
    url, store, _ = service(block_with(7))  # beside: seven placed, one free
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.6")
    group = box.get_by_role("group", name=POSITION_GROUP)
    # the window is the test's subject: nothing may happen in it (a free position is left: no notice)
    watch_for(p.page, lambda: FULL in on_screen(p), 0.3)
    assert FULL not in on_screen(p), "a free position is left: no notice"
    assert p.button(GROUP).count() == 0 and p.button(WAIT).count() == 0 and p.button(SWAP).count() == 0, (
        "and none of the three choices"
    )
    p.field(box).first.fill(STEP_TEXT)
    p.tap(p.button("Top left", group))  # a taken position is never the Step's
    # the window is the test's subject: nothing may happen in it (a taken position is never the Step's)
    watch_for(p.page, lambda: draft(store, f"{HULL}|5.6|0") is not None, 0.7)
    assert draft(store, f"{HULL}|5.6|0") is None and p.button("Top left", group).get_attribute("aria-pressed") != "true"
    p.tap(p.button("Left", group))  # the free one is
    got = eventually(lambda: draft(store, f"{HULL}|5.6|0"))
    assert got and got["value"] == {"title": STEP_TEXT, "position": 8}, got
    clean(p, allowed=1)


def test_the_full_block_says_so_and_offers_the_three_choices_word_for_word(service, pages):
    url, _store, _ = service(block_with(8))
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.6")
    p.expect(box.get_by_text(FULL)).to_be_visible()
    for name in (GROUP, WAIT, SWAP):
        p.expect(p.button(name, box)).to_be_visible()
        assert p.button(name, box).get_attribute("aria-pressed") == "false", name
        assert p.button(name, box).bounding_box()["height"] >= 44 - 0.5, name
    p.tap(p.button(WAIT, box))
    assert p.button(WAIT, box).get_attribute("aria-pressed") == "true"
    assert (
        p.button(SWAP, box).get_attribute("aria-pressed") == "false"
        and p.button(GROUP, box).get_attribute("aria-pressed") == "false"
    ), "one at most"
    clean(p)


def test_waiting_saves_the_step_with_no_position_and_goes_on(service, pages):
    url, store, _ = service(block_with(8))
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.6")
    p.field(box).first.fill(STEP_TEXT)
    p.tap(key(p, NEXT))  # nothing chosen yet: refused
    stays_on(p, "5.6")
    assert draft(store, f"{HULL}|5.6|0") is None
    p.tap(p.button(WAIT, box))  # beside it: the choice made
    got = eventually(lambda: draft(store, f"{HULL}|5.6|0"))
    assert got and got["value"] == {"title": STEP_TEXT, "waiting": True}, got
    p.tap(key(p, NEXT))
    p.expect(p.q("5.6")).to_have_count(0)
    clean(p, allowed=1)


def test_swapping_shows_the_eight_placed_nodes_and_saves_the_position_taken_with_swap(service, pages):
    url, store, _ = service(block_with(8))
    p = pages(url)
    open_part(p, "block", HULL)
    box = at(p, "5.6")
    p.field(box).first.fill(STEP_TEXT)
    p.tap(p.button(SWAP, box))
    tiles = box.locator("[data-swap]")
    p.expect(tiles).to_have_count(8)
    for n in range(1, 9):
        tile = box.locator(f'[data-swap="{n}"]')
        assert f"Existing step {n}" in tile.inner_text() and tile.get_attribute("aria-pressed") == "false", n
    # the window is the test's subject: nothing may happen in it (nothing is saved until one is chosen)
    watch_for(p.page, lambda: draft(store, f"{HULL}|5.6|0") is not None, 0.7)
    assert draft(store, f"{HULL}|5.6|0") is None, "nothing is saved until one is chosen"
    p.tap(box.locator('[data-swap="3"]'))
    assert box.locator('[data-swap="3"]').get_attribute("aria-pressed") == "true"
    got = eventually(lambda: draft(store, f"{HULL}|5.6|0"))
    assert got and got["value"] == {"title": STEP_TEXT, "position": 3, "swap": True}, got
    p.tap(key(p, NEXT))
    p.expect(p.q("5.6")).to_have_count(0)
    clean(p, allowed=1)


# ================================================================ an ongoing goal
def test_an_ongoing_goal_opens_on_no_milestone_screen_and_a_goal_with_an_end_is_asked_them(service, pages):
    url, _store, _ = service(hull_not_ongoing_upto("5.3"))  # beside: the hull has a test of done, the part opens on 5.3
    p = pages(url)
    open_part(p, "block", HULL)
    at(p, "5.3")
    clean(p)


def test_an_ongoing_goal_in_session_5_skips_5_3_to_5_5_is_asked_no_5_o1_and_keeps_no_milestone(service, pages):
    url, store, _ = service(ongoing_store(leave_out=("5.6",)))  # the first Step is the one question left
    p = pages(url)
    open_part(p, "block", LEARN)
    assert qid_now(p) == "5.6", "no Milestone screen: the part opens on the first Step"
    seen, _texts = walk(p, store, LEARN)
    assert "5.3" not in seen and "5.4" not in seen, (
        f"no Milestone is worked back from a test of done that an ongoing goal does not have: {seen}"
    )
    assert "5.5" not in seen and "5.o1" not in seen, f"5.5 and 5.o1 are not Session 5's: {seen}"
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert store.query("MATCH (m:Milestone) RETURN count(m) AS n")[0]["n"] == 0, "a Milestone is not made here"
    clean(p)


def test_a_goal_with_an_end_is_offered_the_successor_part_and_an_ongoing_one_is_not(service, pages):
    def build(path):
        store, who = seeded(path, "start")
        make_ongoing(store)
        return store, who

    url, _store, _ = service(build)
    p = pages(url)
    p.tap(p.page.get_by_role("button", name=re.compile(r"^Menu\b")))
    p.tap(c1.role_named(p, "Setup questions"))
    p.expect(p.page.locator('[data-part="block"][data-scope="g-a"]')).to_be_visible()
    assert p.page.locator(f'[data-part="after-this-goal"][data-scope="{HULL}"]').count() == 1, (
        "the hull has an end: 5.5 is offered for it"
    )
    assert p.page.locator(f'[data-part="after-this-goal"][data-scope="{LEARN}"]').count() == 0, (
        "an ongoing goal has no end to name a successor of: 5.5 is skipped"
    )


# ================================================================ a live goal not broken down yet
def labels_of(p, node):
    return p.page.locator(f'[role="gridcell"][data-node="{node}"]').evaluate_all(
        "els => els.map(e => e.getAttribute('aria-label'))"
    )


def test_an_empty_live_goal_reads_not_broken_down_yet_on_every_square_it_shows_and_no_other_square_does(service, pages):
    url, _store, _ = service(lambda path: seeded(path, "start"))
    p = pages(url)
    p.page.locator('[role="gridcell"][data-node]').first.wait_for()
    mine = labels_of(p, HULL)
    assert len(mine) >= 1 and all(NOT_BROKEN in (name or "") for name in mine), (
        f"the goal can show twice: every square of it says so: {mine}"
    )
    for other in ("g-b", "g-d", "g-centre"):  # parked goals and the centre
        assert all(NOT_BROKEN not in (name or "") for name in labels_of(p, other)), other
    clean(p)


def test_a_goal_that_is_broken_down_or_has_a_step_does_not_read_not_broken_down_yet(service, pages):
    url, _store, _ = service(broken_down)
    p = pages(url)
    p.page.locator('[role="gridcell"][data-node]').first.wait_for()
    assert all(NOT_BROKEN not in (name or "") for name in labels_of(p, HULL)), "a Milestone and Steps are under it"
    clean(p)


def test_a_goal_with_only_a_step_under_it_is_broken_down_enough_not_to_read_it(service, pages):
    url, _store, _ = service(with_a_step)
    p = pages(url)
    p.page.locator('[role="gridcell"][data-node]').first.wait_for()
    assert all(NOT_BROKEN not in (name or "") for name in labels_of(p, HULL))
    clean(p)


def open_panel_of(p, node):
    """A Goal's panel opens from its 3x3 (decision 0013: a press on a Goal travels there), any other square's from the square."""
    dialog = fix7_open_panel_of(p.page, f'[role="gridcell"][data-node="{node}"]')
    p.expect(dialog).to_be_visible()
    return dialog


def test_the_block_view_of_an_empty_live_goal_reads_it_too_and_a_broken_down_one_does_not(service, pages):
    url, _store, _ = service(lambda path: seeded(path, "start"))
    p = pages(url)
    p.page.locator('[role="gridcell"][data-node]').first.wait_for()
    open_panel_of(
        p, HULL
    )  # decision 0013: reaching the Goal's panel took the person into its 3x3, so its block is what shows behind the panel
    p.page.keyboard.press("Escape")
    p.expect(p.page.locator('[role="dialog"]')).to_have_count(0)
    block = p.page.locator('[data-view="block"]')
    p.expect(block).to_be_visible()
    assert NOT_BROKEN in squash(block.inner_text()), "the cue is in the block itself"


def test_the_block_view_of_a_broken_down_goal_does_not_read_it(service, pages):
    url, _store, _ = service(broken_down)
    p = pages(url)
    p.page.locator('[role="gridcell"][data-node]').first.wait_for()
    open_panel_of(
        p, HULL
    )  # decision 0013: reaching the Goal's panel took the person into its 3x3, so its block is what shows behind the panel
    p.page.keyboard.press("Escape")
    p.expect(p.page.locator('[role="dialog"]')).to_have_count(0)
    block = p.page.locator('[data-view="block"]')
    p.expect(block).to_be_visible()
    assert NOT_BROKEN not in squash(block.inner_text())


def test_the_panel_of_a_live_goal_offers_break_this_goal_down_which_opens_session_5_for_it_and_a_steps_panel_does_not(
    service, pages
):
    url, _store, _ = service(with_a_step)
    p = pages(url)
    p.page.locator('[role="gridcell"][data-node]').first.wait_for()
    step_dialog = open_panel_of(p, "f1")
    assert p.button(BREAK, step_dialog).count() == 0, "a Step is not broken down by Session 5"
    p.page.keyboard.press("Escape")
    p.expect(p.page.locator('[role="dialog"]')).to_have_count(0)
    dialog = open_panel_of(p, HULL)
    p.expect(p.button(BREAK, dialog)).to_be_visible()
    p.tap(p.button(BREAK, dialog))
    box = at(p, "5.1")
    assert filled(question(url, "block", HULL, "5.1")["text"], HULL_TITLE) in squash(box.inner_text()), (
        "Session 5 for this goal: the goal's title is in the question"
    )
    clean(p)


# ================================================================ where things land
FOR_LAYOUT = [
    ("5.9", "block", HULL, lambda: picks_store()),
    ("5.7", "next-step-unclear", HULL, lambda: later_before("next-step-unclear", "5.7")),
    ("5.8a", "next-step-unclear", HULL, lambda: later_before("next-step-unclear", "5.8a")),
    ("5.8b", "next-step-unclear", HULL, lambda: later_before("next-step-unclear", "5.8b")),
    ("5.8c", "next-step-unclear", HULL, lambda: later_before("next-step-unclear", "5.8c")),
    ("5.6", "block", HULL, lambda: block_with(8)),
]


@pytest.mark.parametrize(("qid", "part", "scope", "store_of"), FOR_LAYOUT, ids=[f[0] for f in FOR_LAYOUT])
def test_one_question_per_screen_keys_44_px_and_no_sideways_overflow_at_390(service, pages, qid, part, scope, store_of):
    url, _store, _ = service(store_of())
    p = pages(url, size=PHONE)
    open_part(p, part, scope)
    at(p, qid)
    p.expect(p.shown).to_have_count(1)
    if qid == "5.9":
        p.tap(p.q("5.9").locator("[data-pick]").first)  # a row with its date field is on screen too
        p.expect(p.q("5.9").locator("[data-picked]")).to_have_count(1)
    wide = p.page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert wide <= 0, f"sideways overflow of {wide}px at 390"
    small = [
        (b.inner_text().strip(), b.bounding_box()["height"])
        for b in p.page.locator("#setup button:visible").all()
        if b.bounding_box() and b.bounding_box()["height"] < 44 - 0.5
    ]
    assert small == [], f"every key at least 44 px tall: {small}"
    keys = p.page.locator("#setup button:visible", has_text=re.compile(r"^(Next|That is all|Keep these answers)$"))
    assert keys.count() == 1 and keys.first.bounding_box()["height"] >= 56 - 0.5, "one primary key, 56 px tall at least"
    clean(p)
