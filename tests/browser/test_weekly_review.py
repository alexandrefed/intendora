"""Step 15b2: he does the weekly review on its screen, branch by branch (Story 10.2; experience/04-daily-use.md "The weekly review"; EXPERIENCE.md menu row `Weekly review`). BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_weekly_review.py

Spec wording tested (Story 10.2): "`Weekly review` ... opens as a short sequence"; "the review ... shows once the week's morning lines in order and the obstacle plans, each as `You planned: When ___, I will
___.`"; "each live branch, when its step shows, then it lists the week's events by date with no count, the agents' work with its evidence, asks `Keep, change or park?` ... and asks `What is the next Step?`";
"the end of the review ... lists once ... any Milestone or Goal whose date has passed ..., any Step whose date has passed, any agent work awaiting acknowledgement"; "the last screen, when `Done` is tapped, then
`finish_review` records one `done` on the weekly review Habit; and closing earlier keeps every change already made and leaves no mark"; AD-21: `note_shown(review_listing)` "the weekly review lists passed dates,
passed Steps and unopened Milestones" and sets `date_review_listed_for` on each listed node. The node's check: "the weekly review view lists each live branch with keep, change or park and the waiting agent work".

The service side is used as it is (15b1 and 5b2 are on main): POST /api/ops/finish_review {idempotency_key}; POST /api/ops/note_shown {what: "review_listing", targets, idempotency_key}.

DOM contract the builder implements (derived; the spec names the words, not the hooks):
  * Menu row `[data-item="weekly-review"]` (`Weekly review`). Choosing it opens `[data-view="weekly-review"]` (role region, named `Weekly review`), which shows ONE `[data-step]` at a time:
    `data-step="start"`, then one `data-step="branch"` with `data-branch="<goal id>"` for each LIVE related Goal in rank order (g-meals, g-pantry, g-health; the parked g-guests has none), then `data-step="end"`.
    `button[data-action="next"]` (`Next`) goes on; `button[data-action="close"]` (`Close`) is on every step. Keys are at least 44 px high.
  * The start step holds the week's morning lines in the order of their days (oldest first) and each obstacle plan as `You planned: When <when>, I will <i_will>.`
  * A branch step holds the Goal's title, its events of the week by date as `<d> Dec` (for example `8 Dec`) with the square's title and NO count (no `3 times`, no `2 of 3`, no `x2`), the agent work waiting
    under that branch with its evidence and the agent's name, the words `Keep, change or park?`, `What is the next Step?`, and `button[data-action="keep"]`, `change` and `park` (`Keep`, `Change`, `Park`).
    Keep sends nothing and goes on. Change sends nothing (it opens that Goal's setup part and comes back). Park sends ONE write that makes the branch quiet (its `live` goes false) and goes on.
  * The end step lists once: each passed date (Milestone or Goal) and each passed Step by title, and each agent work awaiting acknowledgement with `Waiting for your harvest`, and
    `button[data-action="finish-review"]` (`Done`). When it is painted the page sends ONE `note_shown` `{what: "review_listing", targets: [<ids of the passed Milestone, Goal and Step listed>], idempotency_key}`.
  * Done sends ONE `finish_review` with exactly `{idempotency_key}`; the view closes; the day's header no longer lists the review. Closing before the end writes nothing: no `finish_review`, no `note_shown`, no mark.
  * No sideways scroll at 390 px; nothing in the board is replaced by the view's opening.
"""

import re
from datetime import date, datetime

import pytest
from support_page_steps import BROWSER, OBSTACLES, PHONE, SUNDAY, TZ, VIEWPORTS, Page, record, service, tall_enough

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

VIEW = '[data-view="weekly-review"]'
STEP = f"{VIEW} [data-step]"
EVIDENCE = "Counted 14 jars and binned 6."
LINES = {"went_well": "Cooked twice and ate sitting down.", "later": "Slept badly, supper still happened."}
PASSED_MILESTONE, PASSED_MILESTONE_TITLE = "m-shop-list", "A shopping list I trust"
PASSED_STEP, PASSED_STEP_TITLE = "s-practice-cuts", "Cut a bag of onions"
AGENT_NODE, AGENT_TITLE = "s-clean-out", "Clear out the shelf of expired jars"
LIVE = ["g-meals", "g-pantry", "g-health"]
NO_COUNT = re.compile(r"\b\d+ (times|events|dones)\b|\b\d+ of \d+\b|[x×]\s?\d+")


def at(day, hour=10):
    return datetime(2026, 12, day, hour, 0, tzinfo=TZ)


def seeded(store):
    mod("ops.reflect").save_reflection(
        store, {"went_well": LINES["went_well"], "idempotency_key": "r-1"}, actor="person", via="web", now=at(9)
    )
    mod("ops.reflect").save_reflection(
        store, {"went_well": LINES["later"], "idempotency_key": "r-2"}, actor="person", via="web", now=at(11)
    )
    record(store, "h-cook-supper", now=at(8), key="week-1")
    record(store, "h-cook-supper", now=at(10), key="week-2")
    seeded.agent = record(
        store, AGENT_NODE, actor="agent:scribe", via="cli", now=at(11), key="agent-1", evidence=EVIDENCE
    )
    store.query(
        "MATCH (n:Node {id:$id}) SET n.target_date = $d RETURN n.id AS id",
        {"id": PASSED_MILESTONE, "d": date(2026, 12, 1)},
    )
    store.query(
        "MATCH (n:Node {id:$id}) SET n.due_date = $d RETURN n.id AS id", {"id": PASSED_STEP, "d": date(2026, 12, 2)}
    )


def current(p):
    return p.page.locator(STEP)


def kind_of(p):
    return p.page.eval_on_selector(STEP, "e => e.dataset.step + (e.dataset.branch ? ':' + e.dataset.branch : '')")


def open_review(p):
    p.choose("weekly-review")
    p.need(STEP)


def next_step(p):
    p.hit(f'{VIEW} button[data-action="next"]')


def to_end(p):
    open_review(p)
    for _ in range(len(LIVE) + 1):
        before = kind_of(p)
        next_step(p)
        assert p.poll(lambda b=before: kind_of(p) != b), f"Next did not move on from {before}"
    p.need(f'{VIEW} [data-step="end"]')


def listed(store, node_id):
    return store.query("MATCH (n:Node {id:$id}) RETURN n.date_review_listed_for AS d", {"id": node_id})[0]["d"]


# ---------------------------------------------------------------- opening it
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_menu_opens_the_review_as_a_short_sequence_that_starts_with_the_morning_lines_and_the_obstacle_plans(
    browser, viewport
):
    with service(clock=SUNDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            p.open_menu()
            row = p.page.locator('#main-menu [data-item="weekly-review"]')
            assert row.count() == 1 and "Weekly review" in row.inner_text()
            p.page.keyboard.press("Escape")
            open_review(p)
            region = p.page.locator(VIEW)
            assert region.get_attribute("role") == "region"
            name = p.page.evaluate(
                """() => { const d = document.querySelector('[data-view="weekly-review"]');
                  const ids = (d.getAttribute('aria-labelledby') || '').split(' ').filter(Boolean);
                  return d.getAttribute('aria-label') || ids.map(i => (document.getElementById(i) || {}).textContent).join(' '); }"""
            )
            assert "Weekly review" in (name or ""), name
            assert current(p).count() == 1, "the review shows one step at a time"
            assert kind_of(p) == "start"
            text = p.visible_text(f'{VIEW} [data-step="start"]')
            assert text.index(LINES["went_well"]) < text.index(LINES["later"]), (
                "the morning lines are in the order of their days"
            )
            for plan in OBSTACLES:
                assert plan in text, plan
            assert tall_enough(p.box(f'{VIEW} button[data-action="next"]')) and tall_enough(
                p.box(f'{VIEW} button[data-action="close"]')
            )
            if p.phone:
                assert p.no_sideways_scroll()
            p.settle()
            assert p.writes() == [] and p.errors == [], "opening the review wrote something"
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_each_live_branch_has_a_step_in_rank_order_and_the_parked_one_has_none(browser, viewport):
    with service(clock=SUNDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            open_review(p)
            seen = []
            for _ in range(len(LIVE)):
                before = kind_of(p)
                next_step(p)
                assert p.poll(lambda b=before: kind_of(p) != b), f"Next did not move on from {before}"
                seen.append(kind_of(p))
            assert seen == [f"branch:{g}" for g in LIVE], seen
            next_step(p)
            p.need(f'{VIEW} [data-step="end"]')
            assert "g-guests" not in p.page.locator(VIEW).inner_html()
        finally:
            p.close()


# ---------------------------------------------------------------- a branch
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_branch_step_lists_the_weeks_events_by_date_without_a_count_the_agent_work_and_the_three_keys(
    browser, viewport
):
    with service(clock=SUNDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            open_review(p)
            next_step(p)  # g-meals: Cook supper on 8 and 10 Dec
            p.need(f'{VIEW} [data-step="branch"][data-branch="g-meals"]')
            text = p.visible_text(STEP)
            assert "Cooking suppers" in text and "Cook supper" in text, text
            assert re.search(r"\b8 Dec(ember)?\b", text) and re.search(r"\b10 Dec(ember)?\b", text), text
            assert text.index("8 Dec") < text.index("10 Dec"), "the events are by date, oldest first"
            assert not NO_COUNT.search(text), f"a count is shown: {NO_COUNT.search(text).group(0)!r}"
            assert "Keep, change or park?" in text and "What is the next Step?" in text, text
            for action, word in (("keep", "Keep"), ("change", "Change"), ("park", "Park")):
                key = p.page.locator(f'{STEP} button[data-action="{action}"]')
                assert key.count() == 1 and key.inner_text().strip() == word and tall_enough(key.bounding_box()), action
            group = p.page.locator(f'{STEP} [role="group"][aria-labelledby]')
            assert (
                group.count() == 1
                and "Keep, change or park?" in p.page.locator(f"#{group.get_attribute('aria-labelledby')}").inner_text()
            )
            assert [
                group.locator("button").nth(i).inner_text().strip() for i in range(group.locator("button").count())
            ] == ["Keep", "Change", "Park"], "the question is tied to its three keys"
            labels = p.page.locator(f"{STEP} label").all_inner_texts()
            assert "What is the next Step?" in labels and any(t.startswith("How does this help") for t in labels), (
                labels
            )
            next_step(p)  # g-pantry holds the agent's work
            p.need(f'{VIEW} [data-step="branch"][data-branch="g-pantry"]')
            pantry = p.visible_text(STEP)
            assert EVIDENCE in pantry and "scribe" in pantry and AGENT_TITLE in pantry, pantry
            if p.phone:
                assert p.no_sideways_scroll()
        finally:
            p.close()


def test_keep_and_change_send_nothing_and_park_sends_one_write_that_makes_the_branch_quiet(browser):
    with service(clock=SUNDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_review(p)
            next_step(p)
            p.need(f'{STEP}[data-branch="g-meals"]')
            p.hit(f'{STEP} button[data-action="keep"]')
            p.need(f'{STEP}[data-branch="g-pantry"]')
            p.settle()
            assert p.writes() == [], "Keep sent something"
            live = lambda g: svc.store.query("MATCH (n:Node {id:$id}) RETURN n.live AS live", {"id": g})[0]["live"]  # noqa: E731
            assert live("g-pantry") is True
            p.hit(f'{STEP} button[data-action="park"]')
            p.need(f'{STEP}[data-branch="g-health"]')
            p.settle()
            assert len(p.writes()) == 1, [w.url for w in p.writes()]
            assert live("g-pantry") is False and live("g-meals") is True
        finally:
            p.close()


def test_change_sends_nothing(browser):
    with service(clock=SUNDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_review(p)
            next_step(p)
            p.need(f'{STEP}[data-branch="g-meals"]')
            p.hit(f'{STEP} button[data-action="change"]')
            p.settle()
            assert p.writes() == [] and p.errors == []
        finally:
            p.close()


# ---------------------------------------------------------------- the end
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_end_lists_passed_dates_the_passed_step_and_the_waiting_agent_work_once_and_notes_it_once(
    browser, viewport
):
    with service(clock=SUNDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            to_end(p)
            text = p.visible_text(f'{VIEW} [data-step="end"]')
            for title in (PASSED_MILESTONE_TITLE, PASSED_STEP_TITLE, AGENT_TITLE):
                assert text.count(title) == 1, f"{title!r} is not listed once: {text}"
            assert "Waiting for your harvest" in text
            done = p.page.locator(f'{VIEW} button[data-action="finish-review"]')
            assert done.count() == 1 and done.inner_text().strip() == "Done" and tall_enough(done.bounding_box())

            # the morning strip notes itself too (15a, `what: morning_strip`): only the listing's own note is counted here
            def listing_notes():
                return [r for r in p.posts("note_shown") if p.body_of(r).get("what") == "review_listing"]

            assert p.poll(lambda: len(listing_notes()) == 1)
            p.settle()
            assert len(listing_notes()) == 1, "the listing was noted more than once"
            sent = p.body_of(listing_notes()[0])
            assert sent["what"] == "review_listing" and sent["idempotency_key"], sent
            assert set(sent["targets"]) == {PASSED_MILESTONE, PASSED_STEP}, sent
            assert (
                str(listed(svc.store, PASSED_MILESTONE))[:10] == "2026-12-01"
                and str(listed(svc.store, PASSED_STEP))[:10] == "2026-12-02"
            )
            assert p.posts("finish_review") == []
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_done_sends_one_finish_review_records_the_weekly_review_and_closes_the_view(browser, viewport):
    with service(clock=SUNDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            assert [e["node_id"] for e in p.day()["header"]["review_due_today"]] == ["h-review"]
            to_end(p)
            answer = p.hit_and_wait_for(f'{VIEW} button[data-action="finish-review"]', "finish_review")
            assert answer["ok"] is True, answer
            p.settle()
            assert len(p.posts("finish_review")) == 1
            sent = p.body_of(p.posts("finish_review")[0])
            assert set(sent) == {"idempotency_key"} and sent["idempotency_key"], sent
            done = svc.store.query(
                "MATCH (e:Event {kind:'done', op:'finish_review'})-[:ON]->(n:Node) RETURN n.id AS id"
            )
            assert [d["id"] for d in done] == ["h-review"]
            assert p.poll(lambda: p.page.locator(VIEW).count() == 0), "the review did not close"
            assert p.day()["header"]["review_due_today"] == []
            assert p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("step", ["start", "branch"])
def test_closing_before_the_end_writes_nothing_and_leaves_no_mark(browser, step):
    with service(clock=SUNDAY, seed=seeded) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            open_review(p)
            if step == "branch":
                next_step(p)
                p.need(f'{STEP}[data-branch="g-meals"]')
            p.hit(f'{VIEW} button[data-action="close"]')
            assert p.poll(lambda: p.page.locator(VIEW).count() == 0)
            p.settle()
            assert p.writes() == [], [w.url for w in p.writes()]
            assert listed(svc.store, PASSED_MILESTONE) is None and listed(svc.store, PASSED_STEP) is None
            assert svc.store.query("MATCH (e:Event {op:'finish_review'}) RETURN count(e) AS n")[0]["n"] == 0
        finally:
            p.close()
