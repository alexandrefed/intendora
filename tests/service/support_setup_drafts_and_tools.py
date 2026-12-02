"""Slice 5c: helpers shared by the draft, session-tool and start-up tests. Written by the tester; the builder never edits tests/.

Later testers (12b, 12d, 13a, 13b, W1) import this file. It holds no assertion of its own.

What it gives:

    SCRIPT, QUESTION, SESSION_OF       the approved script 2.0, each question by id, the part each question belongs to (text; a capture has None)
    ANSWERS, plain(...), body_of(e)    the invented person's answers (tests/fixtures/rehearsal-answers-v2-shapes.json) and the
                                       `save_draft` body of one of them (its `part` is the part it is saved in); the goal she names
                                       first is the loaded grid's `g-a`, the next four `g-b` to `g-e`
    loaded_store / blank_store         a store holding the day grid (with Settings), and one holding nothing at all
    connect_who / oauth_who            a connection, as the `Who` the operations are called with (actor, via, connection)
    save(...), read(...), draft(...)   one call of `ops.setup_write.save_draft`, of `ops.setup_read.read_session_script`, and
                                       one draft as the store holds it (its JSON decoded)
    ScriptSwap                         replaces the packaged script for the length of a test, in every module that imported it
    completion_store(...)              a store whose setup would complete the moment the part `first-day` is opened (Monday), or not (Tuesday)

Names the tests expect the builder to implement (all from the plan's section 3 and the 5c brief):

    intendora.ops.setup_write.save_draft(store, body, *, actor, via, now=None, connection=None, centre=None)
    intendora.ops.setup_write.open_session(store, body, *, actor, via, now=None, connection=None, centre=None)
    intendora.ops.setup_write.skip_session(store, body, *, actor, via, now=None, connection=None, centre=None)
    intendora.ops.setup_write.check_complete(tx, ctx)
"""

import copy
import json
import re
import sys
from dataclasses import dataclass

import pytest
from support_record_and_patch import LOADED_AT, NOW_MON, open_loaded

from conftest import ROOT, mod
from intendora.ops import OpError
from script_v2_walk import answers_v2, approved_v2, owner_of, question_index

CONTENT = ROOT / "src" / "intendora" / "content"
SCRIPT = approved_v2()
ANSWERS = answers_v2()
GOAL = "g-a"  # the related Goal of the loaded grid that stands for the person's first related goal (her `new:4.1.1`)
MARK = {"not_yet_known": True}
PAGE = {"actor": "person", "via": "web"}
# The first sitting kept for one goal: the keys `<part>` and `<part>:<goal id>` as the settings hold them (version 2 has parts, not numbers).
SETUP_DONE = ["centre", "ring", "start", f"block:{GOAL}", f"routine:{GOAL}"]

SESSION_OF = owner_of(SCRIPT)  # question id -> the part that holds it (text); a capture (L.0) has None
QUESTION = question_index(SCRIPT)


# ---------------------------------------------------------------- the invented person's answers as save_draft bodies
def sub(value):
    """The fixture names a goal it has not got an id for yet `<id:new:4.1.1>`; the loaded grid's `g-a` stands for it."""
    if isinstance(value, str):
        return re.sub(r"<id:new:4\.1\.([1-5])>", lambda m: "g-" + "abcde"[int(m[1]) - 1], value)
    if isinstance(value, list):
        return [sub(v) for v in value]
    if isinstance(value, dict):
        return {k: sub(v) for k, v in value.items()}
    return value


def plain(sessions=None, qids=None):
    """The fixture's main-run saves, in its order, `then` lines expanded: no refused case, no suggestion, no save the page makes."""
    out = []
    for e in ANSWERS:
        if "expect" in e or "suggestion" in e or "saved_by" in e or "run" in e or e.get("skip"):
            continue
        if sessions is not None and (e.get("part") or SESSION_OF[e["id"]]) not in sessions:
            continue
        if qids is not None and e["id"] not in qids:
            continue
        out.append(e)
        out += [{"id": e["id"], "scope": e.get("scope"), **t} for t in e.get("then", [])]
    return out


def body_of(entry, **more):
    qid = entry["id"]
    out = {
        "session": entry.get("part") or SESSION_OF[qid],
        "question": qid,
        "item": sub(entry["draft_item"]),
        "scope": sub(entry.get("scope") or "centre"),
    }
    if entry.get("that_is_all"):
        out["that_is_all"] = True
    else:
        out["value"] = sub(entry["value"])
    return {**out, **more}


def body(qid, value=None, *, item="0", scope="centre", **what):
    """A `save_draft` body written by hand: `body("1.1", "text")`, `body("1.d1", skip=True)`, `body("3.1", that_is_all=True, item="end")`."""
    out = {"session": SESSION_OF[qid] or "centre", "question": qid, "item": item, "scope": scope}
    if value is not None:
        out["value"] = value
    return {**out, **what}


def fixture_value(qid, draft_item="0", nth=0):
    """The value of the `nth` plain fixture answer to a question at one item (the fixture's own words)."""
    found = [e for e in plain() if e["id"] == qid and sub(e["draft_item"]) == draft_item and "value" in e]
    return sub(found[nth]["value"])


# ---------------------------------------------------------------- stores
def set_setting(store, name, value):
    rows = store.query(f"MATCH (s:Settings {{key:'settings'}}) SET s.{name} = $v RETURN count(s) AS n", {"v": value})
    assert rows[0]["n"] == 1, "the store has no Settings record"


def loaded_store(path, reads_why=None):
    """The day grid, with Settings (Europe/Paris), and the constraints of every slice; `ai_reads_why` unset unless given."""
    store = open_loaded(path)
    mod("schema").ensure(store)
    if reads_why is not None:
        set_setting(store, "ai_reads_why", reads_why)
    return store


def blank_store(path):
    """Nothing in it: no Settings, no Goal, no Draft."""
    store = mod("store").open_store(str(path))
    mod("schema").ensure(store)
    return store


def settings_of(store):
    rows = store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")
    return rows[0]["p"] if rows else None


def settings_events(store, op):
    """The events of one op written ON the Settings record, oldest first."""
    return store.query(
        "MATCH (e:Event)-[:ON]->(:Settings) WHERE e.op = $op "
        "RETURN e.id AS id, e.actor AS actor, e.via AS via, e.kind AS kind ORDER BY e.seq",
        {"op": op},
    )


def draft_count(store):
    return store.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"]


def _decoded(props):
    out = dict(props)
    for field in ("value_json", "alts_json", "suggestion_json"):
        text = out.pop(field, None)
        out[field[: -len("_json")]] = json.loads(text) if isinstance(text, str) else None
    return out


def draft(store, key):
    """The one draft with this key as the store holds it, its JSON decoded (`value`, `alts`, `suggestion`); None when there is none."""
    rows = store.query("MATCH (d:Draft {key: $key}) RETURN properties(d) AS p", {"key": key})
    assert len(rows) <= 1, key
    return _decoded(rows[0]["p"]) if rows else None


def all_drafts(store):
    return {r["p"]["key"]: _decoded(r["p"]) for r in store.query("MATCH (d:Draft) RETURN properties(d) AS p")}


# ---------------------------------------------------------------- who acts
@dataclass
class Who:
    id: str
    slug: str

    @property
    def kw(self):
        return {"actor": f"agent:{self.slug}", "via": f"ai:{self.id}", "connection": self.id}


def connect_who(store, name="ChatGPT", read_only=False):
    """A private-token connection the person made on the page: approved at once, as 5b says. Returns its `Who`."""
    made = mod("ops.connections").connect_ai(
        store, {"name": name, "read_only": read_only}, actor="person", via="web", now=NOW_MON
    )["result"]["connection"]
    return Who(made["id"], made.get("slug") or mod("ops.connections").slug_of(name))


def oauth_who(store, approved, name="ChatGPT", subject="subject-5c"):
    """A signed-in AI: waiting for the person's approval, or approved as a writer."""
    ops = mod("ops.connections")
    made = ops.ensure_oauth_connection(
        store,
        client_id="https://chatgpt.com/oauth/client.json",
        subject=subject,
        name=name,
        provider="OpenAI",
        now=NOW_MON,
    )
    if approved:
        ops.approve_connection(
            store, {"connection_id": made["id"], "read_only": False}, actor="person", via="web", now=NOW_MON
        )
    return Who(made["id"], made.get("slug") or ops.slug_of(name))


# ---------------------------------------------------------------- the operations, as a door calls them
def save(store, payload, who=None, now=NOW_MON):
    ident = who.kw if who is not None else PAGE
    return mod("ops.setup_write").save_draft(store, payload, now=now, **ident)


def open_(store, session, scope=None, who=None, now=NOW_MON):
    ident = who.kw if who is not None else PAGE
    payload = {"session": session, **({"scope": scope} if scope else {})}
    return mod("ops.setup_write").open_session(store, payload, now=now, **ident)


def skip(store, session, who=None, now=NOW_MON):
    ident = who.kw if who is not None else PAGE
    return mod("ops.setup_write").skip_session(store, {"session": session}, now=now, **ident)


def read(store, session=None, scope=None, who=None, now=NOW_MON):
    ident = who.kw if who is not None else PAGE
    return mod("ops.setup_read").read_session_script(store, session=session, scope=scope, now=now, **ident)


def refuse(call, rule):
    """The refusal `call` raises, with this rule id. Returns it."""
    with pytest.raises(OpError) as caught:
        call()
    assert caught.value.rule == rule, (caught.value.rule, caught.value.message)
    return caught.value


def save_all(store, entries, who=None):
    """Save every fixture entry given, in order. Returns the bodies sent."""
    sent = [body_of(e) for e in entries]
    for payload in sent:
        save(store, payload, who)
    return sent


def seed_session5_items(store, who=None):
    """The six things she brainstorms for her first related goal (5.1 items 1 to 6 and the `that is all` mark), saved as the page would."""
    return save_all(store, plain(qids={"5.1"}), who)


# ---------------------------------------------------------------- a replaced script
class ScriptSwap:
    """Replace `content.load_script` for the length of a test, in `intendora.content` and in every module that imported it by name.

    A module imported while the swap is on is put right again by `restore`, so nothing leaks into the next test.
    """

    def __init__(self):
        self.real = mod("content").load_script
        self.fakes = []

    def _modules(self):
        return [m for n, m in list(sys.modules.items()) if n.startswith("intendora") and m is not None]

    def use(self, script):
        def fake():
            return copy.deepcopy(script)

        self.fakes.append(fake)
        known = (self.real, *self.fakes)
        for module in self._modules():
            if getattr(module, "load_script", None) in known:
                module.load_script = fake

    def restore(self):
        for module in self._modules():
            if getattr(module, "load_script", None) in self.fakes:
                module.load_script = self.real


def script_with(**by_session):
    """A copy of the approved script with keys changed on some parts: `script_with(**{"help": {"optional": False}})`."""
    script = copy.deepcopy(SCRIPT)
    for s in script["sessions"]:
        s.update(by_session.get(str(s["id"]), {}))
    return script


# ---------------------------------------------------------------- a store whose setup can complete
def completion_grid():
    """A centre with a test of done, one live related Goal and one monthly Habit (the first Monday of each month) under it, a reason on every link.

    On Monday 7 December 2026 the Habit has a target today; on Tuesday 8 December no square has one.
    """
    base = {"important": False, "urgent": False, "owner": "person"}
    return {
        "format": "intendora-grid/1",
        "settings": {"time_zone": "Europe/Paris", "day_start": "04:00"},
        "nodes": [
            {
                "id": "g-centre",
                "type": "Goal",
                "title": "g-centre",
                "centre": True,
                "live": True,
                "test_of_done": "Everything above is true.",
                **base,
            },
            {
                "id": "g-a",
                "type": "Goal",
                "title": "g-a",
                "live": True,
                "test_of_done": "Done when it is done.",
                **base,
            },
            {
                "id": "h-monthly",
                "type": "Habit",
                "title": "h-monthly",
                "minimum": "One minute.",
                "daily_target": 1,
                "mode": "count",
                "time_slots": [],
                "schedule": {"kind": "monthly", "nth": 1, "weekday": "monday"},
                **base,
            },
        ],  # fmt: skip
        "links": [
            {
                "type": "SUPPORTS",
                "from": "g-a",
                "to": "g-centre",
                "reason": "g-a helps g-centre",
                "position": 1,
                "rank": 1,
            },
            {
                "type": "SUPPORTS",
                "from": "h-monthly",
                "to": "g-a",
                "reason": "h-monthly helps g-a",
                "position": 1,
                "rank": 1,
            },
        ],
    }


def completion_store(path, kept=None, skipped=None, opened=None, bare=False):
    """The grid above with the first sitting kept for its one goal (unless told otherwise); the part `first-day` not opened.

    `bare` leaves out the monthly Habit: no live square has a target on any day (A-16), so opening `first-day` does not complete the setup on any day.
    """
    store = mod("store").open_store(str(path))
    grid = completion_grid()
    if bare:
        grid["nodes"] = [n for n in grid["nodes"] if n["type"] == "Goal"]
        grid["links"] = [x for x in grid["links"] if x["from"] != "h-monthly"]
    mod("loader").load_grid(store, grid, now=LOADED_AT)
    mod("schema").ensure(store)
    set_setting(store, "setup_kept", SETUP_DONE if kept is None else kept)
    set_setting(store, "setup_skipped", [] if skipped is None else skipped)
    if opened is not None:
        set_setting(store, "setup_opened", opened)
    return store
