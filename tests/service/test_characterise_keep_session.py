"""Brief 6, tester first: `intendora.ops.keep.keep_session` (complexity 26 before the split), characterised at its entry point.

Each case builds a store (an empty one with an AI connection, or one `support_keepv2.seeded` as the parts before leave it), saves the invented person's answers of the part as drafts (the real
`save_draft`, as the AI and the page make them), and then calls `keep_session(store, body, actor=, via=, now=)` once, as the page does. The answer (the write result, or the refusal's code,
rule and path) is compared, with what the Keep left in the store (the Settings, the nodes and how many links, drafts and events there are), with the answer RECORDED from the code before the
split (`EXPECTED`, written by `characterise_record.py`, never typed). Refusals sit beside the successes of the same branch, so a function that refuses everything, or allows everything, fails.
The split may not change one answer.
"""

import itertools
import json

import pytest
from support_characterise import answer_of, normalise, rules_answered, rules_in, unreached
from support_keep_session import EMPTY_BUILD, ai_store, forget_package, make_sessions_package
from support_keepv2 import HULL, LEARN, SAND, SEED_IDS, TRAILER, entries, save_entries, seeded
from support_record_and_patch import NOW_MON, counts
from support_setup_drafts_and_tools import MARK, body, body_of, plain, save, set_setting

from conftest import mod

KEY = itertools.count(1)
PAGE = {"actor": "person", "via": "web"}
CLI = {"actor": "person", "via": "cli"}
AGENT = {"actor": "agent:replay", "via": "cli"}
BY_AN_AI = {"actor": "person", "via": "ai:replay"}
TZ = "Europe/London"
UNREACHED = {}  # rule -> why no case can reach it


def ask(store, session="centre", who=PAGE, now=NOW_MON, key=True, payload=None, **more):
    """One call of the entry point. `payload` replaces the body; otherwise the body is the page's: session, scope, lines, a time zone and a new key."""
    sent = (
        payload
        if payload is not None
        else {"session": session, "scope": "centre", "lines": [], "time_zone": TZ, **more}
    )
    sent = dict(sent)
    sent.pop("sessions_package", None)
    package = more.get("sessions_package")
    if key is True:
        sent.setdefault("idempotency_key", f"k-{next(KEY):05d}")
    centre = sent.pop("centre_grid", None)
    extra = {"sessions_package": package} if package else {}
    return mod("ops.keep").keep_session(store, sent, now=now, centre=centre, **who, **extra)


def world(store):
    """What a Keep leaves: the Settings, the nodes (by type and title), how many links and drafts and events there are, and the drafts that are left."""
    settings = store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")
    nodes = store.query(
        "MATCH (n:Node) RETURN labels(n) AS labels, n.title AS title, n.live AS live, n.unfinished AS unfinished ORDER BY n.title, n.id"
    )
    count = lambda cypher: store.query(cypher)[0]["n"]  # noqa: E731
    return {
        "settings": settings[0]["p"] if settings else None,
        "nodes": sorted((sorted(n["labels"]), n["title"], n["live"], n["unfinished"]) for n in nodes),
        "live_links": count("MATCH (:Node)-[r:SUPPORTS]->(:Node) WHERE r.ended_at IS NULL RETURN count(r) AS n"),
        "drafts": sorted(
            (d["key"], d["status"]) for d in store.query("MATCH (d:Draft) RETURN d.key AS key, d.status AS status")
        ),
        "events": counts(store)[0],
    }


def answer(store, call):
    before = counts(store)[0]
    got = answer_of(call)
    got["events_written"] = counts(store)[0] - before
    got["world"] = world(store)
    return got


CASES = {}


def case(fn):
    CASES[fn.__name__] = fn
    return fn


NOT_MAPPED_YET = {"1.9", "3.9", "3.9b", "6.10"}  # questions the engine does not map yet: the fixture still holds them


def save_fixture(store, part_id, who=None, skip=()):
    """The invented person's answers of one part saved as drafts through the AI `who`, then what only the page may answer (1.4b `Yes` in `centre`)."""
    for e in plain(sessions={part_id}):
        if e["id"] in NOT_MAPPED_YET or e["id"] in skip:
            continue
        save(store, body_of(e), who)
    if part_id == "centre" and "1.4b" not in skip:
        save(store, body("1.4b", "Yes"))


def blank(tmp_path, **kw):
    """An empty store with one approved AI, and the centre part's answers saved as drafts; `skip` leaves some questions out."""
    store, who = ai_store(tmp_path / "s")
    save_fixture(store, "centre", who, **kw)
    return store, who


def adopt_suggestion(store, who):
    words = "The launch log shows the Wren leaving Mount Batten with one person aboard, and a dated photo shows her on Cawsand beach."
    save(store, body("1.4a", suggestion=words), who)
    save(store, body("1.4a", use_suggestion=True), who)


def part(stage, name, handle=None, run=None, tmp_path=None, **where):
    """A store as the parts before leave it (`seeded`), with the fixture's answers of one part saved as drafts."""
    store, who = seeded(tmp_path / "s", stage)
    save_entries(store, entries(name, scope=handle, run=run, **where), SEED_IDS, who)
    return store, who


# ---------------------------------------------------------------- refusals before anything is read
@case
def refused_by_an_agent(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, who=AGENT))


@case
def refused_by_the_person_on_the_command_line(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, who=CLI))


@case
def refused_by_the_person_through_an_ai(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, who=BY_AN_AI))


@case
def kept_by_the_person_on_the_page(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store))


@case
def refused_lines_are_not_a_list(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, lines="no"))


@case
def refused_a_line_is_not_an_object(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, lines=["centre|1.4a|0"]))


@case
def refused_no_such_part(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, "no-such-part"))


@case
def refused_no_part_named(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, payload={"scope": "centre", "time_zone": TZ}))


# ---------------------------------------------------------------- the first Keep and its time zone
@case
def refused_the_first_keep_names_no_time_zone(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, payload={"session": "centre", "lines": []}))


@case
def refused_an_unknown_time_zone(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, time_zone="Mars/Olympus"))


@case
def refused_a_time_zone_that_is_not_text(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, time_zone=7))


@case
def kept_the_first_keep_creates_the_settings(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, time_zone="Europe/Paris"))


@case
def kept_a_second_part_needs_no_time_zone(tmp_path):
    store, who = seeded(tmp_path / "s", "centre")
    save_entries(store, entries("ring"), SEED_IDS, who)
    return answer(
        store, lambda: ask(store, "ring", time_zone=None, payload={"session": "ring", "scope": "centre", "lines": []})
    )


# ---------------------------------------------------------------- a part that cannot be kept yet
@case
def refused_a_part_with_no_test_of_done(tmp_path):
    store, _ = blank(tmp_path, skip={"1.4a"})
    return answer(store, lambda: ask(store))


@case
def refused_a_part_with_no_title(tmp_path):
    store, _ = blank(tmp_path, skip={"1.1"})
    return answer(store, lambda: ask(store))


@case
def dry_run_of_a_part_that_cannot_be_kept_lists_what_is_held_back(tmp_path):
    store, _ = blank(tmp_path, skip={"1.4a"})
    return answer(store, lambda: ask(store, dry_run=True))


@case
def refused_a_check_that_only_the_page_answers(tmp_path):
    store, _ = blank(tmp_path, skip={"1.4b"})
    return answer(store, lambda: ask(store))


@case
def dry_run_of_a_part_with_a_check_waiting_lists_it(tmp_path):
    store, _ = blank(tmp_path, skip={"1.4b"})
    return answer(store, lambda: ask(store, dry_run=True))


@case
def refused_an_adopted_suggestion_waits_for_the_person(tmp_path):
    store, who = blank(tmp_path, skip={"1.4a"})
    adopt_suggestion(store, who)
    return answer(store, lambda: ask(store))


@case
def dry_run_lists_an_adopted_suggestion(tmp_path):
    store, who = blank(tmp_path, skip={"1.4a"})
    adopt_suggestion(store, who)
    return answer(store, lambda: ask(store, dry_run=True))


@case
def kept_an_adopted_suggestion_with_the_line_that_takes_it(tmp_path):
    store, who = blank(tmp_path, skip={"1.4a"})
    adopt_suggestion(store, who)
    return answer(store, lambda: ask(store, lines=[{"key": "centre|1.4a|0", "use_suggestion": True}]))


@case
def kept_an_adopted_suggestion_with_the_persons_own_words(tmp_path):
    store, who = blank(tmp_path, skip={"1.4a"})
    adopt_suggestion(store, who)
    return answer(
        store,
        lambda: ask(store, lines=[{"key": "centre|1.4a|0", "value": "In my own words: she floats and I sail her."}]),
    )


# ---------------------------------------------------------------- the lines the page sends
@case
def kept_a_line_with_new_words(tmp_path):
    store, _ = blank(tmp_path)
    return answer(
        store,
        lambda: ask(store, lines=[{"key": "centre|1.3a|0", "value": "By the end of August I will have sailed her."}]),
    )


@case
def refused_a_line_for_a_draft_that_is_not_there(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, lines=[{"key": "centre|9.9|0", "value": "x"}]))


@case
def refused_a_line_naming_a_version_that_does_not_exist(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, lines=[{"key": "centre|1.3a|0", "version": 5}]))


@case
def refused_a_line_taking_a_suggestion_that_is_not_there(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, lines=[{"key": "centre|1.3a|0", "use_suggestion": True}]))


@case
def kept_a_line_naming_a_version(tmp_path):
    store, who = blank(tmp_path, skip={"1.3a"})
    save(store, body("1.3a", "A first wording."), who)
    save(store, body("1.3a", "A second wording.", base_rev=1))
    save(store, body("1.3a", "Alt one.", base_rev=1), who)
    save(store, body("1.3a", "Alt two, the one to keep.", base_rev=1))
    return answer(store, lambda: ask(store, lines=[{"key": "centre|1.3a|0", "version": 1}]))


@case
def kept_a_line_taking_a_suggestion_held_beside_the_value(tmp_path):
    store, who = blank(tmp_path)
    save(store, body("1.4a", suggestion="A dated photo shows the Wren on Cawsand beach."), who)
    return answer(store, lambda: ask(store, lines=[{"key": "centre|1.4a|0", "use_suggestion": True}]))


# ---------------------------------------------------------------- dry runs, replays and kept parts
@case
def dry_run_of_a_part_that_can_be_kept_writes_nothing(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, dry_run=True))


@case
def refused_a_part_that_is_already_kept(tmp_path):
    store, _ = blank(tmp_path)
    ask(store)
    return answer(store, lambda: ask(store))


@case
def refused_the_dry_run_of_a_part_that_is_already_kept(tmp_path):
    store, _ = blank(tmp_path)
    ask(store)
    return answer(store, lambda: ask(store, dry_run=True))


@case
def kept_again_with_the_same_key_replays(tmp_path):
    store, _ = blank(tmp_path)
    ask(store, payload={"session": "centre", "lines": [], "time_zone": TZ, "idempotency_key": "again"}, key=False)
    return answer(
        store,
        lambda: ask(
            store, payload={"session": "centre", "lines": [], "time_zone": TZ, "idempotency_key": "again"}, key=False
        ),
    )


@case
def refused_the_same_key_for_another_part(tmp_path):
    store, who = seeded(tmp_path / "s", "centre")
    save_entries(store, entries("ring"), SEED_IDS, who)
    ask(store, payload={"session": "ring", "lines": [], "idempotency_key": "same"}, key=False)
    return answer(
        store, lambda: ask(store, payload={"session": "start", "lines": [], "idempotency_key": "same"}, key=False)
    )


@case
def refused_a_grid_that_does_not_exist(tmp_path):
    store, _ = blank(tmp_path)
    return answer(store, lambda: ask(store, centre_grid="g-nowhere"))


# ---------------------------------------------------------------- the registry of parts: one module each
def through_a_copy(tmp_path, files):
    name = make_sessions_package(tmp_path, files)
    store = mod("store").open_store(str(tmp_path / "copy-store"))
    mod("schema").ensure(store)
    return store, name


@case
def refused_two_modules_declare_the_same_part(tmp_path):
    store, name = through_a_copy(
        tmp_path,
        {
            "a_one.py": EMPTY_BUILD + '\nSESSIONS = {"centre": build}\n',
            "b_two.py": EMPTY_BUILD + '\nSESSIONS = {"centre": build}\n',
        },
    )
    try:
        return answer(store, lambda: ask(store, sessions_package=name))
    finally:
        forget_package(tmp_path, name)


@case
def kept_through_a_copy_whose_modules_declare_different_parts(tmp_path):
    store, name = through_a_copy(
        tmp_path,
        {
            "a_one.py": EMPTY_BUILD + '\nSESSIONS = {"centre": build}\n',
            "b_two.py": EMPTY_BUILD + '\nSESSIONS = {"ring": build}\n',
        },
    )
    try:
        return answer(store, lambda: ask(store, sessions_package=name))
    finally:
        forget_package(tmp_path, name)


# ---------------------------------------------------------------- the later parts, each on the store the parts before leave
@case
def refused_a_part_before_the_parts_it_needs(tmp_path):
    store, _ = part("ring", "start", tmp_path=tmp_path)
    set_setting(store, "setup_kept", ["centre"])  # the ring was not kept
    return answer(store, lambda: ask(store, "start"))


@case
def kept_the_ring(tmp_path):
    store, _ = part("centre", "ring", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "ring"))


@case
def dry_run_of_the_ring(tmp_path):
    store, _ = part("centre", "ring", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "ring", dry_run=True))


@case
def refused_the_ring_with_more_than_eight(tmp_path):
    store, _ = part("centre", "ring", run="variant: more than eight", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "ring"))


@case
def kept_the_start(tmp_path):
    store, _ = part("ring", "start", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "start"))


@case
def kept_a_block_for_a_goal(tmp_path):
    store, _ = part("start", "block", "new:4.1.1", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "block", scope=HULL))


@case
def dry_run_of_a_block(tmp_path):
    store, _ = part("start", "block", "new:4.1.1", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "block", scope=HULL, dry_run=True))


@case
def refused_a_block_for_something_that_is_not_a_related_goal(tmp_path):
    store, _ = part("start", "block", "new:4.1.1", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "block", scope="h-nowhere"))


@case
def refused_a_block_with_no_scope_names_the_centre(tmp_path):
    store, _ = part("start", "block", "new:4.1.1", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, payload={"session": "block", "lines": []}))


@case
def refused_a_routine_before_its_block(tmp_path):
    store, _ = part("block", "routine", "new:4.1.1", tmp_path=tmp_path)
    set_setting(store, "setup_kept", ["centre", "ring", "start"])  # the block of the hull was not kept
    return answer(store, lambda: ask(store, "routine", scope=HULL))


@case
def kept_a_routine_after_its_block(tmp_path):
    store, _ = part("block", "routine", "new:4.1.1", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "routine", scope=HULL))


@case
def kept_after_this_goal(tmp_path):
    store, _ = part("start", "after-this-goal", "new:4.1.1", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "after-this-goal", scope=HULL))


@case
def kept_next_step_unclear(tmp_path):
    store, _ = part("start", "next-step-unclear", "new:4.1.1", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "next-step-unclear", scope=HULL))


@case
def kept_a_part_that_is_not_for_a_goal_with_a_scope_sent(tmp_path):
    store, _ = part("centre", "ring", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "ring", scope=HULL))


@case
def refused_the_second_run_of_the_ring_check_before_the_first(tmp_path):
    store, _ = part("start", "ring-check", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "ring-check", scope="2"))


@case
def kept_the_next_goals(tmp_path):
    store, _ = part("start", "next-goals", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "next-goals"))


@case
def kept_the_next_goals_with_five_live(tmp_path):
    store, _ = part("start", "next-goals", run="variant: five live", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "next-goals"))


@case
def kept_what_waits(tmp_path):
    store, who = seeded(tmp_path / "s", "start")
    save(store, body("4.8", "every dry weekend goes on the planks first.", item=SAND, scope="centre"), who)
    save(store, body("4.8", MARK, item=TRAILER, scope="centre"), who)
    return answer(store, lambda: ask(store, "what-waits"))


@case
def kept_the_first_run_of_the_ring_check(tmp_path):
    store, _ = part("start", "ring-check", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, payload={"session": "ring-check", "lines": []}))


@case
def kept_the_month_choice_with_no_change(tmp_path):
    store, who = seeded(tmp_path / "s", "start")
    store.query(
        "MATCH (n:Node {id: $id}) SET n.test_of_done = 'Done when it is done.', n.unfinished = false, n.live = true RETURN n.id AS id",
        {"id": LEARN},
    )
    save(
        store,
        body("4.9", {"moved_most": HULL, "make_live": None, "park": None, "reason": None}, item="0", scope="centre"),
        who,
    )
    return answer(store, lambda: ask(store, "month-choice"))


@case
def kept_the_look_back(tmp_path):
    store, _ = part("centre", "morning-1", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "morning-1"))


@case
def kept_the_setback(tmp_path):
    store, _ = part("centre", "morning-2", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "morning-2"))


@case
def kept_the_why_for_others(tmp_path):
    store, _ = part("centre", "morning-3", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "morning-3"))


@case
def kept_the_cost_and_the_obstacles(tmp_path):
    store, _ = part("centre", "cost-and-obstacles", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "cost-and-obstacles"))


@case
def refused_how_possible_before_the_obstacles(tmp_path):
    store, _ = part("centre", "how-possible", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "how-possible"))


@case
def kept_how_possible_after_the_obstacles(tmp_path):
    store, who = part("centre", "cost-and-obstacles", tmp_path=tmp_path)
    ask(store, "cost-and-obstacles")
    save_entries(store, entries("how-possible"), SEED_IDS, who)
    return answer(store, lambda: ask(store, "how-possible"))


@case
def kept_two_weeks_in(tmp_path):
    store, _ = part("centre", "two-weeks-in", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "two-weeks-in"))


@case
def kept_the_help(tmp_path):
    store, _ = part("centre", "help", run="variant: help answered", tmp_path=tmp_path)
    return answer(store, lambda: ask(store, "help"))


def run(name, tmp_path):
    out = CASES[name](tmp_path)
    return normalise(json.loads(json.dumps(out, default=str)))


def record_all():
    import pathlib
    import tempfile

    out = {}
    for name in CASES:
        with tempfile.TemporaryDirectory() as d:
            out[name] = run(name, pathlib.Path(d))
    return out


def rules_of_the_function():
    return rules_in(mod("ops.keep").keep_session)


# BEGIN RECORDED
EXPECTED = {
    "refused_by_an_agent": {
        "refused": {"code": "refused", "rule": "keeping_happens_in_the_app", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_by_the_person_on_the_command_line": {
        "refused": {"code": "refused", "rule": "keeping_happens_in_the_app", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_by_the_person_through_an_ai": {
        "refused": {"code": "refused", "rule": "keeping_happens_in_the_app", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "kept_by_the_person_on_the_page": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": ["<id1>"], "links": [], "settings": {"setup_kept": ["centre"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id2>", "seq": 1, "kind": "changed"}, {"id": "<id3>", "seq": 2, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 0,
                "nodes": [
                    {
                        "node_id": "<id1>",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren alone to Cawsand",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 1,
                        "label": "Sail the Wren alone to Cawsand, Goal",
                    }
                ],
                "cells": [{"cell": "5-5", "node_id": "<id1>"}],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": None,
                        "setup_theme": None,
                    },
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    },
                },
            },
            "seq": 2,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "refused_lines_are_not_a_list": {
        "refused": {"code": "refused", "rule": "the_lines_are_a_list_of_objects", "path": "lines"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_a_line_is_not_an_object": {
        "refused": {"code": "refused", "rule": "the_lines_are_a_list_of_objects", "path": "lines"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_no_such_part": {
        "refused": {"code": "not_found", "rule": "no_such_session", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_no_part_named": {
        "refused": {"code": "not_found", "rule": "no_such_session", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_the_first_keep_names_no_time_zone": {
        "refused": {"code": "refused", "rule": "the_first_keep_needs_a_time_zone", "path": "time_zone"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_an_unknown_time_zone": {
        "refused": {"code": "refused", "rule": "a_time_zone_is_a_known_name", "path": "time_zone"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_a_time_zone_that_is_not_text": {
        "refused": {"code": "refused", "rule": "a_time_zone_is_a_known_name", "path": "time_zone"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "kept_the_first_keep_creates_the_settings": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": ["<id1>"], "links": [], "settings": {"setup_kept": ["centre"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id2>", "seq": 1, "kind": "changed"}, {"id": "<id3>", "seq": 2, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 0,
                "nodes": [
                    {
                        "node_id": "<id1>",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren alone to Cawsand",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 1,
                        "label": "Sail the Wren alone to Cawsand, Goal",
                    }
                ],
                "cells": [{"cell": "5-5", "node_id": "<id1>"}],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": None,
                        "setup_theme": None,
                    },
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    },
                },
            },
            "seq": 2,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/Paris",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "kept_a_second_part_needs_no_time_zone": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "ring",
                "scope": "centre",
                "written": {
                    "nodes": ["<id1>", "<id2>", "<id3>", "<id4>", "<id5>", "<id6>"],
                    "links": ["<id7>", "<id8>", "<id9>", "<id10>", "<id11>", "<id12>"],
                    "settings": {"setup_kept": ["centre", "ring"]},
                },
                "held_back": [],
                "parked": ["centre|L.0|1"],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [
                {"id": "<id13>", "seq": 9, "kind": "changed"},
                {"id": "<id14>", "seq": 10, "kind": "changed"},
                {"id": "<id15>", "seq": 11, "kind": "changed"},
                {"id": "<id16>", "seq": 12, "kind": "changed"},
                {"id": "<id17>", "seq": 13, "kind": "changed"},
                {"id": "<id18>", "seq": 14, "kind": "changed"},
                {"id": "<id19>", "seq": 15, "kind": "changed"},
                {"id": "<id20>", "seq": 16, "kind": "changed"},
                {"id": "<id21>", "seq": 17, "kind": "changed"},
                {"id": "<id22>", "seq": 18, "kind": "changed"},
                {"id": "<id23>", "seq": 19, "kind": "changed"},
                {"id": "<id24>", "seq": 20, "kind": "changed"},
                {"id": "<id25>", "seq": 21, "kind": "changed"},
            ],
            "undo": None,
            "patch": {
                "base_seq": 2,
                "nodes": [
                    {
                        "node_id": "<id6>",
                        "type": "goal",
                        "state": "parked",
                        "title": "A trailer and somewhere to launch from.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 20,
                        "label": "A trailer and somewhere to launch from., Goal",
                    },
                    {
                        "node_id": "<id5>",
                        "type": "goal",
                        "state": "parked",
                        "title": "Learn to sail a dinghy alone, including getting back in after a capsize.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 19,
                        "label": "Learn to sail a dinghy alone, including getting back in after a capsize., Goal",
                    },
                    {
                        "node_id": "<id4>",
                        "type": "goal",
                        "state": "parked",
                        "title": "New sails and rigging, fitted by me.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 18,
                        "label": "New sails and rigging, fitted by me., Goal",
                    },
                    {
                        "node_id": "<id2>",
                        "type": "goal",
                        "state": "parked",
                        "title": "Repair the hull: the two cracked planks and the transom.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 16,
                        "label": "Repair the hull: the two cracked planks and the transom., Goal",
                    },
                    {
                        "node_id": "<id3>",
                        "type": "goal",
                        "state": "parked",
                        "title": "Sanding and varnishing, inside and out.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 17,
                        "label": "Sanding and varnishing, inside and out., Goal",
                    },
                    {
                        "node_id": "<id1>",
                        "type": "goal",
                        "state": "parked",
                        "title": "relationships and community",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 15,
                        "label": "relationships and community, Goal",
                    },
                ],
                "cells": [
                    {"cell": "2-2", "node_id": "<id3>"},
                    {"cell": "2-5", "node_id": "<id2>"},
                    {"cell": "2-8", "node_id": "<id5>"},
                    {"cell": "4-4", "node_id": "<id3>"},
                    {"cell": "4-5", "node_id": "<id2>"},
                    {"cell": "4-6", "node_id": "<id5>"},
                    {"cell": "5-2", "node_id": "<id1>"},
                    {"cell": "5-4", "node_id": "<id1>"},
                    {"cell": "5-6", "node_id": "<id4>"},
                    {"cell": "5-8", "node_id": "<id4>"},
                    {"cell": "6-6", "node_id": "<id6>"},
                    {"cell": "8-8", "node_id": "<id6>"},
                ],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "start",
                        "label": "First sitting · 3 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id1>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · "
                                "Repair the hull: the two "
                                "cracked planks and the "
                                "transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id2>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id3>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id4>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn "
                                "to sail a dinghy alone, "
                                "including getting back in "
                                "after a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id5>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id6>",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                        ],
                    }
                },
            },
            "seq": 21,
            "day": "2026-12-07",
        },
        "events_written": 19,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", False, True],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [["centre|L.0|1", "parked"]],
            "events": 21,
        },
    },
    "refused_a_part_with_no_test_of_done": {
        "refused": {"code": "refused", "rule": "this_session_cannot_be_kept_yet", "path": "centre|1.4a|0"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_a_part_with_no_title": {
        "refused": {"code": "refused", "rule": "this_session_cannot_be_kept_yet", "path": "centre|1.1|0"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "dry_run_of_a_part_that_cannot_be_kept_lists_what_is_held_back": {
        "returned": {
            "ok": True,
            "result": {
                "kept": False,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": [], "links": [], "settings": {}},
                "held_back": [{"key": "centre|1.4a|0", "missing": "a test of done"}],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
        },
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_a_check_that_only_the_page_answers": {
        "refused": {"code": "refused", "rule": "a_check_waits_in_the_app", "path": "1.4b"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "dry_run_of_a_part_with_a_check_waiting_lists_it": {
        "returned": {
            "ok": True,
            "result": {
                "kept": False,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": [], "links": [], "settings": {}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [
                    {
                        "question": "1.4b",
                        "kind": "check",
                        "key": "centre|1.4b|0",
                        "message": "Say whether the test of done is right: Yes, or rewrite it.",
                    }
                ],
            },
        },
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_an_adopted_suggestion_waits_for_the_person": {
        "refused": {"code": "refused", "rule": "a_suggested_answer_waits_for_you", "path": "1.4a"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "dry_run_lists_an_adopted_suggestion": {
        "returned": {
            "ok": True,
            "result": {
                "kept": False,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": [], "links": [], "settings": {}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [
                    {
                        "question": "1.4a",
                        "kind": "suggestion",
                        "key": "centre|1.4a|0",
                        "words": "The launch log shows the Wren leaving Mount "
                        "Batten with one person aboard, and a dated "
                        "photo shows her on Cawsand beach.",
                        "suggested_by": "agent:intendora-replay",
                    }
                ],
            },
        },
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "kept_an_adopted_suggestion_with_the_line_that_takes_it": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": ["<id1>"], "links": [], "settings": {"setup_kept": ["centre"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id2>", "seq": 1, "kind": "changed"}, {"id": "<id3>", "seq": 2, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 0,
                "nodes": [
                    {
                        "node_id": "<id1>",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren alone to Cawsand",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 1,
                        "label": "Sail the Wren alone to Cawsand, Goal",
                    }
                ],
                "cells": [{"cell": "5-5", "node_id": "<id1>"}],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": None,
                        "setup_theme": None,
                    },
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    },
                },
            },
            "seq": 2,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "kept_an_adopted_suggestion_with_the_persons_own_words": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": ["<id1>"], "links": [], "settings": {"setup_kept": ["centre"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id2>", "seq": 1, "kind": "changed"}, {"id": "<id3>", "seq": 2, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 0,
                "nodes": [
                    {
                        "node_id": "<id1>",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren alone to Cawsand",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 1,
                        "label": "Sail the Wren alone to Cawsand, Goal",
                    }
                ],
                "cells": [{"cell": "5-5", "node_id": "<id1>"}],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": None,
                        "setup_theme": None,
                    },
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    },
                },
            },
            "seq": 2,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "kept_a_line_with_new_words": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": ["<id1>"], "links": [], "settings": {"setup_kept": ["centre"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id2>", "seq": 1, "kind": "changed"}, {"id": "<id3>", "seq": 2, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 0,
                "nodes": [
                    {
                        "node_id": "<id1>",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren alone to Cawsand",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 1,
                        "label": "Sail the Wren alone to Cawsand, Goal",
                    }
                ],
                "cells": [{"cell": "5-5", "node_id": "<id1>"}],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": None,
                        "setup_theme": None,
                    },
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    },
                },
            },
            "seq": 2,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "refused_a_line_for_a_draft_that_is_not_there": {
        "refused": {"code": "not_found", "rule": "no_such_draft", "path": "lines"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_a_line_naming_a_version_that_does_not_exist": {
        "refused": {"code": "refused", "rule": "that_version_does_not_exist", "path": "centre|1.3a|0"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_a_line_taking_a_suggestion_that_is_not_there": {
        "refused": {"code": "refused", "rule": "there_is_no_suggestion_here", "path": "centre|1.3a|0"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "kept_a_line_naming_a_version": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": ["<id1>"], "links": [], "settings": {"setup_kept": ["centre"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id2>", "seq": 1, "kind": "changed"}, {"id": "<id3>", "seq": 2, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 0,
                "nodes": [
                    {
                        "node_id": "<id1>",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren alone to Cawsand",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 1,
                        "label": "Sail the Wren alone to Cawsand, Goal",
                    }
                ],
                "cells": [{"cell": "5-5", "node_id": "<id1>"}],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": None,
                        "setup_theme": None,
                    },
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    },
                },
            },
            "seq": 2,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "kept_a_line_taking_a_suggestion_held_beside_the_value": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": ["<id1>"], "links": [], "settings": {"setup_kept": ["centre"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id2>", "seq": 1, "kind": "changed"}, {"id": "<id3>", "seq": 2, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 0,
                "nodes": [
                    {
                        "node_id": "<id1>",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren alone to Cawsand",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 1,
                        "label": "Sail the Wren alone to Cawsand, Goal",
                    }
                ],
                "cells": [{"cell": "5-5", "node_id": "<id1>"}],
                "header": {
                    "morning_strip": {
                        "yesterday_open": [],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": None,
                        "setup_theme": None,
                    },
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    },
                },
            },
            "seq": 2,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "dry_run_of_a_part_that_can_be_kept_writes_nothing": {
        "returned": {
            "ok": True,
            "result": {
                "kept": False,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": ["<id1>"], "links": [], "settings": {"setup_kept": ["centre"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
        },
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_a_part_that_is_already_kept": {
        "refused": {"code": "refused", "rule": "this_session_is_already_kept", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "refused_the_dry_run_of_a_part_that_is_already_kept": {
        "refused": {"code": "refused", "rule": "this_session_is_already_kept", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "kept_again_with_the_same_key_replays": {
        "returned": {
            "ok": True,
            "result": {"replayed": True},
            "events": [{"id": "<id1>", "seq": 2, "kind": "changed"}],
            "undo": None,
            "patch": {"base_seq": 2, "nodes": [], "cells": [], "header": {}},
            "seq": 2,
            "day": "2026-12-07",
        },
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren alone to Cawsand", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 2,
        },
    },
    "refused_the_same_key_for_another_part": {
        "refused": {"code": "refused", "rule": "this_key_was_used_for_another_command", "path": "idempotency_key"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", False, True],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [["centre|L.0|1", "parked"]],
            "events": 21,
        },
    },
    "refused_a_grid_that_does_not_exist": {
        "refused": {"code": "not_found", "rule": "no_such_node", "path": "centre"},
        "events_written": 0,
        "world": {
            "settings": None,
            "nodes": [],
            "live_links": 0,
            "drafts": [
                ["centre|1.1b|0", "open"],
                ["centre|1.1|0", "open"],
                ["centre|1.2|0", "open"],
                ["centre|1.3a|0", "open"],
                ["centre|1.4a|0", "open"],
                ["centre|1.4b|0", "open"],
                ["centre|1.8a|0", "open"],
                ["centre|1.8b|0", "open"],
                ["centre|2.1|0", "open"],
                ["centre|2.2|0", "open"],
                ["centre|2.6|0", "open"],
            ],
            "events": 0,
        },
    },
    "refused_two_modules_declare_the_same_part": {
        "refused": {"code": "refused", "rule": "a_session_is_kept_by_one_module", "path": "SESSIONS"},
        "events_written": 0,
        "world": {"settings": None, "nodes": [], "live_links": 0, "drafts": [], "events": 0},
    },
    "kept_through_a_copy_whose_modules_declare_different_parts": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "centre",
                "scope": "centre",
                "written": {"nodes": [], "links": [], "settings": {"setup_kept": ["centre"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 1, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 0,
                "nodes": [],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    }
                },
            },
            "seq": 1,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [],
            "live_links": 0,
            "drafts": [],
            "events": 1,
        },
    },
    "refused_a_part_before_the_parts_it_needs": {
        "refused": {"code": "refused", "rule": "this_part_needs_another_first", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", False, True],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [["centre|4.4|g-a", "open"], ["centre|4.7|0", "open"]],
            "events": 14,
        },
    },
    "kept_the_ring": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "ring",
                "scope": "centre",
                "written": {
                    "nodes": ["<id1>", "<id2>", "<id3>", "<id4>", "<id5>", "<id6>"],
                    "links": ["<id7>", "<id8>", "<id9>", "<id10>", "<id11>", "<id12>"],
                    "settings": {"setup_kept": ["centre", "ring"]},
                },
                "held_back": [],
                "parked": ["centre|L.0|1"],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [
                {"id": "<id13>", "seq": 9, "kind": "changed"},
                {"id": "<id14>", "seq": 10, "kind": "changed"},
                {"id": "<id15>", "seq": 11, "kind": "changed"},
                {"id": "<id16>", "seq": 12, "kind": "changed"},
                {"id": "<id17>", "seq": 13, "kind": "changed"},
                {"id": "<id18>", "seq": 14, "kind": "changed"},
                {"id": "<id19>", "seq": 15, "kind": "changed"},
                {"id": "<id20>", "seq": 16, "kind": "changed"},
                {"id": "<id21>", "seq": 17, "kind": "changed"},
                {"id": "<id22>", "seq": 18, "kind": "changed"},
                {"id": "<id23>", "seq": 19, "kind": "changed"},
                {"id": "<id24>", "seq": 20, "kind": "changed"},
                {"id": "<id25>", "seq": 21, "kind": "changed"},
            ],
            "undo": None,
            "patch": {
                "base_seq": 2,
                "nodes": [
                    {
                        "node_id": "<id6>",
                        "type": "goal",
                        "state": "parked",
                        "title": "A trailer and somewhere to launch from.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 20,
                        "label": "A trailer and somewhere to launch from., Goal",
                    },
                    {
                        "node_id": "<id5>",
                        "type": "goal",
                        "state": "parked",
                        "title": "Learn to sail a dinghy alone, including getting back in after a capsize.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 19,
                        "label": "Learn to sail a dinghy alone, including getting back in after a capsize., Goal",
                    },
                    {
                        "node_id": "<id4>",
                        "type": "goal",
                        "state": "parked",
                        "title": "New sails and rigging, fitted by me.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 18,
                        "label": "New sails and rigging, fitted by me., Goal",
                    },
                    {
                        "node_id": "<id2>",
                        "type": "goal",
                        "state": "parked",
                        "title": "Repair the hull: the two cracked planks and the transom.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 16,
                        "label": "Repair the hull: the two cracked planks and the transom., Goal",
                    },
                    {
                        "node_id": "<id3>",
                        "type": "goal",
                        "state": "parked",
                        "title": "Sanding and varnishing, inside and out.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 17,
                        "label": "Sanding and varnishing, inside and out., Goal",
                    },
                    {
                        "node_id": "<id1>",
                        "type": "goal",
                        "state": "parked",
                        "title": "relationships and community",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 15,
                        "label": "relationships and community, Goal",
                    },
                ],
                "cells": [
                    {"cell": "2-2", "node_id": "<id3>"},
                    {"cell": "2-5", "node_id": "<id2>"},
                    {"cell": "2-8", "node_id": "<id5>"},
                    {"cell": "4-4", "node_id": "<id3>"},
                    {"cell": "4-5", "node_id": "<id2>"},
                    {"cell": "4-6", "node_id": "<id5>"},
                    {"cell": "5-2", "node_id": "<id1>"},
                    {"cell": "5-4", "node_id": "<id1>"},
                    {"cell": "5-6", "node_id": "<id4>"},
                    {"cell": "5-8", "node_id": "<id4>"},
                    {"cell": "6-6", "node_id": "<id6>"},
                    {"cell": "8-8", "node_id": "<id6>"},
                ],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "start",
                        "label": "First sitting · 3 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id1>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair the hull: the two "
                                "cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id2>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id3>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id4>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn to sail a dinghy alone, "
                                "including getting back in after a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id5>",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "<id6>",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                        ],
                    }
                },
            },
            "seq": 21,
            "day": "2026-12-07",
        },
        "events_written": 19,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", False, True],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [["centre|L.0|1", "parked"]],
            "events": 21,
        },
    },
    "dry_run_of_the_ring": {
        "returned": {
            "ok": True,
            "result": {
                "kept": False,
                "session": "ring",
                "scope": "centre",
                "written": {
                    "nodes": ["<id1>", "<id2>", "<id3>", "<id4>", "<id5>", "<id6>"],
                    "links": ["<id7>", "<id8>", "<id9>", "<id10>", "<id11>", "<id12>"],
                    "settings": {"setup_kept": ["centre", "ring"]},
                },
                "held_back": [],
                "parked": ["centre|L.0|1"],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
        },
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [
                ["centre|4.1|1", "open"],
                ["centre|4.1|2", "open"],
                ["centre|4.1|3", "open"],
                ["centre|4.1|4", "open"],
                ["centre|4.1|5", "open"],
                ["centre|4.2|0", "open"],
                ["centre|4.3|new:4.1.1", "open"],
                ["centre|4.3|new:4.1.2", "open"],
                ["centre|4.3|new:4.1.3", "open"],
                ["centre|4.3|new:4.1.4", "open"],
                ["centre|4.3|new:4.1.5", "open"],
                ["centre|4.3|new:4.2.1", "open"],
                ["centre|4.6|0", "open"],
                ["centre|L.0|1", "parked"],
            ],
            "events": 2,
        },
    },
    "refused_the_ring_with_more_than_eight": {
        "refused": {"code": "refused", "rule": "an_inside_goal_names_a_related_goal", "path": "4.b1"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [["centre|4.2|0", "open"], ["centre|4.b1|0", "open"]],
            "events": 2,
        },
    },
    "kept_the_start": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "start",
                "scope": "centre",
                "written": {"nodes": ["g-a"], "links": [], "settings": {"setup_kept": ["centre", "ring", "start"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 15, "kind": "changed"}, {"id": "<id2>", "seq": 16, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [
                    {
                        "node_id": "g-a",
                        "type": "goal",
                        "state": "goal",
                        "title": "Repair the hull: the two cracked planks and the transom.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": [
                            "open_block",
                            "break_down",
                            "confirm_achieved",
                            "add_successor",
                            "details",
                            "why",
                            "history",
                        ],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 15,
                        "label": "Repair the hull: the two cracked planks and the transom., Goal",
                        "not_broken_down": True,
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "block",
                        "label": "First sitting · 4 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair the hull: the two "
                                "cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn to sail a dinghy "
                                "alone, including getting back in after a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair the hull: the two "
                                "cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · Repair the hull: "
                                "the two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                        ],
                    }
                },
            },
            "seq": 16,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [],
            "events": 16,
        },
    },
    "kept_a_block_for_a_goal": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "block",
                "scope": "g-a",
                "written": {
                    "nodes": ["<id1>", "<id2>", "<id3>", "<id4>", "<id5>"],
                    "links": ["<id6>", "<id7>", "<id8>", "<id9>"],
                    "settings": {"setup_kept": ["centre", "ring", "start", "block:g-a"]},
                },
                "held_back": [{"key": "g-a|5.3|1", "missing": "a date", "keys": ["g-a|5.3|1"]}],
                "parked": [
                    "g-a|5.r|new:5.3.1",
                    "g-a|5.1|2",
                    "g-a|5.2|new:5.1.2",
                    "g-a|5.1|3",
                    "g-a|5.2|new:5.1.3",
                    "g-a|5.r|new:5.1.3",
                    "g-a|5.1|4",
                    "g-a|5.2|new:5.1.4",
                    "g-a|5.r|new:5.1.4",
                    "g-a|5.1|6",
                    "g-a|5.2|new:5.1.6",
                ],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [
                {"id": "<id10>", "seq": 15, "kind": "changed"},
                {"id": "<id11>", "seq": 16, "kind": "changed"},
                {"id": "<id12>", "seq": 17, "kind": "changed"},
                {"id": "<id13>", "seq": 18, "kind": "changed"},
                {"id": "<id14>", "seq": 19, "kind": "changed"},
                {"id": "<id15>", "seq": 20, "kind": "changed"},
                {"id": "<id16>", "seq": 21, "kind": "changed"},
                {"id": "<id17>", "seq": 22, "kind": "changed"},
                {"id": "<id18>", "seq": 23, "kind": "changed"},
                {"id": "<id19>", "seq": 24, "kind": "changed"},
            ],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [
                    {
                        "node_id": "<id5>",
                        "type": "step",
                        "state": "active",
                        "title": "Ask Tom from the club to look at the transom",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 23,
                        "label": "Ask Tom from the club to look at the transom, Step, 0 of 1 today",
                    },
                    {
                        "node_id": "<id1>",
                        "type": "step",
                        "state": "active",
                        "title": "Clear the bench and plug in the heat gun to check it still works. Five minutes.",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 20,
                        "label": "Clear the bench and plug in the heat gun to check it still works. "
                        "Five minutes., Step, 0 of 1 today",
                    },
                    {
                        "node_id": "g-a",
                        "type": "goal",
                        "state": "goal",
                        "title": "Repair the hull: the two cracked planks and the transom.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": [
                            "open_block",
                            "break_down",
                            "confirm_achieved",
                            "add_successor",
                            "details",
                            "why",
                            "history",
                        ],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "Repair the hull: the two cracked planks and the transom., Goal",
                        "not_broken_down": False,
                    },
                    {
                        "node_id": "<id4>",
                        "type": "step",
                        "state": "active",
                        "title": "Strip the old varnish off the hull",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": True,
                        "goal_colour": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 22,
                        "label": "Strip the old varnish off the hull, Step, 0 of 1 today",
                    },
                    {
                        "node_id": "<id2>",
                        "type": "milestone",
                        "state": "milestone",
                        "title": "all the old varnish is off and every plank that needs replacing "
                        "has a chalk cross on it.",
                        "owner": "person",
                        "icon": "flag",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["confirm_achieved", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 21,
                        "label": "all the old varnish is off and every plank that needs replacing "
                        "has a chalk cross on it., Milestone",
                    },
                ],
                "cells": [
                    {"cell": "1-4", "node_id": "<id1>"},
                    {"cell": "1-5", "node_id": "<id2>"},
                    {"cell": "1-6", "node_id": "<id4>"},
                    {"cell": "2-6", "node_id": "<id5>"},
                ],
                "header": {
                    "nothing_scheduled": False,
                    "morning_strip": {
                        "yesterday_open": [],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": {
                            "node_id": "<id4>",
                            "title": "Strip the old varnish off the hull",
                            "minimum": None,
                        },
                        "setup_theme": None,
                    },
                    "setup": {
                        "complete": False,
                        "next_session": "routine",
                        "label": "First sitting · 5 of 6",
                        "drafts_waiting": [{"session": "block", "scope": "g-a", "count": 1}],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair the hull: "
                                "the two cracked planks and the transom.",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn to sail a "
                                "dinghy alone, including getting back in "
                                "after a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "routine",
                                "label": "First sitting · 5 of 6 · Repair the hull: "
                                "the two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair the hull: the "
                                "two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · Repair the "
                                "hull: the two cracked planks and the "
                                "transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                        ],
                    },
                },
            },
            "seq": 24,
            "day": "2026-12-07",
        },
        "events_written": 10,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start", "block:g-a"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
                [
                    ["Milestone", "Node"],
                    "all the old varnish is off and every plank that needs replacing has a chalk cross on it.",
                    None,
                    None,
                ],
                [
                    ["Milestone", "Node"],
                    "the two new planks are riveted in and the hull is fair to the hand.",
                    None,
                    None,
                ],
                [["Node", "Step"], "Ask Tom from the club to look at the transom", None, None],
                [
                    ["Node", "Step"],
                    "Clear the bench and plug in the heat gun to check it still works. Five minutes.",
                    None,
                    None,
                ],
                [["Node", "Step"], "Strip the old varnish off the hull", None, None],
            ],
            "live_links": 10,
            "drafts": [
                ["g-a|5.1|2", "parked"],
                ["g-a|5.1|3", "parked"],
                ["g-a|5.1|4", "parked"],
                ["g-a|5.1|6", "parked"],
                ["g-a|5.2|new:5.1.2", "parked"],
                ["g-a|5.2|new:5.1.3", "parked"],
                ["g-a|5.2|new:5.1.4", "parked"],
                ["g-a|5.2|new:5.1.6", "parked"],
                ["g-a|5.3|1", "open"],
                ["g-a|5.r|new:5.1.3", "parked"],
                ["g-a|5.r|new:5.1.4", "parked"],
                ["g-a|5.r|new:5.3.1", "parked"],
            ],
            "events": 24,
        },
    },
    "dry_run_of_a_block": {
        "returned": {
            "ok": True,
            "result": {
                "kept": False,
                "session": "block",
                "scope": "g-a",
                "written": {
                    "nodes": ["<id1>", "<id2>", "<id3>", "<id4>", "<id5>"],
                    "links": ["<id6>", "<id7>", "<id8>", "<id9>"],
                    "settings": {"setup_kept": ["centre", "ring", "start", "block:g-a"]},
                },
                "held_back": [{"key": "g-a|5.3|1", "missing": "a date", "keys": ["g-a|5.3|1"]}],
                "parked": [
                    "g-a|5.r|new:5.3.1",
                    "g-a|5.1|2",
                    "g-a|5.2|new:5.1.2",
                    "g-a|5.1|3",
                    "g-a|5.2|new:5.1.3",
                    "g-a|5.r|new:5.1.3",
                    "g-a|5.1|4",
                    "g-a|5.2|new:5.1.4",
                    "g-a|5.r|new:5.1.4",
                    "g-a|5.1|6",
                    "g-a|5.2|new:5.1.6",
                ],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
        },
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [
                ["g-a|5.1b|0", "open"],
                ["g-a|5.1|1", "open"],
                ["g-a|5.1|2", "open"],
                ["g-a|5.1|3", "open"],
                ["g-a|5.1|4", "open"],
                ["g-a|5.1|5", "open"],
                ["g-a|5.1|6", "open"],
                ["g-a|5.1|end", "open"],
                ["g-a|5.2|new:5.1.1", "open"],
                ["g-a|5.2|new:5.1.2", "open"],
                ["g-a|5.2|new:5.1.3", "open"],
                ["g-a|5.2|new:5.1.4", "open"],
                ["g-a|5.2|new:5.1.5", "open"],
                ["g-a|5.2|new:5.1.6", "open"],
                ["g-a|5.3|1", "open"],
                ["g-a|5.3|2", "open"],
                ["g-a|5.3|3", "open"],
                ["g-a|5.3|end", "open"],
                ["g-a|5.4|0", "open"],
                ["g-a|5.6|0", "open"],
                ["g-a|5.9|0", "open"],
                ["g-a|5.r|new:5.1.3", "open"],
                ["g-a|5.r|new:5.1.4", "open"],
                ["g-a|5.r|new:5.3.1", "open"],
                ["g-a|5.r|new:5.3.2", "open"],
                ["g-a|5.r|new:5.3.3", "open"],
                ["g-a|5.r|new:5.6.0", "open"],
            ],
            "events": 14,
        },
    },
    "refused_a_block_for_something_that_is_not_a_related_goal": {
        "refused": {"code": "refused", "rule": "this_part_needs_another_first", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [
                ["g-a|5.1b|0", "open"],
                ["g-a|5.1|1", "open"],
                ["g-a|5.1|2", "open"],
                ["g-a|5.1|3", "open"],
                ["g-a|5.1|4", "open"],
                ["g-a|5.1|5", "open"],
                ["g-a|5.1|6", "open"],
                ["g-a|5.1|end", "open"],
                ["g-a|5.2|new:5.1.1", "open"],
                ["g-a|5.2|new:5.1.2", "open"],
                ["g-a|5.2|new:5.1.3", "open"],
                ["g-a|5.2|new:5.1.4", "open"],
                ["g-a|5.2|new:5.1.5", "open"],
                ["g-a|5.2|new:5.1.6", "open"],
                ["g-a|5.3|1", "open"],
                ["g-a|5.3|2", "open"],
                ["g-a|5.3|3", "open"],
                ["g-a|5.3|end", "open"],
                ["g-a|5.4|0", "open"],
                ["g-a|5.6|0", "open"],
                ["g-a|5.9|0", "open"],
                ["g-a|5.r|new:5.1.3", "open"],
                ["g-a|5.r|new:5.1.4", "open"],
                ["g-a|5.r|new:5.3.1", "open"],
                ["g-a|5.r|new:5.3.2", "open"],
                ["g-a|5.r|new:5.3.3", "open"],
                ["g-a|5.r|new:5.6.0", "open"],
            ],
            "events": 14,
        },
    },
    "refused_a_block_with_no_scope_names_the_centre": {
        "refused": {"code": "refused", "rule": "this_part_needs_another_first", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [
                ["g-a|5.1b|0", "open"],
                ["g-a|5.1|1", "open"],
                ["g-a|5.1|2", "open"],
                ["g-a|5.1|3", "open"],
                ["g-a|5.1|4", "open"],
                ["g-a|5.1|5", "open"],
                ["g-a|5.1|6", "open"],
                ["g-a|5.1|end", "open"],
                ["g-a|5.2|new:5.1.1", "open"],
                ["g-a|5.2|new:5.1.2", "open"],
                ["g-a|5.2|new:5.1.3", "open"],
                ["g-a|5.2|new:5.1.4", "open"],
                ["g-a|5.2|new:5.1.5", "open"],
                ["g-a|5.2|new:5.1.6", "open"],
                ["g-a|5.3|1", "open"],
                ["g-a|5.3|2", "open"],
                ["g-a|5.3|3", "open"],
                ["g-a|5.3|end", "open"],
                ["g-a|5.4|0", "open"],
                ["g-a|5.6|0", "open"],
                ["g-a|5.9|0", "open"],
                ["g-a|5.r|new:5.1.3", "open"],
                ["g-a|5.r|new:5.1.4", "open"],
                ["g-a|5.r|new:5.3.1", "open"],
                ["g-a|5.r|new:5.3.2", "open"],
                ["g-a|5.r|new:5.3.3", "open"],
                ["g-a|5.r|new:5.6.0", "open"],
            ],
            "events": 14,
        },
    },
    "refused_a_routine_before_its_block": {
        "refused": {"code": "refused", "rule": "this_part_needs_another_first", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [
                ["g-a|5.1|3", "parked"],
                ["g-a|5.1|4", "parked"],
                ["g-a|5.2|new:5.1.3", "parked"],
                ["g-a|5.2|new:5.1.4", "parked"],
                ["g-a|5.r|new:5.1.3", "parked"],
                ["g-a|5.r|new:5.1.4", "parked"],
                ["g-a|6.1|0", "open"],
                ["g-a|6.3|draft:g-a|5.1|3", "open"],
                ["g-a|6.3|draft:g-a|5.1|4", "open"],
                ["g-a|6.4|draft:g-a|5.1|3", "open"],
                ["g-a|6.4|draft:g-a|5.1|4", "open"],
                ["g-a|6.5a|draft:g-a|5.1|3", "open"],
                ["g-a|6.5a|draft:g-a|5.1|4", "open"],
                ["g-a|6.5b|draft:g-a|5.1|3", "open"],
                ["g-a|6.5b|draft:g-a|5.1|4", "open"],
                ["g-a|6.9|0", "open"],
            ],
            "events": 14,
        },
    },
    "kept_a_routine_after_its_block": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "routine",
                "scope": "g-a",
                "written": {
                    "nodes": ["<id1>", "<id2>", "<id3>", "<id4>"],
                    "links": ["<id5>", "<id6>", "<id7>", "<id8>"],
                    "settings": {"setup_kept": ["centre", "ring", "start", "block:g-a", "routine:g-a"]},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [
                    {
                        "key": "creates|weekly_review",
                        "text": "Keeps the plan true to what is happening",
                        "source": "suggested:system",
                    },
                    {
                        "key": "creates|monthly_revision",
                        "text": "Keeps the plan true to what is happening",
                        "source": "suggested:system",
                    },
                ],
                "waiting_in_app": [],
            },
            "events": [
                {"id": "<id9>", "seq": 17, "kind": "changed"},
                {"id": "<id10>", "seq": 18, "kind": "changed"},
                {"id": "<id11>", "seq": 19, "kind": "changed"},
                {"id": "<id12>", "seq": 20, "kind": "changed"},
                {"id": "<id13>", "seq": 21, "kind": "changed"},
                {"id": "<id14>", "seq": 22, "kind": "changed"},
                {"id": "<id15>", "seq": 23, "kind": "changed"},
                {"id": "<id16>", "seq": 24, "kind": "changed"},
                {"id": "<id17>", "seq": 25, "kind": "changed"},
            ],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [
                    {
                        "node_id": "<id2>",
                        "type": "habit",
                        "state": "resting",
                        "title": "Check the planks with the moisture meter every Sunday",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["plan_for_today", "do_it_anyway", "done_yesterday", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 22,
                        "label": "Check the planks with the moisture meter every Sunday, Habit",
                    },
                    {
                        "node_id": "<id1>",
                        "type": "habit",
                        "state": "active",
                        "title": "Fifteen minutes in the shed after work",
                        "owner": "person",
                        "icon": "repeat",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [{"name": "any time in the evening", "status": "pending"}],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": "Open the shed and do five minutes.",
                        "suggested_next": True,
                        "goal_colour": None,
                        "actions": ["done", "skip_time_slot", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 21,
                        "label": "Fifteen minutes in the shed after work, Habit, 0 of 1 "
                        "today, any time in the evening pending",
                    },
                ],
                "cells": [{"cell": "1-4", "node_id": "<id1>"}, {"cell": "1-5", "node_id": "<id2>"}],
                "header": {
                    "nothing_scheduled": False,
                    "morning_strip": {
                        "yesterday_open": [
                            {"node_id": "<id2>", "title": "Check the planks with the moisture meter every Sunday"}
                        ],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": {
                            "node_id": "<id1>",
                            "title": "Fifteen minutes in the shed after work",
                            "minimum": "Open the shed and do five minutes.",
                        },
                        "setup_theme": None,
                    },
                    "review_due_today": [{"node_id": "<id4>", "title": "Monthly revision", "role": "monthly_revision"}],
                    "setup": {
                        "complete": False,
                        "next_session": "another-goal",
                        "label": "Another goal?",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair the "
                                "hull: the two cracked planks and the "
                                "transom.",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn to "
                                "sail a dinghy alone, including "
                                "getting back in after a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "routine",
                                "label": "First sitting · 5 of 6 · Repair the "
                                "hull: the two cracked planks and the "
                                "transom.",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "another-goal",
                                "label": "Another goal?",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "first-day",
                                "label": "First sitting · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "routine-after-a-week",
                                "label": "First weekly review · 3 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair the "
                                "hull: the two cracked planks and the "
                                "transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · "
                                "Repair the hull: the two cracked "
                                "planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "quiet-day",
                                "label": "After a quiet day",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                        ],
                    },
                },
            },
            "seq": 25,
            "day": "2026-12-07",
        },
        "events_written": 11,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start", "block:g-a", "routine:g-a"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
                [["Habit", "Node"], "Check the planks with the moisture meter every Sunday", None, None],
                [["Habit", "Node"], "Fifteen minutes in the shed after work", None, None],
                [["Habit", "Node"], "Monthly revision", None, None],
                [["Habit", "Node"], "Weekly review", None, None],
            ],
            "live_links": 10,
            "drafts": [],
            "events": 25,
        },
    },
    "kept_after_this_goal": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "after-this-goal",
                "scope": "g-a",
                "written": {
                    "nodes": [],
                    "links": [],
                    "settings": {"setup_kept": ["centre", "ring", "start", "after-this-goal:g-a"]},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 15, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "block",
                        "label": "First sitting · 4 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair the hull: the "
                                "two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn to sail a dinghy "
                                "alone, including getting back in after a "
                                "capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair the hull: the two "
                                "cracked planks and the transom.",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · Repair the "
                                "hull: the two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                        ],
                    }
                },
            },
            "seq": 15,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start", "after-this-goal:g-a"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [],
            "events": 15,
        },
    },
    "kept_next_step_unclear": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "next-step-unclear",
                "scope": "g-a",
                "written": {
                    "nodes": ["<id1>"],
                    "links": ["<id2>"],
                    "settings": {"setup_kept": ["centre", "ring", "start", "next-step-unclear:g-a"]},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [
                {"id": "<id3>", "seq": 21, "kind": "changed"},
                {"id": "<id4>", "seq": 22, "kind": "changed"},
                {"id": "<id5>", "seq": 23, "kind": "changed"},
            ],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [
                    {
                        "node_id": "<id1>",
                        "type": "step",
                        "state": "active",
                        "title": "I don't know if the transom's oak is rotten inside or just stained.",
                        "owner": "person",
                        "icon": "check",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["done", "skip", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 22,
                        "label": "I don't know if the transom's oak is rotten inside or just "
                        "stained., Step, 0 of 1 today",
                    },
                    {
                        "node_id": "g-a",
                        "type": "goal",
                        "state": "goal",
                        "title": "Repair the hull: the two cracked planks and the transom.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": [
                            "open_block",
                            "break_down",
                            "confirm_achieved",
                            "add_successor",
                            "details",
                            "why",
                            "history",
                        ],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 0,
                        "label": "Repair the hull: the two cracked planks and the transom., Goal",
                        "not_broken_down": False,
                    },
                    {
                        "node_id": "<id6>",
                        "type": "quest",
                        "state": "active",
                        "title": "Replace the two cracked planks on the port side",
                        "owner": "person",
                        "icon": "list-numbers",
                        "image": None,
                        "priority": "n",
                        "target": 1,
                        "done_today": 0,
                        "level": 0.0,
                        "badge": "0/1",
                        "time_slots": [],
                        "next_step": {"node_id": "<id7>", "title": "order the larch"},
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": True,
                        "goal_colour": None,
                        "actions": ["done", "mark_delivered", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 20,
                        "label": "Replace the two cracked planks on the port side, Quest, 0 of 1 today",
                    },
                ],
                "cells": [{"cell": "1-4", "node_id": "<id6>"}, {"cell": "1-5", "node_id": "<id1>"}],
                "header": {
                    "nothing_scheduled": False,
                    "morning_strip": {
                        "yesterday_open": [],
                        "morning_sentence": None,
                        "grid_time_and_place": None,
                        "first_today": {
                            "node_id": "<id6>",
                            "title": "Replace the two cracked planks on the port side",
                            "minimum": None,
                        },
                        "setup_theme": None,
                    },
                    "setup": {
                        "complete": False,
                        "next_session": "block",
                        "label": "First sitting · 4 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair the hull: the "
                                "two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn to sail a "
                                "dinghy alone, including getting back in after "
                                "a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair the hull: the "
                                "two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · Repair the "
                                "hull: the two cracked planks and the transom.",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                                "scope": "g-a",
                            },
                        ],
                    },
                },
            },
            "seq": 23,
            "day": "2026-12-07",
        },
        "events_written": 9,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start", "next-step-unclear:g-a"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
                [["Node", "Quest"], "Replace the two cracked planks on the port side", None, None],
                [["Node", "Step"], "I don't know if the transom's oak is rotten inside or just stained.", None, None],
                [["Node", "Step"], "order the larch", None, None],
                [["Node", "Step"], "rivet it", None, None],
                [["Node", "Step"], "steam and fit the first plank", None, None],
                [["Node", "Step"], "then the second one", None, None],
            ],
            "live_links": 8,
            "drafts": [],
            "events": 23,
        },
    },
    "kept_a_part_that_is_not_for_a_goal_with_a_scope_sent": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "ring",
                "scope": "g-a",
                "written": {"nodes": [], "links": [], "settings": {"setup_kept": ["centre", "ring"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 3, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 2,
                "nodes": [],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "start",
                        "label": "First sitting · 3 of 6",
                        "drafts_waiting": [{"session": "ring", "scope": "centre", "count": 13}],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                        ],
                    }
                },
            },
            "seq": 3,
            "day": "2026-12-07",
        },
        "events_written": 1,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [
                ["centre|4.1|1", "open"],
                ["centre|4.1|2", "open"],
                ["centre|4.1|3", "open"],
                ["centre|4.1|4", "open"],
                ["centre|4.1|5", "open"],
                ["centre|4.2|0", "open"],
                ["centre|4.3|new:4.1.1", "open"],
                ["centre|4.3|new:4.1.2", "open"],
                ["centre|4.3|new:4.1.3", "open"],
                ["centre|4.3|new:4.1.4", "open"],
                ["centre|4.3|new:4.1.5", "open"],
                ["centre|4.3|new:4.2.1", "open"],
                ["centre|4.6|0", "open"],
                ["centre|L.0|1", "parked"],
            ],
            "events": 3,
        },
    },
    "refused_the_second_run_of_the_ring_check_before_the_first": {
        "refused": {"code": "refused", "rule": "this_part_needs_another_first", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [["centre|4.10|1", "open"], ["centre|4.10|end", "open"], ["centre|4.3|new:4.10.1", "open"]],
            "events": 14,
        },
    },
    "kept_the_next_goals": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "next-goals",
                "scope": "centre",
                "written": {
                    "nodes": ["g-f"],
                    "links": [],
                    "settings": {"setup_kept": ["centre", "ring", "start", "next-goals"]},
                },
                "held_back": [{"key": "centre|4.4|g-d", "missing": "a test of done or the ongoing mark", "keys": []}],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 15, "kind": "changed"}, {"id": "<id2>", "seq": 16, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [
                    {
                        "node_id": "g-f",
                        "type": "goal",
                        "state": "goal",
                        "title": "relationships and community",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": [
                            "open_block",
                            "break_down",
                            "confirm_achieved",
                            "add_successor",
                            "details",
                            "why",
                            "history",
                        ],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 15,
                        "label": "relationships and community, Goal",
                        "not_broken_down": True,
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "block",
                        "label": "First sitting · 4 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair the hull: the "
                                "two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn to sail a dinghy "
                                "alone, including getting back in after a "
                                "capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair the hull: the two "
                                "cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · Repair the "
                                "hull: the two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                        ],
                    }
                },
            },
            "seq": 16,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start", "next-goals"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", True, False],
            ],
            "live_links": 6,
            "drafts": [],
            "events": 16,
        },
    },
    "kept_the_next_goals_with_five_live": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "next-goals",
                "scope": "centre",
                "written": {
                    "nodes": ["g-f", "g-c"],
                    "links": [],
                    "settings": {"setup_kept": ["centre", "ring", "start", "next-goals"]},
                },
                "held_back": [
                    {"key": "centre|4.4|g-d", "missing": "a test of done or the ongoing mark", "keys": []},
                    {
                        "key": "centre|4.4|g-e",
                        "missing": "a test of done or the ongoing mark",
                        "keys": ["centre|4.4|g-e"],
                    },
                ],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [
                {"id": "<id1>", "seq": 15, "kind": "changed"},
                {"id": "<id2>", "seq": 16, "kind": "changed"},
                {"id": "<id3>", "seq": 17, "kind": "changed"},
            ],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [
                    {
                        "node_id": "g-c",
                        "type": "goal",
                        "state": "goal",
                        "title": "New sails and rigging, fitted by me.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": [
                            "open_block",
                            "break_down",
                            "confirm_achieved",
                            "add_successor",
                            "details",
                            "why",
                            "history",
                        ],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 16,
                        "label": "New sails and rigging, fitted by me., Goal",
                        "not_broken_down": True,
                    },
                    {
                        "node_id": "g-f",
                        "type": "goal",
                        "state": "goal",
                        "title": "relationships and community",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": [
                            "open_block",
                            "break_down",
                            "confirm_achieved",
                            "add_successor",
                            "details",
                            "why",
                            "history",
                        ],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 15,
                        "label": "relationships and community, Goal",
                        "not_broken_down": True,
                    },
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "block",
                        "label": "First sitting · 4 of 6",
                        "drafts_waiting": [{"session": "next-goals", "scope": "centre", "count": 1}],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair "
                                "the hull: the two cracked planks "
                                "and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn to "
                                "sail a dinghy alone, including "
                                "getting back in after a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair the "
                                "hull: the two cracked planks and "
                                "the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · "
                                "Repair the hull: the two cracked "
                                "planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                        ],
                    }
                },
            },
            "seq": 17,
            "day": "2026-12-07",
        },
        "events_written": 3,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start", "next-goals"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", True, False],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", True, False],
            ],
            "live_links": 6,
            "drafts": [["centre|4.4|g-e", "open"]],
            "events": 17,
        },
    },
    "kept_what_waits": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "what-waits",
                "scope": "centre",
                "written": {
                    "nodes": ["g-b"],
                    "links": [],
                    "settings": {"setup_kept": ["centre", "ring", "start", "what-waits"]},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 15, "kind": "changed"}, {"id": "<id2>", "seq": 16, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [
                    {
                        "node_id": "g-b",
                        "type": "goal",
                        "state": "parked",
                        "title": "Sanding and varnishing, inside and out.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 15,
                        "label": "Sanding and varnishing, inside and out., Goal",
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "block",
                        "label": "First sitting · 4 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair the hull: the two "
                                "cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn to sail a dinghy "
                                "alone, including getting back in after a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair the hull: the two "
                                "cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear · Repair the hull: "
                                "the two cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                        ],
                    }
                },
            },
            "seq": 16,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start", "what-waits"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [],
            "events": 16,
        },
    },
    "kept_the_first_run_of_the_ring_check": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "ring-check",
                "scope": "1",
                "written": {
                    "nodes": ["g-e"],
                    "links": [],
                    "settings": {"setup_kept": ["centre", "ring", "start", "ring-check:1"]},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 15, "kind": "changed"}, {"id": "<id2>", "seq": 16, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [
                    {
                        "node_id": "g-e",
                        "type": "goal",
                        "state": "parked",
                        "title": "A trailer and a space in the club's dinghy park",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "add_successor", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 15,
                        "label": "A trailer and a space in the club's dinghy park, Goal",
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "block",
                        "label": "First sitting · 4 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair "
                                "the hull: the two cracked "
                                "planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn "
                                "to sail a dinghy alone, "
                                "including getting back in after "
                                "a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and a space in the club's dinghy park",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "2",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair "
                                "the hull: the two cracked "
                                "planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear "
                                "· Repair the hull: the two "
                                "cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                        ],
                    }
                },
            },
            "seq": 16,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start", "ring-check:1"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and a space in the club's dinghy park", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    False,
                    True,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [],
            "events": 16,
        },
    },
    "kept_the_month_choice_with_no_change": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "month-choice",
                "scope": "centre",
                "written": {
                    "nodes": ["g-a"],
                    "links": [],
                    "settings": {"setup_kept": ["centre", "ring", "start", "month-choice"]},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 15, "kind": "changed"}, {"id": "<id2>", "seq": 16, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 14,
                "nodes": [
                    {
                        "node_id": "g-a",
                        "type": "goal",
                        "state": "goal",
                        "title": "Repair the hull: the two cracked planks and the transom.",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": [
                            "open_block",
                            "break_down",
                            "confirm_achieved",
                            "add_successor",
                            "details",
                            "why",
                            "history",
                        ],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 15,
                        "label": "Repair the hull: the two cracked planks and the transom., Goal",
                        "not_broken_down": True,
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "block",
                        "label": "First sitting · 4 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "start",
                                "label": "First sitting · 3 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · relationships and community",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-f",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Repair "
                                "the hull: the two cracked "
                                "planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Sanding and varnishing, inside and out.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-b",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · New sails and rigging, fitted by me.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-c",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · Learn "
                                "to sail a dinghy alone, "
                                "including getting back in after "
                                "a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "block",
                                "label": "First sitting · 4 of 6 · A trailer and somewhere to launch from.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-e",
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "ring-check",
                                "label": "First weekly review · 4 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "1",
                            },
                            {
                                "id": "next-goals",
                                "label": "First weekly review · 5 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "what-waits",
                                "label": "First weekly review · 6 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Repair "
                                "the hull: the two cracked "
                                "planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "after-this-goal",
                                "label": "After [related goal] · Learn to "
                                "sail a dinghy alone, including "
                                "getting back in after a "
                                "capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                            {
                                "id": "month-choice",
                                "label": "First monthly revision · 2 of 3",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear "
                                "· Repair the hull: the two "
                                "cracked planks and the transom.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-a",
                            },
                            {
                                "id": "next-step-unclear",
                                "label": "When the next step is not clear "
                                "· Learn to sail a dinghy alone, "
                                "including getting back in after "
                                "a capsize.",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                                "scope": "g-d",
                            },
                        ],
                    }
                },
            },
            "seq": 16,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "ring", "start", "month-choice"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "A trailer and somewhere to launch from.", False, True],
                [
                    ["Goal", "Node"],
                    "Learn to sail a dinghy alone, including getting back in after a capsize.",
                    True,
                    False,
                ],
                [["Goal", "Node"], "New sails and rigging, fitted by me.", False, True],
                [["Goal", "Node"], "Repair the hull: the two cracked planks and the transom.", True, False],
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Goal", "Node"], "Sanding and varnishing, inside and out.", False, True],
                [["Goal", "Node"], "relationships and community", False, True],
            ],
            "live_links": 6,
            "drafts": [],
            "events": 16,
        },
    },
    "kept_the_look_back": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "morning-1",
                "scope": "centre",
                "written": {"nodes": ["g-centre"], "links": [], "settings": {"setup_kept": ["centre", "morning-1"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 3, "kind": "changed"}, {"id": "<id2>", "seq": 4, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 2,
                "nodes": [
                    {
                        "node_id": "g-centre",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren across the Sound",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 3,
                        "label": "Sail the Wren across the Sound, Goal",
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    }
                },
            },
            "seq": 4,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "morning-1"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 4,
        },
    },
    "kept_the_setback": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "morning-2",
                "scope": "centre",
                "written": {
                    "nodes": ["g-centre"],
                    "links": [],
                    "settings": {"setup_kept": ["centre", "morning-2"], "revisit_at_first_monthly": ["3.4"]},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 3, "kind": "changed"}, {"id": "<id2>", "seq": 4, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 2,
                "nodes": [
                    {
                        "node_id": "g-centre",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren across the Sound",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 3,
                        "label": "Sail the Wren across the Sound, Goal",
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    },
                    "revisit": [
                        {
                            "question": "3.4",
                            "text": "Look at what happened. Which parts were in your control, and "
                            "which were not? For the ones that were, what will you "
                            "change?",
                            "session": "morning-2",
                            "scope": "centre",
                        }
                    ],
                },
            },
            "seq": 4,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "revisit_at_first_monthly": ["3.4"],
                "setup_kept": ["centre", "morning-2"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 4,
        },
    },
    "kept_the_why_for_others": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "morning-3",
                "scope": "centre",
                "written": {"nodes": ["g-centre"], "links": [], "settings": {"setup_kept": ["centre", "morning-3"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 3, "kind": "changed"}, {"id": "<id2>", "seq": 4, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 2,
                "nodes": [
                    {
                        "node_id": "g-centre",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren across the Sound",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 3,
                        "label": "Sail the Wren across the Sound, Goal",
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    }
                },
            },
            "seq": 4,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "morning-3"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 4,
        },
    },
    "kept_the_cost_and_the_obstacles": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "cost-and-obstacles",
                "scope": "centre",
                "written": {
                    "nodes": ["g-centre"],
                    "links": [],
                    "settings": {"setup_kept": ["centre", "cost-and-obstacles"], "revisit_at_first_monthly": ["2.7b"]},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 3, "kind": "changed"}, {"id": "<id2>", "seq": 4, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 2,
                "nodes": [
                    {
                        "node_id": "g-centre",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren across the Sound",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 3,
                        "label": "Sail the Wren across the Sound, Goal",
                    }
                ],
                "cells": [],
                "header": {
                    "obstacle_plans": [
                        {
                            "when": "the garage is too cold to work",
                            "i_will": "put the heater lamp on and do fifteen minutes of small jobs anyway",
                        },
                        {
                            "when": "I'm stuck on a repair for more than a week",
                            "i_will": "ring Tom at the club and ask him to come and look",
                        },
                        {
                            "when": "I'm offered a Saturday shift",
                            "i_will": "say no unless it's a real emergency at work",
                        },
                    ],
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "<id3>",
                                "label": "First weekly review · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    },
                    "revisit": [
                        {
                            "question": "2.7b",
                            "text": "Knowing that, do you still choose it?",
                            "session": "cost-and-obstacles",
                            "scope": "centre",
                        }
                    ],
                },
            },
            "seq": 4,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "revisit_at_first_monthly": ["2.7b"],
                "setup_kept": ["centre", "cost-and-obstacles"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 4,
        },
    },
    "refused_how_possible_before_the_obstacles": {
        "refused": {"code": "refused", "rule": "this_part_needs_another_first", "path": "session"},
        "events_written": 0,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [
                ["centre|1.6a|0", "open"],
                ["centre|1.7|0", "open"],
                ["centre|3.9b|0", "open"],
                ["centre|3.9|0", "open"],
            ],
            "events": 2,
        },
    },
    "kept_how_possible_after_the_obstacles": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "<id1>",
                "scope": "centre",
                "written": {
                    "nodes": ["g-centre"],
                    "links": [],
                    "settings": {"setup_kept": ["centre", "cost-and-obstacles", "<id1>"]},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id2>", "seq": 5, "kind": "changed"}, {"id": "<id3>", "seq": 6, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 4,
                "nodes": [
                    {
                        "node_id": "g-centre",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren across the Sound",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 5,
                        "label": "Sail the Wren across the Sound, Goal",
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "<id1>",
                                "label": "First weekly review · 2 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    }
                },
            },
            "seq": 6,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "revisit_at_first_monthly": ["2.7b"],
                "setup_kept": ["centre", "cost-and-obstacles", "<id1>"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 6,
        },
    },
    "kept_two_weeks_in": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "two-weeks-in",
                "scope": "centre",
                "written": {"nodes": ["g-centre"], "links": [], "settings": {"setup_kept": ["centre", "two-weeks-in"]}},
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [{"id": "<id1>", "seq": 3, "kind": "changed"}, {"id": "<id2>", "seq": 4, "kind": "changed"}],
            "undo": None,
            "patch": {
                "base_seq": 2,
                "nodes": [
                    {
                        "node_id": "g-centre",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren across the Sound",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 3,
                        "label": "Sail the Wren across the Sound, Goal",
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": True,
                            },
                        ],
                    }
                },
            },
            "seq": 4,
            "day": "2026-12-07",
        },
        "events_written": 2,
        "world": {
            "settings": {
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "two-weeks-in"],
                "time_zone": "Europe/London",
            },
            "nodes": [[["Goal", "Node"], "Sail the Wren across the Sound", None, None]],
            "live_links": 0,
            "drafts": [],
            "events": 4,
        },
    },
    "kept_the_help": {
        "returned": {
            "ok": True,
            "result": {
                "kept": True,
                "session": "help",
                "scope": "centre",
                "written": {
                    "nodes": ["<id1>", "g-centre"],
                    "links": ["<id2>"],
                    "settings": {"setup_kept": ["centre", "help"], "agent_company": "weekly_review"},
                },
                "held_back": [],
                "parked": [],
                "proposed_reasons": [],
                "waiting_in_app": [],
            },
            "events": [
                {"id": "<id3>", "seq": 3, "kind": "changed"},
                {"id": "<id4>", "seq": 4, "kind": "changed"},
                {"id": "<id5>", "seq": 5, "kind": "changed"},
                {"id": "<id6>", "seq": 6, "kind": "changed"},
            ],
            "undo": None,
            "patch": {
                "base_seq": 2,
                "nodes": [
                    {
                        "node_id": "g-centre",
                        "type": "goal",
                        "state": "centre",
                        "title": "Sail the Wren across the Sound",
                        "owner": "person",
                        "icon": "target",
                        "image": None,
                        "priority": "n",
                        "target": 0,
                        "done_today": 0,
                        "level": 0,
                        "badge": "0 due",
                        "time_slots": [],
                        "next_step": None,
                        "ready": False,
                        "waiting_ack": False,
                        "through_ai": False,
                        "ai_name": None,
                        "even_just": None,
                        "suggested_next": False,
                        "goal_colour": None,
                        "actions": ["open_block", "confirm_achieved", "details", "why", "history"],
                        "undo_event_id": None,
                        "ack_event_id": None,
                        "seq": 4,
                        "label": "Sail the Wren across the Sound, Goal",
                    }
                ],
                "cells": [],
                "header": {
                    "setup": {
                        "complete": False,
                        "next_session": "ring",
                        "label": "First sitting · 2 of 6",
                        "drafts_waiting": [],
                        "parts": [
                            {
                                "id": "centre",
                                "label": "First sitting · 1 of 6",
                                "offered": False,
                                "kept": True,
                                "optional": False,
                            },
                            {
                                "id": "ring",
                                "label": "First sitting · 2 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-1",
                                "label": "Morning · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-2",
                                "label": "Morning · 2 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "morning-3",
                                "label": "Morning · 3 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "cost-and-obstacles",
                                "label": "First weekly review · 1 of 6",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "two-weeks-in",
                                "label": "Second weekly review · 1 of 3",
                                "offered": True,
                                "kept": False,
                                "optional": False,
                            },
                            {
                                "id": "help",
                                "label": "Second weekly review · 2 of 3",
                                "offered": False,
                                "kept": True,
                                "optional": True,
                            },
                        ],
                    }
                },
            },
            "seq": 6,
            "day": "2026-12-07",
        },
        "events_written": 4,
        "world": {
            "settings": {
                "agent_company": "weekly_review",
                "day_start": "04:00",
                "key": "settings",
                "setup_kept": ["centre", "help"],
                "time_zone": "Europe/London",
            },
            "nodes": [
                [["Goal", "Node"], "Sail the Wren across the Sound", None, None],
                [["Node", "Step"], "Ask Tom to look at my plank list on the first Sunday in January.", None, None],
            ],
            "live_links": 1,
            "drafts": [],
            "events": 6,
        },
    },
}

RULES = [
    "a_check_waits_in_the_app",
    "a_session_is_kept_by_one_module",
    "a_suggested_answer_waits_for_you",
    "a_time_zone_is_a_known_name",
    "keeping_happens_in_the_app",
    "no_such_draft",
    "no_such_session",
    "that_version_does_not_exist",
    "the_first_keep_needs_a_time_zone",
    "the_lines_are_a_list_of_objects",
    "there_is_no_suggestion_here",
    "this_session_cannot_be_kept_yet",
    "this_session_is_already_kept",
]
# END RECORDED


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_answer_is_the_one_recorded(name, tmp_path):
    assert name in EXPECTED, "record the answers: uv run python tests/service/characterise_record.py keep_session"
    assert run(name, tmp_path) == EXPECTED[name]


def test_every_case_is_recorded_and_no_other():
    assert set(EXPECTED) == set(CASES)


def test_the_cases_hold_both_refusals_and_successes():
    refused = [n for n, a in EXPECTED.items() if "refused" in a]
    returned = [n for n, a in EXPECTED.items() if "returned" in a]
    assert len(refused) >= 15 and len(returned) >= 15
    assert all(EXPECTED[n]["events_written"] == 0 for n in refused), "a refusal writes nothing"


def test_every_refusal_the_function_can_name_is_reached_by_a_case():
    assert RULES, "record the answers first"
    assert unreached(RULES, rules_answered(EXPECTED), UNREACHED) == set()
