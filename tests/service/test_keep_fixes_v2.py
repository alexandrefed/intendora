"""Slice fix-keepv2: two faults the whole-session replay found on setup script 2.0.1. Written by the tester; the builder never edits tests/.

Fault 1, `ring-check` run 2. The part runs twice (4.10 at two visits). An AI saves its answers with `save_draft` under the scope the part asks (`centre`), while Keep reads the
run's drafts under the run number ("1" or "2"), as the position of `read_session_script` names it. So run 1's drafts stayed open after Keep, and run 2's save of 4.10 landed as an
alternative of run 1's value and read back `Add one` where `Change one` was sent. Pin (derived): whatever scope the caller saves a ring-check run under (the run number the position
names, or `centre`), the Keep of that run uses the same drafts, leaves none open, and the next run's save reads back exactly as sent.

Fault 2, `next-goals` with five live goals. The Keep result carried a `datetime.date`, which the web door cannot turn into JSON (`something_went_wrong`). Pin (derived): the door
answers 200 with a JSON result, any date an ISO string, and no part's Keep result, dry run or real, needs a JSON encoder with a default.

Every must-refuse case sits beside a must-allow twin: the saves under the run's own number, and the main run's three live goals, keep as they do today.
"""

import json
import re

import pytest
from starlette.testclient import TestClient
from support_keep_session import inner, keep, settings
from support_keepv2 import (
    CENTRE,
    HULL,
    LEARN,
    PEOPLE,
    SAILS,
    SEED_IDS,
    TRAILER,
    Sitting,
    children,
    drafts_by_status,
    entries,
    goal,
    goal_by,
    link,
    live_goals,
    save_entries,
    seeded,
    subst,
)
from support_record_and_patch import CLOCK_MON, ORIGIN
from support_setup_drafts_and_tools import body_of
from support_setup_drafts_and_tools import open_ as open_part
from support_setup_drafts_and_tools import read as read_part
from support_setup_drafts_and_tools import save as plain_save

from conftest import mod

RUN_1_KEYS = ("centre|4.10|1", "centre|4.10|end", "centre|4.3|new:4.10.1")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
WEB = {"Origin": ORIGIN}


def finish(store, gid):
    store.query(
        "MATCH (n:Node {id: $id}) SET n.test_of_done = 'Done when it is done.', n.unfinished = false, n.live = false RETURN n.id AS id",
        {"id": gid},
    )


@pytest.fixture
def ring(tmp_path):
    store, who = seeded(tmp_path / "ring", "ring")
    yield store, who
    store.close()


@pytest.fixture
def start(tmp_path):
    store, who = seeded(tmp_path / "start", "start")
    finish(store, LEARN)
    yield store, who
    store.close()


def door(store):
    """The web door, as the page reaches it; a server error comes back as a status, not as a raised exception."""
    app = mod("web.app").create_app(store, allowed_origins=[ORIGIN], clock=CLOCK_MON, allowed_hosts=["testserver"])
    return TestClient(app, raise_server_exceptions=False)


def keep_through_door(client, part, *, scope="centre", dry_run, key):
    payload = {"session": part, "scope": scope, "lines": [], "dry_run": dry_run, "idempotency_key": key}
    return client.post("/api/ops/keep_session", json=payload, headers=WEB)


# ---------------------------------------------------------------- a ring-check run, as a connected AI does it
def run_scope(store, who, run):
    """The scope the position names for the run: `read_session_script`, then `open_session`, as an AI does before it saves. Run 2 is opened by its run number."""
    asked = None if run == 1 else str(run)
    position = read_part(store, "ring-check", asked, who=who)["position"]
    open_part(store, "ring-check", asked, who=who)
    return position["scope"] if run == 1 else str(run)


def save_run(store, who, run, scope_to_save):
    """Save the fixture's answers of one ring-check run with `save_draft`, under `centre` or under the run number. Returns the bodies sent."""
    sent = []
    for e in entries("ring-check", part_run=run):
        payload = {**body_of(subst(e, SEED_IDS)), "scope": scope_to_save}
        plain_save(store, payload, who)
        sent.append(payload)
    return sent


def keep_run(store, run):
    """The Keep the page makes: a dry run first, then the Keep."""
    dry = inner(keep(store, "ring-check", scope=str(run), dry_run=True))
    assert dry["kept"] is False
    return inner(keep(store, "ring-check", scope=str(run)))


def open_drafts(store, question):
    return {k: s for k, s in drafts_by_status(store).items() if s == "open" and f"|{question}|" in k}


@pytest.mark.parametrize("saved_under", ["centre", "run"])
def test_after_run_1_is_kept_none_of_its_drafts_is_open_and_its_change_is_in_the_store(ring, saved_under):
    """Must-refuse: the drafts saved under `centre` stay open after Keep. Must-allow: the same answers saved under the run number are consumed (as today)."""
    store, who = ring
    scope = run_scope(store, who, 1)
    assert scope == "1"
    save_run(store, who, 1, "centre" if saved_under == "centre" else scope)
    out = keep_run(store, 1)
    assert out["kept"] is True
    assert open_drafts(store, "4.10") == {} and open_drafts(store, "4.3") == {}, drafts_by_status(store)
    new = goal_by(store, "body")
    assert new["unfinished"] is True
    assert link(store, new["id"])["position"] == 6
    assert "ring-check:1" in [str(k) for k in settings(store)["setup_kept"]]


@pytest.mark.parametrize("saved_under", ["centre", "run"])
def test_run_2_reads_back_exactly_what_was_sent_and_its_keep_writes_it(ring, saved_under):
    """Run 1 adds `body`; run 2 changes the trailer's name. Run 2's save of 4.10 reads back as sent (no alternative, no `Add one`) and its Keep renames the trailer."""
    store, who = ring
    first = run_scope(store, who, 1)
    save_run(store, who, 1, "centre" if saved_under == "centre" else first)
    keep_run(store, 1)
    second = run_scope(store, who, 2)
    sent = save_run(store, who, 2, "centre" if saved_under == "centre" else second)
    sent_4_10 = next(p for p in sent if p["question"] == "4.10" and p["item"] == "1")
    read_back = next(
        d
        for d in read_part(store, "ring-check", "2", who=who)["drafts"]
        if d["question"] == "4.10" and d["item"] == "1"
    )
    assert read_back["value"] == sent_4_10["value"] and read_back["value"]["choice"] == "Change one", read_back
    assert read_back["alts"] == [], read_back
    out = keep_run(store, 2)
    assert out["kept"] is True
    assert goal(store, TRAILER)["title"] == "A trailer and a space in the club's dinghy park"
    assert open_drafts(store, "4.10") == {}
    assert [str(k) for k in settings(store)["setup_kept"]][-2:] == ["ring-check:1", "ring-check:2"]


def test_a_single_ring_check_run_keeps_as_it_does_today(ring):
    """Must-allow twin: one run, saved under its own number, adds its goal and is kept once; the six other goals keep their squares."""
    store, who = ring
    scope = run_scope(store, who, 1)
    save_run(store, who, 1, scope)
    assert keep_run(store, 1)["kept"] is True
    assert len(children(store, CENTRE)) == 7 and goal_by(store, "body")["id"] not in (HULL, PEOPLE, SAILS)
    assert live_goals(store) == []


# ---------------------------------------------------------------- next-goals with five live goals, through the web door
@pytest.fixture
def five(start):
    store, who = start
    save_entries(store, entries("next-goals", run="variant: five live"), SEED_IDS, who)
    return store


@pytest.fixture
def three(start):
    store, who = start
    save_entries(store, entries("next-goals"), SEED_IDS, who)
    return store


def test_keep_of_next_goals_with_five_live_goals_answers_200_and_json_through_the_web_door(five):
    store = five
    client = door(five)
    dry = keep_through_door(client, "next-goals", dry_run=True, key="five-dry")
    assert dry.status_code == 200, dry.text
    assert dry.json()["result"]["kept"] is False
    real = keep_through_door(client, "next-goals", dry_run=False, key="five-real")
    assert real.status_code == 200, real.text
    result = real.json()["result"]
    assert result["kept"] is True and result.get("say_once") == "few_at_a_time"
    assert live_goals(store) == sorted([HULL, LEARN, PEOPLE, SAILS])  # the trailer's 4.4 is `Not yet known`: not live
    assert goal(store, TRAILER)["unfinished"] is True
    dates = [v for v in _strings(result) if ISO_DATE.match(v)]
    assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) or "T" in v for v in dates)


def test_keep_of_next_goals_with_three_live_goals_answers_200_through_the_web_door(three):
    """Must-allow twin, as today: the main run's three goals carry no advice line and no date."""
    client = door(three)
    real = keep_through_door(client, "next-goals", dry_run=False, key="three-real")
    assert real.status_code == 200, real.text
    assert real.json()["result"]["kept"] is True and live_goals(three) == sorted([HULL, LEARN, PEOPLE])


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


# ---------------------------------------------------------------- every part's Keep result is plain JSON
def test_next_goals_results_with_five_live_goals_need_no_json_default(five):
    store = five
    json.dumps(inner(keep(store, "next-goals", dry_run=True)))
    json.dumps(inner(keep(store, "next-goals")))


def test_every_part_of_the_first_sitting_keeps_a_json_serializable_result_dry_and_real(tmp_path):
    """The main run, from an empty store, as `test_keep_first_sitting_v2` runs it: before each real Keep, its dry run; each result goes through `json.dumps` with no default."""
    sitting = Sitting(tmp_path / "sitting")
    seen = []
    real_keep = sitting.keep

    def both(part, scope="centre", **more):
        dry = inner(keep(sitting.store, part, scope=scope, dry_run=True))
        json.dumps(dry)
        out = real_keep(part, scope, **more)
        json.dumps(out)
        seen.append(part)
        return out

    sitting.keep = both
    try:
        sitting.through("routine:new:4.1.4")
    finally:
        sitting.close()
    assert seen == ["centre", "ring", "start", "block", "routine", "block", "routine"]


def test_ring_check_and_next_goals_results_of_the_main_run_are_json_serializable(start):
    """The later parts of the main run on the seeded store, dry and real: `ring-check` (both runs, saved under the run) and `next-goals` (its three goals)."""
    store, who = start
    save_entries(store, entries("next-goals"), SEED_IDS, who)
    for part in ("next-goals",):
        json.dumps(inner(keep(store, part, dry_run=True)))
        json.dumps(inner(keep(store, part)))
    for run in (1, 2):
        scope = run_scope(store, who, run)
        save_run(store, who, run, scope)
        json.dumps(inner(keep(store, "ring-check", scope=str(run), dry_run=True)))
        json.dumps(inner(keep(store, "ring-check", scope=str(run))))
