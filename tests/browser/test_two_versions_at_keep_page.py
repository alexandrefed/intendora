# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Two versions of one answer at 6.7a (check 70): the AI's, saved in the chat, and the person's, typed in the app before Keep. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_two_versions_at_keep_page.py

THE SPEC (derived from three places that agree): the fixture's note on 6.7a, version 2 ("typed in the app at the same base revision: neither overwrites the other; both are in
alts_json and Keep shows both. She keeps version 2"), check 69 ("the AI's version stays, the page's is an alt with `conflict: true`") and check 70 ("every version is listed
and the person keeps one"; the rehearsal keeps version 2). So: BOTH versions are shown at Keep and the person chooses. The person's typed version does not win silently, and the
AI's is not shown as replaced.

THE CAUSE (read, not guessed): the page's 6.7a text box opens holding the AI's words, and the page sends its edit with `base_rev` set to the draft's current `rev` (setup.js `send`,
`body.base_rev = held.rev`). The service's write rule (8.3, pinned by tests/service/test_drafts.py) says a save at the current revision REPLACES the value, so version 1 is gone
from `value` and from `alts_json` before Keep, and the Keep read (`ops/keep.py` `_view`) can only show what the draft holds. The Keep screen (keep.js) already lists `alts` with
`Keep this one`, and the Keep read already carries `alts`: the service half works when a save arrives as another version (check 69, a save with a stale or zero `base_rev`).
SO THE HALF TO CHANGE IS THE PAGE'S: an edit of an answer the person did not write herself (`written_via` is an AI) must reach the service as a version beside it, not at the
current revision; and typing it in two bursts must leave ONE version of hers, not one per pause. (A service-side alternative, answered by the lead, is also possible: treat a page
save over an AI-written value as a version. The tests below do not care which side does it: they read what the draft holds and what the Keep screen shows.)

Reaching it (the same walk as the rehearsal): the part `routine-after-a-week` with 6.2 answered, 6.6 skipped and 6.7a saved by the AI; the page opens the part on 6.7b,
`Back` shows 6.7a with the AI's words in the box.

What the tests ask: after the edit, the draft holds both versions (the value and `alts` together are exactly the two texts); the Keep screen shows both texts in 6.7a's block, and
a key `Keep this one` on the version that is not the one held; keeping the person's version stores it as `daily_time`. Must-allow beside: an answer the person wrote herself and then
edits is replaced as today (one version, no `Keep this one`); the same words typed again over the AI's add no version; keeping the default (no choice made) keeps what is held.
Sizes: 390 by 844 and desktop.
"""

from datetime import timedelta

import pytest
from support_setup_app import (
    BROWSER,
    DESKTOP,
    KEEP_BUTTON,
    NEXT,
    NOW_MON,
    PHONE,
    Sitting,
    clean,
    draft,
    eventually,
    pages,  # noqa: F401
    service,  # noqa: F401
    settings_of,
)
from support_setup_drafts_and_tools import (  # noqa: E402  (support_setup_app puts the service helpers on the path)
    body,
    read,
)
from support_setup_drafts_and_tools import save as raw_save  # noqa: E402

from conftest import mod  # noqa: E402

pytestmark = [pytest.mark.browser, BROWSER]
LATER = NOW_MON + timedelta(days=7)
PART = "routine-after-a-week"
SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
V1 = "About forty minutes on a weekday, more at weekends."  # typed in the chat
V2 = "Half an hour on weekdays, two hours on a Saturday morning."  # typed in the app
KEY = "centre|6.7a|0"
BLOCK = f'#keep [data-key="{KEY}"]'


def week_at_6_7a(who_writes):
    """`build(path)`: the first sitting kept, a week on; 6.2 answered, 6.6 skipped, 6.7a saved as V1 by `who_writes` ("ai" or "person"), 6.7c by the AI."""

    def build(path):
        s = Sitting(path)
        s.through("routine:new:4.1.1")
        raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
        mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)

        def save(qid, value=None, writer=s.who, **what):
            return raw_save(s.store, {**body(qid, value, **what), "session": PART}, writer, now=LATER)

        for _ in range(20):
            pos = read(s.store, session=PART, who=s.who, now=LATER)["position"]
            if pos["question_id"] != "6.2":
                break
            save("6.2", "Steadier days.", item=pos["item"])
        save("6.6", "Skip")
        save("6.7a", V1, writer=s.who if who_writes == "ai" else None)
        # the sharpest hours (2.0.4), asked in the chat: 6.7b stays the one question left for the app
        save("6.7c", "morning")
        return s.store, s

    return build


def open_6_7a(p):
    """`Menu` > `Setup questions` > `Do this now` on the part (it opens on 6.7b, the one question left for the app), then `Back` to 6.7a."""
    p.tap(p.page.get_by_role("button", name="Menu", exact=True))
    p.tap(p.page.get_by_role("menuitem", name="Setup questions"))
    row = p.page.locator(f'[data-part="{PART}"]')
    p.expect(row.first).to_be_visible()
    p.tap(row.first.get_by_role("button", name="Do this now", exact=True))
    p.expect(p.q("6.7b")).to_be_visible()
    p.tap(p.button("Back"))
    p.expect(p.q("6.7a")).to_be_visible()
    p.expect(p.q("6.7a").get_by_role("textbox")).to_have_value(V1)  # the box opens holding what was saved


def retype(p, text):
    box = p.q("6.7a").get_by_role("textbox")
    p.saving(lambda: box.fill(text))


def to_keep(p):
    p.tap(p.button(NEXT))
    p.expect(p.q("6.7b")).to_be_visible()
    p.tap(p.button("Keep all of these"))  # 6.7b is the one question only the app answers
    p.tap(p.button(NEXT))
    p.expect(p.q("6.7c")).to_be_visible()  # the sharpest hours (2.0.4) come after 6.7b, already answered in the chat
    p.tap(p.button(NEXT))
    p.expect(p.page.locator("#keep")).to_be_visible()


def held(store):
    """The draft's value and every other version, as the service holds them."""
    d = draft(store, KEY)
    return d["value"], [a["value"] for a in d["alts"]]


# ---------------------------------------------------------------- the two versions: both kept, both shown, the person chooses
@pytest.mark.parametrize("size", SIZES)
def test_the_ais_version_and_the_persons_are_both_kept_and_both_shown_at_keep(service, pages, size):
    url, store, _ = service(week_at_6_7a("ai"), now=LATER)
    p = pages(url, size=size)
    open_6_7a(p)
    retype(p, V2)
    value, alts = held(store)
    assert sorted([value, *alts]) == sorted([V1, V2]), (value, alts)  # neither overwrote the other
    to_keep(p)
    block = p.page.locator(BLOCK)
    p.expect(block).to_contain_text(V1)
    p.expect(block).to_contain_text(V2)
    p.expect(block.get_by_role("button", name="Keep this one", exact=True)).to_have_count(
        1
    )  # one version is the held one, the other is offered
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_keeping_the_persons_version_stores_it(service, pages, size):
    url, store, _ = service(week_at_6_7a("ai"), now=LATER)
    p = pages(url, size=size)
    open_6_7a(p)
    retype(p, V2)
    to_keep(p)
    block = p.page.locator(BLOCK)
    p.expect(block).to_contain_text(V1)  # both are there to choose from
    mine = block.locator("[data-version]", has_text=V2)
    if mine.count():  # V2 is the other version: choose it. When V2 is the held one it is kept as it stands.
        p.tap(mine.get_by_role("button", name="Keep this one", exact=True))
    p.tap(p.button(KEEP_BUTTON))
    assert eventually(lambda: settings_of(store).get("daily_time") == V2), settings_of(store).get("daily_time")
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_typing_in_two_bursts_leaves_one_version_of_hers_not_one_per_pause(service, pages, size):
    url, store, _ = service(week_at_6_7a("ai"), now=LATER)
    p = pages(url, size=size)
    open_6_7a(p)
    retype(p, "Half an hour on weekdays")  # a pause: the page saves what is typed so far
    retype(p, V2)  # and she finishes
    value, alts = held(store)
    assert sorted([value, *alts]) == sorted([V1, V2]), (
        value,
        alts,
    )  # the AI's and her final words: two versions, never three
    clean(p)


# ---------------------------------------------------------------- must-allow
@pytest.mark.parametrize("size", SIZES)
def test_an_answer_she_wrote_herself_and_edits_is_replaced_as_today(service, pages, size):
    url, store, _ = service(week_at_6_7a("person"), now=LATER)
    p = pages(url, size=size)
    open_6_7a(p)
    retype(p, V2)
    assert held(store) == (V2, [])  # her own edit of her own words: one version
    to_keep(p)
    block = p.page.locator(BLOCK)
    p.expect(block).to_contain_text(V2)
    p.expect(block).not_to_contain_text(V1)
    p.expect(block.get_by_role("button", name="Keep this one", exact=True)).to_have_count(0)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_the_same_words_typed_over_the_ais_add_no_version(service, pages, size):
    url, store, _ = service(week_at_6_7a("ai"), now=LATER)
    p = pages(url, size=size)
    open_6_7a(p)
    box = p.q("6.7a").get_by_role("textbox")
    box.fill(V1 + "!")  # a change, then back to what the AI saved: nothing new to keep
    box.fill(V1)
    to_keep(p)
    block = p.page.locator(BLOCK)
    p.expect(block).to_contain_text(V1)
    p.expect(block.get_by_role("button", name="Keep this one", exact=True)).to_have_count(0)
    assert held(store) == (V1, [])  # the words typed and taken back leave no version
    clean(p)
