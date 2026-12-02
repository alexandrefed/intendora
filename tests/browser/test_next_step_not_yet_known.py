# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""In the weekly review, a goal's `What is the next Step?` offers `Not yet known`, and choosing it opens the setup part `next-step-unclear` for that goal. BROWSER TEST MACHINE ONLY.
Written by the tester; the builder never edits tests/. Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_next_step_not_yet_known.py

The rule (setup-sessions-v2.json, part `next-step-unclear`: moment `on_trigger`, scope `live_goal`, "offered at: where the trigger happens: the weekly review's `What is the next Step?`, or the passed-date
question's `Change the plan`"; rule 3: "`Not yet known` is always an answer"). The server already opens the part for a goal (`open_session` with `{session, scope: <goal id>}`); the page never reaches it:
the review's branch step has `What is the next Step?` as a plain line, no field and no `Not yet known`.

DOM contract (derived: the script gives the place and the words, not the hooks; no new data attribute is demanded):
    Not yet known   in each branch step `[data-view="weekly-review"] [data-step="branch"]`, exactly one button named `Not yet known`, beside the line `What is the next Step?`
    choosing it     sends ONE `open_session` `{session: "next-step-unclear", scope: <that branch's goal id, the step's data-branch>}` and nothing else of the person's (no Step, no Quest, no set_live, no skip);
                    the part's first question (`5.7`, its text as the service serves it for that goal) is the one visible `[data-question]`
    must-allow      `Keep` and `Next` on the branch step open no part and send no write, as today; each branch's key opens the part for its own goal

Passed-date `Change the plan` (features/passed_date.js): it records `answer_date_question` and opens the goal's grid and the `block` part; that screen has no next-step field, so there is nothing to pin
there. If a next-step field is later added to it, `Not yet known` there needs its own test.

Not pinnable today: "typing a next Step works as today". The review's branch step has no field to type in and no operation writes a typed next Step, so there is no behaviour to keep; the must-allow
below pins the keys the step does have.
"""

import pytest
from support_setup_app import (
    BROWSER,
    NOW_MON,
    Sitting,
    clean,
    eventually,
    pages,  # noqa: F401
    question_text,
    service,  # noqa: F401
)
from support_setup_drafts_and_tools import body, set_setting  # noqa: E402
from support_setup_drafts_and_tools import save as raw_save  # noqa: E402
from test_review_opens_setup_part import (
    MORNINGS,
    REVIEW_DAY,
    SIZES,
    START,
    VIEW,
    header_setup,
    kept_ids,
    open_review,
)

from conftest import mod  # noqa: E402

pytestmark = [pytest.mark.browser, BROWSER]

PART = "next-step-unclear"
FIRST_QUESTION = "5.7"
BRANCH = f'{VIEW} [data-step="branch"]'


# ---------------------------------------------------------------- the store: the review day, every waiting part kept, so the review opens at its own steps
def review_day_store(path):
    """The first sitting kept through BOTH goals' routines (the hull and learning to sail), so the review has two live branches; mornings kept as in the entry test."""
    s = Sitting(path)
    s.through("routine:new:4.1.4")
    raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
    mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
    kept = s.store.query("MATCH (x:Settings {key:'settings'}) RETURN x.setup_kept AS k")[0]["k"]
    set_setting(s.store, "setup_kept", [*kept, *MORNINGS])
    return s.store, s


def kept_through(url, store):
    for _ in range(12):
        waiting = header_setup(url)["next_session"]
        if waiting is None:
            break
        set_setting(store, "setup_kept", sorted(kept_ids(store) | {waiting}))
    assert header_setup(url)["next_session"] is None, header_setup(url)


def to_first_branch(p):
    open_review(p)
    p.expect(p.page.locator(START)).to_be_visible()
    p.tap(p.page.locator(f'{VIEW} button[data-action="next"]'))
    p.expect(p.page.locator(BRANCH)).to_have_count(1)


def goal_of_branch(p):
    return p.page.locator(BRANCH).get_attribute("data-branch")


def not_yet_known(p):
    return p.page.locator(BRANCH).get_by_role("button", name="Not yet known", exact=True)


def count_of(store, label):
    return store.query(f"MATCH (n:{label}) RETURN count(n) AS n")[0]["n"]


# ================================================================ must-refuse first: `Not yet known` is an offer to open a part, not an answer that writes a Step
@pytest.mark.parametrize("size", SIZES)
def test_not_yet_known_opens_the_part_for_that_goal_and_writes_no_step(service, pages, size):
    url, store, _ = service(review_day_store, now=REVIEW_DAY)
    kept_through(url, store)
    steps_before, quests_before = count_of(store, "Step"), count_of(store, "Quest")
    p = pages(url, size=size)
    to_first_branch(p)
    goal = goal_of_branch(p)
    assert goal, "the branch step names its goal (data-branch)"
    p.expect(p.page.get_by_text("What is the next Step?", exact=True)).to_be_visible()
    p.expect(not_yet_known(p)).to_have_count(1)  # the offer is on the branch step
    assert p.writes("open_session") == [], "showing the key writes nothing"
    p.tap(not_yet_known(p))
    p.expect(p.page.locator(f'[data-question="{FIRST_QUESTION}"]:not([aria-busy="true"]):visible')).to_have_count(1)
    assert [(w["session"], str(w.get("scope"))) for w in p.writes("open_session")] == [(PART, goal)], p.writes(
        "open_session"
    )
    first = p.page.locator(f'[data-question="{FIRST_QUESTION}"]:not([aria-busy="true"]):visible')
    p.expect(first).to_contain_text(question_text(url, PART, FIRST_QUESTION, goal)[:40])
    others = [op for op, _body, _h in p.write_requests() if op != "/api/ops/open_session"]
    assert others == [], others  # no Step, no Quest, no set_live, no skip: only the part's opening
    assert (count_of(store, "Step"), count_of(store, "Quest")) == (steps_before, quests_before)
    assert PART not in kept_ids(store)
    clean(p)


# ================================================================ must-allow beside it: the step's own keys open nothing, and each branch asks for its own goal
@pytest.mark.parametrize("size", SIZES)
def test_keep_and_next_on_the_branch_open_no_part_and_write_nothing(service, pages, size):
    url, store, _ = service(review_day_store, now=REVIEW_DAY)
    kept_through(url, store)
    p = pages(url, size=size)
    to_first_branch(p)
    first = goal_of_branch(p)
    p.tap(p.page.locator(f'{BRANCH} button[data-action="keep"]'))
    p.expect(p.page.locator(f'{VIEW} [data-step="branch"][data-branch="{first}"]')).to_have_count(0)  # Keep went on
    assert p.write_requests() == [], p.write_requests()
    assert p.writes("open_session") == []
    p.expect(p.page.locator(f'[data-question="{FIRST_QUESTION}"]:visible')).to_have_count(0)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_each_branch_opens_the_part_for_its_own_goal(service, pages, size):
    url, store, _ = service(review_day_store, now=REVIEW_DAY)
    kept_through(url, store)
    p = pages(url, size=size)
    to_first_branch(p)
    first = goal_of_branch(p)
    p.expect(not_yet_known(p)).to_have_count(1)
    p.tap(p.page.locator(f'{BRANCH} button[data-action="keep"]'))  # on to the next branch, nothing written
    p.expect(p.page.locator(f'{VIEW} [data-step="branch"]:not([data-branch="{first}"])')).to_have_count(1)
    second = goal_of_branch(p)
    assert second and second != first
    p.expect(not_yet_known(p)).to_have_count(1)
    p.tap(not_yet_known(p))
    assert eventually(lambda: len(p.writes("open_session")) == 1), p.writes("open_session")
    assert [(w["session"], str(w.get("scope"))) for w in p.writes("open_session")] == [(PART, second)], p.writes(
        "open_session"
    )
    clean(p)
