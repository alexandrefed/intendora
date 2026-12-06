"""Walk-15 findings 1, 2 and 5 on the page: the monthly revision is offered only when due and says a refusal; a finished weekly review says so.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_review_offered_when_due_page.py

Evidence: the walk of 29 Nov. The server side is in tests/service/test_review_due_read.py.

Pinned (every item derived from the lead's brief unless marked; the words in quotes are the server's or the lead's):
  1. The menu row `[data-item="monthly-revision"]` is listed only when the day's header says a monthly review is due (the demo grid has no monthly review Habit, so on the first Monday it is not due; the twin turns
     the demo's review Habit into the monthly one). After its `Done` it is no longer listed. A refusal the server sends on `Done` (`No review is due today.`, when a second client finished it first) is shown on
     the screen in the server's words, in `#problem`, and the screen (`[data-view="monthly-revision"]`) stays open.
  2. The menu's own setup row opens the setup screen (`#setup`, one question, no list). (The "questions left" step of the revision is gone with the setup's parts.)
  3. After the weekly review is finished, choosing `Weekly review` again says plainly `this week's review is done` (the lead's words; case and the apostrophe's shape are free), in the same page and after a reload.
"""

import re

import pytest
from support_page_steps import BROWSER, MONDAY, SUNDAY, VIEWPORTS, Page, service

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

MONTHLY = '#main-menu [data-item="monthly-revision"]'
REVISION = '[data-view="monthly-revision"]'
WEEKLY = '[data-view="weekly-review"]'
DONE = f'{REVISION} button[data-action="finish-review"]'
REFUSED = "No review is due today."
DONE_WORDS = re.compile(r"this week.?s review is done", re.I)


def monthly_due(store):
    """The demo's one review Habit becomes the monthly revision (first Monday, 7 December): the server then says a monthly review is due on MONDAY."""
    store.query(
        "MATCH (n:Habit {id:'h-review'}) SET n.role = 'monthly_revision', n.schedule_kind = 'monthly', n.schedule_nth = 1, "
        "n.schedule_weekday = 'monday', n.schedule_weekdays = [] RETURN n.id AS id"
    )


def finished_elsewhere(store, now):
    out = mod("ops.reviews").finish_review(store, {"idempotency_key": "elsewhere"}, actor="person", via="web", now=now)
    assert out["ok"], out


def roles(p):
    return [e.get("role") for e in p.day()["header"]["review_due_today"]]


def problem_text(p):
    return " ".join(p.page.locator("#problem").inner_text().split())


# ---------------------------------------------------------------- 1: offered only when due, and a refusal is said
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menu_lists_the_monthly_revision_only_when_a_monthly_review_is_due(browser, viewport):
    with service(clock=MONDAY) as svc:  # must-refuse: no monthly review Habit is due
        p = Page(browser, svc.url, viewport)
        try:
            assert p.day()["header"]["review_due_today"] == []
            p.open_menu()
            assert p.page.locator(MONTHLY).count() == 0, "the monthly revision is offered when none is due"
        finally:
            p.close()
    with service(clock=MONDAY, seed=monthly_due) as svc:  # twin: one is due
        p = Page(browser, svc.url, viewport)
        try:
            assert roles(p) == ["monthly_revision"], roles(p)
            p.open_menu()
            assert p.page.locator(MONTHLY).count() == 1 and "Monthly revision" in p.page.locator(MONTHLY).inner_text()
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_done_sends_one_finish_review_closes_the_screen_and_the_row_is_gone_after(browser, viewport):
    with service(clock=MONDAY, seed=monthly_due) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.choose("monthly-revision")
            p.need(f"{REVISION} [data-step]")
            while p.page.locator(DONE).count() == 0:
                p.hit(p.page.locator(f'{REVISION} button[data-action="next"]'))
                p.poll(lambda: p.page.locator(f"{REVISION} [data-step]").count() == 1)
            answer = p.hit_and_wait_for(DONE, "finish_review")
            assert answer["ok"] is True, answer
            assert p.poll(lambda: p.page.locator(REVISION).count() == 0)
            assert p.day()["header"]["review_due_today"] == []
            p.open_menu()
            assert p.page.locator(MONTHLY).count() == 0, "the monthly revision is still offered once it is done"
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_refusal_on_done_is_shown_in_the_servers_words_and_the_screen_stays_open(browser, viewport):
    with service(clock=MONDAY, seed=monthly_due) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.choose("monthly-revision")
            p.need(f"{REVISION} [data-step]")
            while p.page.locator(DONE).count() == 0:
                p.hit(p.page.locator(f'{REVISION} button[data-action="next"]'))
                p.poll(lambda: p.page.locator(f"{REVISION} [data-step]").count() == 1)
            # A second client finishes it while this screen is open (since eb3dad6d the menu re-reads the day when opened,
            # so a row already finished elsewhere is no longer offered: the screen has to be open first).
            finished_elsewhere(svc.store, MONDAY)
            answer = p.hit_and_wait_for(DONE, "finish_review")
            assert answer["ok"] is False and answer["error"]["rule"] == "no_review_is_due_today", answer
            assert p.poll(lambda: REFUSED in problem_text(p)), f"the refusal is not on the screen: {problem_text(p)!r}"
            on_screen = "e => { const r = e.getBoundingClientRect(); return r.height > 0 && r.bottom > 0 && r.top < innerHeight; }"
            assert p.page.locator("#problem").evaluate(on_screen), (
                "the refusal is in the page but not in the part of it the person sees"
            )
            assert p.page.locator(REVISION).count() == 1 and p.page.locator(REVISION).first.is_visible()
            assert len(p.posts("finish_review")) == 1
        finally:
            p.close()


# ---------------------------------------------------------------- 2: the questions left, filled, and Answer


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menus_own_setup_row_opens_the_same_screen(browser, viewport):
    with service(clock=MONDAY, seed=None) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.choose("setup")
            p.need("#setup .stext")
        finally:
            p.close()


# ---------------------------------------------------------------- 3: a finished weekly review says so
def to_done(p):
    p.choose("weekly-review")
    p.need(f"{WEEKLY} [data-step]")
    done = f'{WEEKLY} button[data-action="finish-review"]'
    for _ in range(12):
        if p.page.locator(done).count():
            return done
        p.hit(p.page.locator(f'{WEEKLY} button[data-action="next"]'))
        p.poll(lambda: p.page.locator(f"{WEEKLY} [data-step]").count() == 1)
    raise AssertionError("the weekly review never ended")


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_choosing_the_weekly_review_after_finishing_it_says_this_weeks_review_is_done(browser, viewport):
    with service(clock=SUNDAY) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            assert not DONE_WORDS.search(p.text())  # must-refuse: before the review is done, nothing says it is
            done = to_done(p)  # twin: while it is due, the menu row opens the review itself
            assert p.hit_and_wait_for(done, "finish_review")["ok"] is True
            assert p.poll(lambda: p.page.locator(WEEKLY).count() == 0)
            p.choose("weekly-review")
            assert p.poll(lambda: bool(DONE_WORDS.search(p.text())), 4.0), (
                f"nothing says it is done: {p.text()[:300]!r}"
            )
            assert p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_same_after_a_reload_when_the_review_was_finished_earlier_the_same_day(browser, viewport):
    with service(clock=SUNDAY) as svc:
        finished_elsewhere(svc.store, SUNDAY)
        p = Page(browser, svc.url, viewport)
        try:
            assert p.day()["header"]["review_due_today"] == []
            p.choose("weekly-review")
            assert p.poll(lambda: bool(DONE_WORDS.search(p.text())), 4.0), f"a blank screen: {p.text()[:300]!r}"
            assert p.errors == []
        finally:
            p.close()
