"""Slice 2f: the command line, in-process with `--store` and through a real service with `--url`.
Written by the tester; the builder never edits tests/. The names the tests expect are in the docstring of `support_cli.py`.

Every test that writes checks the stored events (who, through which door) and what `today` shows afterwards. Items marked
"derived" are the tester's own reading of the architecture (8.1, AD-7, AD-16), not a line of the brief.
"""

import json
from datetime import timedelta

import pytest
from support_cli import (
    HELD,
    all_events,
    dead_url,
    loaded_path,
    node_of,
    real_today,
    record_events,
    reflection_events,
    run,
    serving,
    today_body,
)

from conftest import day_grid


@pytest.fixture
def path(tmp_path):
    return loaded_path(tmp_path)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """No agent and no service address in the environment, so every test says what it needs."""
    monkeypatch.delenv("INTENDORA_AGENT", raising=False)
    monkeypatch.delenv("INTENDORA_URL", raising=False)
    return monkeypatch


# ---------------------------------------------------------------- today
def test_today_json_shows_the_81_squares_and_the_day(path, capsys):
    body = today_body(capsys, "--store", path)
    assert len(body["cells"]) == 81
    assert body["day"] == real_today(path).isoformat()
    h = node_of(body, "h-daily")
    assert (h["target"], h["done_today"], h["level"], h["waiting_ack"]) == (1, 0, 0, False)


def test_today_for_a_date_shows_that_days_targets(path, capsys):  # a Monday, then the Tuesday after it
    mon = today_body(capsys, "--store", path, extra=("--date", "2026-12-07"))
    tue = today_body(capsys, "--store", path, extra=("--date", "2026-12-08"))
    assert (mon["day"], tue["day"]) == ("2026-12-07", "2026-12-08")
    assert node_of(mon, "h-weekdays")["target"] == 1
    assert node_of(tue, "h-weekdays")["target"] == 0  # must-differ: the date really chooses the day


def test_today_with_a_bad_date_is_refused_and_names_the_rule(path, capsys):
    r = run(capsys, "today", "--store", path, "--date", "7 december")
    assert r.code == 2, r.text
    assert "a_date_is_year_month_day" in r.text


def test_today_without_json_is_plain_text_that_names_the_day(path, capsys):
    r = run(capsys, "today", "--store", path, "--date", "2026-12-07")
    assert r.code == 0, r.text
    assert r.out.strip() and not r.out.lstrip().startswith("{"), r.out
    assert "2026-12-07" in r.out


# ---------------------------------------------------------------- who did it (AD-7), in-process
def test_done_by_the_person_moves_the_level_and_is_recorded_as_person_through_the_command_line(path, capsys):
    r = run(capsys, "done", "h-daily", "--store", path, "--json")
    assert r.code == 0, r.text
    body = r.json()
    assert body["ok"] is True and [e["kind"] for e in body["events"]] == ["done"]
    assert body["undo"]["operation"] == "reverse_event"
    after = node_of(today_body(capsys, "--store", path), "h-daily")
    assert (after["done_today"], after["level"], after["waiting_ack"]) == (1, 1.0, False)
    assert [(e["actor"], e["via"], e["kind"], e["node_id"]) for e in record_events(path)] == [
        ("person", "cli", "done", "h-daily")
    ]


def test_done_by_an_agent_named_in_the_environment_waits_for_acknowledgement(path, capsys, monkeypatch):
    monkeypatch.setenv("INTENDORA_AGENT", "helper")
    r = run(capsys, "done", "h-daily", "--store", path, "--json")
    assert r.code == 0, r.text
    assert r.json()["ok"] is True
    body = today_body(capsys, "--store", path)
    h = node_of(body, "h-daily")
    assert (h["waiting_ack"], h["done_today"], h["level"]) == (True, 0, 0)  # level and count unchanged
    assert body["header"]["agent_work_waiting"] == 1
    assert [(e["actor"], e["via"]) for e in record_events(path)] == [("agent:helper", "cli")]


def test_done_by_an_agent_named_with_the_flag_waits_for_acknowledgement(path, capsys):
    r = run(capsys, "done", "h-daily", "--store", path, "--agent", "helper", "--json")
    assert r.code == 0, r.text
    h = node_of(today_body(capsys, "--store", path), "h-daily")
    assert (h["waiting_ack"], h["done_today"], h["level"]) == (True, 0, 0)
    assert [(e["actor"], e["via"]) for e in record_events(path)] == [("agent:helper", "cli")]


def test_the_flag_wins_over_the_environment(path, capsys, monkeypatch):  # derived: the loader already does it
    monkeypatch.setenv("INTENDORA_AGENT", "helper")
    assert run(capsys, "done", "h-daily", "--store", path, "--agent", "scribe", "--json").code == 0
    assert [e["actor"] for e in record_events(path)] == ["agent:scribe"]


def test_a_bad_agent_name_is_refused_and_nothing_is_written(path, capsys, monkeypatch):
    before = all_events(path)
    r = run(capsys, "done", "h-daily", "--store", path, "--agent", "Not A Name")
    assert r.code == 2, r.text
    assert "an_agent_name_is_lowercase_letters_digits_and_dashes" in r.text
    monkeypatch.setenv("INTENDORA_AGENT", "Bad_Name")
    r = run(capsys, "done", "h-daily", "--store", path)
    assert r.code == 2, r.text
    assert all_events(path) == before
    # must-allow twin: a good name is accepted and written
    assert run(capsys, "done", "h-daily", "--store", path, "--agent", "good-name-2").code == 0
    assert all_events(path) == before + 1


# ---------------------------------------------------------------- the options of done
def test_done_takes_a_time_slot_and_a_note(path, capsys):
    r = run(
        capsys, "done", "h-slots", "--time-slot", "Morning", "--note", "before breakfast", "--store", path, "--json"
    )
    assert r.code == 0, r.text
    (e,) = record_events(path)
    assert (e["time_slot"], e["note"], e["kind"]) == ("Morning", "before breakfast", "done")
    h = node_of(today_body(capsys, "--store", path), "h-slots")
    assert [s["status"] for s in h["time_slots"]] == ["done", "pending"]


def test_done_for_a_time_slot_that_is_not_scheduled_is_refused(path, capsys):
    before = all_events(path)
    r = run(capsys, "done", "h-slots", "--time-slot", "Midnight", "--store", path)
    assert r.code == 2, r.text
    assert "that_time_slot_is_not_scheduled_today" in r.text
    assert all_events(path) == before
    assert run(capsys, "done", "h-slots", "--time-slot", "Evening", "--store", path).code == 0  # must-allow twin


def test_done_yesterday_is_recorded_late_for_the_day_before_and_leaves_today_alone(path, capsys):
    today = real_today(path)
    r = run(capsys, "done", "h-daily", "--yesterday", "--store", path, "--json")
    assert r.code == 0, r.text
    (e,) = record_events(path)
    assert (e["actor"], e["via"], e["recorded_late"], e["day"]) == ("person", "cli", True, today - timedelta(days=1))
    yesterday = today_body(capsys, "--store", path, extra=("--date", (today - timedelta(days=1)).isoformat()))
    assert node_of(yesterday, "h-daily")["done_today"] == 1
    assert node_of(today_body(capsys, "--store", path), "h-daily")["done_today"] == 0
    # must-allow twin: a Done without --yesterday is not late and lands on today
    assert run(capsys, "done", "h-daily", "--store", path).code == 0
    assert record_events(path)[-1]["recorded_late"] in (None, False)
    assert node_of(today_body(capsys, "--store", path), "h-daily")["done_today"] == 1


def test_the_output_of_a_write_is_one_plain_line_unless_json_is_asked(path, capsys):
    r = run(capsys, "done", "h-daily", "--store", path)
    assert r.code == 0, r.text
    assert len(r.out.strip().splitlines()) == 1 and not r.out.lstrip().startswith("{"), r.out
    event_id = record_events(path)[0]["id"]
    r = run(capsys, "undo", event_id, "--store", path)
    assert r.code == 0, r.text
    assert len(r.out.strip().splitlines()) == 1 and not r.out.lstrip().startswith("{"), r.out


# ---------------------------------------------------------------- undo
def test_undo_reverses_a_done_and_the_count_goes_back(path, capsys):
    done = run(capsys, "done", "h-daily", "--store", path, "--json").json()
    event_id = done["events"][0]["id"]
    assert node_of(today_body(capsys, "--store", path), "h-daily")["done_today"] == 1
    r = run(capsys, "undo", event_id, "--store", path, "--json")
    assert r.code == 0, r.text
    assert r.json()["ok"] is True and r.json()["undo"] is None
    assert node_of(today_body(capsys, "--store", path), "h-daily")["done_today"] == 0
    assert [(e["kind"], e["via"]) for e in record_events(path)] == [("done", "cli"), ("undone", "cli")]


def test_undoing_twice_is_refused_with_exit_2_and_names_the_rule(path, capsys):
    event_id = run(capsys, "done", "h-daily", "--store", path, "--json").json()["events"][0]["id"]
    assert run(capsys, "undo", event_id, "--store", path).code == 0
    before = all_events(path)
    r = run(capsys, "undo", event_id, "--store", path)
    assert r.code == 2, r.text
    assert "this_is_already_undone" in r.text
    assert all_events(path) == before


# ---------------------------------------------------------------- an unknown node or event is exit 3
def test_an_unknown_node_is_exit_3_and_a_known_one_is_exit_0(path, capsys):
    before = all_events(path)
    r = run(capsys, "done", "no-such-node", "--store", path)
    assert r.code == 3, r.text
    assert "no_such_node" in r.text
    assert all_events(path) == before
    assert run(capsys, "done", "h-daily", "--store", path).code == 0  # must-allow twin


def test_an_unknown_event_is_exit_3_and_a_known_one_is_exit_0(path, capsys):
    event_id = run(capsys, "done", "h-daily", "--store", path, "--json").json()["events"][0]["id"]
    before = all_events(path)
    r = run(capsys, "undo", "ev-nothing-like-this", "--store", path)
    assert r.code == 3, r.text
    assert "no_such_event" in r.text
    assert all_events(path) == before
    assert run(capsys, "undo", event_id, "--store", path).code == 0  # must-allow twin


def test_a_goal_takes_no_done_and_is_exit_2_not_3(path, capsys):  # derived: the node exists, the rule refuses
    before = all_events(path)
    r = run(capsys, "done", "g-a", "--store", path)
    assert r.code == 2, r.text
    assert "events_are_for_quests_steps_and_habits" in r.text
    assert all_events(path) == before


# ---------------------------------------------------------------- reflect
def test_reflect_writes_the_morning_lines_about_yesterday(path, capsys):
    r = run(capsys, "reflect", "--sleep", "ok", "--went-well", "x", "--store", path, "--json")
    assert r.code == 0, r.text
    assert [e["kind"] for e in r.json()["events"]] == ["reflection"]
    (e,) = reflection_events(path)
    assert (e["actor"], e["via"], e["about_day"]) == ("person", "cli", real_today(path) - timedelta(days=1))
    assert e["lines"] == {"sleep": "ok", "went_well": "x"}


def test_reflect_takes_the_third_line_too(path, capsys):
    assert run(capsys, "reflect", "--differently", "start earlier", "--store", path).code == 0
    assert reflection_events(path)[0]["lines"] == {"differently": "start earlier"}


def test_reflect_with_nothing_to_say_writes_nothing_and_is_not_an_error(path, capsys):
    before = all_events(path)
    r = run(capsys, "reflect", "--sleep", "   ", "--store", path, "--json")
    assert r.code == 0, r.text
    assert r.json()["ok"] is True and r.json()["events"] == []
    assert all_events(path) == before
    # must-allow twin: a real line is written
    assert run(capsys, "reflect", "--sleep", "ok", "--store", path).code == 0
    assert all_events(path) == before + 1


# ---------------------------------------------------------------- no service and no store: exit 4
@pytest.mark.parametrize(
    "argv",
    [("today",), ("done", "h-daily"), ("undo", "ev-1"), ("reflect", "--sleep", "ok")],
    ids=["today", "done", "undo", "reflect"],
)
def test_with_no_service_and_no_store_the_command_exits_4_and_names_the_rule(argv, capsys, clean_env):
    r = run(capsys, *argv, "--url", dead_url())
    assert r.code == 4, r.text
    assert "the_service_is_not_answering" in r.text
    clean_env.setenv("INTENDORA_URL", dead_url())  # the same through the environment
    r = run(capsys, *argv)
    assert r.code == 4, r.text
    assert "the_service_is_not_answering" in r.text


# ---------------------------------------------------------------- through a real service
def test_through_the_service_today_done_undo_and_reflect_work_and_are_recorded_as_the_person_through_cli(
    path, tmp_path, capsys, clean_env
):
    with serving(path, tmp_path) as url:
        body = today_body(capsys, "--url", url)
        assert len(body["cells"]) == 81
        assert node_of(body, "h-daily")["done_today"] == 0
        clean_env.setenv("INTENDORA_URL", url)  # the environment names the service, as --url does
        assert len(today_body(capsys)["cells"]) == 81
        clean_env.delenv("INTENDORA_URL")

        first = run(capsys, "done", "h-daily", "--url", url, "--json")
        assert first.code == 0, first.text
        assert node_of(today_body(capsys, "--url", url), "h-daily")["done_today"] == 1
        undone = run(capsys, "undo", first.json()["events"][0]["id"], "--url", url, "--json")
        assert undone.code == 0, undone.text
        assert node_of(today_body(capsys, "--url", url), "h-daily")["done_today"] == 0

        r = run(capsys, "done", "no-such-node", "--url", url)
        assert (r.code, "no_such_node" in r.text) == (3, True)
        r = run(capsys, "undo", "ev-nothing-like-this", "--url", url)
        assert (r.code, "no_such_event" in r.text) == (3, True)
        r = run(capsys, "done", "g-a", "--url", url)
        assert r.code == 2 and "events_are_for_quests_steps_and_habits" in r.text, r.text

        # the store is held by the service, so a command given --store goes to the service (AD-16)
        r = run(capsys, "done", "h-daily", "--store", path, "--url", url, "--json")
        assert r.code == 0, r.text
        assert node_of(today_body(capsys, "--url", url), "h-daily")["done_today"] == 1
        assert run(capsys, "reflect", "--sleep", "ok", "--url", url).code == 0
    # the service is stopped; what it wrote was written for the person, through the command line
    assert [(e["actor"], e["via"], e["kind"]) for e in record_events(path)] == [
        ("person", "cli", "done"), ("person", "cli", "undone"), ("person", "cli", "done"),
    ]  # fmt: skip
    (refl,) = reflection_events(path)
    assert (refl["actor"], refl["via"], refl["lines"]) == ("person", "cli", {"sleep": "ok"})


def test_through_the_service_an_agent_in_the_environment_is_recorded_as_that_agent_and_waits(
    path, tmp_path, capsys, clean_env
):
    with serving(path, tmp_path) as url:
        clean_env.setenv("INTENDORA_AGENT", "helper")
        r = run(capsys, "done", "h-daily", "--url", url, "--json")
        assert r.code == 0, r.text
        clean_env.delenv("INTENDORA_AGENT")
        h = node_of(today_body(capsys, "--url", url), "h-daily")
        assert (h["waiting_ack"], h["done_today"], h["level"]) == (True, 0, 0)
        # must-allow twin: the same command without the variable is the person's and moves the level
        assert run(capsys, "done", "h-daily", "--url", url).code == 0
        assert node_of(today_body(capsys, "--url", url), "h-daily")["done_today"] == 1
    assert [(e["actor"], e["via"]) for e in record_events(path)] == [("agent:helper", "cli"), ("person", "cli")]


def test_load_while_the_service_holds_the_store_exits_5_with_exactly_the_text_and_works_once_it_stops(
    path, tmp_path, capsys
):
    grid = tmp_path / "grid.json"
    grid.write_text(json.dumps(day_grid()))
    with serving(path, tmp_path):
        r = run(capsys, "load", grid, "--store", path)
        assert r.code == 5, r.text
        assert r.err.strip() == HELD, r.err
        assert "Traceback" not in r.text
    # must-allow twin: the service has stopped, the same file loads (it is already there, so nothing changes)
    n = all_events(path)
    r = run(capsys, "load", grid, "--store", path)
    assert r.code == 0, r.text
    assert all_events(path) == n
