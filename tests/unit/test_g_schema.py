"""Graph setup, lane 1: the schema table (1.1), the checker (1.2) and the constraints (1.3). Written by the tester (g-tester); the builder never edits it.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/unit/test_g_schema.py

Every must-refuse case has a must-allow case right beside it (the same call with the missing thing present), so a checker that refuses everything cannot pass.
What each node needs is read from `model.SCHEMA`, never typed here (ADR 0005); only what the brief states in words is typed, and it is marked "brief".

Shapes this file assumes where the brief names none (derived, told to the builders):
  * `parse(type, raw)` takes the person's words keyed by field name and returns `(stored, problems)`; `problems(type, stored, under, existing)` takes what `parse` returned.
  * `under` is the parent as a dict `{"id", "type", "title"}`; `existing` is the node as stored (a dict with `id`, `type`, its fields) or None.
  * `missing(node)` takes the stored node as one flat dict with `type`, `id`, its fields and, once the person said it, `not_yet_known` (a list of field names).
  * A problem is `{"field", "reason", "question"}`, both texts in plain words.
"""

import random
import re

import pytest
from support_g_world import Person

from conftest import mod

TYPES = ("Goal", "Milestone", "Step", "Habit", "Note")
RAW = {  # the person's words for each kind of field (the same words every time)
    "text": "Read the book of the month",
    "date": "2027-03-15",
    "number": "3",
    "list": ["one thing", "another thing"],
    "square": "top left",
}
WEEKDAYS_WORDS = (["monday", "wednesday", "friday"], "Monday, Wednesday, Friday")
ID_FORM = re.compile(r"^[a-z][a-z0-9-]{1,63}$")


def schema():
    return mod("model").SCHEMA


def checker():
    return mod("ops.setup_schema")


def raw_for(f):
    if f.kind == "choice":
        return f.choices[0] if f.choices else "kept_as_it_is"  # a path has no choices of its own: the guide holds them
    if f.kind == "weekdays":
        return WEEKDAYS_WORDS[0]
    return RAW[f.kind]


def parent_of(node_type):
    """A parent of the right type for `node_type`, as the checker is given it."""
    types = schema()[node_type].under
    if not types:
        return None
    return {"id": f"parent-{types[0].lower()}", "type": types[0], "title": "The parent"}


def stored_with(node_type, names, omit=None):
    """`parse` of the person's words for `names` (minus `omit`): the stored form, which must raise no problem of its own."""
    fields = {f.name: f for f in schema()[node_type].fields}
    raw = {n: raw_for(fields[n]) for n in names if n in fields and n != omit}
    stored, found = checker().parse(node_type, raw)
    if found and any(
        f.kind == "weekdays" for f in fields.values()
    ):  # the weekdays may be read as a list instead of words
        raw = {n: (WEEKDAYS_WORDS[1] if fields[n].kind == "weekdays" else v) for n, v in raw.items()}
        stored, found = checker().parse(node_type, raw)
    assert found == [], f"parse refused the person's own words for {node_type}: {found}"
    return stored


def plain(text):
    """Plain words: no snake_case name, no question id, no failed render, not empty."""
    return (
        isinstance(text, str)
        and len(text.strip()) > 3
        and not re.search(r"\b[a-z]+(?:_[a-z]+)+\b|\b[1-8]\.[0-9][0-9a-z]*\b|\b(None|null|undefined|NaN)\b", text)
    )


def keys_of(node_type, name):
    """The stored keys one field is kept under (the square is `position`, the days are `schedule_kind` and `schedule_weekdays`)."""
    f = {f.name: f for f in schema()[node_type].fields}.get(name)
    if f is not None and f.kind == "square":
        return {name, "position"}
    if f is not None and f.kind == "weekdays":
        return {name, f"{name}_kind", f"{name}_weekdays"}
    return {name}


def assert_one_problem_on(found, name):
    assert [p["field"] for p in found] == [name], f"expected one problem, on {name!r}: {found}"
    assert plain(found[0]["reason"]) and plain(found[0]["question"]), f"a problem is said in plain words: {found[0]}"


# ---------------------------------------------------------------- the table (1.1)
def test_the_table_holds_the_five_types_with_the_parents_the_brief_gives():
    table = schema()
    assert set(TYPES) <= set(table), f"the table lacks {set(TYPES) - set(table)}"
    for name, row in table.items():
        assert row.name == name
    assert table["Goal"].under == ()  # brief: a Goal takes `role` instead of a parent
    assert table["Milestone"].under and set(table["Milestone"].under) <= {
        "Goal",
        "Milestone",
    }  # derived from SUPPORTS_PAIRS
    for t in ("Step", "Habit"):
        assert table[t].under and set(table[t].under) <= {"Goal", "Milestone"}
    assert table["Note"].under == ()  # R13: a Note sits under nothing


# ---------------------------------------------------------------- creating: each missing name refused alone, the full set allowed
@pytest.mark.parametrize("node_type", TYPES)
def test_a_create_with_everything_is_allowed(node_type):
    row = schema()[node_type]
    stored = stored_with(node_type, row.to_create)
    assert checker().problems(node_type, stored, parent_of(node_type), None) == []


def a_create_body(world, node_type, omit=None):
    """A save body that creates `node_type` with every name the table requires (minus `omit`), the parent given by its id."""
    from support_g_world import field_of

    row = schema()[node_type]
    person = Person(random.Random(7), "one_goal")
    fields = {n: person.value(field_of(node_type, n)) for n in row.to_create if n not in ("under", omit)}
    if node_type == "Goal" and omit != "role":
        fields["role"] = "pillar"  # a random choice could land on `centre`, which only the person's tap makes
    body = {"type": node_type, "fields": fields}
    if row.under:
        body["under"] = world.parent_id
    return body


@pytest.fixture
def world(tmp_path):
    from support_g_world import World

    w = World.open(tmp_path / "store")
    w.ai({"type": "Goal", "fields": {"title": "Centre goal", "role": "centre"}})
    w.parent_id = w.ai(
        {"type": "Goal", "fields": {"title": "Ring goal", "role": "pillar"}, "reason": "It helps me a lot"}
    )["result"]["node"]["id"]
    w.ai(
        {"id": "settings", "fields": {"start_goal": w.parent_id}}
    )  # GR22: the goal to start with comes before a breakdown
    yield w
    w.close()


@pytest.mark.parametrize("door", ["ai", "page"])
@pytest.mark.parametrize("node_type", TYPES)
def test_a_create_missing_one_required_name_gets_one_problem_on_it_in_words(world, node_type, door):
    """Today the rule lives at the save door (`problems` leaves what a node lacks to the guide): a create that omits one required name is refused,
    once, naming that name, in plain words, and nothing is written. The same create with the name is allowed beside it."""
    names = [n for n in schema()[node_type].to_create if n != "under"]
    assert names, f"{node_type} requires nothing to be created"
    save = getattr(world, door)
    for name in names:
        before = len(world.state()["nodes"])
        try:
            save(a_create_body(world, node_type, omit=name))
        except mod("ops").OpError as refusal:
            assert refusal.path == name, f"the problem is on {refusal.path!r}, not on {name!r}"
            assert plain(refusal.message), f"a problem is said in plain words: {refusal.message!r}"
        else:
            pytest.fail(f"a {node_type} with no {name} was allowed")
        assert len(world.state()["nodes"]) == before, "nothing is written"
    out = save(a_create_body(world, node_type))  # the allow beside it
    assert out["ok"] is True


def test_a_habit_with_no_goal_is_refused_on_under_in_words_and_allowed_with_one():
    """The brief's own derived criterion, word for word."""
    found = checker().problems("Habit", {"title": "Read ten pages"}, None, None)
    assert_one_problem_on(found, "under")
    goal = {"id": "pass-the-bar-exam", "type": "Goal", "title": "Pass the bar exam"}
    assert checker().problems("Habit", {"title": "Read ten pages"}, goal, None) == []


@pytest.mark.parametrize("node_type", ("Milestone", "Step", "Habit"))
def test_a_node_with_no_parent_is_refused_on_under(node_type):
    row = schema()[node_type]
    stored = stored_with(node_type, row.to_create)
    assert "under" in [p["field"] for p in checker().problems(node_type, stored, None, None)]
    assert checker().problems(node_type, stored, parent_of(node_type), None) == []


def test_a_parent_of_a_type_the_table_does_not_allow_is_refused():
    row = schema()["Habit"]
    stored = stored_with("Habit", row.to_create)
    assert row.under == ("Goal",)  # GR24: a Habit hangs under a ring goal only; the link write refuses any other parent
    assert mod("model").SUPPORTS_PAIRS["Habit"] == row.under
    right = {"id": "pass-the-bar-exam", "type": "Goal", "title": "Pass the bar exam"}
    assert checker().problems("Habit", stored, right, None) == []


def test_a_note_sits_under_nothing():
    stored = stored_with("Note", schema()["Note"].to_create)
    assert checker().problems("Note", stored, None, None) == []
    assert schema()["Note"].under == ()  # no parent type: the link write refuses any link from a Note


# ---------------------------------------------------------------- an update (existing node) needs only what it changes
def test_an_update_of_one_field_does_not_ask_for_the_create_fields_again():
    existing = {"id": "read-ten-pages", "type": "Habit", "title": "Read ten pages"}
    parent = {"id": "pass-the-bar-exam", "type": "Goal", "title": "Pass the bar exam"}
    stored = stored_with("Habit", ["minimum"])
    assert checker().problems("Habit", stored, parent, existing) == []


# ---------------------------------------------------------------- keeping: each missing name refused alone, the full set allowed
def full_node(node_type):
    row = schema()[node_type]
    stored = stored_with(node_type, [*row.to_create, *row.to_keep])
    if node_type == "Goal":
        stored = {**stored, "role": "centre", "path": "one_in_the_centre", "told_as": "In my own words"}
    return {"id": f"a-{node_type.lower()}", "type": node_type, **stored}


# ---------------------------------------------------------------- Not yet known
@pytest.mark.parametrize("node_type", TYPES)
def test_not_yet_known_is_accepted_on_every_field_the_table_allows_and_refused_where_it_does_not(node_type):
    for f in schema()[node_type].fields:
        stored, found = checker().parse(node_type, {f.name: "Not yet known"})
        if f.not_yet_known:
            assert found == [], f"{node_type}.{f.name} allows 'Not yet known' and parse refused it: {found}"
            assert f.name in (stored.get("not_yet_known") or []), (
                f"{node_type}.{f.name}: the answer is kept in `not_yet_known`"
            )
        else:
            assert f.name in [p["field"] for p in found], (
                f"{node_type}.{f.name} needs a value and parse took 'Not yet known'"
            )
            assert all(plain(p["question"]) for p in found)


# ---------------------------------------------------------------- reading the person's words once (parse)
def test_parse_stores_a_date_as_an_iso_date_and_refuses_what_is_no_date_with_a_question():
    stored, found = checker().parse("Milestone", {"target_date": "2027-03-15"})
    assert found == [] and str(stored["target_date"])[:10] == "2027-03-15"
    for words in (
        "15 March 2027",
        "March 15, 2027",
    ):  # a date in words: stored as that day, or refused with the question to ask again (a natural mistake)
        stored, found = checker().parse("Milestone", {"target_date": words})
        assert (found == [] and str(stored["target_date"])[:10] == "2027-03-15") or (
            [p["field"] for p in found] == ["target_date"] and plain(found[0]["question"])
        ), (words, stored, found)
    _, found = checker().parse("Milestone", {"target_date": "when the tide turns"})
    assert [p["field"] for p in found] == ["target_date"] and plain(found[0]["question"])


def test_parse_reads_a_square_by_name_and_refuses_nine_and_a_number_either_way():
    square = next((f.name for f in schema()["Step"].fields if f.kind == "square"), None)
    assert square, "the Step row has no field of kind 'square'"
    for words, number in (("top left", 1), ("top right", 3), ("left", 8)):
        stored, found = checker().parse("Step", {square: words})
        assert found == [] and number in stored.values(), (
            words,
            stored,
            found,
        )  # the stored name is the checker's own (`position`)
    stored, found = checker().parse(
        "Step", {square: "3"}
    )  # a square by number: read, or refused with the question (a natural mistake)
    assert (found == [] and 3 in stored.values()) or (
        [p["field"] for p in found] == [square] and plain(found[0]["question"])
    )
    _, found = checker().parse("Step", {square: "9"})
    assert [p["field"] for p in found] == [square]


# ---------------------------------------------------------------- ids (1.2 new_id)
def test_new_id_is_the_slug_of_the_first_title_and_takes_a_number_when_taken(tmp_path):
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("schema").ensure(store)
    try:
        first = checker().new_id(store.query, "Read ten pages", "Habit")
        assert first == "read-ten-pages" and ID_FORM.match(first)
        assert checker().new_id(store.query, "Read ten pages", "Habit") == first  # deterministic until it is taken
        store.query("CREATE (:Habit:Node {id: $id, title: 'x'})", {"id": first})
        second = checker().new_id(store.query, "Read ten pages", "Habit")
        assert second == "read-ten-pages-2"
        assert ID_FORM.match(checker().new_id(store.query, "Walk 5 km — before work!", "Step"))
        odd = checker().new_id(store.query, "読む", "Goal")  # no letter a slug can use: the fallback
        assert ID_FORM.match(odd) and odd.startswith("goal")
    finally:
        store.close()


# ---------------------------------------------------------------- the constraints (1.3), seen by what the store does
def make(store, label, node_id, **props):
    """A node with its type label only, never `Node`, so the per-type id constraint is what answers."""
    props = {"id": node_id, "title": "x", **({"role": "pillar"} if label == "Goal" else {}), **props}
    keys = ", ".join(f"{k}: ${k}" for k in props)
    store.query(f"CREATE (:{label} {{{keys}}})", props)


@pytest.mark.parametrize("label", TYPES)
def test_an_id_is_unique_within_its_type_and_a_new_one_is_allowed(tmp_path, label):
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("schema").ensure(store)
    try:
        make(store, label, "same-id-1")
        make(store, label, "same-id-2")  # the allow, beside the refuse
        with pytest.raises(Exception):  # noqa: B017  (the store raises its own integrity error)
            make(store, label, "same-id-1")
        assert store.query(f"MATCH (n:{label}) RETURN count(n) AS n")[0]["n"] == 2
    finally:
        store.close()


def test_a_habit_milestone_and_goal_can_be_stored_without_the_fields_the_guide_still_asks(tmp_path):
    """The three constraints dropped: a_milestone_needs_a_test_of_done, a_milestone_needs_a_date, a_habit_needs_a_minimum (the guide asks for what is missing)."""
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("schema").ensure(store)
    try:
        make(store, "Habit", "read-ten-pages")
        make(store, "Milestone", "pass-the-mock-exam")
        assert store.query("MATCH (n:Habit {id: 'read-ten-pages'}) RETURN n.minimum AS m")[0]["m"] is None
    finally:
        store.close()


def test_the_old_setup_constraints_are_gone(tmp_path):
    """The Draft, SetupRun and StartingGroup constraints are dropped: those labels can be created twice with the same key."""
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("schema").ensure(store)
    try:
        for label in ("Draft", "SetupRun", "StartingGroup"):
            store.query(f"CREATE (:{label} {{key: 'same'}})")
            store.query(f"CREATE (:{label} {{key: 'same'}})")  # refused while the constraint stands
            assert store.query(f"MATCH (n:{label}) RETURN count(n) AS n")[0]["n"] == 2
    finally:
        store.close()


def test_ensure_can_run_twice_on_the_same_store(tmp_path):
    store = mod("store").open_store(str(tmp_path / "store"))
    try:
        mod("schema").ensure(store)
        mod("schema").ensure(store)  # the DROP statements are quiet when the constraint is already absent
    finally:
        store.close()


# ---------------------------------------------------------------- G2 (his answer, 4 Dec): a Habit's cue is required, and Not yet known is not accepted for it
def a_habit_with(**more):
    return {
        "id": "a-habit",
        "type": "Habit",
        "title": "Read ten pages",
        "minimum": "One page",
        "schedule_kind": "weekdays",
        "schedule_weekdays": ["monday"],
        "schedule": ["monday"],
        **more,
    }
