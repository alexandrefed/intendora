"""Slice 5a-position: any part opens when its `needs` hold, only the optional one is passed, and the setup completes by the part that ends it. Written by the tester; the builder never edits tests/.

Pins N20 (`open_session` and `read_session_script` of a part follow its `needs`, at any time, whatever its moment says; refused with
`this_part_needs_another_first` naming what is missing in the file's words), N12 (`skip_session` accepts the part with `optional: true` and no other),
N1 (a repeated part's key is `<part id>:<scope>`, `ring-check` keys its two runs `ring-check:1` and `ring-check:2`), N2's end (the setup is complete when
`first-day` has been opened and today's four tests hold), the refusal that a part for one goal names it, and N11 at start-up. Each refusal has its twin.

Names the builder must implement (all exist; their behaviour changes):

    intendora.ops.setup_write.open_session(store, body, *, actor, via, now=None, connection=None, centre=None)
        body {session: part id, scope?}; returns {ok, result: {opened: bool, position}}; records `<part>` or `<part>:<scope>` once in Settings.setup_opened
        rule ids   no_such_session, this_part_needs_another_first (new, N20), a_part_for_a_goal_names_its_goal (new; was session_5_names_its_goal)
    intendora.ops.setup_write.skip_session(store, body, *, actor, via, ...)   rule id only_an_optional_part_is_passed (new; was a_session_other_than_7_cannot_be_skipped)
    intendora.ops.setup_write.check_complete(tx, ctx)   writes `setup_complete_on` once, the first time the part `first-day` is opened and the four tests hold
    intendora.web.routes.setup.START_CHECKS          the one start check also catches a trigger name the service does not know (N11)

Choices of the tester (the brief left them open):
  * For a part that runs per moment (`ring-check`), `scope` is the run: "1" or "2". For a part per goal, `scope` is the goal's id.
  * The message of this_part_needs_another_first holds the `why` the file gives for that part's `needs`.
  * A part is "kept" for `needs` when any key `<id>` or `<id>:<scope>` is in `setup_kept`; `kept_same_scope` asks for the same scope.
  * `exists: habit` and `exists: parked_related_goal` are read from the store (the day grid has Habits and the parked goal `g-park`).
"""

import pytest
from support_record_and_patch import NOW_MON, NOW_TUE
from support_setup_drafts_and_tools import ScriptSwap, completion_grid, open_, refuse, settings_of, skip
from support_setup_position import AI, V2, kept, loaded, set_settings

from conftest import DEMO, mod
from intendora.ops import OpError  # noqa: F401
from script_v2_walk import part as part_of


@pytest.fixture
def store(tmp_path):
    s = loaded(tmp_path)
    yield s
    s.close()


@pytest.fixture
def swap():
    s = ScriptSwap()
    yield s
    s.restore()


def why(part_id):
    return part_of(V2, part_id)["needs"]["why"]


def opened(store):
    return {str(k) for k in (settings_of(store) or {}).get("setup_opened") or []}


# ---------------------------------------------------------------- N20: a part opens whenever its needs hold
def test_a_part_whose_needs_hold_opens_on_day_0_whatever_its_moment_says_and_is_recorded_once(store):
    kept(store, "centre")
    assert part_of(V2, "morning-1")["suggested_from"] == {
        "morning_of_day": 1
    }  # its moment is a morning that has not come
    out = open_(store, "morning-1")["result"]
    assert (
        out["opened"] is True and out["position"]["session"] == "morning-1" and out["position"]["question_id"] == "1.5"
    )
    assert open_(store, "morning-1")["result"]["opened"] is False  # twin: recorded once
    assert opened(store) == {"morning-1"}


@pytest.mark.parametrize(
    ("part_id", "needs_kept", "scope"),
    [
        ("ring", [], None),  # needs `centre`
        ("how-possible", ["centre"], None),  # needs `cost-and-obstacles` too
        ("start", ["centre"], None),  # needs `ring`
        ("routine", ["centre", "ring"], "g-a"),  # needs `block` for the same goal
        ("first-day", ["centre", "ring"], None),  # needs `routine`
    ],
)
def test_a_part_whose_needs_do_not_hold_is_refused_naming_what_is_missing_and_the_twin_after_it_is_kept_opens(
    store, part_id, needs_kept, scope
):
    kept(store, *needs_kept)
    stopped = refuse(lambda: open_(store, part_id, scope), "this_part_needs_another_first")
    assert why(part_id) in stopped.message
    assert opened(store) == set()  # a refusal writes nothing
    kept(
        store, "centre", "ring", "start", "cost-and-obstacles", "block:g-a", "routine:g-a"
    )  # now everything it needs is kept
    assert open_(store, part_id, scope)["result"]["opened"] is True


def test_reading_a_part_follows_the_same_needs(store):
    from support_setup_position import read

    with pytest.raises(OpError) as seen:
        read(store, session="how-possible")
    assert seen.value.rule == "this_part_needs_another_first" and why("how-possible") in seen.value.message
    kept(store, "centre", "cost-and-obstacles")
    assert read(store, session="how-possible")["position"]["session"] == "how-possible"  # twin


def test_a_part_that_exists_for_a_goal_needs_a_goal_that_qualifies(store):
    kept(store, "centre", "ring", "start", "block:g-a")
    stopped = refuse(
        lambda: open_(store, "next-step-unclear", "g-park"), "this_part_needs_another_first"
    )  # g-park is not live
    assert why("next-step-unclear") in stopped.message
    assert open_(store, "next-step-unclear", "g-a")["result"]["opened"] is True  # twin: a live related goal
    assert "next-step-unclear:g-a" in opened(store)


def test_a_part_for_a_goal_names_it_and_a_second_run_of_a_part_needs_the_first(store):
    kept(store, "centre", "ring")
    refuse(lambda: open_(store, "block", "centre"), "a_part_for_a_goal_names_its_goal")
    assert open_(store, "block", "g-a")["result"]["opened"] is True and "block:g-a" in opened(store)  # twin
    refuse(lambda: open_(store, "ring-check", "2"), "this_part_needs_another_first")
    assert part_of(V2, "ring-check")["repeat"] == "per_moment"
    assert open_(store, "ring-check", "1")["result"]["opened"] is True and "ring-check:1" in opened(store)
    kept(store, "centre", "ring", "ring-check:1")
    assert open_(store, "ring-check", "2")["result"]["opened"] is True  # run 2 needs run 1 kept


def test_a_number_and_an_unknown_part_are_no_part_and_opening_by_an_ai_is_the_same_door(store):
    for bad in (5, "5", 1, "no-such-part"):
        refuse(lambda b=bad: open_(store, b), "no_such_session")
    kept(store, "centre")
    ident = {"actor": AI["actor"], "via": AI["via"]}
    out = mod("ops.setup_write").open_session(store, {"session": "morning-1"}, now=NOW_MON, **ident)
    assert out["result"]["opened"] is True


# ---------------------------------------------------------------- N12: only the optional part is passed
def test_only_the_optional_part_is_passed_and_a_passed_part_counts_as_done(store):
    assert [p["id"] for p in V2["sessions"] if p.get("optional")] == ["help"]
    refuse(lambda: skip(store, "cost-and-obstacles"), "only_an_optional_part_is_passed")
    refuse(lambda: skip(store, 7), "no_such_session")
    assert settings_of(store).get("setup_skipped") in (None, [])
    assert skip(store, "help")["result"]["skipped"] is True
    assert [str(k) for k in settings_of(store)["setup_skipped"]] == ["help"]
    assert skip(store, "help")["result"]["skipped"] is False  # recorded once
    position = mod("ops.setup_position")
    help_part = part_of(V2, "help")
    assert position.is_done(help_part, settings_of(store)) is True
    assert position.is_done(help_part, {}) is False  # twin
    assert (
        position.is_done(part_of(V2, "cost-and-obstacles"), {"setup_skipped": ["cost-and-obstacles"]}) is False
    )  # a part that is not optional is never done by a pass


# ---------------------------------------------------------------- the done rules the file states
def test_done_is_kept_for_a_part_that_keeps_and_opened_for_a_part_that_keeps_none_and_per_goal_by_its_scoped_key():
    position = mod("ops.setup_position")
    done = position.is_done
    assert done(part_of(V2, "centre"), {"setup_kept": ["centre"]}) is True
    assert (
        done(part_of(V2, "centre"), {"setup_opened": ["centre"]}) is False
    )  # opening a part that keeps is not keeping it
    assert done(part_of(V2, "block"), {"setup_kept": ["block:g-abc12345"]}) is True
    assert done(part_of(V2, "block"), {"setup_kept": ["block-other:g-abc12345"]}) is False
    assert done(part_of(V2, "ring"), {"setup_kept": ["ring-check:1"]}) is False  # `ring` is not `ring-check`
    for keepless in ("another-goal", "first-day"):
        assert done(part_of(V2, keepless), {"setup_opened": [keepless]}) is True
        assert done(part_of(V2, keepless), {"setup_kept": [keepless]}) is False
        assert done(part_of(V2, keepless), {}) is False
    assert done(part_of(V2, "ring-check"), {"setup_kept": ["ring-check:1"]}) is True


# ---------------------------------------------------------------- the end of the setup: first-day, with the day's four tests
def completion_store(path, opened_parts=None):
    store = mod("store").open_store(str(path))
    mod("loader").load_grid(store, completion_grid(), now=NOW_MON)
    mod("schema").ensure(store)
    kept(store, "centre", "ring", "start", "block:g-a", "routine:g-a")
    if opened_parts is not None:
        set_settings(store, setup_opened=opened_parts)
    return store


def test_the_setup_is_complete_when_first_day_is_opened_and_the_day_holds_its_tests_and_not_before(tmp_path):
    store = completion_store(tmp_path / "monday")
    assert settings_of(store).get("setup_complete_on") is None
    open_(store, "morning-1", now=NOW_MON)  # any other part opened does not end it
    assert settings_of(store).get("setup_complete_on") is None
    open_(store, "first-day", now=NOW_MON)  # Monday 7 December: the monthly Habit has a target today
    assert str(settings_of(store).get("setup_complete_on"))[:10] == "2026-12-07"
    store.close()
    store = completion_store(tmp_path / "tuesday")
    open_(
        store, "first-day", now=NOW_TUE
    )  # Tuesday: nothing has a target today, but the monthly Habit has one on its own days (A-16)
    assert str(settings_of(store).get("setup_complete_on"))[:10] == "2026-12-08"
    assert "first-day" in opened(store)
    assert check_complete_events(store) == 1, "one `check_setup_complete` event, once"
    open_(store, "first-day", now=NOW_TUE)  # and never written again
    assert check_complete_events(store) == 1
    store.close()


def check_complete_events(store):
    return store.query("MATCH (e:Event {op: 'check_setup_complete'}) RETURN count(e) AS n")[0]["n"]


def test_the_setup_is_not_complete_when_no_live_square_has_a_target_on_any_day(tmp_path):
    """A-16, the twin of the Tuesday case: the same sitting kept, `first-day` opened, but the grid holds no Habit, Quest or Step at all (only Goals), so no live square has a target today or on its own days."""
    grid = completion_grid()
    grid["nodes"] = [n for n in grid["nodes"] if n["type"] == "Goal"]
    grid["links"] = [x for x in grid["links"] if x["from"] != "h-monthly"]
    for name, now in (("monday", NOW_MON), ("tuesday", NOW_TUE)):
        store = mod("store").open_store(str(tmp_path / name))
        mod("loader").load_grid(store, grid, now=NOW_MON)
        mod("schema").ensure(store)
        kept(store, "centre", "ring", "start", "block:g-a", "routine:g-a")
        open_(store, "first-day", now=now)
        assert settings_of(store).get("setup_complete_on") is None, name
        assert "first-day" in opened(store) and check_complete_events(store) == 0, name
        store.close()


# ---------------------------------------------------------------- N11 at start-up
def test_a_trigger_name_the_service_does_not_know_stops_the_start_check_naming_the_part(swap):
    import copy

    checks = mod("web.routes.setup").START_CHECKS
    assert checks[0]() == []  # the served script is sound
    broken = copy.deepcopy(V2)
    part_of(broken, "quiet-day")["suggested_from"]["trigger"] = "a_day_the_moon_was_full"
    swap.use(broken)
    problems = checks[0]()
    assert len(problems) == 1 and problems[0].startswith("quiet-day ") and "a_trigger_is_not_understood" in problems[0]
    swap.use(copy.deepcopy(V2))
    assert checks[0]() == []  # twin: the same script with its own trigger


def test_serve_exits_2_on_an_unknown_trigger_and_listens_on_the_served_script(swap, tmp_path, monkeypatch, capsys):
    import copy
    import json

    calls = []
    monkeypatch.setattr(mod("web.app").uvicorn, "run", lambda *a, **kw: calls.append((a, kw)))
    served = tmp_path / "served"
    s = mod("store").open_store(str(served))
    mod("loader").load_grid(s, json.loads(DEMO.read_text()))
    s.close()
    assert (
        mod("cli").main(["serve", "--store", str(served)]) == 0 and len(calls) == 1
    )  # the twin comes first: the served 2.0 reaches uvicorn
    broken = copy.deepcopy(V2)
    part_of(broken, "quiet-day")["suggested_from"]["trigger"] = "a_day_the_moon_was_full"
    swap.use(broken)
    assert mod("cli").main(["serve", "--store", str(served)]) == 2
    err = capsys.readouterr().err
    assert "quiet-day" in err and "a_trigger_is_not_understood" in err and "a_start_check_failed" in err
    assert len(calls) == 1  # uvicorn.run was not called a second time
