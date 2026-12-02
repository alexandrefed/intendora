"""Slice fix-rehearsal-3, server side. Written by the tester; the builder never edits tests/.

What the rehearsal in the owner's ChatGPT showed (the Keep screen half is in tests/browser/test_keep_screen_fixreh3.py):

  A. The save of 6.1 was flagged as `Suspicious content: opaque or repackaged payload`: 6.1's value named the repeated items by draft references
     (`draft:<goal>|5.1|<n>`). Contract (derived from the brief):
       * `save_draft` for 6.1 accepts each item named by its 5.1 number (`3`, `"3"`) or by its exact 5.1 title, and stores exactly what a `draft:` reference stores today;
         a `draft:` reference still works (the must-allow twin); a number or title that is not one of the repeated 5.1 items is refused (derived: a number
         that names nothing must not be stored as if it did); a `{title}` entry (a Habit named here for the first time) is still a new Habit;
       * what `read_session_script` returns about 6.1 (the question, its drafts, the position) names those items by number and title and never by `draft:` keys.
         The shape is the builder's choice: the checks read every string of the question, whatever field holds it.
     NOT pinned (said in the report): the item of the later questions 6.3 to 6.5b is still a `draft:` key.
  B. A Step picked at 5.9 is never asked its 5.r reason, yet it kept with the reason `Not yet known`, which the grid shows. After the build it has no reason line;
     a reason answered `Not yet known` still shows `Not yet known`, and a written reason still shows.
  C. (server half) The words the Keep screen fills a question's placeholders with come from `placeholders`: `[related goal]` (5.1, 5.r) has no entry in a goal's block today, and
     5.3's `[test of done]` is the centre's test (1.4a) where the goal's own (4.4) is meant.

Every refusal has its must-allow twin beside it.
"""

import json
import re

import pytest
from support_keepv2 import (
    HULL,
    HULL_TEST,
    MARK,
    SEED_IDS,
    TITLES,
    Sitting,
    block_items,
    entries,
    goal_by,
    save,
    save_entries,
    seeded,
)
from support_setup_drafts_and_tools import all_drafts, body, read
from support_setup_drafts_and_tools import save as raw_save

from intendora.ops import OpError

HULL_TITLE = TITLES["new:4.1.1"]
CENTRE_TEST = "She is on Cawsand beach and I sailed her there alone."  # the seeded centre's own test of done (1.4a)
REF = f"draft:{HULL}|5.1|"  # what 6.1's value holds today for item n: REF + n
ITEMS = block_items()  # {"1": "Strip the old varnish off the hull", ...}
THREE, FOUR = ITEMS["3"], ITEMS["4"]  # the two items 5.2 typed `repeated`
SAVED_TODAY = [{"item": REF + "3"}, {"item": REF + "4"}]


# ---------------------------------------------------------------- stores
@pytest.fixture
def routine_start(tmp_path):
    """The hull's block is kept and its repeated items wait as the routine's: nothing of the routine is saved yet, so the position is 6.1."""
    store, who = seeded(tmp_path / "s", "block")
    yield store, who
    store.close()


def six_one(store):
    return all_drafts(store).get(f"{HULL}|6.1|0")


def save_61(store, who, value):
    return raw_save(store, body("6.1", value, scope=HULL), who)


def strings(value):
    """Every string inside any JSON-like value, keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def names_by_number_and_title(blob, number, title):
    """True when, somewhere in `blob`, the item is named with its number and its exact title together: in one string, or in one object's fields."""
    token = re.compile(rf"(?<![0-9]){number}(?![0-9])")

    def walk(v):
        if isinstance(v, str):
            return title in v and bool(token.search(v))
        if isinstance(v, dict):
            scalars = [str(x) for x in v.values() if isinstance(x, (str, int)) and not isinstance(x, bool)]
            if any(s == title for s in scalars) and any(token.fullmatch(s) for s in scalars):
                return True
            return any(walk(x) for x in v.values())
        if isinstance(v, list):
            return any(walk(x) for x in v)
        return False

    return walk(blob)


def no_draft_key(blob):
    text = json.dumps(blob, ensure_ascii=False)
    assert "draft:" not in text and "|5.1|" not in text, text


# ================================================================ A. 6.1 by number or by title
@pytest.mark.parametrize(
    "value",
    [
        [{"item": 3}, {"item": 4}],
        [{"item": "3"}, {"item": "4"}],
        [{"item": THREE}, {"item": FOUR}],
        [{"item": 3}, {"item": FOUR}],
    ],
    ids=["by-number", "by-number-as-text", "by-title", "mixed"],
)
def test_6_1_names_the_items_by_number_or_title_and_stores_what_a_draft_reference_stores(routine_start, value):
    store, who = routine_start
    save_61(store, who, value)
    assert six_one(store)["value"] == SAVED_TODAY


def test_6_1_by_draft_reference_still_works_and_is_stored_as_it_was(routine_start):
    """Twin of the ones above."""
    store, who = routine_start
    save_61(store, who, SAVED_TODAY)
    assert six_one(store)["value"] == SAVED_TODAY


def test_6_1_keeps_the_places_in_the_list_when_the_items_are_named_by_number(routine_start):
    """Most important first: the order the person gave is the order stored (it becomes each link's rank)."""
    store, who = routine_start
    save_61(store, who, [{"item": 4}, {"item": 3}])
    assert six_one(store)["value"] == [{"item": REF + "4"}, {"item": REF + "3"}]


@pytest.mark.parametrize("first", [{"item": REF + "3"}, {"item": 3}], ids=["draft-reference", "number"])
def test_6_1_a_title_entry_is_still_a_habit_named_here_for_the_first_time(routine_start, first):
    """Twin: only `item` names a 5.1 line; `title` is a new Habit and is stored as given, beside one named by reference or by number."""
    store, who = routine_start
    save_61(store, who, [first, {"title": "Stretch every morning"}])
    assert six_one(store)["value"] == [{"item": REF + "3"}, {"title": "Stretch every morning"}]


@pytest.mark.parametrize(
    "named",
    [
        1,
        "1",
        9,
        "Strip the old varnish off the hull",
        "Not a line of the list at all",
    ],
    ids=[
        "a-once-item-by-number",
        "a-once-item-by-text-number",
        "a-number-of-no-item",
        "a-once-item-by-title",
        "a-title-of-no-item",
    ],
)
def test_6_1_refuses_a_number_or_title_that_is_not_a_repeated_5_1_item_and_stores_nothing(routine_start, named):
    """Derived: items 1 and 5.. of the fixture's list were typed `once` (or are no item), so they cannot be a routine's Habit. The valid pair beside it is the twin."""
    store, who = routine_start
    before = all_drafts(store)
    with pytest.raises(OpError):
        save_61(store, who, [{"item": REF + "3"}, {"item": named}])
    assert all_drafts(store) == before
    save_61(store, who, SAVED_TODAY)  # the twin: the same call with items that are offered
    assert six_one(store)["value"] == SAVED_TODAY


# ---------------------------------------------------------------- what the AI reads
def test_the_position_for_6_1_has_no_draft_key(routine_start):
    store, who = routine_start
    got = read(store, session="routine", scope=HULL, who=who)
    assert got["position"]["question_id"] == "6.1"  # guard: the check below looks at the right place
    no_draft_key(got["position"])


def test_the_question_6_1_names_each_repeated_item_by_its_number_and_its_title_and_never_by_a_draft_key(routine_start):
    store, who = routine_start
    got = read(store, session="routine", scope=HULL, who=who)
    (q,) = [q for q in got["questions"] if q["id"] == "6.1"]
    no_draft_key(q)
    assert names_by_number_and_title(q, 3, THREE), json.dumps(q, ensure_ascii=False)
    assert names_by_number_and_title(q, 4, FOUR), json.dumps(q, ensure_ascii=False)
    # the twin: the items typed `once` are not offered as Habits
    assert not any(ITEMS["2"] in s for s in strings(q))


@pytest.mark.parametrize("value", [SAVED_TODAY, [{"item": 3}, {"item": 4}]], ids=["draft-reference", "number"])
def test_after_the_save_the_drafts_and_the_reminder_name_the_items_by_their_words(routine_start, value):
    """However 6.1 was saved, what is read back names the items by title, never by a `draft:` key."""
    store, who = routine_start
    save_61(store, who, value)
    got = read(store, session="routine", scope=HULL, who=who)
    (draft,) = [d for d in got["drafts"] if d["question"] == "6.1"]
    no_draft_key(draft)
    assert THREE in json.dumps(draft, ensure_ascii=False) and FOUR in json.dumps(draft, ensure_ascii=False)
    no_draft_key(got["position"].get("reminder"))
    assert THREE in json.dumps(got["position"].get("reminder"), ensure_ascii=False)


# ================================================================ B. a Step nobody was asked about shows no reason
def block_kept(path, extra=()):
    """The first sitting up to the hull's block, kept for real; `extra` are `save` bodies added before the Keep (the answers the fixture has no entry for)."""
    sitting = Sitting(path)
    sitting.through("start")
    sitting.save("block", scope="new:4.1.1")
    hull = sitting.ids["new:4.1.1"]
    for payload in extra:
        save(sitting.store, {"session": "block", "scope": hull, **payload}, sitting.who)
    assert sitting.keep("block", scope=hull)["kept"] is True
    sitting._through.add("block:new:4.1.1")  # noqa: SLF001 (the helper's own memory of what is kept)
    return sitting, hull


def step_link(store, title):
    rows = store.query(
        "MATCH (n:Step {title: $t})-[l:SUPPORTS]->(:Node) WHERE l.ended_at IS NULL RETURN properties(l) AS l, n.id AS id",
        {"t": title},
    )
    assert len(rows) == 1, (title, len(rows))
    return rows[0]["l"], rows[0]["id"]


def shown_reason(store, hull, title):
    """The reason the page's grid shows in the square of `title`, from the same read the page makes."""
    from intendora.ops.page_grid import page_grid

    cells = [c for block in page_grid(store, hull)["blocks"] for c in block["cells"] if c and c.get("title") == title]
    assert len(cells) == 1, (title, cells)
    return cells[0]["reason"]


PICKED_AT_5_9 = ["Strip the old varnish off the hull", "Ask Tom from the club to look at the transom"]


@pytest.mark.parametrize("title", PICKED_AT_5_9)
def test_a_step_picked_at_5_9_and_never_asked_its_reason_shows_no_reason_line(tmp_path, title):
    sitting, hull = block_kept(tmp_path / "s")
    try:
        link, node_id = step_link(sitting.store, title)
        assert link.get("reason") in (None, ""), link
        assert link.get("reason_source") != "not_yet_known", link
        assert shown_reason(sitting.store, hull, title) in (None, "")
        from intendora.ops.node_read import read_node

        links = read_node(sitting.store, node_id)["links"]
        assert [x.get("reason") for x in links] and all(x.get("reason") in (None, "") for x in links)
        # the twin in the same store: a node that WAS asked still shows its written reason
        asked = goal_by(
            sitting.store, "Clear the bench and plug in the heat gun to check it still works. Five minutes.", typ="Step"
        )
        assert step_link(sitting.store, asked["title"])[0]["reason"] == (
            "Nothing starts until the bench is clear and the heat gun works."
        )
    finally:
        sitting.close()


def test_a_step_whose_reason_was_answered_not_yet_known_still_shows_not_yet_known(tmp_path):
    """Twin: the person was asked and said it. The other Step, never asked, shows nothing."""
    sitting, hull = block_kept(tmp_path / "s", extra=[{"question": "5.r", "item": "new:5.1.1", "value": MARK}])
    try:
        link, _ = step_link(sitting.store, PICKED_AT_5_9[0])
        assert link["reason"] == "Not yet known" and link["reason_source"] == "not_yet_known"
        assert shown_reason(sitting.store, hull, PICKED_AT_5_9[0]) == "Not yet known"
        assert shown_reason(sitting.store, hull, PICKED_AT_5_9[1]) in (None, "")
    finally:
        sitting.close()


def test_a_step_with_a_written_reason_shows_it(tmp_path):
    sitting, hull = block_kept(
        tmp_path / "s",
        extra=[{"question": "5.r", "item": "new:5.1.5", "value": "Tom knows what the transom looks like."}],
    )
    try:
        assert shown_reason(sitting.store, hull, PICKED_AT_5_9[1]) == "Tom knows what the transom looks like."
        assert step_link(sitting.store, PICKED_AT_5_9[1])[0]["reason_source"] == "person"
        assert shown_reason(sitting.store, hull, PICKED_AT_5_9[0]) in (None, "")
    finally:
        sitting.close()


def test_a_habit_asked_its_reason_and_answering_not_yet_known_still_shows_it(tmp_path):
    """Twin on the Habit side (fixture 5.r on `new:5.1.4`): the change is for what was never asked, not for every `Not yet known`."""
    sitting, hull = block_kept(tmp_path / "s")
    try:
        sitting.save("routine", scope="new:4.1.1")
        assert sitting.keep("routine", scope=hull)["kept"] is True
        rows = sitting.store.query(
            "MATCH (n:Habit {title: $t})-[l:SUPPORTS]->(:Node) RETURN l.reason AS r, l.reason_source AS s", {"t": FOUR}
        )
        assert [(r["r"], r["s"]) for r in rows] == [("Not yet known", "not_yet_known")]
    finally:
        sitting.close()


# ================================================================ C. the words the Keep screen fills in
def block_with_drafts(path):
    store, who = seeded(path, "start")
    save_entries(store, entries("block", scope="new:4.1.1"), SEED_IDS, who)
    return store, who


def routine_with_drafts(path):
    store, who = seeded(path, "block")
    save_entries(store, entries("routine", scope="new:4.1.1"), SEED_IDS, who)
    return store, who


def around_the_centre(path, part):
    """`ring`: the centre kept for real, the ring's drafts waiting. `start`: the ring kept, the start's drafts waiting. Returns `(store, who)`."""
    if part == "start":
        store, who = seeded(path, "ring")
        save_entries(store, entries("start"), {"new:4.1.1": SEED_IDS["new:4.1.1"]}, who)
        return store, who
    sitting = Sitting(path)
    sitting.centre()
    sitting.save("ring")
    return sitting.store, sitting.who


def placeholders_of(store, who, part, scope):
    return {k.lower(): v for k, v in read(store, session=part, scope=scope, who=who)["placeholders"].items()}


@pytest.mark.parametrize("part", ["block", "routine"])
def test_a_goals_block_and_routine_name_the_related_goal_in_the_placeholders(tmp_path, part):
    build = block_with_drafts if part == "block" else routine_with_drafts
    store, who = build(tmp_path / "s")
    try:
        assert placeholders_of(store, who, part, HULL).get("related goal") == HULL_TITLE
    finally:
        store.close()


def test_5_3_quotes_the_goals_own_test_of_done_not_the_centres(tmp_path):
    store, who = block_with_drafts(tmp_path / "s")
    try:
        held = placeholders_of(store, who, "block", HULL)
        assert held["test of done"] == HULL_TEST
        assert held["test of done"] != CENTRE_TEST
    finally:
        store.close()


@pytest.mark.parametrize("part", ["ring", "start"])
def test_the_parts_around_the_centre_still_quote_the_centres_test_of_done(tmp_path, part):
    """Twin of the one above: the change is for a goal's own block, not for every part."""
    store, who = around_the_centre(tmp_path / "s", part)
    try:
        own = store.query("MATCH (g:Goal {centre: true}) RETURN g.test_of_done AS t")[0]["t"]
        assert own and placeholders_of(store, who, part, "centre")["test of done"] == own
    finally:
        store.close()


@pytest.mark.parametrize("part", ["ring", "start", "block", "routine"])
def test_every_placeholder_in_a_question_the_screen_shows_has_a_value(tmp_path, part):
    """The Keep screen shows the questions that have a draft and leaves a `[name]` it has no value for as it is: none may be left."""
    if part == "block":
        store, who = block_with_drafts(tmp_path / "s")
        scope = HULL
    elif part == "routine":
        store, who = routine_with_drafts(tmp_path / "s")
        scope = HULL
    else:
        store, who = around_the_centre(tmp_path / "s", part)
        scope = "centre"
    try:
        got = read(store, session=part, scope=scope, who=who)
        held = {k.lower() for k in got["placeholders"]}
        shown = {d["question"] for d in got["drafts"]}
        assert shown, "guard: the part has answers"
        missing = {
            (q["id"], name)
            for q in got["questions"]
            if q["id"] in shown
            for text in [q["text"], *(q.get("choices") or [])]
            for name in re.findall(r"\[([^\]]+)\]", text)
            if name.lower() not in held
        }
        assert missing == set(), missing
    finally:
        store.close()
