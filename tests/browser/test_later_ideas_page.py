# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""The page side of the later list: `Not now, later` on the ninth-goal screen, and `L.1` at `month-choice` with its three choices and the Undo of `Let it go`.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_later_ideas_page.py
(the server side, `later_idea` on `create_node`, `let_go` in Keep's result and an `L.0` idea saved with no item, is on the later-park branch: merge it first)

The four calls, all through the page's api.js (from the server owner):
    (1) `Not now, later`     save_draft {question "L.0", scope "centre", value <the name in the person's words>, idempotency_key}, NO item; the answer's
                             result.draft has `key`, `item` and status `parked`.
    (2) L.1 at month-choice  save_draft {session "month-choice", question "L.1", item <the idea's item>, scope "centre", value <one of the three choices, verbatim>}
    (3) `Place it now`       create_node with its usual fields plus `later_idea` (the idea's key); the idea is removed in the same transaction
    (4) Undo of `Let it go`  Keep's result carries `let_go: [{key, undo: {operation "reverse_event", event_id}}]`; `reverse_event` with that id brings the idea back parked
Never on the grid, never counted.

DOM contract (derived: the plan names none beyond product copy; the hooks of 12e's and 12b7's tests are reused):
    ninth-goal screen     `#setup` shows the nine names as text, each with a button `Not now, later` in the same row (the nearest ancestor of the name that holds
                          one of those buttons holds exactly one); tapping it sends call (1) once, and the name leaves the screen. The line
                          `Eight fit around the centre. Which of these belong inside another one?` goes once eight remain. No count of ideas is said anywhere.
    L.1 screen            `[data-question="L.1"]`, one visible per idea, holding the question line verbatim from the served script and that idea's words
                          (and not another idea's); the choices are tiles (buttons with aria-pressed named exactly `Place it now`, `Keep it for later`,
                          `Let it go`), at least 44 px tall, in the order of the script. The ideas come in the order they were set aside. `Next` goes on.
    the end               after the last idea the Keep screen (`Keep these answers`); Keep sends a dry-run keep_session first, then the real one.
    Undo                  after `Kept.`, one button whose name starts with `Undo` for each idea let go (none for the others); it sends ONE `reverse_event` with the
                          event id the store holds for that `let_it_go`, and nothing else; the idea is back, parked, with its words.
    layout                at 390 px (touch) and 1280 px: one idea per screen, no sideways overflow.
Must-refuse beside must-allow: an idea kept for later has no Undo beside the one let go, which has; an empty list is never asked (no L.1) beside a list that holds
something (asked); eight goals offer no `Not now, later` (12e) beside nine, which do; a `Not now, later` tap writes no node and no square.

Where it is NOT pinned: `Place it now` leading on to the page where the idea is placed (call 3). The page has no add-a-node screen at all yet and no source says
what it looks like, so only what the choice itself sends and leaves behind is pinned here.
"""

import re

import pytest
from support_keepv2 import TITLES, seeded  # noqa: E402  (support_setup_app puts tests/service on the path)
from support_polling import let_the_page_idle
from support_setup_app import (
    BROWSER,
    CONTINUE,
    DESKTOP,
    KEEP_BUTTON,
    NEXT,
    PHONE,
    all_drafts,  # noqa: F401
    body,
    clean,
    draft,
    eventually,
    pages,  # noqa: F401
    question_text,
    save,
    service,  # noqa: F401
    squash,
)
from test_setup_sitting_b_app import EIGHT, LATER, goals_named, open_part, role_named

pytestmark = [pytest.mark.browser, BROWSER]

CHOICES = ["Place it now", "Keep it for later", "Let it go"]
WELD, MOORING = "Learn to weld", "Ask the club about a mooring"
UNDO = re.compile(r"^Undo")
COUNT_WORDS = re.compile(
    r"(\b\d+\b|\b(one|two|three|four|five|six|seven|eight|nine|ten)\b)\s+(ideas?|things?|goals?)?\s*(set aside|parked|for later|waiting)",
    re.I,
)
NO_ANSWER = {"moved_most": None, "make_live": None, "park": None, "reason": None}


# ================================================================ the stores
def month_with(*ideas):
    """The first sitting kept (so `month-choice` is offered), 4.9 answered `No change`, and each idea set aside through call (1) (no item: the server numbers it)."""

    def build(path):
        store, who = seeded(path, "start")
        save(store, body("4.9", NO_ANSWER))
        for words in ideas:
            save(store, {"question": "L.0", "scope": "centre", "value": words})
        return store, who

    return build


def writes_of(p, question, operation="save_draft"):
    return [w for w in p.writes(operation) if w.get("question") == question]


def l0(store):
    return {k: d for k, d in all_drafts(store).items() if "|L.0|" in k}


def let_it_go_events(store):
    return store.query(
        "MATCH (e:Event) WHERE e.op = 'let_it_go' RETURN e.id AS id, e.before_json AS before ORDER BY e.seq"
    )


def node_count(store):
    return store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]


def no_sideways_overflow(p):
    wide = p.page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
    assert wide <= 1, f"sideways overflow of {wide}px"


def tile(p, name):
    return p.button(name, p.q("L.1"))


def answer_each(p, store, choices):  # noqa: ARG001
    """Open month-choice and answer each idea in order with `choices`; stops on the screen after the last (the Keep screen)."""
    open_part(p, "month-choice")
    for number, choice in enumerate(choices, start=1):
        p.expect(p.q("L.1")).to_be_visible()
        p.tap(tile(p, choice))
        p.expect(tile(p, choice)).to_have_attribute("aria-pressed", "true")
        assert eventually(
            lambda n=number, c=choice: [
                w for w in writes_of(p, "L.1") if w.get("item") == str(n) and w.get("value") == c
            ]
        ), (number, choice)
        if choice == "Place it now" and p.page.locator('[role="dialog"]:visible').count():
            # `Place it now` opens the grid's Add here form; this walk only answers L.1, so it closes the form unplaced.
            p.page.keyboard.press("Escape")
            p.expect(p.page.locator('[role="dialog"]:visible')).to_have_count(0)
        p.tap(p.button(NEXT))
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()


# ================================================================ A. the ninth-goal screen
def later_beside(p, name):
    """The `Not now, later` button in the row of `name`: marks it and returns it. Fails when the name is not on the screen or its row has other such buttons."""
    marked = p.page.evaluate(
        """([name, label]) => {
          const setup = document.querySelector('#setup');
          const own = [...setup.querySelectorAll('*')].filter(e => e.children.length === 0 && e.textContent.trim() === name
              || [...e.childNodes].some(t => t.nodeType === 3 && t.textContent.trim() === name));
          if (own.length === 0) return 'name not on the screen';
          for (let node = own[0]; node && node !== setup; node = node.parentElement) {
            const found = [...node.querySelectorAll('button')].filter(b => b.innerText.trim() === label);
            if (found.length === 1) { found[0].setAttribute('data-test-target', 'later'); return 'ok'; }
            if (found.length > 1) return 'row holds several `' + label + '` buttons';
          }
          return 'no `' + label + '` beside the name';
        }""",
        [name, LATER],
    )
    assert marked == "ok", marked
    return p.page.locator('[data-test-target="later"]')


def ninth(service, pages):
    url, store, _ = service(goals_named(["body", "mind", "learning", "money"]))  # 5 + 4 = 9
    p = pages(url)
    p.tap(p.button(CONTINUE))
    p.expect(p.page.get_by_text(EIGHT)).to_be_visible()
    return p, store


def test_not_now_later_beside_a_name_sends_call_one_and_the_name_leaves_the_list(service, pages):
    p, store = ninth(service, pages)
    name, other = TITLES["new:4.1.2"], TITLES["new:4.1.3"]
    assert p.button(LATER).count() == 9, "must-allow: nine names, nine keys"
    nodes_before = node_count(store)
    p.tap(later_beside(p, name))
    assert eventually(lambda: writes_of(p, "L.0")), "no save_draft of L.0 was sent"
    let_the_page_idle(p.page)  # exactly one call, not a second one behind it
    sent = writes_of(p, "L.0")
    assert len(sent) == 1, ("exactly one call", sent)
    (call,) = sent
    assert call["scope"] == "centre" and squash(call["value"]) == squash(name), call
    assert "item" not in call, "no item: the server numbers the idea"
    assert call.get("idempotency_key"), call
    got = eventually(lambda: draft(store, "centre|L.0|1"))
    assert got and got["status"] == "parked" and got["value"] == call["value"], got
    shown = p.page.locator("#setup").inner_text()
    assert name not in shown, "the name did not leave the list"
    assert other in shown, "another name left with it"
    p.expect(p.page.get_by_text(EIGHT)).to_have_count(0)  # eight remain: the line about eight goes
    assert node_count(store) == nodes_before and not store.query(
        "MATCH (n:Node {title: $t}) RETURN n.id AS id", {"t": name}
    ), "an idea set aside became a node"
    clean(p)


def test_a_second_name_set_aside_is_a_second_call_with_its_own_key_and_the_first_is_not_sent_again(service, pages):
    p, store = ninth(service, pages)
    first, second = TITLES["new:4.1.1"], TITLES["new:4.1.4"]
    p.tap(later_beside(p, first))
    assert eventually(lambda: len(writes_of(p, "L.0")) == 1)
    p.page.evaluate(
        "() => document.querySelectorAll('[data-test-target]').forEach(e => e.removeAttribute('data-test-target'))"
    )
    p.tap(later_beside(p, second))
    assert eventually(lambda: len(writes_of(p, "L.0")) == 2)
    one, two = writes_of(p, "L.0")
    assert (squash(one["value"]), squash(two["value"])) == (squash(first), squash(second))
    assert one["idempotency_key"] != two["idempotency_key"], "a second tap reused the first call's key"
    assert eventually(lambda: sorted(l0(store)) == ["centre|L.0|1", "centre|L.0|2"]), sorted(l0(store))
    assert {d["status"] for d in l0(store).values()} == {"parked"}
    clean(p)


def test_nothing_on_the_ninth_goal_screen_or_after_it_counts_the_ideas_set_aside(service, pages):
    p, _store = ninth(service, pages)
    p.tap(later_beside(p, TITLES["new:4.1.2"]))
    assert eventually(lambda: writes_of(p, "L.0"))
    text = p.text()
    assert COUNT_WORDS.search(text) is None, COUNT_WORDS.search(text)
    assert "set aside" not in text.lower() or not re.search(
        r"\d", text[text.lower().index("set aside") - 20 : text.lower().index("set aside") + 20]
    )
    p.tap(p.button("Menu"))
    assert COUNT_WORDS.search(p.text()) is None, "the menu counts the ideas"
    clean(p)


# ================================================================ B. L.1 at month-choice
def test_l1_is_one_screen_per_idea_showing_its_words_with_three_tiles(service, pages):
    url, _store, _ = service(month_with(WELD, MOORING))
    line = question_text(url, "month-choice", "L.1")
    assert line == "You set these aside for later. For each one: place it now, keep it for later, or let it go."
    p = pages(url)
    open_part(p, "month-choice")
    p.expect(p.q("L.1")).to_be_visible()
    p.expect(p.shown).to_have_count(1)
    shown = squash(p.q("L.1").inner_text())
    assert squash(line) in shown and WELD in shown and MOORING not in shown, shown
    names = p.q("L.1").get_by_role("button").evaluate_all("els => els.map(e => e.innerText.trim())")
    for choice in CHOICES:
        assert choice in names, (choice, names)
        p.expect(tile(p, choice)).to_have_attribute("aria-pressed", "false")
        assert tile(p, choice).bounding_box()["height"] >= 44, choice
    assert [n for n in names if n in CHOICES] == CHOICES, "the order of the script"
    assert p.field(p.q("L.1")).count() == 0, "tiles, not a text field"
    p.tap(tile(p, "Keep it for later"))
    p.tap(p.button(NEXT))
    p.expect(p.q("L.1")).to_contain_text(MOORING)
    assert WELD not in squash(p.q("L.1").inner_text())
    no_sideways_overflow(p)
    clean(p)


@pytest.mark.parametrize("size", [PHONE, DESKTOP], ids=["phone", "desktop"])
def test_l1_tiles_are_44px_and_nothing_overflows_at_both_sizes(service, pages, size):
    url, _store, _ = service(
        month_with(
            "A long idea, set aside for later, that runs on past what a single short line can hold on a narrow screen of a phone"
        )
    )
    p = pages(url, size=size)
    open_part(p, "month-choice")
    p.expect(p.q("L.1")).to_be_visible()
    for choice in CHOICES:
        box = tile(p, choice).bounding_box()
        assert box["height"] >= 44 and box["width"] >= 44, (choice, box)
        assert box["x"] >= 0 and box["x"] + box["width"] <= size[0] + 1, (choice, box)
    no_sideways_overflow(p)
    clean(p)


def test_l1_is_not_asked_when_the_list_is_empty(service, pages):
    url, _store, _ = service(month_with())
    p = pages(url)
    p.tap(p.button("Menu"))
    p.tap(role_named(p, "Setup questions"))
    row = p.page.locator('[data-part="month-choice"]')
    p.expect(row).to_be_visible()  # the part is offered, yet nothing is left to ask: it opens on its Keep screen
    p.tap(p.button("Do this now", row))
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()
    assert p.q("L.1").count() == 0 or not p.q("L.1").is_visible()
    assert writes_of(p, "L.1") == []
    clean(p)


def test_each_choice_sends_call_two_and_keep_leaves_kept_and_placed_ideas_parked_with_no_undo(service, pages):
    url, store, _ = service(month_with(WELD, MOORING))
    p = pages(url)
    answer_each(p, store, ["Place it now", "Keep it for later"])
    sent = {w["item"]: w for w in writes_of(p, "L.1")}
    assert sorted(sent) == ["1", "2"], sent
    for item, choice in (("1", "Place it now"), ("2", "Keep it for later")):
        w = sent[item]
        assert (w["session"], w["scope"], w["value"]) == ("month-choice", "centre", choice), w
        assert w.get("idempotency_key")
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    dry = [w for w in p.writes("keep_session") if w.get("dry_run")]
    real = [w for w in p.writes("keep_session") if not w.get("dry_run")]
    assert len(dry) >= 1 and len(real) == 1 and p.writes("keep_session")[0].get("dry_run"), (
        "a dry run first, then one real Keep"
    )
    assert sorted(l0(store)) == ["centre|L.0|1", "centre|L.0|2"] and {d["status"] for d in l0(store).values()} == {
        "parked"
    }
    assert p.page.get_by_role("button", name=UNDO).count() == 0, (
        "an idea kept or placed has no Undo (must-refuse beside the let-go case)"
    )
    assert p.writes("create_node") == [], "Keep made a node by itself: placing is the person's own step"
    clean(p)


def test_let_it_go_shows_an_undo_after_keep_that_sends_call_four_and_brings_the_idea_back(service, pages):
    url, store, _ = service(month_with(WELD, MOORING))
    p = pages(url)
    answer_each(p, store, ["Keep it for later", "Let it go"])
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert "centre|L.0|2" not in l0(store) and "centre|L.0|1" in l0(store), "Keep did not remove only the idea let go"
    (event,) = let_it_go_events(store)
    assert MOORING in event["before"]
    undo = p.page.get_by_role("button", name=UNDO)
    p.expect(undo).to_have_count(1)  # must-allow: the one let go; the one kept has none
    assert undo.bounding_box()["height"] >= 44
    before = len(p.writes("reverse_event"))
    p.tap(undo)
    assert eventually(lambda: len(p.writes("reverse_event")) == before + 1)
    let_the_page_idle(p.page)  # Undo sends exactly one call
    reverses = p.writes("reverse_event")
    assert len(reverses) == before + 1, "Undo sent more than one call"
    assert reverses[-1]["event_id"] == event["id"] and reverses[-1].get("idempotency_key"), reverses[-1]
    back = eventually(lambda: l0(store).get("centre|L.0|2"))
    assert back and back["status"] == "parked" and back["value"] == MOORING, back
    assert l0(store)["centre|L.0|1"]["value"] == WELD
    clean(p)


def test_every_idea_let_go_has_its_own_undo_and_one_undo_brings_back_only_its_idea(service, pages):
    url, store, _ = service(month_with(WELD, MOORING))
    p = pages(url)
    answer_each(p, store, ["Let it go", "Let it go"])
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text("Kept.")).to_be_visible()
    assert l0(store) == {}
    events = {("centre|L.0|1" if WELD in e["before"] else "centre|L.0|2"): e["id"] for e in let_it_go_events(store)}
    undo = p.page.get_by_role("button", name=UNDO)
    p.expect(undo).to_have_count(2)
    p.tap(undo.first)
    assert eventually(lambda: len(p.writes("reverse_event")) == 1)
    (call,) = p.writes("reverse_event")
    back = eventually(lambda: l0(store))
    assert len(back) == 1 and call["event_id"] == events[next(iter(back))], (call, back, events)
    clean(p)
