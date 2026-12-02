# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Morning 1's Keep screen names the success each 3.2 answer belongs to. BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser` and skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_keep_per_success.py

The fault (rehearsal, 30 Nov, part 2a day 1): 3.2 is asked once for each success of 3.1 (area-per-success), and each 3.2 answer carries its 3.1 item. On `Keep these answers`
for morning 1 the 3.2 rows show the same question twice, with no word of which success each answer belongs to, and the value as the bare lower-case choice word
("habits and environment"). The person cannot tell which area goes with which success.

Criteria (derived):
    names the success   each 3.2 row (`[data-key="centre|3.2|<item>"]`) holds the words of the 3.1 answer of the same item, and not those of the other success
    display label       the choice shows with a capital first letter ("Habits and environment") and nowhere in lower case
    kept value          unchanged by the display: Keep sends no line for an untouched 3.2 row, and the centre Goal keeps `habits_and_environment` / `mind` against the
                        right `what` (the store's own mapping of the lower-case choice word)
    must-allow          one success: still one 3.2 row, named and labelled the same way (the count passes today, the naming does not); the 1.5 and 3.1 rows are drawn exactly as before (question, words, `through <AI>`)
The success's words are in the same page's data already: the part's drafts (`script.drafts`) hold the 3.1 answer of the same item, so a page-only fix is possible.
"""

import json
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
    pages,  # noqa: F401
    question_text,
    service,  # noqa: F401
)
from support_setup_drafts_and_tools import body  # noqa: E402
from support_setup_drafts_and_tools import save as raw_save  # noqa: E402

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

NOW_TUE = NOW_MON + timedelta(days=1)
PART = "morning-1"
SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]
RAN, COOK = "Ran my first half marathon", "Learned to cook for six"
ROW = '#keep [data-key="centre|{q}|{i}"]'


def morning_1(successes):
    """`build(path)`: first sitting kept, first day opened, then the AI's morning-1 drafts: 1.5, each success of 3.1 with its 3.2 area (`[(words, choice), ...]`)."""

    def build(path):
        s = Sitting(path)
        s.through("routine:new:4.1.1")
        raw_save(s.store, body("4.11", {"choice": "Go to my grid"}, item="1"), s.who)
        mod("ops.setup_write").open_session(s.store, {"session": "first-day"}, now=NOW_MON, **s.who.kw)
        saves = [body("1.5", "A morning that starts with the grid.")]
        saves += [body("3.1", words, item=str(n)) for n, (words, _) in enumerate(successes, 1)]
        saves += [body("3.1", that_is_all=True, item="end")]
        saves += [body("3.2", choice, item=str(n)) for n, (_, choice) in enumerate(successes, 1)]
        for payload in saves:
            raw_save(s.store, payload, s.who, now=NOW_TUE)
        return s.store, s

    return build


TWO = [(RAN, "habits and environment"), (COOK, "mind")]
ONE = [(RAN, "habits and environment")]


def open_keep(p):
    p.tap(p.page.get_by_role("button", name="Menu", exact=True))
    p.tap(p.page.locator("#main-menu").get_by_role("menuitem", name="Setup questions", exact=True))
    row = p.page.locator(f'[data-part="{PART}"]')
    p.expect(row).to_be_visible()
    p.tap(p.button("Do this now", row))
    p.expect(p.page.locator("#keep")).to_be_visible()
    p.expect(p.page.locator(ROW.format(q="1.5", i=0))).to_be_visible()


def row_text(p, q, i):
    loc = p.page.locator(ROW.format(q=q, i=i))
    p.expect(loc).to_have_count(1)
    return loc.inner_text()


# ================================================================ each 3.2 row names its success
@pytest.mark.parametrize("size", SIZES)
def test_each_3_2_row_names_its_own_success_and_not_the_other(service, pages, size):
    url, _, _ = service(morning_1(TWO), now=NOW_TUE)
    p = pages(url, size=size)
    open_keep(p)
    first, second = row_text(p, "3.2", 1), row_text(p, "3.2", 2)
    assert RAN in first and COOK not in first, first  # must-refuse: the other success's words
    assert COOK in second and RAN not in second, second
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_the_choice_shows_as_a_label_with_a_capital_and_never_in_lower_case(service, pages, size):
    url, _, _ = service(morning_1(TWO), now=NOW_TUE)
    p = pages(url, size=size)
    open_keep(p)
    first, second = row_text(p, "3.2", 1), row_text(p, "3.2", 2)
    assert "Habits and environment" in first and "habits and environment" not in first, first
    assert "Mind" in second and "mind" not in second, second
    clean(p)


def test_a_choice_with_brackets_and_one_with_an_article_take_a_capital_too(service, pages):
    url, _, _ = service(
        morning_1([(RAN, "luck (exposure and preparation)"), (COOK, "the goal's own craft")]), now=NOW_TUE
    )
    p = pages(url, size=PHONE)
    open_keep(p)
    first, second = row_text(p, "3.2", 1), row_text(p, "3.2", 2)
    assert "Luck (exposure and preparation)" in first and "luck (exposure" not in first, first
    assert "The goal's own craft" in second and "the goal's own craft" not in second, second
    clean(p)


# ================================================================ the kept value does not change
@pytest.mark.parametrize("size", SIZES)
def test_keep_leaves_the_kept_areas_in_their_lower_case_form_against_the_right_success(service, pages, size):
    url, store, _ = service(morning_1(TWO), now=NOW_TUE)
    p = pages(url, size=size)
    open_keep(p)
    p.tap(p.button(KEEP_BUTTON))
    p.expect(p.page.locator("#keep")).to_contain_text("Kept")
    sent = [w for w in p.writes("keep_session") if not w.get("dry_run")]
    assert [w["lines"] for w in sent] == [[]], sent  # nothing was edited, so the display label travels nowhere
    rows = store.query("MATCH (n) WHERE n.look_back_json IS NOT NULL RETURN n.look_back_json AS j")
    kept = json.loads(rows[0]["j"])["successes"]
    assert [(s["what"], s["area"]) for s in kept] == [(RAN, "habits_and_environment"), (COOK, "mind")], (
        kept
    )  # the area stays with its own success
    clean(p)


# ================================================================ must-allow
@pytest.mark.parametrize("size", SIZES)
def test_with_one_success_there_is_still_exactly_one_3_2_row(service, pages, size):
    url, _, _ = service(morning_1(ONE), now=NOW_TUE)
    p = pages(url, size=size)
    open_keep(p)
    assert p.page.locator('#keep [data-key*="|3.2|"]').count() == 1
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_with_one_success_the_one_3_2_row_names_it_and_shows_the_label(service, pages, size):
    url, _, _ = service(morning_1(ONE), now=NOW_TUE)
    p = pages(url, size=size)
    open_keep(p)
    text = row_text(p, "3.2", 1)
    assert RAN in text, text
    assert "Habits and environment" in text and "habits and environment" not in text, text
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_the_other_rows_are_drawn_as_before(service, pages, size):
    url, _, _ = service(morning_1(TWO), now=NOW_TUE)
    p = pages(url, size=size)
    open_keep(p)
    expected = {
        ("1.5", 0): "A morning that starts with the grid.",
        ("3.1", 1): RAN,
        ("3.1", 2): COOK,
    }
    for (q, i), words in expected.items():
        texts = p.page.locator(ROW.format(q=q, i=i)).locator("p").all_inner_texts()
        assert len(texts) == 3, (q, i, texts)
        assert texts[0] == question_text(url, PART, q), texts
        assert texts[1] == words, texts
        assert texts[2].startswith("through "), texts
    assert RAN not in row_text(p, "3.1", 2) and COOK not in row_text(
        p, "3.1", 1
    )  # a 3.1 row is not given the other success's name
    clean(p)
