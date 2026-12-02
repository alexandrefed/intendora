# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""The ring check's `Add one` on the page (question 4.10, `Do the goals around [centre goal] still look right?`). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_ring_check_add_one_page.py

The fault (rehearsal of 30 Nov, part 2b, day 7): pressing `Add one` on the page showed the service's refusal "`choice` is `Change one`, `Add one` or `Leave it`."
and stayed put. THE CAUSE: 4.10 has no screen of its own, so the page draws it as a plain choice: pressing a tile sends `save_draft` with the bare WORD as the value
(`"Add one"`), while the service accepts only the script's shape for 4.10 (`shapes.check_ring_change`): an object, `{"choice": "Add one", "title": text, "position": 1..8 or null}`
for `Add one`, `{"choice": "Leave it"}` for `Leave it`, `{"choice": "Change one", "item": id, "title"|"remove": true}` for `Change one`. A bare word is refused for all three.
THE FIX IS THE PAGE'S (setup.js / a 4.10 screen); the service's shape is the script's and ChatGPT already sends it.

What these tests ask of the page (derived from the script's 4.10 `answer_shape`, from `screen_notes` of 4.10 and from the shared DOM contract in support_setup_app.py):
    a screen   `[data-question="4.10"]` offers `Change one`, `Add one` and `Leave it` as tiles (buttons with aria-pressed).
    Add one    pressing it asks the goal's name in a textbox and offers the eight places (`[data-place="1".."8"]`, 1 top left then clockwise, so 6 is bottom middle), a place being optional.
               `Next` then sends `save_draft` {session `ring-check`, question `4.10`, item `1`, value {"choice": "Add one", "title": <the text typed>, "position": <place or null>}}
               and the service answers it ok. No refusal notice shows. The screen goes on to the reason: `[data-question="4.3"]` of the goal just added (handle new:4.10.1).
    Leave it   pressing it sends value {"choice": "Leave it"}, the service answers ok, no refusal notice shows, and the question ends (the part goes on past 4.10).
    never      a bare word as the value of 4.10, in any press.
Must-refuse beside must-allow: the bare word is refused beside the object accepted (service half, runs without a browser); `Leave it` beside `Add one`; `Add one` with no name typed saves nothing.
Sizes: 390 by 844 and desktop.
"""

from datetime import timedelta

import pytest
from support_setup_app import (
    BROWSER,
    DESKTOP,
    NEXT,
    NOW_MON,
    PHONE,
    Sitting,
    clean,
    eventually,
    pages,  # noqa: F401
    service,  # noqa: F401
)
from support_setup_drafts_and_tools import (  # noqa: E402  (support_setup_app puts the service helpers on the path)
    body,
    read,
)
from support_setup_drafts_and_tools import save as raw_save  # noqa: E402

from conftest import mod  # noqa: E402

pytestmark = [pytest.mark.browser, BROWSER]
WEEK_LATER = NOW_MON + timedelta(days=7)
SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
REFUSAL = "`choice` is `Change one`, `Add one` or `Leave it`."
NAME = "my body"


def ring_check_due(path):
    """The first sitting kept for real and the grid offered; a week later the ring check (4.10) is the part waiting, nothing of it answered."""
    s = Sitting(path)
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    return s.store, s


def open_ring_check(p):
    """`Menu` > `Setup questions` > `Do this now` on the ring check; waits for a question screen."""
    p.tap(p.page.get_by_role("button", name="Menu", exact=True))
    p.tap(p.page.get_by_role("menuitem", name="Setup questions"))
    row = p.page.locator('[data-part="ring-check"]')
    p.expect(row.first).to_be_visible()
    p.tap(row.first.get_by_role("button", name="Do this now", exact=True))
    p.expect(p.q("4.10")).to_be_visible()


def tile(p, name):
    return p.q("4.10").get_by_role("button", name=name, exact=True)


def ring_writes(p):
    return [w for w in p.writes("save_draft") if w.get("question") == "4.10"]


# ---------------------------------------------------------------- the service half: the bare word is refused, the script's object accepted (no browser needed)
def test_the_service_refuses_a_bare_word_for_4_10_and_accepts_the_scripts_object(tmp_path):
    s = Sitting(tmp_path / "sitting")
    try:
        s.through("routine:new:4.1.1")
        raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
        mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
        run = read(s.store, session="ring-check", who=s.who, now=WEEK_LATER)["position"]["scope"]
        with pytest.raises(Exception, match="choice"):  # must-refuse: what the page sends today
            raw_save(s.store, body("4.10", "Add one", item="1", scope=run), s.who, now=WEEK_LATER)
        raw_save(
            s.store,
            body("4.10", {"choice": "Add one", "title": NAME, "position": 6}, item="1", scope=run),
            s.who,
            now=WEEK_LATER,
        )  # must-allow
        raw_save(
            s.store, body("4.10", {"choice": "Leave it"}, item="1", scope=run), s.who, now=WEEK_LATER
        )  # must-allow
    finally:
        s.close()


# ---------------------------------------------------------------- the page: Add one
@pytest.mark.parametrize("size", SIZES)
def test_add_one_names_a_goal_places_it_and_goes_on_to_the_reason(service, pages, size):
    url, store, _ = service(ring_check_due, now=WEEK_LATER)
    p = pages(url, size=size)
    open_ring_check(p)
    for word in ("Change one", "Add one", "Leave it"):
        p.expect(tile(p, word)).to_be_visible()
    p.tap(tile(p, "Add one"))
    name = p.q("4.10").get_by_role("textbox")
    p.expect(name).to_be_visible()  # the goal's name is asked
    p.expect(p.q("4.10").locator('[data-place="6"]')).to_be_visible()  # and a place
    name.fill(NAME)
    p.tap(p.q("4.10").locator('[data-place="6"]'))  # bottom middle
    p.saving(lambda: p.tap(p.button(NEXT)))
    sent = ring_writes(p)
    assert sent, "nothing was saved for 4.10"
    for w in sent:
        assert isinstance(w.get("value"), dict), f"a bare word was sent: {w.get('value')!r}"
    assert sent[-1]["value"] == {"choice": "Add one", "title": NAME, "position": 6}, sent
    p.expect(p.q("4.3")).to_be_visible()  # the screen goes on: the reason for the goal just added (new:4.10.1)
    assert REFUSAL not in p.text()
    stored = eventually(
        lambda: (
            [d for d in store.query("MATCH (d:Draft) RETURN d.question AS q, d.value AS v") if d["q"] == "4.10"] or None
        )
    )
    assert stored, "the service kept no answer to 4.10"
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_add_one_with_no_name_saves_nothing_and_shows_no_refusal(service, pages, size):
    url, store, _ = service(ring_check_due, now=WEEK_LATER)
    p = pages(url, size=size)
    open_ring_check(p)
    p.tap(tile(p, "Add one"))
    p.expect(p.q("4.10").get_by_role("textbox")).to_be_visible()  # the name is asked first
    p.tap(p.button(NEXT))
    assert [w for w in ring_writes(p) if w.get("value") is not None] == [], ring_writes(
        p
    )  # a name is needed; nothing is saved without it
    p.expect(p.q("4.10")).to_be_visible()
    assert REFUSAL not in p.text()  # the page asks for the name in its own words, never the service's
    clean(p)


# ---------------------------------------------------------------- must-allow: Leave it
@pytest.mark.parametrize("size", SIZES)
def test_leave_it_sends_the_scripts_object_and_the_question_ends(service, pages, size):
    url, store, _ = service(ring_check_due, now=WEEK_LATER)
    p = pages(url, size=size)
    open_ring_check(p)
    p.saving(lambda: p.tap(tile(p, "Leave it")))
    sent = ring_writes(p)
    assert sent and all(isinstance(w.get("value"), dict) for w in sent), sent  # never a bare word
    assert sent[-1]["value"] == {"choice": "Leave it"}, sent
    assert REFUSAL not in p.text()
    clean(p)
