"""Slice 5a-position: helpers shared by the position tests. Written by the tester; the builder never edits tests/. It holds no assertion.

What it gives (every question id and every part id is read from the approved file, never typed from script 1.5):

    V2, OWNER, QUESTION       the approved version 2.0 script, `{question id: part id}`, `{question id: question object}`
    blank / loaded            stores: nothing at all; the day grid (centre `g-centre`, live goals `g-a` to `g-g`, parked `g-park`) with Settings
    set_settings(store, **p)  Settings fields by raw Cypher (a missing Settings record is made)
    kept(store, *keys)        `Settings.setup_kept` set to exactly these keys (`block:g-a` is the key of a part for one goal)
    put(store, qid, item, v)  one `:Draft` by raw Cypher, as the draft write rule stores it; `value=None` with `suggestion=` is a suggestion-only draft
    read / pos / at           `read_session_script` as the page or as an AI, its `position`, and `(question_id, item)`
    walk(store, ...)          answers whatever the position names, one question at a time, until nothing is left; returns what was asked, in order
"""

import json

from support_record_and_patch import NOW_MON, open_loaded

from conftest import mod
from script_v2_walk import approved_v2, owner_of, question_index

V2 = approved_v2()
OWNER = owner_of(V2)
QUESTION = question_index(V2)
AI = {"actor": "agent:chatgpt", "via": "ai:c-test0001"}
OTHER_AI = {"actor": "agent:claude-code", "via": "ai:c-test0002"}
PAGE = {"actor": "person", "via": "web"}
MARK = {"not_yet_known": True}
POSITION_KEYS = {"session", "scope", "question_id", "item", "label", "reminder", "to_answer_in_app"}


def blank(tmp_path):
    store = mod("store").open_store(str(tmp_path / "blank"))
    mod("schema").ensure(store)  # no Settings, no Goal, no Draft
    return store


def loaded(tmp_path):
    store = open_loaded(tmp_path / "loaded")
    mod("schema").ensure(store)
    return store


def set_settings(store, **props):
    if store.query("MATCH (s:Settings) RETURN count(s) AS n")[0]["n"] == 0:
        store.query(
            "CREATE (s:Settings) SET s = $p RETURN s.key AS k",
            {"p": {"key": "settings", "time_zone": "Europe/Paris", "day_start": "04:00"}},
        )
    for key, value in props.items():
        store.query(f"MATCH (s:Settings {{key: 'settings'}}) SET s.{key} = $v RETURN s.key AS k", {"v": value})


def kept(store, *keys):
    set_settings(store, setup_kept=list(keys))


def put(store, qid, item, value, *, scope="centre", part=None, status="open", rev=1, via="ai:c-test0001", by="person",
        source="person", suggestion=None, suggested_by=None):  # fmt: skip
    """One draft as the store holds it. `part` is the part the draft was saved in (its owner unless the question is asked there also)."""
    key = f"{scope}|{qid}|{item}"
    store.query("MATCH (d:Draft {key: $key}) DELETE d RETURN count(d) AS n", {"key": key})
    props = {
        "key": key, "scope": scope, "session": part or OWNER[qid] or "centre", "question": qid, "item": item,
        "status": status, "rev": rev, "written_by": by, "written_via": via, "alts_json": "[]",
    }  # fmt: skip
    if value is not None or suggestion is None:
        props["value_json"] = json.dumps(value, ensure_ascii=False)
        props["value_source"] = source
    if suggestion is not None:
        props["suggestion_json"] = json.dumps(suggestion, ensure_ascii=False)
        props["suggested_by"] = suggested_by or "agent:chatgpt"
        if value is None:
            props["rev"] = 0
    store.query("CREATE (d:Draft) SET d = $p RETURN d.key AS k", {"p": props})


def rm(store, qid, item, scope="centre"):
    store.query("MATCH (d:Draft {key: $key}) DELETE d RETURN count(d) AS n", {"key": f"{scope}|{qid}|{item}"})


def read(store, caller=PAGE, **kw):
    return mod("ops.setup_read").read_session_script(store, now=NOW_MON, **caller, **kw)


def pos(store, caller=PAGE, **kw):
    return read(store, caller, **kw)["position"]


def at(position):
    return position["question_id"], position["item"]


def walk(store, caller=PAGE, *, session, scope=None, give=None, limit=40):
    """Answer what the position names, one question at a time; `give` maps a question id to the value to give. Returns `(asked, last position)`."""
    give = give or {}
    asked = []
    for _ in range(limit):
        p = pos(store, caller, session=session, scope=scope)
        if p["question_id"] is None:
            return asked, p
        asked.append(at(p))
        put(store, p["question_id"], p["item"], give.get(p["question_id"], "an answer"), scope=p["scope"], part=session)
    raise AssertionError(f"the position never ended: {asked[-6:]}")


def without_test_of_done(store, goal):
    store.query("MATCH (n:Node {id: $id}) REMOVE n.test_of_done RETURN n.id AS id", {"id": goal})
