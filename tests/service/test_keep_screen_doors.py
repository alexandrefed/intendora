"""Slice 12c, the service half: what the Keep screen reads at the door. Written by the tester; the builder never edits tests/.

What stays: the five checks of the doors the screen reads (the day header's waiting session, the served script with its drafts and placeholders,
the dry run a person may try and an agent may not, the connections list, the health read). The checks that read the old page's module files
(`keep_12c.js` and its stylesheet) retired with those files; the screen is now the shell's, pinned by tests/browser/test_setup_keep_app.py and
its neighbours. The copy of this file as it was is in `_retired-20261129/`.
"""

import pytest
from support_keep_session import ai_store
from support_keepv2 import entries, save_entries
from support_record_and_patch import CLOCK_MON, ORIGIN

from conftest import ROOT

STATIC = ROOT / "src" / "intendora" / "web" / "static"
WEB, AGENT = {"Origin": ORIGIN}, {"Intendora-Agent": "helper"}


@pytest.fixture
def store(tmp_path):
    s, _who = ai_store(tmp_path / "s", "Replay Helper")
    save_entries(s, entries("centre"), {}, _who)  # the first part's drafts; 1.4b is the page's and is not saved
    yield s
    s.close()


# ---------------------------------------------------------------- the doors the screen reads and writes (these hold today and must go on holding)
def test_the_day_header_names_the_session_waiting_for_keep(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    setup = c.get("/api/day", headers=WEB).json()["header"]["setup"]
    assert setup["complete"] is False and setup["next_session"] == "centre", setup
    waiting = [w for w in setup["drafts_waiting"] if w["session"] == "centre"]
    assert waiting and waiting[0]["scope"] == "centre" and waiting[0]["count"] > 0, setup
    assert setup["label"], setup


def test_the_person_reads_the_script_with_its_drafts_and_placeholders(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    out = c.get("/api/setup/script?session=centre&scope=centre", headers=WEB).json()
    assert out["ok"] is True and out["questions"] and out["drafts"], out.keys()
    assert out["placeholders"].get("date"), out["placeholders"]
    assert {d["question"] for d in out["drafts"]} >= {"1.1", "1.4a"}
    assert any(str(d["written_via"]).startswith("ai:") for d in out["drafts"]), (
        "the drafts say which AI they came through"
    )


def test_the_person_may_try_a_keep_as_a_dry_run_and_an_agent_may_not(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    body = {
        "session": "centre",
        "scope": "centre",
        "lines": [],
        "time_zone": "Europe/London",
        "dry_run": True,
        "idempotency_key": "k-1",
    }
    ok = c.post("/api/ops/keep_session", json=body, headers=WEB)
    assert ok.status_code == 200 and ok.json()["result"]["kept"] is False, ok.text
    waits = ok.json()["result"]["waiting_in_app"]
    assert (
        [w["question"] for w in waits] == ["1.4b"]
        and waits[0]["kind"] == "check"
        and waits[0]["key"] == "centre|1.4b|0"
    ), waits
    refused = c.post("/api/ops/keep_session", json={**body, "idempotency_key": "k-2"}, headers=AGENT)
    assert refused.status_code >= 400 and refused.json()["ok"] is False, refused.text
    # nothing was written by either: the store has no Settings yet
    assert store.query("MATCH (s:Settings) RETURN count(s) AS n")[0]["n"] == 0


def test_the_connections_list_names_the_ais_the_screen_shows(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    listed = c.get("/api/connections", headers=WEB).json()["connections"]
    assert [x["name"] for x in listed] == ["Replay Helper"], listed
    assert listed[0]["id"].startswith("c-")


def test_the_health_read_says_which_store_is_served(client, tmp_path):
    rehearsal, plain = ai_store(tmp_path / "store-rehearsal-a")[0], ai_store(tmp_path / "store")[0]
    c1, c2 = client(rehearsal, clock=CLOCK_MON), client(plain, clock=CLOCK_MON)
    assert c1.get("/api/health").json()["rehearsal"] is True
    assert c2.get("/api/health").json()["rehearsal"] is False  # must-refuse twin: a store named `store` is no rehearsal
    rehearsal.close()
    plain.close()
