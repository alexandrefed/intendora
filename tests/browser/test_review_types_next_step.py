"""In the weekly review, a goal's `What is the next Step?` takes a typed Step: type it, confirm, and it is added under that goal; the review goes on. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_review_types_next_step.py

What exists: the app adds a Step under a goal with ONE write, `create_node` (`ops/nodes.py`), exactly as `Add here` does (`features/place_10b2.js`): `{type: "Step", title, parent_id, reason, position}`.
The server needs `type`, `title` (not blank), `parent_id` and `reason` (text); a Step has no other field (no test of done, no date), and `Add here` asks only the title and the reason, so the
review asks the same two things and no more. The reason is asked because the page's own `Add here` refuses a blank one ("Say how this helps before you add it."), the method asks each new node for its
reason in one line (setup script 5.r: "How does this help [related goal]?") and every link carries one (CLAUDE.md: the person confirms every link, with a reason). Nothing in the method guide's section 6 is
asked as a field for a Step by the existing screen (the "under ten minutes" and "starts with a verb" tests are the AI's when it proposes, not the form's), so the review adds no such check.

DOM contract (derived; the script gives the place and the words, not the hooks; no data attribute is demanded):
    the field      in each branch step, a text field whose accessible name is exactly `What is the next Step?` (the line that is only text today becomes its label; the words stay one visible line)
    the reason     a text field named exactly `How does this help <the goal's title>?` (the words `Add here` uses)
    the key        a button named exactly `Add` in the branch step
    Add            sends ONE `create_node` `{type: "Step", title: <typed, trimmed>, parent_id: <the branch's goal>, reason: <typed, trimmed>, position: <a position 1 to 8>}`, nothing else of the person's; the Step is
                   in the store as a Step under that goal with that reason (source `person`); the branch step is replaced by the next branch's
    refuse         an empty step field, or a step with a blank reason, sends nothing (no write at all) and the typed words stay
    must-allow     `Not yet known` still opens `next-step-unclear` for the goal; `Keep` and `Next` still go on with no write; keys and fields are at least 44 px tall
"""

import pytest
from support_page_steps import BROWSER, SUNDAY, VIEWPORTS, Page, service
from test_next_step_not_yet_known import BRANCH, not_yet_known, to_first_branch

pytestmark = [pytest.mark.browser, BROWSER]

VIEW = '[data-view="weekly-review"]'
STEP = "Buy the first can of antifouling paint"
REASON = "It is the first thing the hull needs."


def goal_of_branch(p):
    return p.page.locator(BRANCH).get_attribute("data-branch")


def step_field(p):
    return p.page.locator(BRANCH).get_by_label("What is the next Step?", exact=True)


def reason_field(p):
    title = p.page.locator(f"{BRANCH} h3").inner_text()
    return p.page.locator(BRANCH).get_by_label(f"How does this help {title}?", exact=True)


def add_key(p):
    return p.page.locator(BRANCH).get_by_role("button", name="Add", exact=True)


def count_of(store, label):
    return store.query(f"MATCH (n:{label}) RETURN count(n) AS n")[0]["n"]


def steps_under(store, goal):
    return store.query(
        f"MATCH (s:Step)-[l:SUPPORTS]->(g {{id: '{goal}'}}) WHERE l.ended_at IS NULL "
        "RETURN s.title AS title, l.reason AS reason, l.reason_source AS source, l.position AS position"
    )


# ================================================================ must-refuse first
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_an_empty_field_writes_nothing(browser, viewport):
    with service(clock=SUNDAY) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            steps_before = count_of(svc.store, "Step")
            to_first_branch(p)
            goal = goal_of_branch(p)
            p.hit(add_key(p))
            assert p.writes() == [], p.writes()
            assert p.page.locator(f'{BRANCH}[data-branch="{goal}"]').count() == 1  # still on this branch
            step_field(p).fill("   ")  # blanks are empty too
            reason_field(p).fill(REASON)
            p.hit(add_key(p))
            assert p.writes() == [], p.writes()
            assert count_of(svc.store, "Step") == steps_before
            assert p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_step_without_its_reason_writes_nothing_and_the_words_stay(browser, viewport):
    with service(clock=SUNDAY) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            steps_before = count_of(svc.store, "Step")
            to_first_branch(p)
            step_field(p).fill(STEP)
            p.hit(add_key(p))
            assert p.writes() == [], p.writes()
            assert count_of(svc.store, "Step") == steps_before
            assert step_field(p).input_value() == STEP
            assert p.errors == []
        finally:
            p.close()


# ================================================================ the feature
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_typing_a_step_and_confirming_adds_it_under_that_goal_and_goes_on(browser, viewport):
    with service(clock=SUNDAY) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            to_first_branch(p)
            first = goal_of_branch(p)
            before = steps_under(svc.store, first)
            step_field(p).fill(f"  {STEP}  ")
            reason_field(p).fill(REASON)
            p.hit(add_key(p))
            assert p.poll(lambda: len(p.posts("create_node")) == 1), p.posts("create_node")
            call = p.body_of(p.posts("create_node")[0])
            assert call["type"] == "Step" and call["title"] == STEP and call["parent_id"] == first, call
            assert call["reason"] == REASON and call.get("position") is None, (
                call
            )  # GR15: the page never picks a square, the server gives the lowest free one
            assert not call.get("waiting") and not call.get("swap") and "later_idea" not in call, call
            assert [r for r in p.writes() if not r.url.endswith("/api/ops/create_node")] == []  # the Step only
            assert p.poll(lambda: len(steps_under(svc.store, first)) == len(before) + 1), steps_under(svc.store, first)
            added = [s for s in steps_under(svc.store, first) if s["title"] == STEP]
            assert len(added) == 1 and added[0]["reason"] == REASON and added[0]["source"] == "person", added
            assert added[0]["position"] in range(1, 9), added  # the square the server gave
            assert p.poll(lambda: goal_of_branch(p) != first)  # the review went on to the next branch
            assert step_field(p).input_value() == ""  # a fresh field for the next goal
            assert p.errors == []
        finally:
            p.close()


# ================================================================ must-allow beside it
@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_not_yet_known_adds_no_step_and_keep_and_next_go_on_with_no_write(browser, viewport):
    with service(clock=SUNDAY) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            to_first_branch(p)
            first = goal_of_branch(p)
            step_field(p).fill(STEP)  # typed but not confirmed: leaving by Keep sends nothing
            p.hit(p.page.locator(f'{BRANCH} button[data-action="keep"]'))
            assert p.poll(lambda: p.page.locator(f'{VIEW} [data-step="branch"][data-branch="{first}"]').count() == 0)
            assert p.writes() == [], p.writes()
            assert p.posts("create_node") == []
        finally:
            p.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_field_and_the_keys_are_at_least_44_px(browser, viewport):
    with service(clock=SUNDAY) as svc:
        p = Page(browser, svc.url, viewport)
        try:
            to_first_branch(p)
            targets = {
                "step field": step_field(p),
                "reason field": reason_field(p),
                "Add": add_key(p),
                "Keep": p.page.locator(f'{BRANCH} button[data-action="keep"]'),
                "Not yet known": not_yet_known(p),
                "Next": p.page.locator(f'{VIEW} button[data-action="next"]'),
            }
            small = {}
            for name, loc in targets.items():
                box = loc.bounding_box()
                fields = name in ("step field", "reason field")
                if box is None or box["height"] < 43.5 or (not fields and box["width"] < 43.5):
                    small[name] = box
            assert small == {}, small
        finally:
            p.close()
