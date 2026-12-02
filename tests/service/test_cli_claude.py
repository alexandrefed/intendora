"""Slice 3a: a Claude session must say which agent it is before it acts on his data from the command line (plan "Decisions" 1, item 4).
Written by the tester; the builder never edits tests/.

Contract (3a brief, part 4):
    When the environment has a non-empty CLAUDECODE and no agent is named (neither `--agent` nor INTENDORA_AGENT), the commands
    `today`, `done`, `undo`, `reflect` and `load` exit 2, stderr names `a_claude_session_names_its_agent`, and nothing is written
    (no request is sent either: this is checked before the service is asked).
    `--as-person` (a new flag, on those five commands) acts as the person on purpose: recorded `person`, via `cli`.
    `--as-person` together with an agent name exits 2 naming `as_person_and_an_agent_cannot_both_be_given`.
    `check` and `serve` are unaffected.

The tests assert the rule id in STDERR, because argparse also exits 2 on a flag it does not know, and that would be the wrong
reason. Derived items are marked. Not pinned: `--as-person` together with INTENDORA_AGENT in the environment (the brief says
"an agent name"; the tests use `--agent` for that case).
"""

import pytest
from support_cli import all_events, dead_url, loaded_path, record_events, reflection_events, rows, run

from conftest import DEMO, mod

RULE = "a_claude_session_names_its_agent"
BOTH = "as_person_and_an_agent_cannot_both_be_given"


@pytest.fixture
def path(tmp_path):
    return loaded_path(tmp_path)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """No agent, no service address and no Claude session in the environment: every test says what it needs."""
    for name in ("INTENDORA_AGENT", "INTENDORA_URL", "CLAUDECODE"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.fixture
def claude(clean_env):
    clean_env.setenv("CLAUDECODE", "1")
    return clean_env


def named(r, rule):
    assert r.code == 2, (r.code, r.text)
    assert rule in r.err, r.err  # stderr, not just any exit 2: argparse also exits 2


def actors(path):
    return {r["a"] for r in rows(path, "MATCH (e:Event) RETURN e.actor AS a")}


# ---------------------------------------------------------------- done
def test_a_claude_session_that_names_no_agent_cannot_record_a_done(path, capsys, claude):  # noqa: ARG001
    before = all_events(path)
    named(run(capsys, "done", "h-daily", "--store", path), RULE)
    assert all_events(path) == before and record_events(path) == []


@pytest.mark.parametrize(
    "how,actor",
    [
        ("flag", "agent:builder"),
        ("env", "agent:builder"),
        ("as-person", "person"),
        ("not-claude", "person"),
        ("empty", "person"),
    ],
)
def test_each_way_of_saying_who_acts_is_allowed_and_recorded_as_itself(
    path, capsys, clean_env, how, actor
):  # the twins
    extra = []
    if how != "not-claude":
        clean_env.setenv("CLAUDECODE", "" if how == "empty" else "1")  # an empty value is not a Claude session
    if how == "flag":
        extra = ["--agent", "builder"]
    elif how == "env":
        clean_env.setenv("INTENDORA_AGENT", "builder")
    elif how == "as-person":
        extra = ["--as-person"]
    r = run(capsys, "done", "h-daily", "--store", path, *extra)
    assert r.code == 0, r.text
    (event,) = record_events(path)
    assert (event["actor"], event["via"]) == (actor, "cli")


def test_the_rule_is_checked_before_the_service_is_asked(path, capsys, claude):  # noqa: ARG001
    url = dead_url()
    named(run(capsys, "done", "h-daily", "--url", url), RULE)  # not exit 4 (nothing answering): no request was made
    claude.delenv("CLAUDECODE")
    assert run(capsys, "done", "h-daily", "--url", url).code == 4  # twin: outside a Claude session the request is tried


# ---------------------------------------------------------------- the other commands
def test_today_follows_the_rule(path, capsys, claude):  # noqa: ARG001
    named(run(capsys, "today", "--store", path), RULE)
    assert run(capsys, "today", "--store", path, "--agent", "builder").code == 0
    assert run(capsys, "today", "--store", path, "--as-person").code == 0


def test_undo_follows_the_rule(path, capsys, clean_env):
    first = run(capsys, "done", "h-daily", "--store", path, "--json")  # outside a Claude session
    assert first.code == 0, first.text
    event_id = first.json()["events"][0]["id"]
    clean_env.setenv("CLAUDECODE", "1")
    named(run(capsys, "undo", event_id, "--store", path), RULE)
    assert [e["kind"] for e in record_events(path)] == ["done"]  # nothing was undone
    r = run(capsys, "undo", event_id, "--store", path, "--as-person")  # the twin: the person says so on purpose
    assert r.code == 0, r.text
    assert [(e["kind"], e["actor"], e["via"]) for e in record_events(path)] == [
        ("done", "person", "cli"),
        ("undone", "person", "cli"),
    ]


def test_reflect_follows_the_rule(path, capsys, claude):  # noqa: ARG001
    named(run(capsys, "reflect", "--sleep", "ok", "--store", path), RULE)
    assert reflection_events(path) == []
    r = run(capsys, "reflect", "--sleep", "ok", "--store", path, "--as-person")  # the twin
    assert r.code == 0, r.text
    (event,) = reflection_events(path)
    assert (event["actor"], event["via"]) == ("person", "cli")


# ---------------------------------------------------------------- load
def test_a_claude_session_that_names_no_agent_cannot_load_a_file(tmp_path, capsys, claude):  # noqa: ARG001
    target = tmp_path / "new"
    named(run(capsys, "load", DEMO, "--store", target), RULE)
    assert not target.exists()  # nothing was written, not even the folder


@pytest.mark.parametrize(
    "how,actor",
    [("flag", "agent:builder"), ("env", "agent:builder"), ("as-person", "person"), ("not-claude", "person")],
)
def test_each_way_of_saying_who_loads_is_allowed_and_recorded_as_itself(
    tmp_path, capsys, clean_env, how, actor
):  # the twins
    target = tmp_path / "new"
    extra = []
    if how != "not-claude":
        clean_env.setenv("CLAUDECODE", "1")
    if how == "flag":
        extra = ["--agent", "builder"]
    elif how == "env":
        clean_env.setenv("INTENDORA_AGENT", "builder")
    elif how == "as-person":
        extra = ["--as-person"]
    r = run(capsys, "load", DEMO, "--store", target, *extra)
    assert r.code == 0, r.text
    assert actors(target) == {actor}


# ---------------------------------------------------------------- --as-person with an agent
@pytest.mark.parametrize("in_claude", [True, False], ids=["in-claude", "not-claude"])
def test_as_person_with_an_agent_name_is_refused(path, tmp_path, capsys, clean_env, in_claude):
    if in_claude:
        clean_env.setenv("CLAUDECODE", "1")
    before = all_events(path)
    named(run(capsys, "done", "h-daily", "--store", path, "--as-person", "--agent", "builder"), BOTH)
    assert all_events(path) == before
    target = tmp_path / "new"
    named(run(capsys, "load", DEMO, "--store", target, "--as-person", "--agent", "builder"), BOTH)
    assert not target.exists()
    assert (
        run(capsys, "done", "h-daily", "--store", path, "--agent", "builder").code == 0
    )  # twin: either one alone is fine
    assert run(capsys, "done", "h-daily", "--store", path, "--as-person").code == 0


# ---------------------------------------------------------------- what the rule leaves alone
def test_check_is_unaffected_by_a_claude_session(capsys, claude):  # noqa: ARG001
    r = run(capsys, "check", DEMO)
    assert r.code == 0, r.text
    assert "valid" in r.out


def test_serve_is_unaffected_by_a_claude_session(path, capsys, claude, monkeypatch):  # derived  # noqa: ARG001
    calls = []
    monkeypatch.setattr(mod("web.app").uvicorn, "run", lambda *a, **kw: calls.append(kw))  # noqa: ARG005
    assert run(capsys, "serve", "--store", path).code == 0
    assert len(calls) == 1
