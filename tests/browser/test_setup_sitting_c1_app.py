# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Slice 13a2: Sitting C part 1 in the `/app` shell, the part `block` of script version 2 ("First sitting · 4 of 6"): one goal broken down. The three-minute list
(5.1, once or crossed out), once or repeated (5.2), the Milestones worked back from the test of done (5.3), the one that depends only on the person (5.4),
the first Step (5.6) and the reason of each new node (5.r), and the second-link offer for a thing that serves the nearest Milestone. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_sitting_c1_app.py

Story 7.6, the criteria a browser can see. The hooks of `support_setup_app.py` and the opener of 12e hold; every question id and word is read from the
served script (`/api/setup/script?session=block&scope=<goal id>`) or from the invented person's fixture, never typed. Part 1 is kept for the goal `g-a`
(the hull), the store being the one the parts before leave (`seeded(path, "start")`: the ring kept, the hull live with its test of done), and the
person's own answers up to a question are saved as drafts, so the part opens at the question under test (12b7: it opens at the first unanswered one).

THE DOM CONTRACT (derived: the plan gives no hooks; every word in backticks is product copy)
    opening        `Menu` > `Setup questions` > the row `[data-part="block"][data-scope="<goal id>"]` > `Do this now` (one row per goal the part is offered for)
    5.1 the list   one textbox for the whole list, ONE ITEM PER LINE (blank lines dropped). Each line is a draft `<goal id>|5.1|<n>` (n from 1), saved when the
                   typing pauses; `Next` ends the list (a draft `<goal id>|5.1|end`) and an empty list does not go on. `Not yet known` (a toggle) is allowed.
                   No AI proposal `[data-proposal]` shows on 5.1 until at least one of the person's own lines is saved (the screen is then opened again).
    5.1b crossing  one tile per item of the list `[data-item="<handle>"]` (`new:5.1.<n>`, a button with aria-pressed, the item's words in it); tapping crosses it
                   out (aria-pressed true); the draft `<goal id>|5.1b|0` holds the list of crossed-out handles; a crossed-out item is never asked at 5.2.
    5.2 per item   one screen per item that is not crossed out, naming the item's words, with the two tiles `once` and `repeated` (buttons with aria-pressed,
                   one pressed at most), saved as the draft `<goal id>|5.2|<handle>` with the choice word verbatim.
    5.3 Milestone  one screen per Milestone (`Add another`, `That is all`), in the order named working back from the test of done: the LAST one before `That is all`
                   is the nearest. Two fields: `[data-field="test_of_done"]` (a textbox) and `[data-field="target_date"]` (an `input[type=date]`), each holding a
                   toggle `Not yet known`. The draft `<goal id>|5.3|<n>` is `{"title": <text>, "test_of_done": <text>, "target_date": "YYYY-MM-DD"}` (a field
                   `Not yet known` is `{"not_yet_known": true}`; the title is the page's own, never empty). A Milestone with a field `Not yet known` says
                   `This stays a draft until it has a date.` (or `a test of done`). `That is all` on the nearest Milestone with a field `Not yet known`, or an empty one,
                   is refused: the screen stays, says that the nearest Milestone needs a test of done and a date, and no `end` draft is saved.
    5.4 depends    one tile per Milestone `[data-milestone="new:5.3.<n>"]` (aria-pressed, the Milestone's test of done in it); the draft `<goal id>|5.4|0` is the
                   handle. A tile that is not the nearest offers the two keys `Make it the nearest` and `Keep the order`; the nearest offers neither.
    5.6 first Step a textbox for the Step and the group `Position around the centre Goal` of eight tiles (`Top left` ... `Left`, positions 1 to 8, as 4.6); the
                   draft `<goal id>|5.6|0` is `{"title": <text>, "position": <1 to 8>}`; `Next` with no position does not go on (the person chooses the position).
    5.r reason     one screen per new node of the session, the node's title on it, one textbox named by the question; the draft `<goal id>|5.r|<handle>` is the text.
    second link    after a reason is saved for a thing that serves the nearest Milestone (the first Step), `[data-second-link]` appears holding a textbox prefilled
                   `It moves <nearest Milestone's title> forward: <the first reason>` and the key `Keep this link`; a rewrite is sent as the key is tapped.
                   A Milestone's own reason offers none.
    the block      `#draft-block` (12b4) on the screens of 5.6 and 5.r: the related Goal's eight places; the first Step in the place the person chose; the nearest
                   Milestone in exactly ONE place; the later Milestones in none.
    the end        `#keep` with `Keep these answers` once every question is answered; Keep sends a dry run first; then `Kept.` and `block:<goal id>` is in
                   `Settings.setup_kept`.
Must-refuse beside must-allow in every test below: no proposal before the list is saved beside one after; the nearest Milestone refused `Not yet known` beside a later one
allowed; no offer for a Milestone's reason beside one for the first Step; no `Next` on 5.6 without a position beside one with it; nothing in 5.2 for a crossed-out item.
"""

import json
import re

import pytest
from support_keepv2 import HULL, HULL_SCOPE, HULL_TEST, SEED_IDS, TITLES, block_items, fx, seeded
from support_polling import poll_until, watch_for
from support_setup_app import (
    BROWSER,
    KEEP_BUTTON,
    NEXT,
    NOT_YET,
    NOW_MON,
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
    settings_of,
    squash,
)

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

SCOPE = "new:4.1.1"  # the fixture's own name for the hull's block
HULL_TITLE = TITLES[SCOPE]
POSITIONS = ["Top left", "Top", "Top right", "Right", "Bottom right", "Bottom", "Bottom left", "Left"]
GROUP = "Position around the centre Goal"
AGAIN, ALL, BACK = "Add another", "That is all", "Back"
MAKE, ORDER = "Make it the nearest", "Keep the order"
KEEP_LINK = "Keep this link"
SECOND_LINK = (
    "new:5.6.0>new:5.3.3"  # the item of the second link's draft: the node's handle, `>`, the nearest Milestone's handle
)
ITEMS = block_items(HULL_SCOPE)  # {"1": "Strip the old varnish off the hull", ...}
MILESTONES = {n: fx("5.3", n) for n in ("1", "2", "3")}  # the fixture's three, item 3 is the nearest
NEAREST = MILESTONES["3"]
STEP = fx("5.6", "0")  # {"title": ..., "position": 1}


def filled(text):
    """The served text with the page's own fill: the related goal's title and its test of done (the service keeps the placeholders)."""
    return (
        text.replace("[related goal]", HULL_TITLE).replace("[test of done]", HULL_TEST).replace("..", ".")
    )  # a title that ends in a full stop adds no second one


# ---------------------------------------------------------------- stores
def block_before(qid, *, leave_out=()):
    """`build(path)`: the store the parts before leave (the hull live), and the person's own answers of `block` saved as drafts up to, not including,
    question `qid`; `leave_out` is a set of `(question id, draft item)` left unsaved too."""

    def build(path):
        store, who = seeded(path, "start")
        ents = entries("block", scope=SCOPE)
        cut = next((i for i, e in enumerate(ents) if e["id"] == qid), len(ents))
        kept = [e for e in ents[:cut] if (e["id"], e["draft_item"]) not in set(leave_out)]
        save_entries(store, kept, SEED_IDS, who)
        return store, who

    return build


def all_answered(path):
    """Every answer of `block` saved: the part opens on its Keep screen."""
    return block_before("no-such-question")(path)


def whole_but_reason_of(handle):
    return block_before("no-such-question", leave_out={("5.r", handle)})


def propose(store, who, title):
    body = {"session": "block", "question": "5.1", "scope": HULL, "nodes": [{"type": "Step", "title": title}]}
    out = mod("ops.proposals").propose(store, body, now=NOW_MON, **who.kw)
    return out["result"]["proposals"][0]["id"]


def listed_and_proposed(title):
    def build(path):
        store, who = block_before("5.1b")(path)  # the list and its end are saved; the AI proposes after it
        propose(store, who, title)
        return store, who

    return build


def proposed_on_an_empty_list(title):
    """The service refuses a proposal before the person's own list (`the_person_answers_first`), so the AI proposes after it and the list is then taken back."""

    def build(path):
        store, who = block_before("5.1b")(path)
        propose(store, who, title)
        store.query("MATCH (d:Draft) WHERE d.key STARTS WITH $k DELETE d RETURN count(d) AS n", {"k": f"{HULL}|5.1|"})
        return store, who

    return build


# ---------------------------------------------------------------- the page
def role_named(p, name):
    page = p.page
    return (
        page.get_by_role("button", name=name, exact=True)
        .or_(page.get_by_role("link", name=name, exact=True))
        .or_(page.get_by_role("menuitem", name=name, exact=True))
    )


def open_block(p, on=QUESTION):
    """`on` is what the part opens on: a question, or `#keep` when every question is answered. The `Menu` key may carry a count of waiting proposals (`Menu 1`)."""
    p.tap(p.page.get_by_role("button", name=re.compile(r"^Menu\b")))
    p.tap(role_named(p, "Setup questions"))
    row = p.page.locator(f'[data-part="block"][data-scope="{HULL}"]')
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.page.locator(on + ":visible").first).to_be_visible()


def at(p, qid):
    """Wait until the one screen on show is question `qid`."""
    p.expect(p.q(qid)).to_be_visible()
    return p.q(qid)


def key(p, name):
    return p.button(name, p.page.locator("#setup"))


def wait_until(p, check, seconds=5.0):
    """Poll `check()` making a Playwright call each round, so a request the page makes meanwhile is seen (a bare sleep would starve the page's events)."""
    return poll_until(lambda: (p.page.evaluate("true"), check())[1], seconds, 0.1)


SCREEN_TEXT = """(qid) => {
  const b = document.querySelector(`[data-question="${qid}"]:not([aria-busy="true"])`);
  if (!b || b.offsetParent === null) return null;
  const copy = b.cloneNode(true);
  copy.querySelectorAll('[role=status]').forEach((e) => e.remove());
  return copy.innerText.replace(/\\s+/g, ' ').trim();
}"""


def screen_text(p, qid):
    """What the visible screen of question `qid` says (its saved-status line left out), or None when it is not on screen."""
    return p.page.evaluate(SCREEN_TEXT, qid)


def moved_on(p, qid, before):
    """Wait until the screen of `qid` that said `before` has gone or says something else: the page has moved to its next screen."""
    p.page.wait_for_function(f"([qid, old]) => ({SCREEN_TEXT})(qid) !== old", arg=[qid, before])


def stays_on(p, qid, rounds=5):
    """The screen is still `qid` after the page has had time to move: used where a key must refuse."""
    # the window is the test's subject: nothing may happen in it (the screen stays: a key must refuse)
    assert not watch_for(p.page, lambda: not p.q(qid).is_visible(), 0.6 + rounds * 0.1), f"the screen {qid} went away"


def fill_milestone(p, test, when=None, unknown=()):
    box = p.q("5.3")
    one, two = box.locator('[data-field="test_of_done"]'), box.locator('[data-field="target_date"]')
    if "test_of_done" in unknown:
        p.tap(p.button(NOT_YET, one))
    else:
        p.field(one).first.fill(test)
    if "target_date" in unknown:
        p.tap(p.button(NOT_YET, two))
    else:
        two.locator("input[type=date]").fill(when)


def text_of_screen(p):
    return squash(p.page.locator("#setup").inner_text())


# ================================================================ 5.1 the three-minute list
def test_5_1_reads_with_the_goals_title_and_the_parts_label_one_question_one_field(service, pages):
    url, _store, _ = service(block_before("5.1"))
    said = served(url, "block", HULL)
    asked = next(q for q in said["questions"] if q["id"] == "5.1")["text"]
    assert asked == "In three minutes, write everything you could do for [related goal].", (
        "the served words, the goal's title to be put in"
    )
    asked = filled(asked)
    p = pages(url)
    open_block(p)
    box = at(p, "5.1")
    p.expect(p.shown).to_have_count(1)
    assert asked in squash(box.inner_text()), "the question word for word"
    assert "[related goal]" not in text_of_screen(p)
    assert said["session"]["label"] in text_of_screen(p), "the part's own label is the one progress mark"
    assert p.field(box).count() == 1, "one box for the whole list"
    assert not re.search(
        r"\b\d+\s*(min|minutes|seconds|%)|timer|score", text_of_screen(p).replace("In three minutes", ""), re.I
    ), "no timer, no score"
    clean(p)


def test_5_1_is_one_item_per_line_each_saved_and_the_end_saved_by_next(service, pages):
    url, store, _ = service(block_before("5.1"))
    p = pages(url)
    open_block(p)
    box = at(p, "5.1")
    p.tap(key(p, NEXT))  # an empty list does not go on (beside the lines below, which do)
    stays_on(p, "5.1")
    assert draft(store, f"{HULL}|5.1|end") is None
    p.field(box).fill("Clear the bench\nOrder the rivets\n\nAsk the club about the slip")
    got = eventually(lambda: draft(store, f"{HULL}|5.1|3"))
    assert got, "three lines, three items"
    assert [draft(store, f"{HULL}|5.1|{n}")["value"] for n in (1, 2, 3)] == [
        "Clear the bench",
        "Order the rivets",
        "Ask the club about the slip",
    ], "one item per line, the blank line dropped"
    assert draft(store, f"{HULL}|5.1|4") is None
    p.tap(key(p, NEXT))
    assert eventually(lambda: draft(store, f"{HULL}|5.1|end")), "Next ends the list"
    at(p, "5.1b")
    clean(p)


# ================================================================ no AI suggestion before the list is saved
def test_no_ai_suggestion_shows_on_5_1_before_the_list_is_saved(service, pages):
    waiting = "Book the surveyor for March"
    url, store, _ = service(proposed_on_an_empty_list(waiting))
    p = pages(url)
    open_block(p)
    at(p, "5.1")
    # the window is the test's subject: nothing may happen in it (a waiting proposal stays hidden)
    watch_for(p.page, lambda: p.page.locator("#setup [data-proposal]:visible").count() != 0, 0.5)
    assert p.page.locator("#setup [data-proposal]:visible").count() == 0, (
        "a waiting proposal is hidden while the person's list is not saved"
    )
    assert waiting not in text_of_screen(p)
    p.field(p.q("5.1")).fill(
        "Clear the bench"
    )  # typing alone is not a saved list: the draft is saved after a pause, the list after `Next`
    # the window is the test's subject: nothing may happen in it (typing alone is not a saved list)
    watch_for(p.page, lambda: waiting in text_of_screen(p), 0.1)
    assert waiting not in text_of_screen(p), "not before the list is in"
    clean(p)


def test_the_ai_suggestion_shows_once_the_list_is_saved(service, pages):
    waiting = "Book the surveyor for March"
    url, _store, _ = service(listed_and_proposed(waiting))
    p = pages(url)
    open_block(p)
    at(p, "5.1b")
    p.tap(key(p, BACK))
    at(p, "5.1")
    p.expect(p.page.locator("#setup [data-proposal]:visible")).to_have_count(1)
    assert waiting in p.page.locator("#setup [data-proposal]").first.inner_text(), (
        "the list is saved: the suggestion is offered"
    )
    clean(p)


# ================================================================ 5.1b crossing out, 5.2 once or repeated
def test_5_1b_shows_each_item_as_a_tile_and_crossing_one_out_saves_its_handle(service, pages):
    url, store, _ = service(block_before("5.1b"))
    p = pages(url)
    open_block(p)
    box = at(p, "5.1b")
    tiles = box.locator("[data-item]")
    p.expect(tiles).to_have_count(len(ITEMS))
    for n, words in ITEMS.items():
        tile = box.locator(f'[data-item="new:5.1.{n}"]')
        assert words in tile.inner_text() and tile.get_attribute("aria-pressed") == "false", n
    p.tap(box.locator('[data-item="new:5.1.3"]'))
    assert box.locator('[data-item="new:5.1.3"]').get_attribute("aria-pressed") == "true"
    assert box.locator('[data-item="new:5.1.2"]').get_attribute("aria-pressed") == "false", "only the one tapped"
    got = eventually(lambda: draft(store, f"{HULL}|5.1b|0"))
    assert got and got["value"] == ["new:5.1.3"], got
    clean(p)


def test_5_2_asks_one_item_per_screen_once_or_repeated_and_never_a_crossed_out_item(service, pages):
    crossed = "3"

    def build(path):
        store, who = block_before("5.1b")(path)
        save_entries(
            store,
            [
                {
                    "id": "5.1b",
                    "part": "block",
                    "scope": f"<id:{SCOPE}>",
                    "draft_item": "0",
                    "value": [f"new:5.1.{crossed}"],
                }
            ],
            SEED_IDS,
            who,
        )
        return store, who

    url, store, _ = service(build)
    p = pages(url)
    open_block(p)
    box = at(p, "5.2")
    asked = next(q for q in served(url, "block", HULL)["questions"] if q["id"] == "5.2")
    assert asked["choices"] == ["once", "repeated"]
    seen = []
    for _ in range(len(ITEMS)):
        # wait for a settled screen: 5.2 painted fresh (both tiles, neither pressed) or the part already on another question
        p.page.wait_for_function(
            """() => {
              const shown = (e) => e && e.offsetParent !== null;
              const b = document.querySelector('[data-question="5.2"]:not([aria-busy="true"])');
              if (shown(b)) return !b.querySelector('[aria-pressed="true"]') && /repeated/.test(b.innerText);
              return [...document.querySelectorAll('[data-question]:not([aria-busy="true"])')].some((e) => shown(e)) || !!document.querySelector('#keep');
            }"""
        )
        box = p.q("5.2")
        if not box.is_visible():
            break
        shown = squash(box.inner_text())
        seen.append(next((n for n, words in ITEMS.items() if words in shown), None))
        assert [
            b.inner_text().strip()
            for b in box.get_by_role("button", pressed=False).all()
            if b.inner_text().strip() in ("once", "repeated")
        ] == [
            "once",
            "repeated",
        ], "the two tiles, neither pressed yet"
        if len(seen) == 1:  # the first screen: `repeated`, then changed to `once`
            p.tap(p.button("repeated", box))
            assert eventually(lambda: (draft(store, f"{HULL}|5.2|new:5.1.1") or {}).get("value") == "repeated")
            assert p.button("repeated", box).get_attribute("aria-pressed") == "true"
            p.tap(p.button("once", box))
            assert eventually(lambda: (draft(store, f"{HULL}|5.2|new:5.1.1") or {}).get("value") == "once")
            assert p.button("repeated", box).get_attribute("aria-pressed") == "false", "one tile pressed at most"
        else:
            p.tap(p.button("once", box))
        before_next = screen_text(p, "5.2")
        p.tap(key(p, NEXT))
        moved_on(p, "5.2", before_next)
    assert seen[0] == "1", seen
    assert crossed not in seen and None not in seen, f"the crossed-out item is never asked: {seen}"
    assert len(seen) == len(ITEMS) - 1, seen
    at(p, "5.3")
    clean(p)


# ================================================================ 5.3 the Milestones, back from the test of done
def test_5_3_reads_with_the_test_of_done_filled_and_each_milestone_has_its_own_screen(service, pages):
    url, store, _ = service(block_before("5.3"))
    asked = next(q for q in served(url, "block", HULL)["questions"] if q["id"] == "5.3")["text"]
    assert asked.startswith("What has to be true just before [test of done]"), asked
    asked = filled(asked)
    p = pages(url)
    open_block(p)
    box = at(p, "5.3")
    assert asked in squash(box.inner_text()), "word for word, the test of done in it"
    assert (
        box.locator('[data-field="test_of_done"]').count() == 1
        and box.locator('[data-field="target_date"] input[type=date]').count() == 1
    )
    for n in ("1", "2", "3"):
        one = MILESTONES[n]
        assert p.field(p.q("5.3").locator('[data-field="test_of_done"]')).first.input_value() == "", (
            f"Milestone {n} opens on an empty screen"
        )
        fill_milestone(p, one["test_of_done"], one["target_date"], unknown=("target_date",) if n == "1" else ())
        got = eventually(lambda n=n: draft(store, f"{HULL}|5.3|{n}"))
        assert got, n
        if n != "3":
            p.tap(key(p, AGAIN))
    saved = [draft(store, f"{HULL}|5.3|{n}")["value"] for n in ("1", "2", "3")]
    assert [s["test_of_done"] for s in saved] == [MILESTONES[n]["test_of_done"] for n in ("1", "2", "3")], (
        "in the order given: the last is the nearest"
    )
    assert (
        saved[1]["target_date"] == MILESTONES["2"]["target_date"]
        and saved[2]["target_date"] == MILESTONES["3"]["target_date"]
    )
    assert saved[0]["target_date"] == {"not_yet_known": True}, "a later Milestone may be left unknown"
    assert all(isinstance(s["title"], str) and s["title"].strip() for s in saved), "each carries a title"
    p.tap(key(p, ALL))
    assert eventually(lambda: draft(store, f"{HULL}|5.3|end")), "the nearest is whole: that is all goes on"
    at(p, "5.4")
    clean(p)


def test_a_later_milestone_may_be_not_yet_known_and_says_it_stays_a_draft(service, pages):
    url, store, _ = service(block_before("5.3"))
    p = pages(url)
    open_block(p)
    at(p, "5.3")
    fill_milestone(p, MILESTONES["1"]["test_of_done"], unknown=("target_date",))
    p.expect(p.page.get_by_text("This stays a draft until it has a date.")).to_be_visible()
    assert p.button(NOT_YET, p.q("5.3").locator('[data-field="target_date"]')).get_attribute("aria-pressed") == "true"
    got = eventually(
        lambda: (draft(store, f"{HULL}|5.3|1") or {}).get("value", {}).get("target_date") == {"not_yet_known": True}
    )
    assert got
    p.tap(key(p, AGAIN))  # allowed: a later one left unknown stays a draft
    p.expect(p.q("5.3").locator('[data-field="test_of_done"]')).to_be_visible()
    clean(p)


@pytest.mark.parametrize("unknown", [("target_date",), ("test_of_done",), ("test_of_done", "target_date")])
def test_the_nearest_milestone_cannot_be_not_yet_known_and_that_is_all_is_refused(service, pages, unknown):
    url, store, _ = service(block_before("5.3"))
    p = pages(url)
    open_block(p)
    at(p, "5.3")
    one, two = MILESTONES["2"], MILESTONES["3"]
    fill_milestone(p, one["test_of_done"], one["target_date"])
    assert eventually(lambda: draft(store, f"{HULL}|5.3|1"))
    p.tap(key(p, AGAIN))
    fill_milestone(p, two["test_of_done"], two["target_date"], unknown=unknown)
    p.tap(key(p, ALL))
    stays_on(p, "5.3")
    assert (
        re.search(r"nearest", text_of_screen(p), re.I)
        and re.search(r"test of done", text_of_screen(p), re.I)
        and "date" in text_of_screen(p)
    ), "the screen says that the nearest Milestone needs a test of done and a date"
    assert draft(store, f"{HULL}|5.3|end") is None, "no end is saved"
    # beside it: the same Milestone made whole goes on
    for field in unknown:
        p.tap(p.button(NOT_YET, p.q("5.3").locator(f'[data-field="{field}"]')))  # toggles it off
    if "test_of_done" in unknown:
        p.field(p.q("5.3").locator('[data-field="test_of_done"]')).first.fill(two["test_of_done"])
    if "target_date" in unknown:
        p.q("5.3").locator('[data-field="target_date"] input[type=date]').fill(two["target_date"])
    p.tap(key(p, ALL))
    at(p, "5.4")
    assert eventually(lambda: draft(store, f"{HULL}|5.3|end"))
    clean(p, allowed=1)


# ================================================================ 5.4 depends only on you
def test_5_4_offers_make_it_the_nearest_only_when_the_pick_is_not_the_nearest(service, pages):
    url, store, _ = service(block_before("5.4"))
    p = pages(url)
    open_block(p)
    box = at(p, "5.4")
    for n in ("1", "2", "3"):
        tile = box.locator(f'[data-milestone="new:5.3.{n}"]')
        assert MILESTONES[n]["test_of_done"] in tile.inner_text(), n
    p.tap(box.locator('[data-milestone="new:5.3.3"]'))  # the nearest: nothing to offer
    assert eventually(lambda: (draft(store, f"{HULL}|5.4|0") or {}).get("value") == "new:5.3.3")
    # the window is the test's subject: nothing may happen in it (the nearest offers nothing)
    watch_for(p.page, lambda: p.button(MAKE).count() != 0 or p.button(ORDER).count() != 0, 0.4)
    assert p.button(MAKE).count() == 0 and p.button(ORDER).count() == 0, "the nearest is already the nearest"
    p.tap(box.locator('[data-milestone="new:5.3.1"]'))  # a later one: the two keys
    assert eventually(lambda: (draft(store, f"{HULL}|5.4|0") or {}).get("value") == "new:5.3.1")
    p.expect(p.button(MAKE)).to_be_visible()
    p.expect(p.button(ORDER)).to_be_visible()
    assert box.locator('[data-milestone="new:5.3.3"]').get_attribute("aria-pressed") == "false"
    p.tap(p.button(ORDER))
    p.expect(p.button(MAKE)).to_have_count(0)
    assert (draft(store, f"{HULL}|5.4|0") or {})["value"] == "new:5.3.1", "keeping the order changes no answer"
    p.tap(box.locator('[data-milestone="new:5.3.2"]'))
    p.expect(p.button(MAKE)).to_be_visible()
    p.tap(p.button(MAKE))
    p.expect(p.button(ORDER)).to_have_count(0)
    clean(p)


# ================================================================ 5.6 the first Step
def test_5_6_asks_for_a_step_and_a_position_it_does_not_go_on_without_one(service, pages):
    url, store, _ = service(block_before("5.6"))
    p = pages(url)
    open_block(p)
    box = at(p, "5.6")
    asked = next(q for q in served(url, "block", HULL)["questions"] if q["id"] == "5.6")["text"]
    assert filled(asked) in squash(box.inner_text())
    group = box.get_by_role("group", name=GROUP)
    assert [b.inner_text().strip() for b in group.get_by_role("button").all()] == POSITIONS, (
        "the eight positions, all free"
    )
    p.field(box).first.fill(STEP["title"])
    p.tap(key(p, NEXT))
    stays_on(p, "5.6")  # the person chooses the position
    p.tap(p.button("Top left", group))
    assert p.button("Top left", group).get_attribute("aria-pressed") == "true"
    got = eventually(lambda: draft(store, f"{HULL}|5.6|0"))
    assert got and got["value"] == {"title": STEP["title"], "position": 1}, got
    p.tap(key(p, NEXT))
    p.expect(p.q("5.6")).to_have_count(0)
    clean(p)


# ================================================================ 5.r the reason of each new node
def test_5_r_asks_how_each_new_node_helps_the_related_goal_one_screen_each(service, pages):
    url, store, _ = service(block_before("5.r"))
    asked = next(q for q in served(url, "block", HULL)["questions"] if q["id"] == "5.r")["text"]
    assert asked == "How does this help [related goal]?", asked
    p = pages(url)
    open_block(p)
    expected = {
        "new:5.3.1",
        "new:5.3.2",
        "new:5.3.3",
        "new:5.6.0",
        "new:5.1.3",
        "new:5.1.4",
    }  # the fixture's nodes of this session that ask
    titles = [MILESTONES[n]["test_of_done"] for n in ("1", "2", "3")] + [STEP["title"], ITEMS["3"], ITEMS["4"]]
    seen = 0
    while seen < 8:
        # wait for a settled screen: 5.r painted with its question, or the part already on another question or its Keep
        p.page.wait_for_function(
            """(question) => {
              const shown = (e) => e && e.offsetParent !== null;
              const b = document.querySelector('[data-question="5.r"]:not([aria-busy="true"])');
              if (shown(b)) return b.innerText.replace(/\\s+/g, ' ').includes(question);
              return [...document.querySelectorAll('[data-question]:not([aria-busy="true"])')].some((e) => shown(e)) || !!document.querySelector('#keep');
            }""",
            arg=f"How does this help {HULL_TITLE.rstrip('.')}?",  # a title ending in a full stop shows no `.?`
        )
        box = p.q("5.r")
        if not box.is_visible():
            break
        shown = squash(box.inner_text())
        assert f"How does this help {HULL_TITLE.rstrip('.')}?" in shown, (
            "the related goal's title in the question, word for word (its own end stop dropped)"
        )
        assert any(t in shown for t in titles), f"the node's own title is on its screen: {shown}"
        seen += 1
        p.field(box).first.fill(f"Because of reason {seen}.")
        before_next = screen_text(p, "5.r")
        p.tap(key(p, NEXT))
        moved_on(p, "5.r", before_next)
    assert seen == len(expected), seen
    saved = {k.split("|", 2)[2] for k in [f"{HULL}|5.r|{h}" for h in expected] if draft(store, k)}
    assert saved == expected, saved
    p.expect(p.page.locator("#keep")).to_be_visible()
    clean(p)


# ================================================================ the second link
def test_the_first_step_serves_the_nearest_milestone_so_a_second_link_is_offered(service, pages):
    url, store, _ = service(whole_but_reason_of("new:5.6.0"))
    p = pages(url)
    open_block(p)
    box = at(p, "5.r")
    assert STEP["title"] in squash(box.inner_text()), "the first Step's reason is the one asked"
    assert p.page.locator("[data-second-link]:visible").count() == 0, "no offer before the first reason is saved"
    reason = "Nothing starts until the bench is clear."
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/save_draft")):
        p.field(box).first.fill(reason)
    offer = p.page.locator("[data-second-link]")
    p.expect(offer).to_be_visible()
    words = f"It moves {NEAREST['title']} forward: {reason}"
    assert squash(offer.get_by_role("textbox").first.input_value()) == squash(words), (
        "taken from the first reason, the nearest Milestone's title in it"
    )
    rewrite = f"It moves {NEAREST['title']} forward: the heat gun has to work first."
    offer.get_by_role("textbox").first.fill(rewrite)
    before = len(p.requests)
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/save_draft")) as sent:
        p.tap(p.button(KEEP_LINK, offer))
    out = sent.value
    assert out.status < 400 and out.json().get("ok", True) is not False, (
        f"a refused save fails the test: {out.status} {out.text()}"
    )
    sent_bodies = [
        json.loads(b) for m, pa, b, _q, _h in p.requests[before:] if m == "POST" and pa == "/api/ops/save_draft"
    ]
    assert len(sent_bodies) == 1, sent_bodies
    assert (
        sent_bodies[0]["question"] == "5.r"
        and sent_bodies[0]["scope"] == HULL
        and sent_bodies[0]["item"] == SECOND_LINK
    ), sent_bodies[0]
    assert squash(sent_bodies[0]["value"]) == squash(rewrite), "the person's words are the draft's value"
    held = eventually(lambda: draft(store, f"{HULL}|5.r|{SECOND_LINK}"))
    assert held and squash(held["value"]) == squash(rewrite), "the stored draft for that item holds the person's words"
    assert (draft(store, f"{HULL}|5.r|new:5.6.0") or {}).get("value") == reason, "the first reason is untouched"
    assert squash(p.page.locator("#problem").inner_text()) == "", "no problem notice shows"
    # it carries on to Keep, and Keep writes the second link
    p.tap(key(p, NEXT))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    rows = store.query(
        "MATCH (s:Node {title: $s})-[r:SUPPORTS]->(m:Node {title: $m}) RETURN properties(r) AS r",
        {"s": STEP["title"], "m": NEAREST["title"]},
    )
    assert len(rows) == 1, "one second link from the first Step to the nearest Milestone"
    link = rows[0]["r"]
    assert squash(link["reason"]) == squash(rewrite) and link.get("reason_source") == "person", link
    assert link.get("position") is None, "the second link has no position"
    first = store.query(
        "MATCH (s:Node {title: $s})-[r:SUPPORTS]->(g:Node {id: $g}) RETURN properties(r) AS r",
        {"s": STEP["title"], "g": HULL},
    )
    assert len(first) == 1 and first[0]["r"].get("position") == 1 and first[0]["r"]["reason"] == reason, (
        "the first link is the first reason, with its position"
    )
    clean(p)


def test_a_milestones_own_reason_offers_no_second_link(service, pages):
    url, store, _ = service(whole_but_reason_of("new:5.3.2"))
    p = pages(url)
    open_block(p)
    box = at(p, "5.r")
    assert MILESTONES["2"]["test_of_done"] in squash(box.inner_text()), "an earlier Milestone's reason is the one asked"
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/save_draft")):
        p.field(box).first.fill("New planks are what stops the leak.")
    # the window is the test's subject: nothing may happen in it (a Milestone serves no Milestone: no offer)
    watch_for(p.page, lambda: p.page.locator("[data-second-link]").count() != 0, 0.6)
    assert p.page.locator("[data-second-link]").count() == 0, "a Milestone serves no Milestone: no offer"
    clean(p)


# ================================================================ the block on screen
def test_the_block_holds_the_first_step_and_the_nearest_milestone_in_one_place_and_no_later_milestone(service, pages):
    url, _store, _ = service(whole_but_reason_of("new:5.6.0"))
    p = pages(url)
    open_block(p)
    at(p, "5.r")
    block = p.page.locator("#setup #draft-block")
    p.expect(block).to_be_visible()
    places = block.locator("[data-place]")
    assert places.count() == 8, "the related Goal's eight places"
    step_place = block.locator('[data-place="1"]')
    assert step_place.get_attribute("data-draft") == "true" and STEP["title"] in (step_place.text_content() or ""), (
        "the Step is where the person put it"
    )
    holding = [
        i for i in range(1, 9) if NEAREST["test_of_done"] in (block.locator(f'[data-place="{i}"]').text_content() or "")
    ]
    assert len(holding) == 1 and holding != [1], f"the nearest Milestone takes one position: {holding}"
    for n in ("1", "2"):
        for i in range(1, 9):
            assert MILESTONES[n]["test_of_done"] not in (block.locator(f'[data-place="{i}"]').text_content() or ""), (
                f"a later Milestone is in its details, not a square (Milestone {n}, place {i})"
            )
    clean(p)


# ================================================================ the end
def test_the_part_ends_on_keep_these_answers_a_dry_run_first_then_kept(service, pages):
    url, store, _ = service(all_answered)
    p = pages(url)
    open_block(p, on="#keep")
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()
    assert p.q("5.1").count() == 0 or not p.q("5.1").is_visible(), (
        "every question is answered: the Keep screen, not a question"
    )
    dry = p.writes("keep_session")
    assert dry and dry[0].get("dry_run") is True and dry[0].get("session") == "block" and dry[0].get("scope") == HULL, (
        dry
    )
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert any(w.get("dry_run") is not True for w in p.writes("keep_session")), "the real Keep follows the dry run"
    assert eventually(lambda: f"block:{HULL}" in [str(k) for k in (settings_of(store) or {}).get("setup_kept", [])])
    clean(p)


# ================================================================ where things land
@pytest.mark.parametrize("qid", ["5.1", "5.1b", "5.2", "5.3", "5.4", "5.6", "5.r"])
def test_one_question_per_screen_keys_44_px_and_no_sideways_overflow_at_390(service, pages, qid):
    url, _store, _ = service(block_before(qid))
    p = pages(url, size=PHONE)
    open_block(p)
    at(p, qid)
    p.expect(p.shown).to_have_count(1)
    wide = p.page.evaluate("document.documentElement.scrollWidth - window.innerWidth")
    assert wide <= 0, f"sideways overflow of {wide}px at 390"
    small = [
        (b.inner_text().strip(), b.bounding_box()["height"])
        for b in p.page.locator("#setup button:visible").all()
        if b.bounding_box() and b.bounding_box()["height"] < 44 - 0.5
    ]
    assert small == [], f"every key at least 44 px tall: {small}"
    primary = [
        b for b in p.page.locator("#setup button:visible").all() if b.inner_text().strip() in (NEXT, ALL, KEEP_BUTTON)
    ]
    assert primary, "one wide primary key"
    assert all(b.bounding_box()["height"] >= 56 - 0.5 for b in primary), "the primary key is 56 px tall at least"
    assert (
        p.page.locator("#setup button:visible", has_text=re.compile(r"^(Next|That is all|Keep these answers)$")).count()
        == 1
    ), "one primary key"
    clean(p)


# ================================================================ a line deleted from the list is withdrawn; a cross-out still parks
def withdrawn(store, key):
    rows = store.query("MATCH (d:Draft {key: $k}) RETURN d.status AS s", {"k": key})
    return not rows or rows[0]["s"] == "withdrawn"


def save_drafts_after(p, before):
    return [json.loads(b) for m, pa, b, _q, _h in p.requests[before:] if m == "POST" and pa == "/api/ops/save_draft"]


def test_deleting_a_line_from_the_list_sends_one_withdraw_and_keep_makes_no_step_from_it(service, pages):
    last = max(ITEMS, key=int)  # "6": Buy copper rivets and roves, not picked at 5.9
    assert ITEMS[last] == "Buy copper rivets and roves"
    url, store, built = service(block_before("no-such-question", leave_out={("5.1b", "0")}))
    p = pages(url)
    open_block(p)
    at(p, "5.1b")
    p.tap(key(p, BACK))
    box = at(p, "5.1")
    lines = [ITEMS[n] for n in sorted(ITEMS, key=int)]
    assert p.field(box).input_value().split("\n") == lines, "the saved list, one item per line"
    before = len(p.requests)
    p.field(box).fill("\n".join(lines[:-1]))  # clear the last line
    assert wait_until(p, lambda: bool(save_drafts_after(p, before))), "the page sends the withdrawal after a pause"
    # the window is the test's subject: nothing may happen in it (one write, for the line deleted)
    watch_for(p.page, lambda: len(save_drafts_after(p, before)) > 1, 0.8)
    sent = save_drafts_after(p, before)
    assert len(sent) == 1, f"one write, for the line deleted and for no other: {sent}"
    one = sent[0]
    assert one.get("withdraw") is True and "value" not in one and one["question"] == "5.1", one
    assert one["item"] == last and one["scope"] == HULL and one["session"] == "block" and one.get("idempotency_key"), (
        one
    )
    assert withdrawn(store, f"{HULL}|5.1|{last}"), "the draft is gone"
    assert all(draft(store, f"{HULL}|5.1|{n}")["value"] == ITEMS[n] for n in ITEMS if n != last), (
        "the other lines are kept as they were"
    )
    assert squash(p.page.locator("#problem").inner_text()) == ""
    # on to Keep: the person's own 5.1b answer (none crossed out) is saved, and the part opens on its Keep screen
    save_entries(store, [e for e in entries("block", scope=SCOPE) if e["id"] == "5.1b"], SEED_IDS, built[1])
    p.load()
    open_block(p, on="#keep")
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert store.query("MATCH (n:Node {title: $t}) RETURN n.id AS id", {"t": ITEMS[last]}) == [], (
        "no Step from the deleted line"
    )
    assert withdrawn(store, f"{HULL}|5.1|{last}"), "and no parked draft either"
    # beside it: a line that was kept still makes its Step
    assert store.query("MATCH (n:Node {title: $t}) RETURN n.id AS id", {"t": ITEMS["1"]}), (
        "a line picked at 5.9 is still a Step"
    )
    clean(p)


def test_a_cross_out_at_5_1b_still_parks_and_sends_no_withdraw(service, pages):
    crossed = "4"  # repeated: checked every Sunday
    url, store, _ = service(block_before("no-such-question", leave_out={("5.1b", "0")}))
    p = pages(url)
    open_block(p)
    box = at(p, "5.1b")
    before = len(p.requests)
    p.tap(box.locator(f'[data-item="new:5.1.{crossed}"]'))
    assert eventually(lambda: (draft(store, f"{HULL}|5.1b|0") or {}).get("value") == [f"new:5.1.{crossed}"])
    # the window is the test's subject: nothing may happen in it (a cross-out is not a withdrawal)
    watch_for(p.page, lambda: any(w.get("withdraw") for w in save_drafts_after(p, before)), 0.3)
    assert [w for w in save_drafts_after(p, before) if w.get("withdraw")] == [], "a cross-out is not a withdrawal"
    p.load()  # every question is answered: the part opens on its Keep screen
    open_block(p, on="#keep")
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    rows = store.query("MATCH (d:Draft {key: $k}) RETURN d.status AS s", {"k": f"{HULL}|5.1|{crossed}"})
    assert rows and rows[0]["s"] == "parked", "the crossed-out item keeps its draft, parked"
    assert store.query("MATCH (n:Node {title: $t}) RETURN n.id AS id", {"t": ITEMS[crossed]}) == [], (
        "and is not made a node"
    )
    clean(p)
