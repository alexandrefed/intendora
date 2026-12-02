# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""In the weekly review, a goal's `What is the next Step?` takes a typed Step: type it, confirm, and it is added under that goal; the review goes on. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_review_types_next_step.py

What exists (derived): the app adds a Step under a goal with ONE write, `create_node` (`ops/nodes.py`), exactly as `Add here` does (`features/place_10b2.js`): `{type: "Step", title, parent_id, reason, position}`.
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
from support_setup_app import BROWSER, clean, eventually, pages, service  # noqa: F401
from test_next_step_not_yet_known import (
    BRANCH,
    FIRST_QUESTION,
    PART,
    count_of,
    goal_of_branch,
    kept_through,
    not_yet_known,
    review_day_store,
    to_first_branch,
)
from test_review_opens_setup_part import REVIEW_DAY, SIZES, VIEW

pytestmark = [pytest.mark.browser, BROWSER]

STEP = "Buy the first can of antifouling paint"
REASON = "It is the first thing the hull needs."


def step_field(p):
    return p.page.locator(BRANCH).get_by_label("What is the next Step?", exact=True)


def reason_field(p):
    title = p.page.locator(f"{BRANCH} h3").inner_text()
    return p.page.locator(BRANCH).get_by_label(f"How does this help {title}?", exact=True)


def add_key(p):
    return p.page.locator(BRANCH).get_by_role("button", name="Add", exact=True)


def steps_under(store, goal):
    return store.query(
        f"MATCH (s:Step)-[l:SUPPORTS]->(g {{id: '{goal}'}}) WHERE l.ended_at IS NULL "
        "RETURN s.title AS title, l.reason AS reason, l.reason_source AS source, l.position AS position"
    )


def persons_writes(p):
    return [(op, b) for op, b, _h in p.write_requests()]


# ================================================================ must-refuse first
@pytest.mark.parametrize("size", SIZES)
def test_an_empty_field_writes_nothing(service, pages, size):
    url, store, _ = service(review_day_store, now=REVIEW_DAY)
    kept_through(url, store)
    steps_before = count_of(store, "Step")
    p = pages(url, size=size)
    to_first_branch(p)
    goal = goal_of_branch(p)
    p.expect(step_field(p)).to_have_count(1)  # the field is there
    p.tap(add_key(p))
    assert persons_writes(p) == [], persons_writes(p)
    p.expect(p.page.locator(f'{BRANCH}[data-branch="{goal}"]')).to_have_count(1)  # still on this branch
    # blanks are empty too
    step_field(p).fill("   ")
    reason_field(p).fill(REASON)
    p.tap(add_key(p))
    assert persons_writes(p) == [], persons_writes(p)
    assert count_of(store, "Step") == steps_before
    p.expect(p.page.locator(f'{BRANCH}[data-branch="{goal}"]')).to_have_count(1)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_a_step_without_its_reason_writes_nothing_and_the_words_stay(service, pages, size):
    url, store, _ = service(review_day_store, now=REVIEW_DAY)
    kept_through(url, store)
    steps_before = count_of(store, "Step")
    p = pages(url, size=size)
    to_first_branch(p)
    goal = goal_of_branch(p)
    step_field(p).fill(STEP)
    p.tap(add_key(p))
    assert persons_writes(p) == [], persons_writes(p)
    assert count_of(store, "Step") == steps_before
    p.expect(step_field(p)).to_have_value(STEP)
    p.expect(p.page.locator(f'{BRANCH}[data-branch="{goal}"]')).to_have_count(1)
    clean(p)


# ================================================================ the feature
@pytest.mark.parametrize("size", SIZES)
def test_typing_a_step_and_confirming_adds_it_under_that_goal_and_goes_on(service, pages, size):
    url, store, _ = service(review_day_store, now=REVIEW_DAY)
    kept_through(url, store)
    p = pages(url, size=size)
    to_first_branch(p)
    first = goal_of_branch(p)
    before = steps_under(store, first)
    step_field(p).fill(f"  {STEP}  ")
    reason_field(p).fill(REASON)
    p.tap(add_key(p))
    assert eventually(lambda: len(p.writes("create_node")) == 1), p.writes("create_node")
    sent = p.writes("create_node")
    assert len(sent) == 1, sent
    call = sent[0]
    assert (
        call["type"] == "Step" and call["title"] == STEP and call["parent_id"] == first and call["reason"] == REASON
    ), call
    assert call.get("position") in range(1, 9), (
        call
    )  # as `Add here` sends one: the first free position of the goal's block
    assert not call.get("waiting") and not call.get("swap") and "later_idea" not in call, call
    others = [op for op, _b in persons_writes(p) if op != "/api/ops/create_node"]
    assert others == [], others  # no set_live, no open_session, no skip: the Step only
    # read it back from the store: one new Step under that goal, with the person's reason
    assert eventually(lambda: len(steps_under(store, first)) == len(before) + 1), steps_under(store, first)
    added = [s for s in steps_under(store, first) if s["title"] == STEP]
    assert len(added) == 1 and added[0]["reason"] == REASON and added[0]["source"] == "person", added
    assert added[0]["position"] == call["position"], added
    # the review went on to the next branch
    p.expect(p.page.locator(f'{VIEW} [data-step="branch"]:not([data-branch="{first}"])')).to_have_count(1)
    second = goal_of_branch(p)
    assert second and second != first
    p.expect(step_field(p)).to_have_value("")  # a fresh field for the next goal
    assert [s for s in steps_under(store, second) if s["title"] == STEP] == []
    clean(p)


# ================================================================ must-allow beside it
@pytest.mark.parametrize("size", SIZES)
def test_not_yet_known_still_opens_the_part_and_adds_no_step(service, pages, size):
    url, store, _ = service(review_day_store, now=REVIEW_DAY)
    kept_through(url, store)
    steps_before = count_of(store, "Step")
    p = pages(url, size=size)
    to_first_branch(p)
    goal = goal_of_branch(p)
    p.expect(not_yet_known(p)).to_have_count(1)
    p.tap(not_yet_known(p))
    p.expect(p.page.locator(f'[data-question="{FIRST_QUESTION}"]:not([aria-busy="true"]):visible')).to_have_count(1)
    assert [(w["session"], str(w.get("scope"))) for w in p.writes("open_session")] == [(PART, goal)], p.writes(
        "open_session"
    )
    assert p.writes("create_node") == []
    assert count_of(store, "Step") == steps_before
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_keep_and_next_still_go_on_with_no_write(service, pages, size):
    url, store, _ = service(review_day_store, now=REVIEW_DAY)
    kept_through(url, store)
    p = pages(url, size=size)
    to_first_branch(p)
    first = goal_of_branch(p)
    step_field(p).fill(STEP)  # typed but not confirmed: leaving by Keep sends nothing
    p.tap(p.page.locator(f'{BRANCH} button[data-action="keep"]'))
    p.expect(p.page.locator(f'{VIEW} [data-step="branch"][data-branch="{first}"]')).to_have_count(0)
    assert persons_writes(p) == [], persons_writes(p)
    p.expect(step_field(p)).to_have_value("")
    p.tap(p.page.locator(f'{VIEW} button[data-action="next"]'))  # the last branch's Next goes to the end
    p.expect(p.page.locator(f'{VIEW} [data-step="end"]')).to_have_count(1)
    assert persons_writes(p) == [], persons_writes(p)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_the_field_and_the_keys_are_at_least_44_px(service, pages, size):
    url, store, _ = service(review_day_store, now=REVIEW_DAY)
    kept_through(url, store)
    p = pages(url, size=size)
    to_first_branch(p)
    p.expect(step_field(p)).to_have_count(1)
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
        if (
            box is None
            or box["height"] < 43.5
            or (name != "step field" and name != "reason field" and box["width"] < 43.5)
        ):
            small[name] = box
    assert small == {}, small
    clean(p)
