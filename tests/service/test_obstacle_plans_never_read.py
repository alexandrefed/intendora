"""Slice 2m, review finding 3: obstacle plans never leave through a READ at any door. Written by the tester; the builder never edits tests/.

Contract (architecture 9.3 header table, line 823: `obstacle_plans` "web only, never in an AI read"; AD-23 line 972: "the header's
`obstacle_plans` never reach an AI"; B3, line 1441: "never reaches" a caller whose via is `ai:*` or whose actor is `agent:*`, "whichever
door the call came through"): the GET routes take the caller from the request exactly as the POST routes do (`who_did_it(request.headers)`),
so a caller who is an agent gets `header.obstacle_plans == []` with and without `centre`, and the person in the app (no header, or an Origin
only) still gets the stored plans. The person on the command line is `via="cli"` and, as in-process today, gets none either: the web reader
is the only one (9.3). Derived: the same header refusals as a POST (a page cannot claim the command line; a bad agent name).

Through the HTTP door there is no way to say "an AI": `who_did_it` gives only `person/web`, `person/cli` and `agent:<name>/cli`; the
connector (`ai:*`) does not exist yet, so its read is pinned by the existing operation-level test (test_header.py:433), not here.

FOUND, NOT PINNED (not a finding of the review; B3 puts it in step 5c): `GET /api/node/g-centre` and `GET /api/grid` answer any caller with the
centre Goal's stored properties, `obstacles_json` included, because `read_node` and `page_grid` take no caller. `GET /api/agent_work` carries no
obstacle plans (items only). `GET /api/reflections` takes no caller either.
"""

import json
import urllib.request

import pytest
from support_cli import loaded_path, run, serving  # noqa: F401  (loaded_path unused: the store here is the header grid)
from support_header import I_WILL, WHEN, open_header
from support_readiness_and_acknowledge import AGENT, CLI, OTHER_AGENT
from support_record_and_patch import CLOCK_MON, ORIGIN, bad


@pytest.fixture
def store(tmp_path):
    s = open_header(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def plans(r):
    assert r.status_code == 200, (r.status_code, r.text)
    return r.json()["header"]["obstacle_plans"]


def test_the_person_in_the_app_reads_the_stored_plans(mon):  # the twin: must stay allowed
    for headers in ({}, {"Origin": ORIGIN}):
        got = plans(mon.get("/api/day", headers=headers))
        assert len(got) == 1 and got[0]["when"] == WHEN and got[0]["i_will"] == I_WILL, (headers, got)
    assert (
        plans(mon.get("/api/day", params={"centre": "g-a"}))
        and plans(mon.get("/api/day", params={"centre": "g-a"}))[0]["when"] == WHEN
    )


@pytest.mark.parametrize("who", [AGENT, OTHER_AGENT])
def test_an_agent_reading_the_day_gets_no_obstacle_plans(mon, who):
    assert plans(mon.get("/api/day", headers=who)) == []


def test_an_agent_reading_around_a_centre_gets_no_obstacle_plans(mon):
    assert plans(mon.get("/api/day", params={"centre": "g-a"}, headers=AGENT)) == []
    assert len(plans(mon.get("/api/day", params={"centre": "g-a"}))) == 1  # the twin: the person, same grid


def test_the_person_on_the_command_line_gets_none_either(mon):  # 9.3: the web reader only
    assert plans(mon.get("/api/day", headers=CLI)) == []


def test_an_agent_read_is_still_a_full_day_apart_from_the_plans(mon):  # a read that refuses everything cannot pass
    web, agent = mon.get("/api/day").json(), mon.get("/api/day", headers=AGENT).json()
    assert len(agent["cells"]) == 81 and agent["nodes"] == web["nodes"] and agent["seq"] == web["seq"]
    assert {k: v for k, v in agent["header"].items() if k != "obstacle_plans"} == {
        k: v for k, v in web["header"].items() if k != "obstacle_plans"
    }


def test_a_read_from_a_page_cannot_name_the_command_line_or_an_agent(mon):  # derived: who_did_it, as for a POST
    err = bad(mon.get("/api/day", headers={"Origin": ORIGIN, **AGENT}), 422, "a_browser_cannot_claim_the_command_line")
    assert err["field"] == "Intendora-Agent"
    assert mon.get("/api/day", headers={"Origin": ORIGIN}).status_code == 200  # the twin: the page's own read


def test_a_read_with_a_bad_agent_name_is_refused_as_a_write_would_be(mon):  # derived
    bad(
        mon.get("/api/day", headers={"Intendora-Agent": "Not A Name"}),
        422,
        "an_agent_name_is_lowercase_letters_digits_and_dashes",
    )
    assert mon.get("/api/day", headers={"Intendora-Agent": "a-name-2"}).status_code == 200


def test_agent_work_carries_no_obstacle_plans_for_anyone(mon):  # GUARD (passes today): checked, nothing to filter there
    for headers in ({}, AGENT):
        assert "obstacle_plans" not in json.dumps(mon.get("/api/agent_work", headers=headers).json())


# ---------------------------------------------------------------- the command line
@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    monkeypatch.delenv("INTENDORA_AGENT", raising=False)
    monkeypatch.delenv("INTENDORA_URL", raising=False)


def test_today_in_process_shows_no_plans_to_an_agent_nor_to_the_person(
    tmp_path, capsys, monkeypatch
):  # GUARD (passes today)
    path = tmp_path / "cli-store"
    open_header(path).close()
    out = run(capsys, "today", "--store", str(path), "--json")
    assert out.code == 0 and out.json()["header"]["obstacle_plans"] == []  # the command line shows them to no one (9.3)
    monkeypatch.setenv("INTENDORA_AGENT", "helper")
    out = run(capsys, "today", "--store", str(path), "--json")
    assert out.code == 0 and out.json()["header"]["obstacle_plans"] == []


def test_today_through_the_service_as_an_agent_shows_no_plans_while_the_app_still_does(tmp_path, capsys, monkeypatch):
    path = tmp_path / "svc-store"
    open_header(path).close()
    with serving(path, tmp_path) as url:
        with urllib.request.urlopen(url + "/api/day", timeout=10) as r:  # the twin: the person in the app, same service
            assert [p["when"] for p in json.loads(r.read())["header"]["obstacle_plans"]] == [WHEN]
        monkeypatch.setenv("INTENDORA_AGENT", "helper")
        out = run(capsys, "today", "--url", url, "--json")
        assert out.code == 0, out.text
        assert out.json()["header"]["obstacle_plans"] == []
