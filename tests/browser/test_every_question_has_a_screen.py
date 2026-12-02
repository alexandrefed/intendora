# ruff: noqa: F811  (the fixtures `service` and `pages` come from support_setup_app and are used by name)
"""Guard: every question of the served setup script has a screen that can answer it. BROWSER TEST MACHINE ONLY (INTENDORA_BROWSER=1).

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q -rA tests/browser/test_every_question_has_a_screen.py
Strict:  INTENDORA_GUARDS_STRICT=1 turns `NO CONTROL` into a failure. Unset (report-only) it is an expected failure that lists the question.

For each question of `walk(approved_v2())` (the captures, which belong to no part, are left out) the test builds a store in which the part is offered and every question
before this one is answered, opens `/app`, then `Menu` > `Setup questions` > `Do this now` on the part, and reads the screen it lands on. One line per question is printed:

    SHOWN        exactly one visible `[data-question=<id>]` with an answer control that matches the served kind
    NO CONTROL   the question is on screen with no control for its kind, or the screen says `This question is not answered on this screen yet.`
    NOT REACHED  the helpers could not put the page at this question, with the reason (the part is not offered in this store, or the screen opened on another question).
                 Never skipped silently: it is reported as an expected failure, and in strict mode too (a question nobody can reach is a question nobody can answer).

The control by kind: `text`, `sentence_with_blanks` a textbox; `date` a date field or a textbox; `choice`, `pick_from_list`, `rank_list`, `tick_list`, `pick_and_swap` at least one tile (a button
with aria-pressed), and for a question that is served with choices at least as many tiles as choices; `place_on_block` a block of placeable cells.

Must-refuse beside must-allow: `classify` is tested first on invented screens (a textbox for a `text`, none for another; the "not answered on this screen yet" line; tiles for a `choice`).
"""

import os
import re

import pytest
from support_grid_pages import FIRST_LOAD_MS
from support_keepv2 import block_items, subst
from support_setup_app import (
    BROWSER,
    Sitting,
    body,
    entries,
    eventually,
    get_json,
    pages,  # noqa: F401
    save,
    save_entries,
    service,  # noqa: F401
)

from script_v2_walk import approved_v2, walk

pytestmark = [pytest.mark.browser, BROWSER]
STRICT = os.environ.get("INTENDORA_GUARDS_STRICT") == "1"
ELSEWHERE = "This question is not answered on this screen yet."
TILE = "button[aria-pressed]"
TEXTUAL = {"text", "sentence_with_blanks"}
TILED = {"choice", "pick_from_list", "rank_list", "tick_list", "pick_and_swap"}

# What must be kept before a part is offered, as `Sitting.through` names it, then the parts kept after it (each saved and kept in turn). Read from each part's `needs` in the script.
HULL = "new:4.1.1"
AFTER = {
    "centre": ([], None),
    "ring": ([], "centre"),
    "start": ([], "ring"),
    "block": ([], "start"),
    "routine": ([], f"block:{HULL}"),
    "another-goal": ([], f"routine:{HULL}"),
    "first-day": ([], f"routine:{HULL}"),
    "routine-after-a-week": ([], f"routine:{HULL}"),
    "quiet-day": ([], f"routine:{HULL}"),
    "morning-1": ([], "centre"),
    "morning-2": ([], "centre"),
    "morning-3": ([], "centre"),
    "cost-and-obstacles": ([], "centre"),
    "how-possible": (["cost-and-obstacles"], "centre"),
    "two-weeks-in": ([], "centre"),
    "help": ([], "centre"),
    "ring-check": ([], "ring"),
    "next-goals": ([], "ring"),
    "what-waits": ([], "ring"),
    "month-choice": ([], "ring"),
    "after-this-goal": ([], "start"),
    "ongoing-target": ([], "start"),
    "next-step-unclear": ([], "start"),
}
SCOPED = {
    "block": HULL,
    "routine": HULL,
}  # the parts that are asked once per goal: the goal the fixture's answers are about

SCRIPT = approved_v2()
CASES = [(part, q) for part, q in walk(SCRIPT) if part is not None]
BRANCHED = {q["id"] for part in SCRIPT["sessions"] for b in part.get("branches", []) for q in b.get("questions", [])}
ORDER = {part: [q["id"] for p, q in CASES if p == part] for part in {p for p, _ in CASES}}


def classify(kind, *, boxes, textboxes, dates, tiles, place_cells, elsewhere, fields=0, served_choices=0, shown=1):
    """`(verdict, why)` for one question on screen, from counts read off the page. Pure, so it can be tested without a browser."""
    if shown != 1:
        return "NOT REACHED", f"{shown} questions visible, one expected"
    if elsewhere:
        return "NO CONTROL", f"the screen says {ELSEWHERE!r}"
    if kind in TEXTUAL:
        ok = (
            textboxes >= 1 or fields >= 1 or tiles >= 1
        )  # some `text` questions have their own screen (tiles for the slots, a number field)
    elif kind == "date":
        ok = dates >= 1 or textboxes >= 1
    elif kind in TILED:
        ok = tiles >= max(1, served_choices)
    elif kind == "place_on_block":
        ok = place_cells >= 1
    else:
        return "NO CONTROL", f"the guard does not know the kind {kind!r}"
    if ok:
        return "SHOWN", ""
    return (
        "NO CONTROL",
        f"kind {kind}: {textboxes} textbox(es), {dates} date field(s), {tiles} tile(s), {place_cells} placeable cell(s)",
    )


# ---- the classifier: must-refuse beside must-allow
EMPTY = {"boxes": 0, "textboxes": 0, "dates": 0, "tiles": 0, "place_cells": 0, "elsewhere": False, "fields": 0}


def test_a_text_question_with_a_textbox_is_shown_and_without_one_has_no_control():
    assert classify("text", **{**EMPTY, "textboxes": 1})[0] == "SHOWN"
    assert classify("text", **EMPTY)[0] == "NO CONTROL"


def test_the_not_answered_on_this_screen_line_is_no_control_whatever_else_is_there():
    assert classify("text", **{**EMPTY, "textboxes": 1, "elsewhere": True})[0] == "NO CONTROL"


def test_a_choice_needs_tiles_and_as_many_as_the_served_choices():
    assert classify("choice", **{**EMPTY, "tiles": 2}, served_choices=2)[0] == "SHOWN"
    assert classify("choice", **{**EMPTY, "tiles": 1}, served_choices=2)[0] == "NO CONTROL"
    assert classify("pick_and_swap", **EMPTY)[0] == "NO CONTROL"
    assert classify("pick_and_swap", **{**EMPTY, "tiles": 3})[0] == "SHOWN"


def test_a_date_takes_a_date_field_or_a_textbox_but_a_tile_is_not_a_date():
    assert classify("date", **{**EMPTY, "dates": 1})[0] == "SHOWN"
    assert classify("date", **{**EMPTY, "textboxes": 1})[0] == "SHOWN"
    assert classify("date", **{**EMPTY, "tiles": 4})[0] == "NO CONTROL"


def test_place_on_block_needs_placeable_cells():
    assert classify("place_on_block", **{**EMPTY, "place_cells": 8})[0] == "SHOWN"
    assert classify("place_on_block", **{**EMPTY, "textboxes": 1})[0] == "NO CONTROL"


def test_two_questions_on_screen_is_not_reached_rather_than_shown():
    assert classify("text", **{**EMPTY, "textboxes": 1}, shown=2)[0] == "NOT REACHED"
    assert classify("text", **{**EMPTY, "textboxes": 1}, shown=0)[0] == "NOT REACHED"


def test_the_served_script_has_questions_to_walk():
    assert len(CASES) >= 80, f"only {len(CASES)} questions: the walk is not reading the script"
    assert {q["kind"] for _, q in CASES} >= {"text", "choice", "pick_and_swap", "place_on_block", "rank_list"}


# ---- the screens
# Answers the fixture does not hold for a question, because in the real run another goal is live by then or the page saves them itself (`saved_by`): what the
# guard adds in front of the question named, as `(question, item or None for the main item, value)`; an item that is a handle is turned into the goal's id.
STANDS_IN = {
    "4.8b": [
        ("4.8", "new:4.1.1", "Waits for the weather."),
        ("4.8", "new:4.1.4", "Waits for the club to start."),
        ("4.8", "new:4.2.1", "Waits for the spring."),
    ],
    "6.7c": [("6.7b", None, "Keep all of these")],
}


def buildable(store, ents, ids):
    """The answers this store can take today. Script 2.0.6 made 6.2 a question about each Habit (its kept id, not the parked draft it was made from), so a 6.2
    answer is re-addressed to the Habit that holds the same title and dropped when that Habit is not made yet; an answer about a goal the store does not hold
    (`<id:new:4.10.1>` before the ring check is kept) is dropped too. A question left without its answer then opens first on the screen, and says so."""
    out = []
    for e in ents:
        if e["id"] == "6.2":
            scope, _, number = e["draft_item"].removeprefix("draft:").partition("|5.1|")
            title = block_items(scope).get(number) if number else None
            rows = store.query(
                "MATCH (h:Habit {title: $t}) WHERE h.archived_at IS NULL RETURN h.id AS id", {"t": title}
            )
            if len(rows) != 1:
                continue
            e = {**e, "draft_item": rows[0]["id"]}
        try:
            subst(e, ids)
        except KeyError:
            continue
        out.append(e)
    return out


def build_store(part, qid):
    prior, last = AFTER[part]
    scope = SCOPED.get(part)

    def build(path):
        sitting = Sitting(path)
        if last is not None:
            sitting.through(last)
        for earlier in prior:
            sitting.save(earlier)
            sitting.keep(earlier)
        ents = entries(part, scope=scope)
        cut = next((i for i, e in enumerate(ents) if e["id"] == qid), len(ents))
        save_entries(sitting.store, buildable(sitting.store, ents[:cut], sitting.ids), sitting.ids, sitting.who)
        for question, item, value in STANDS_IN.get(qid, []):
            save(sitting.store, body(question, value, item=sitting.ids[item] if item else "0"))
        if (
            part in SCOPED and last is not None
        ):  # the goal's test of done (4.4) was asked at `start`; the page asks it first at the block when it is missing
            sitting.store.query(
                "MATCH (n:Node {id: $id}) SET n.test_of_done = $t, n.unfinished = false, n.live = true RETURN n.id AS id",
                {
                    "id": sitting.ids[HULL],
                    "t": "Done when the club's surveyor has looked her over and signed my sheet saying she's sound.",
                },
            )
        if part == "centre" and qid not in BRANCHED and ORDER["centre"].index(qid) > ORDER["centre"].index("1.4b"):
            save(
                sitting.store, body("1.4b", "Yes")
            )  # the check of 1.4a is answered by the page itself, so a part that goes past it needs its `Yes`
        return sitting.store, sitting

    return build


def open_question(p, part, scope=None):
    """`Menu` > `Setup questions` > `Do this now` on the part. Returns None when it worked, else why it did not."""
    menu = p.page.get_by_role("button", name=re.compile(r"^Menu\b"))
    if menu.count() == 0:
        return "no Menu key on the page"
    p.tap(menu.first)
    item = p.page.get_by_role("menuitem", name="Setup questions")
    if item.count() == 0:
        return "no `Setup questions` item in the menu"
    p.tap(item.first)
    row = p.page.locator(f'[data-part="{part}"]' + (f'[data-scope="{scope}"]' if scope else ""))
    eventually(
        lambda: p.page.locator("[data-part]").count() > 0, 4.0
    )  # the list is read from the service when it opens
    if row.count() == 0:
        return "the part is not offered in this store (no row in `Setup questions`)"
    if row.first.locator("button", has_text="Do this now").count() == 0:
        return "the part is in the list but not open to do (kept already)"
    p.tap(row.first.get_by_role("button", name="Do this now", exact=True))
    p.page.locator("[data-question]:not([aria-busy='true']):visible, #keep:visible, #first-day:visible").first.wait_for(
        timeout=FIRST_LOAD_MS  # a condition wait: a loaded box needs more than 6 s to paint the part, a quiet one is not slowed
    )
    return None


def read_screen(p, qid):
    page = p.page
    shown = page.locator("[data-question]:not([aria-busy='true']):visible")
    names = page.eval_on_selector_all(
        "[data-question]:not([aria-busy='true'])",
        "els => els.filter(e => e.checkVisibility()).map(e => e.dataset.question)",
    )
    box = page.locator(f'[data-question="{qid}"]:not([aria-busy="true"]):visible')
    return {
        "shown": shown.count(),
        "names": names,
        "boxes": box.count(),
        "textboxes": box.get_by_role("textbox").count() if box.count() else 0,
        "dates": box.locator("input[type=date]:visible").count() if box.count() else 0,
        "tiles": box.locator(TILE).count() if box.count() else 0,
        "fields": box.locator("input:not([type=hidden]):visible, textarea:visible, select:visible").count()
        if box.count()
        else 0,
        "place_cells": page.locator("#draft-block [data-place]:visible, [data-question] [data-place]:visible").count(),
        "elsewhere": ELSEWHERE in page.locator("#setup, body").first.inner_text(),
    }


@pytest.mark.parametrize(("part", "question"), [pytest.param(p, q, id=f"{p}-{q['id']}") for p, q in CASES])
def test_the_question_has_a_screen(service, pages, part, question):
    qid, kind = question["id"], question["kind"]
    line = None
    try:
        url, _store, built = service(build_store(part, qid))
    except Exception as err:  # the store could not be made: say so, never skip
        line = f"NOT REACHED: {part} {qid} the store could not be built ({type(err).__name__}: {str(err)[:120]})"
    if line is None:
        p = pages(url)
        why = open_question(p, part, built[1].ids.get(SCOPED[part]) if part in SCOPED else None)
        if why:
            line = f"NOT REACHED: {part} {qid} {why}"
        else:
            seen = read_screen(p, qid)
            served = get_json(
                url,
                f"/api/setup/script?session={part}"
                + (f"&scope={built[1].ids[SCOPED[part]]}" if part in SCOPED else ""),
            )
            choices = next((q.get("choices") or [] for q in served.get("questions", []) if q["id"] == qid), [])
            if seen["boxes"] == 0:
                line = f"NOT REACHED: {part} {qid} the screen opened on {seen['names'] or 'no question'} instead"
                missing = [
                    x
                    for x in ORDER[part][: ORDER[part].index(qid)]
                    if x not in BRANCHED and x not in {e["id"] for e in entries(part, scope=SCOPED.get(part))}
                ]
                if missing and seen["names"] and seen["names"][0] in missing:
                    line += (
                        f" (the invented person's answers have none for {seen['names'][0]}, so it stays open in front)"
                    )
                if qid in BRANCHED:
                    line += " (a detour question: shown only on the way round, and the helpers do not take that path)"
                opened = seen["names"][0] if len(seen["names"]) == 1 else None
                if opened in ORDER[part] and ORDER[part].index(opened) > ORDER[part].index(qid):
                    # the screen went past it: the earlier answers were all there, so this question was passed over, which is a question with no screen
                    line = f"NO CONTROL: {part} {qid} ({kind}) the screen skipped it and opened on {opened}"
            else:
                verdict, why = classify(
                    kind, served_choices=len(choices), shown=seen["shown"], **{k: seen[k] for k in EMPTY}
                )
                line = f"{verdict}: {part} {qid} ({kind})" + (f" {why}" if why else "")
    print(line)  # noqa: T201
    if line.startswith("SHOWN"):
        return
    if line.startswith("NO CONTROL") and STRICT:
        pytest.fail(line, pytrace=False)
    if line.startswith("NOT REACHED") and STRICT:
        pytest.fail(line, pytrace=False)
    pytest.xfail(line)
