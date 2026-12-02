# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""`Menu` > `Weekly review` opens the setup part waiting for the review first, then goes on to the review's own steps. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_review_opens_setup_part.py

The rule (setup-sessions-v2.json, moments `first_weekly_review` and `second_weekly_review`: "the weekly review, before its own steps"; `first_monthly_revision`: "the monthly revision, before its step 5").
The server names the waiting part on the review's day (`header.setup.next_session`). Today the menu's `Weekly review` opens straight into the review's own first step (`Last week, in your words`)
and never leads to the part.

DOM contract (derived: the script gives the place, not the hooks; no new data attribute is demanded, only the words the setup list already uses):
    offer          choosing `Weekly review` on a review day with a part waiting shows the part first, as the list of parts shows it: the part's label (`header.setup.parts[].label`), a key `Do this now`
                   and a key `Not now`, and nothing of the review's own steps (no `[data-step="start"]`, no `Last week, in your words`). The offer itself writes nothing.
    Do this now    opens the part as `Do this now` in the setup list does: ONE `open_session` for that part, then its screens (the AI's saved drafts reach `#keep`); `Keep these answers` keeps it
    after Keep     the review's own steps begin: `[data-view="weekly-review"] [data-step="start"]` with `Last week, in your words`
    Not now        goes straight to the review's own steps; the page sends no write of the person's at all (support_writes.is_persons_write; `note_shown` is not one) and the part stays unkept
    must-allow     on a review day with no part waiting the review opens its own first step as today, with no `Do this now` and no `Not now`

The monthly revision (the lead's ruling): its page (features/monthly_revision.js) has two steps today, `why` and `left`, and no step 5 (`Which goal becomes live next?`; a later node, 15c-full). Until
that exists the month's parts come BEFORE the revision's own steps, the same entry as the weekly review: on the monthly_revision Habit's day (Monday 4 January 2027, 28 days after the first sitting)
with a month part waiting (`header.setup.next_session`; here `month-choice`, 4.9, the weekly parts not kept and no weekly review that day), `Menu` > `Monthly revision` offers it with `Do this now`
and `Not now` and none of the revision's own steps (no `[data-view="monthly-revision"] [data-step="why"]`); `Do this now` then Keep leads to the revision's own first step; `Not now` goes straight
to it with no write of the person's. Must-allow: nothing waiting, it opens as today.
"""

from datetime import timedelta

import pytest
from support_setup_app import (
    BROWSER,
    DESKTOP,
    KEEP_BUTTON,
    NOW_MON,
    PHONE,
    Sitting,
    clean,
    entries,
    eventually,
    get_json,
    pages,  # noqa: F401
    save_entries,
    service,  # noqa: F401
    settings_of,
)
from support_setup_drafts_and_tools import (  # noqa: E402  (support_setup_app puts the service helpers on the path)
    body,
    set_setting,
)
from support_setup_drafts_and_tools import save as raw_save  # noqa: E402

from conftest import mod  # noqa: E402

pytestmark = [pytest.mark.browser, BROWSER]

MONTH_DAY = NOW_MON.replace(
    year=2027, month=1, day=4
)  # Monday: the monthly_revision Habit's day, 28 days after the first sitting; no weekly review that day
MONTH_PARTS = ("month-choice", "ring-check")
MVIEW = '[data-view="monthly-revision"]'
MSTART = f'{MVIEW} [data-step="why"]'
REVIEW_DAY = NOW_MON + timedelta(
    days=6
)  # Sunday 13 December: the first weekly review Habit's day, six days after the first sitting
PART = "cost-and-obstacles"  # first part of the first weekly review: "First weekly review · 1 of 6"
SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
MORNINGS = ["morning-1", "morning-2", "morning-3", "quiet-day"]
VIEW = '[data-view="weekly-review"]'
START = f'{VIEW} [data-step="start"]'
OWN_FIRST_STEP = "Last week, in your words"


# ---------------------------------------------------------------- stores
def sitting_with_mornings_kept(path):
    s = Sitting(path)
    s.through("routine:new:4.1.1")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    kept = s.store.query("MATCH (x:Settings {key:'settings'}) RETURN x.setup_kept AS k")[0]["k"]
    set_setting(s.store, "setup_kept", [*kept, *MORNINGS])
    return s


def part_waiting(path):
    """The review day's store: mornings kept, the first weekly review's part 1 waiting, the AI's answers for it saved as drafts (so `Do this now` reaches `#keep`)."""
    s = sitting_with_mornings_kept(path)
    save_entries(s.store, entries(PART), s.ids, s.who)
    return s.store, s


def kept_ids(store):
    return {str(k) for k in settings_of(store)["setup_kept"]}


# ---------------------------------------------------------------- the page
def header_setup(url):
    return get_json(url, "/api/day")["header"]["setup"]


def premise_waiting(url):
    header = get_json(url, "/api/day")["header"]
    assert any(e["role"] == "weekly_review" for e in header["review_due_today"]), header["review_due_today"]
    assert header["setup"]["next_session"] == PART, header["setup"]  # the server's half (fix/review-moments) holds
    return header["setup"]


def open_review(p):
    p.tap(p.page.get_by_role("button", name="Menu", exact=True))
    p.expect(p.page.locator("#main-menu")).to_be_visible()
    p.tap(p.page.locator("#main-menu").get_by_role("menuitem", name="Weekly review", exact=True))


def label_of(url):
    return next(part["label"] for part in header_setup(url)["parts"] if part["id"] == PART)


def now_keys(p):
    return p.page.get_by_role("button", name="Do this now", exact=True)


def not_now_keys(p):
    return p.page.get_by_role("button", name="Not now", exact=True)


# ================================================================ a part waiting
@pytest.mark.parametrize("size", SIZES)
def test_weekly_review_opens_the_waiting_part_first_and_goes_on_to_its_own_steps_after_keep(service, pages, size):
    url, store, _ = service(part_waiting, now=REVIEW_DAY)
    premise_waiting(url)
    label = label_of(url)
    p = pages(url, size=size)
    open_review(p)
    p.expect(now_keys(p)).to_have_count(1)  # the part is offered first
    p.expect(not_now_keys(p)).to_have_count(1)
    p.expect(p.page.get_by_text(label, exact=False).first).to_be_visible()
    p.expect(p.page.locator(START)).to_have_count(0)  # none of the review's own steps yet
    p.expect(p.page.get_by_text(OWN_FIRST_STEP, exact=True)).to_have_count(0)
    assert p.writes("open_session") == [], "offering the part writes nothing"
    p.tap(now_keys(p))
    p.expect(
        p.page.locator("#keep")
    ).to_be_visible()  # the AI's drafts for the part: the same screen as `Do this now` in the setup list
    assert [str(w["session"]) for w in p.writes("open_session")] == [PART], p.writes("open_session")
    p.tap(p.button(KEEP_BUTTON))
    assert eventually(lambda: PART in kept_ids(store)), kept_ids(store)
    p.expect(p.page.locator(START)).to_be_visible()  # after Keep: the review's own steps begin
    p.expect(p.page.get_by_text(OWN_FIRST_STEP, exact=True)).to_be_visible()
    p.tap(p.page.locator(f'{VIEW} button[data-action="next"]'))  # and they go on as they do today
    p.expect(p.page.locator(f"{VIEW} [data-step]")).not_to_have_attribute("data-step", "start")
    assert p.writes("finish_review") == []
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_not_now_on_the_part_goes_straight_to_the_review_and_records_nothing(service, pages, size):
    url, store, _ = service(part_waiting, now=REVIEW_DAY)
    premise_waiting(url)
    kept_before = kept_ids(store)
    p = pages(url, size=size)
    open_review(p)
    p.expect(not_now_keys(p)).to_have_count(1)
    p.tap(not_now_keys(p))
    p.expect(p.page.locator(START)).to_be_visible()  # the review's own first step
    p.expect(p.page.get_by_text(OWN_FIRST_STEP, exact=True)).to_be_visible()
    p.expect(now_keys(p)).to_have_count(0)  # the offer is gone
    assert p.write_requests() == [], (
        p.write_requests()
    )  # no write of the person's: no open_session, no skip_session, nothing
    assert p.writes("open_session") == [] and p.writes("skip_session") == []
    assert kept_ids(store) == kept_before  # the part is still waiting
    clean(p)


# ================================================================ must-allow: no part waiting
@pytest.mark.parametrize("size", SIZES)
def test_on_a_review_day_with_no_part_waiting_the_review_opens_its_own_steps_as_today(service, pages, size):
    url, store, _ = service(part_waiting, now=REVIEW_DAY)
    premise_waiting(url)
    # Each part that waits is kept in turn (a kept part brings the next one whose needs hold), until none waits; the day is still the review day.
    for _ in range(12):
        waiting = header_setup(url)["next_session"]
        if waiting is None:
            break
        set_setting(store, "setup_kept", sorted(kept_ids(store) | {waiting}))
    setup = header_setup(url)
    assert setup["next_session"] is None, setup  # the premise: the review day, nothing waiting
    p = pages(url, size=size)
    open_review(p)
    p.expect(p.page.locator(START)).to_be_visible()
    p.expect(p.page.get_by_text(OWN_FIRST_STEP, exact=True)).to_be_visible()
    p.expect(now_keys(p)).to_have_count(0)
    p.expect(not_now_keys(p)).to_have_count(0)
    assert p.write_requests() == [], p.write_requests()
    clean(p)


# ================================================================ the monthly revision (the lead's ruling: the month's parts come before its own steps)
def month_part_waiting(path):
    """The month's day: mornings kept, the weekly parts not kept (no weekly review that day), the month part waiting with the AI's drafts saved."""
    s = sitting_with_mornings_kept(path)
    for n, idea in (
        ("1", "Learn to weld"),
        ("2", "Build a bookshelf"),
    ):  # the ideas set aside for later, which 4.9's last question (L.1) asks about one by one
        raw_save(s.store, {"question": "L.0", "scope": "centre", "item": n, "value": idea}, s.who)
    save_entries(
        s.store, entries("month-choice"), s.ids, s.who
    )  # every question of the part answered, as the weekly fixture does
    return s.store, s


def open_monthly(p):
    p.tap(p.page.get_by_role("button", name="Menu", exact=True))
    p.expect(p.page.locator("#main-menu")).to_be_visible()
    p.tap(p.page.locator("#main-menu").get_by_role("menuitem", name="Monthly revision", exact=True))


def premise_month(url):
    header = get_json(url, "/api/day")["header"]
    assert any(e["role"] == "monthly_revision" for e in header["review_due_today"]), header["review_due_today"]
    assert not any(e["role"] == "weekly_review" for e in header["review_due_today"]), header["review_due_today"]
    assert header["setup"]["next_session"] in MONTH_PARTS, header["setup"]  # the server's half holds
    return header["setup"]["next_session"]


@pytest.mark.parametrize("size", SIZES)
def test_monthly_revision_opens_the_waiting_month_part_first_and_goes_on_to_its_own_steps_after_keep(
    service, pages, size
):
    url, store, _ = service(month_part_waiting, now=MONTH_DAY)
    part = premise_month(url)
    p = pages(url, size=size)
    open_monthly(p)
    p.expect(now_keys(p)).to_have_count(1)  # the part is offered first
    p.expect(not_now_keys(p)).to_have_count(1)
    p.expect(p.page.locator(MSTART)).to_have_count(0)  # none of the revision's own steps yet
    assert p.writes("open_session") == [], "offering the part writes nothing"
    p.tap(now_keys(p))
    p.expect(p.page.locator("#keep")).to_be_visible()
    assert [str(w["session"]) for w in p.writes("open_session")] == [part], p.writes("open_session")
    p.tap(p.button(KEEP_BUTTON))
    assert eventually(lambda: part in kept_ids(store)), kept_ids(store)
    p.expect(p.page.locator(MSTART)).to_be_visible()  # after Keep: the revision's own first step
    assert p.writes("finish_review") == []
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_not_now_on_the_month_part_goes_straight_to_the_revision_and_records_nothing(service, pages, size):
    url, store, _ = service(month_part_waiting, now=MONTH_DAY)
    premise_month(url)
    kept_before = kept_ids(store)
    p = pages(url, size=size)
    open_monthly(p)
    p.expect(not_now_keys(p)).to_have_count(1)
    p.tap(not_now_keys(p))
    p.expect(p.page.locator(MSTART)).to_be_visible()
    p.expect(now_keys(p)).to_have_count(0)  # the offer is gone
    assert p.write_requests() == [], p.write_requests()
    assert kept_ids(store) == kept_before
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_on_the_monthly_day_with_no_part_waiting_the_revision_opens_its_own_steps_as_today(service, pages, size):
    url, store, _ = service(month_part_waiting, now=MONTH_DAY)
    premise_month(url)
    for _ in range(12):  # keep each waiting part in turn until none waits; the day is still the monthly day
        waiting = header_setup(url)["next_session"]
        if waiting is None:
            break
        set_setting(store, "setup_kept", sorted(kept_ids(store) | {waiting}))
    assert header_setup(url)["next_session"] is None, header_setup(url)
    p = pages(url, size=size)
    open_monthly(p)
    p.expect(p.page.locator(MSTART)).to_be_visible()
    p.expect(now_keys(p)).to_have_count(0)
    p.expect(not_now_keys(p)).to_have_count(0)
    assert p.write_requests() == [], p.write_requests()
    clean(p)
