# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Fix 2 of the setup and the paste in the `/app` shell: what the second walk of the whole setup (29 Nov 2026) and the walk of copy and paste at phone size still found.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_setup_paste_fix.py
The service's half is tests/service/test_setup_paste_fix_service.py (the row of the offer of another goal; the question a paste is filed under).

The faults, one group of tests each. Technical readings are derived by the tester; every word is the served one or typed by the test. Every must-refuse stands beside a must-allow.

    1  After a goal's routine is kept (the first, or the second of the same sitting) the person reaches 4.11 again, and `Go to my grid` from there opens the first day.
       Diagnosis (walked, not guessed): TWO causes. (a) the page: the `Continue your setup` key of the Kept screen only reloads the page, and a page of a store with
       goals on its grid never draws the setup entry (`setupDue` of main.js counts the grid's goals), so the key leads to the grid, after the first routine as after the
       second; (b) the service: after the 4.11 pick the page opens the part `another-goal`, and `setup.parts` then stops listing it while `setup.next_session` still
       names it, so `Menu` > `Setup questions` has no row (see the service file). Pinned here: the key leads to 4.11 (page), and the row `[data-part="another-goal"]` opens it.
    2  The line above a question is the person's words, never an id: no `g-...` or `new:...` above 4.4 in the part `start`, nor above 5.6; where a line stands it names
       the goal (its served title) or, on 5.6, a node the person wrote (its title or test of done).
    3  4.2 offers setting a foundation aside: the served script has the capture `L.0` `Not now, later` "beside any new idea ... (the setup's lists ...)" (rule 11) and the
       rehearsal fixture taps it beside `money` in 4.2's list. So: a `Not now, later` beside each of the ten foundation tiles and none beside `Not yet known`; a tap sends ONE
       `save_draft` {question "L.0", scope "centre", value <the foundation's words>}, no item (as 4.b1 does), the foundation leaves the screen and is no longer among the
       picks (DERIVED), the draft is parked, no node is made.
    4  A paste is filed under the question on screen: the page sends `question` with the paste (the service's half of the contract), the proposals are stored under it and show on
       that question's screen and on no other. `Menu` > `Proposals` opens the waiting proposals during the setup too, and the badge on `Menu` counts them.
       Diagnosis (walked): the SERVICE files them under the wrong question (the first question of the part that takes proposals and does not refuse: 4.1 as soon as the
       person has a line there), because the page never says which question is on screen; the page shows each waiting proposal on the screen of the question it is filed
       under, correctly. The menu row is the PAGE's (the list is put before an element the setup has taken off the page).
    5  `Undo` after an accepted paste can be tapped: at rest it is not covered, or it is covered only by the sticky action bar and a real tap on it (which scrolls it clear) works.
"""

import json
import re

import pytest
import test_later_ideas_page as li
import test_setup_goal_pickers_app as gp
import test_setup_screens_fix as fx
import test_setup_sitting_c1_app as c1
from support_keepv2 import TITLES, Sitting
from support_polling import watch_for
from support_setup_app import (
    BROWSER,
    CONTINUE,
    KEEP_BUTTON,
    NOT_YET,
    NOW_MON,
    PHONE,
    all_drafts,
    clean,
    entries,
    eventually,
    pages,  # noqa: F401
    save_entries,
    served,
    service,  # noqa: F401
    squash,
    waiting_after_centre,
)
from support_setup_drafts_and_tools import body, open_, save

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

HULL, LEARN = "new:4.1.1", "new:4.1.4"
GRID, KEPT, LATER = gp.GRID, "Kept.", "Not now, later"
GOOD = {
    "proposals": [
        {"title": "Sailing skills for the crossing", "type": "Goal", "reason": "I cannot cross without them.", "position": 1},
        {"title": "Money for the boat", "type": "Goal", "reason": "Without a budget it never gets finished.", "position": 2},
    ]
}  # fmt: skip
GOOD_TEXT = json.dumps(GOOD)
ID_IN_TEXT = re.compile(r"\b(g-[a-z0-9]{6,}|new:\d+\.\d+(\.\d+)?)\b")


# ---------------------------------------------------------------- stores (real runs, from an empty store)
def first_routine_waiting(path):
    """The hull's block kept and its routine answered but not kept: the next screen of the setup is that part's Keep."""
    s = Sitting(path)
    s.through(f"block:{HULL}")
    s.save("routine", scope=HULL)
    return s.store, s


def second_routine_waiting(path):
    """The walk's own state: the 4.11 pick saved and its part opened by the page, the second goal's block kept and its routine answered, not kept."""
    s = Sitting(path)
    s.through(f"routine:{HULL}")
    save(s.store, body("4.11", {"item": s.ids[LEARN]}, item="1"), s.who)
    open_(s.store, "another-goal", None)
    s.through(f"block:{LEARN}")
    s.save("routine", scope=LEARN)
    return s.store, s


def both_routines_kept(path):
    s = Sitting(path)
    s.through(f"routine:{HULL}")
    save(s.store, body("4.11", {"item": s.ids[LEARN]}, item="1"), s.who)
    open_(s.store, "another-goal", None)
    s.through(f"routine:{LEARN}")
    return s.store, s


def keep_routine(p, built, handle):
    """Menu > Setup questions > the routine's row > Do this now > Keep these answers; waits for `Kept.`."""
    fx.open_row(p, "routine", built[1].ids[handle])
    p.expect(p.button(KEEP_BUTTON)).to_be_visible()
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.get_by_text(KEPT)).to_be_visible()


# ================================================================ 1  4.11 is reachable again after each routine's Keep
@pytest.mark.parametrize(
    ("build", "handle", "second"),
    [(first_routine_waiting, HULL, False), (second_routine_waiting, LEARN, True)],
    ids=["after the first goal's routine", "after the second goal's routine"],
)
def test_the_key_after_a_routines_keep_leads_to_the_offer_of_another_goal(service, pages, build, handle, second):
    url, _store, built = service(build)
    p = pages(url, size=PHONE)
    keep_routine(p, built, handle)
    assert served(url, "another-goal")["session"]["id"] == "another-goal"
    p.tap(p.page.locator("#setup").get_by_role("button", name=CONTINUE, exact=True))
    p.expect(
        p.q("4.11")
    ).to_be_visible()  # the sitting goes on where the service says; the grid is not where it goes on
    names = [t["text"] for t in gp.screen(p)["tiles"]]
    assert names[-1] == GRID and TITLES[handle] not in names, names
    if second:
        assert TITLES[HULL] not in names, "neither goal already broken down is offered again"
    clean(p)


def test_go_to_my_grid_from_the_second_offer_opens_the_first_day(service, pages):
    url, _store, built = service(second_routine_waiting)
    p = pages(url, size=PHONE)
    keep_routine(p, built, LEARN)
    p.tap(p.page.locator("#setup").get_by_role("button", name=CONTINUE, exact=True))
    p.expect(p.q("4.11")).to_be_visible()
    p.tap(gp.tile(p, GRID))
    p.saving(lambda: gp.press_next(p))
    last = gp.drafts_of(p, "4.11")[-1]
    assert (last["session"], last["item"], last["value"]) == ("another-goal", "2", {"choice": GRID}), last
    p.expect(p.page.locator("#first-day")).to_be_visible()
    clean(p)


def test_the_offer_has_its_row_in_setup_questions_after_the_second_routine_beside_a_kept_routine_that_has_none(
    service, pages
):
    url, _store, built = service(both_routines_kept)
    p = pages(url, size=PHONE)
    assert served(url, "another-goal")["session"]["id"] == "another-goal"
    p.tap(p.page.get_by_role("button", name=re.compile(r"^Menu\b")))
    p.tap(c1.role_named(p, "Setup questions"))
    kept = p.page.locator(f'[data-part="routine"][data-scope="{built[1].ids[LEARN]}"]')
    p.expect(kept).to_be_visible()
    assert p.button("Do this now", kept).count() == 0, (
        "a kept routine offers no `Do this now`: the must-refuse beside the row below"
    )
    row = p.page.locator('[data-part="another-goal"]')
    p.expect(row).to_have_count(1)  # `setup.next_session` is `another-goal`: the person must be able to open it
    p.tap(p.button("Do this now", row))
    p.expect(p.q("4.11")).to_be_visible()
    clean(p)


# ================================================================ 2  no id above a question
def start_waiting_at_4_4(path):
    s = Sitting(path)
    s.centre()
    s.save("ring")
    s.keep("ring")
    s.save("start", qids={"4.7"})  # the hull is picked: the part goes on to its 4.4
    return s.store, s


def test_the_line_above_4_4_in_start_is_the_goals_title_or_nothing_never_an_id(service, pages):
    url, _store, _ = service(start_waiting_at_4_4)
    p = pages(url, size=PHONE)
    fx.open_row(p, "start")
    s = fx.wait_for_screen(p, "4.4")
    asked = next(q for q in served(url, "start")["questions"] if q["id"] == "4.4")["text"]
    assert asked.split("[")[0].strip() in s["text"], "the question itself is on the screen: the check is not vacuous"
    ids = [x for x in s["above"] if ID_IN_TEXT.search(x)]
    assert ids == [], f"a raw id stands above 4.4: {s['above']}"
    for line in s["above"]:
        assert fx.norm(TITLES[HULL]) in fx.norm(line), f"above 4.4: {line!r} names no goal in words ({TITLES[HULL]!r})"
    clean(p)


def test_the_line_above_5_6_names_a_node_the_person_wrote_never_an_id(service, pages):
    url, store, _ = service(c1.block_before("5.6"))
    p = pages(url, size=PHONE)
    c1.open_block(p)
    s = fx.wait_for_screen(p, "5.6")
    assert "first thing you could do" in s["text"], "the question itself is on the screen: the check is not vacuous"
    assert [x for x in s["above"] if ID_IN_TEXT.search(x)] == [], f"a raw id stands above 5.6: {s['above']}"
    title = served(url, "block", c1.HULL)["placeholders"]["related goal"]
    words = fx.words_of(store, c1.HULL)
    allowed = [title, *words["nodes"], *words["items"]]
    for line in s["above"]:
        assert any(fx.norm(a) and fx.norm(a) in fx.norm(line) for a in allowed), (
            f"above 5.6: {line!r} names neither the goal nor a node the person wrote"
        )
    clean(p)


# ================================================================ 3  4.2: Not now, later beside a foundation
def at_4_2(service, pages):
    url, store, built, p = fx.at_4_2(service, pages)
    return url, store, p


def test_4_2_has_a_not_now_later_beside_each_of_its_ten_foundations_and_none_beside_not_yet_known(service, pages):
    url, _store, p = at_4_2(service, pages)
    spec = next(q for q in served(url, "ring")["questions"] if q["id"] == "4.2")
    box = p.q("4.2")
    assert len(spec["choices"]) == 10 and p.button(NOT_YET, box).count() == 1, "the tiles and the marker are there"
    assert p.button(LATER, box).count() == 10, "one `Not now, later` for each foundation, none for the marker"
    for name in spec["choices"]:
        li.later_beside(p, name)  # exactly one such key in the foundation's own row
        p.page.evaluate(
            "() => document.querySelectorAll('[data-test-target]').forEach(e => e.removeAttribute('data-test-target'))"
        )
    clean(p)


def test_not_now_later_on_a_foundation_parks_it_as_an_idea_and_the_foundation_leaves_the_screen(service, pages):
    url, store, p = at_4_2(service, pages)
    spec = next(q for q in served(url, "ring")["questions"] if q["id"] == "4.2")
    money = next(c for c in spec["choices"] if c.startswith("money"))
    nodes = li.node_count(store)
    p.tap(li.later_beside(p, money))
    assert eventually(lambda: li.writes_of(p, "L.0")), "no save_draft of L.0 was sent"
    watch_for(
        p.page, lambda: len(li.writes_of(p, "L.0")) > 1, 0.6
    )  # the window is the test's subject: exactly one call
    (call,) = li.writes_of(p, "L.0")
    assert (
        call["scope"] == "centre" and call["value"] == money and "item" not in call and call.get("idempotency_key")
    ), call
    got = eventually(lambda: li.l0(store).get("centre|L.0|1"))
    assert got and got["status"] == "parked" and got["value"] == money, got
    left = [t["label"] for t in fx.tiles_of(p, p.q("4.2"))]
    assert money not in left and len(left) == 9, (
        f"the foundation did not leave the list, or another left with it: {left}"
    )
    assert li.node_count(store) == nodes, "an idea set aside became a node"
    clean(p)


def tile_named(p, name):
    return (
        p.page.locator("#setup button[aria-pressed]")
        .filter(has_text=re.compile(rf"^\s*\d*\s*{re.escape(name)}\s*$"))
        .first
    )


def test_a_foundation_picked_and_then_set_aside_is_no_longer_among_the_picks(service, pages):
    url, store, p = at_4_2(service, pages)
    spec = next(q for q in served(url, "ring")["questions"] if q["id"] == "4.2")
    money, other = next(c for c in spec["choices"] if c.startswith("money")), spec["choices"][0]
    p.saving(lambda: p.tap(tile_named(p, other)))
    p.saving(lambda: p.tap(tile_named(p, money)))

    def picks():
        found = next((v for k, v in all_drafts(store).items() if k.endswith("|4.2|0")), None)
        return [x.get("title") for x in (found or {}).get("value") or [] if isinstance(x, dict)]

    assert eventually(lambda: money in picks()), "both are picked first (the must-allow before the refusal)"
    p.tap(li.later_beside(p, money))
    assert eventually(lambda: li.writes_of(p, "L.0"))
    assert eventually(lambda: money not in picks()), picks()
    assert other in picks(), "the other pick stays"
    clean(p)


def test_the_foundation_set_aside_on_4_2_is_listed_once_at_the_first_monthly_revision(service, pages):
    """The call the 4.2 key sends is the later-park call itself: replayed on a store whose first sitting is kept, `L.1` at `month-choice` asks about that idea, once, in its words."""
    url, _store, p = at_4_2(service, pages)
    spec = next(q for q in served(url, "ring")["questions"] if q["id"] == "4.2")
    money = next(c for c in spec["choices"] if c.startswith("money"))
    p.tap(li.later_beside(p, money))
    assert eventually(lambda: li.writes_of(p, "L.0")), "no save_draft of L.0 was sent"
    (call,) = li.writes_of(p, "L.0")
    month_url, _s, _ = service(li.month_with(call["value"]), name="month")
    q = p  # the same page, pointed at the second service: one browser at a time
    q.url = month_url
    q.load()
    li.open_part(q, "month-choice")
    q.expect(q.q("L.1")).to_be_visible()
    assert call["value"] in squash(q.q("L.1").inner_text()), "the idea's words are not on the L.1 screen"
    assert q.page.locator("[data-question='L.1']:visible").count() == 1, "one screen for the one idea"
    clean(q)


# ================================================================ 4  a paste is filed under the question on screen
def ring_at_4_2(path):
    return waiting_after_centre("ring", "4.2")(path)


def ring_with_one_line_of_4_1(path):
    store, s = waiting_after_centre("ring", "4.1")(path)
    first = next(e for e in entries("ring") if e["id"] == "4.1")
    save_entries(store, [first], {}, s.who)
    return store, s


def paste_and_accept(p, text=GOOD_TEXT):
    area = p.page.locator("#setup [data-paste] textarea[data-paste-area]")
    p.expect(area).to_have_count(1)
    area.fill(text)
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/propose_pasted")):
        p.tap(p.page.locator('#setup [data-paste] button[data-action="check-paste"]'))
    p.expect(p.page.locator("#setup [data-paste] [data-would-propose]").first).to_be_visible()
    with p.page.expect_response(
        lambda r: r.url.endswith("/api/ops/propose_pasted") and '"dry_run": true' not in (r.request.post_data or "")
    ):
        p.tap(p.page.locator('#setup [data-paste] button[data-action="accept-paste"]'))
    p.expect(p.page.locator("#setup [data-paste]").get_by_role("button", name="Undo", exact=True)).to_be_visible()


def filed(store):
    return sorted(
        r["question"]
        for r in store.query("MATCH (p:Proposal) WHERE p.status = 'waiting' RETURN p.question AS question")
    )


@pytest.mark.parametrize(
    ("build", "qid", "other"),
    [(ring_at_4_2, "4.2", "4.1"), (ring_with_one_line_of_4_1, "4.1", "4.2")],
    ids=["a paste on 4.2 (4.1 has the person's lines)", "a paste on 4.1 (a line of the person's own)"],
)
def test_a_paste_is_sent_with_the_question_on_screen_filed_under_it_and_shown_there_only(
    service, pages, build, qid, other
):
    url, store, _ = service(build)
    p = pages(url, size=PHONE)
    p.tap(p.button(CONTINUE))
    p.expect(p.q(qid)).to_be_visible()
    paste_and_accept(p)
    sent = [w for w in p.writes("propose_pasted") if not w.get("dry_run")]
    assert len(sent) == 1 and sent[0].get("question") == qid, sent  # the page says which question the paste was made on
    assert eventually(lambda: filed(store) == [qid, qid]), filed(store)
    p.load()  # the screen of the question again, as the person comes back to it
    p.tap(p.button(CONTINUE))
    p.expect(p.q(qid)).to_be_visible()
    shown = p.page.locator(f'[data-question="{qid}"] [data-proposal]')
    p.expect(shown).to_have_count(1)  # the waiting ones show one at a time
    assert "Sailing skills" in shown.inner_text() or "Money for the boat" in shown.inner_text(), shown.inner_text()
    other_screen = p.page.locator(f'[data-question="{other}"] [data-proposal]')
    assert other_screen.count() == 0, f"the paste made on {qid} shows on {other}"
    clean(p)


def waiting_two(path):
    store, s = ring_at_4_2(path)
    mod("ops.paste").propose_pasted(
        store,
        {"session": "ring", "scope": "centre", "text": GOOD_TEXT, "idempotency_key": "seed-the-two"},
        actor="person",
        via="web",
        now=NOW_MON,
    )
    return store, s


def test_menu_proposals_opens_the_waiting_proposals_during_the_setup_and_the_badge_counts_them(service, pages):
    url, store, _ = service(waiting_two)
    assert len(filed(store)) == 2
    p = pages(url, size=PHONE)
    fx.open_row(p, "ring")  # a question of the setup is on screen
    menu = p.page.get_by_role("button", name=re.compile(r"^Menu\b"))
    assert "2 proposals waiting" in (menu.get_attribute("aria-label") or ""), menu.get_attribute("aria-label")
    p.tap(menu)
    p.tap(p.page.locator('[data-item="proposals"]'))
    queue = p.page.locator('[data-list="proposals"]')
    p.expect(queue).to_be_visible()  # today: nothing opens
    text = queue.inner_text()
    assert "Sailing skills for the crossing" in text or "Money for the boat" in text, text
    clean(p)


def test_menu_proposals_opens_the_same_list_on_the_grid_beside_it_during_the_setup(service, pages):
    """The must-allow twin: with the setup not on screen (the hull is live, the grid is drawn) the row opens its list, so a list that never opens is the setup's fault, not the row's."""
    url, _store, _ = service(c1.listed_and_proposed("Order the larch"))
    p = pages(url, size=PHONE)
    p.tap(p.page.get_by_role("button", name=re.compile(r"^Menu\b")))
    p.tap(p.page.locator('[data-item="proposals"]'))
    p.expect(p.page.locator('[data-list="proposals"]')).to_be_visible()
    assert "Order the larch" in p.page.locator('[data-list="proposals"]').inner_text()


# ================================================================ 5  Undo after a paste
@pytest.mark.parametrize(
    ("build", "qid"),
    [(ring_at_4_2, "4.2"), (ring_with_one_line_of_4_1, "4.1")],
    ids=["on 4.2", "on 4.1, the question with `Add another`"],
)
def test_undo_after_an_accepted_paste_can_be_tapped_not_covered_by_the_action_bar(service, pages, build, qid):
    url, store, _ = service(build)
    p = pages(url, size=PHONE)
    p.tap(p.button(CONTINUE))
    p.expect(p.q(qid)).to_be_visible()
    paste_and_accept(p)
    undo = p.page.locator("#setup [data-paste]").get_by_role("button", name="Undo", exact=True)
    hit = p.page.evaluate(
        """() => { const b = [...document.querySelectorAll('#setup [data-paste] button')].find((x) => x.innerText.trim() === 'Undo');
          const r = b.getBoundingClientRect(); const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          let sticky = false; for (let n = e; n; n = n.parentElement) { const pos = getComputedStyle(n).position; if (pos === 'sticky' || pos === 'fixed') sticky = true; }
          return { own: !!e && (e === b || b.contains(e)), cover: e ? e.innerText.trim().slice(0, 30) : null, sticky }; }"""
    )
    if not hit["own"]:
        assert hit["sticky"], (
            f"Undo is covered by {hit['cover']!r}, which is not the sticky action bar: it cannot be scrolled clear"
        )
    under = p.page.evaluate(
        """() => { const b = [...document.querySelectorAll('#setup [data-paste] button')].find((x) => x.innerText.trim() === 'Undo');
          b.scrollIntoView({ block: 'center' }); const r = b.getBoundingClientRect();
          const e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!e && (e === b || b.contains(e)); }"""
    )
    assert under, "scrolled to the middle of the screen, Undo is still covered"
    p.tap(undo)
    assert len(p.writes("reverse_event")) == 1, "one tap on Undo is one undo"
    assert eventually(lambda: filed(store) == []), "Undo left the proposals waiting"
    clean(p)
