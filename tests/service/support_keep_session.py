"""Slice 12b: helpers shared by the Keep tests (and, later, by 12c, 12d, 13a, 13b and W1). Written by the tester; the builder never edits tests/.

It holds no assertion of its own. What it gives:

    ai_store(path, name)              a store with nothing in it and an approved AI connection (private token) named `intendora-replay`
    save_fixture(store, session, who) the invented person's answers of Session 1, 2, 3 or 7 as drafts, saved through the AI (`who`); the answers
                                      only the page may give (1.4b `Yes`, 3.8b `Keep my date`) saved by the page; 1.6b skipped
    keep(store, session, **more)      one call of `intendora.ops.keep.keep_session` as the person on the page (actor `person`, via `web`)
    centre(store), settings(store)    the centre Goal's stored properties (its JSON parts decoded), the Settings record
    look_back(store), obstacles(...)  the decoded `look_back_json` with its null parts dropped, the decoded `obstacles_json`
    node_events(store)                the `keep_session` events written ON a node, oldest first, `came_through` decoded
    mark_sessions_kept(store, ...)    Settings.setup_kept set by hand, for the tests of Session 7 (Sessions 4 to 6 belong to later slices)

Names the tests expect the builder to implement (the plan's section 3 and the 12b brief; "derived" marks the tester's reading where the brief is silent):

    intendora.ops.keep.keep_session(store, body, *, actor, via, now=None, centre=None, sessions_package="intendora.ops.keep_sessions")
        body      {session, scope?, lines?, time_zone?, dry_run?, idempotency_key?}   `session` is the text "1", "2", "3", "7" (script version 2's parts are
                  strings too; nothing here depends on the number); `scope` defaults to "centre"; `lines` to []
        returns   a real Keep: the write result of 8.1, so `out["result"]` is {kept, session, scope, written: {nodes, links, settings}, held_back:
                  [{key, missing}], parked, proposed_reasons, waiting_in_app}; a dry run: the same `result` (with or without the 8.1 envelope; the tests
                  read it through `inner`), `kept: false`, nothing written
        `sessions_package` (derived) names the package whose modules are loaded instead of the real `intendora.ops.keep_sessions`; the tests put a copy
                  on `sys.path` and name it, as r-split's `routes_package` does
    the loader      every module of that package whose name does not start with an underscore, in file-name order; `SESSIONS` merged; a session declared by
                  two modules refuses with `a_session_is_kept_by_one_module`, the message naming both module files. Session keys are compared as TEXT
                  ("1" and 1 are the same session)
    a build function  `(tx, ctx, drafts, lines, helpers) -> {nodes, links, settings, held_back, parked, proposed_reasons}`; the engine writes what it returns
    the operation   `keep_session` at POST /api/ops/keep_session (web/routes/keep.py)
    rule ids        keeping_happens_in_the_app, this_session_is_already_kept, keep_the_sessions_in_order, the_first_keep_needs_a_time_zone,
                    a_time_zone_is_a_known_name, no_such_session, a_session_is_kept_by_one_module, this_session_cannot_be_kept_yet,
                    an_obstacle_plan_is_needed, a_check_waits_in_the_app, a_suggested_answer_waits_for_you
    events          each node or link a Keep writes has one `changed` event with op `keep_session`, actor `person`, via `web`, and `came_through`: the sorted
                    NAMES of the AI connections whose drafts fed the write (a list, or its JSON text), absent or empty when none did; the Settings change is
                    one `changed` event (op `keep_session`) ON the Settings record

Choices of the tester (the brief left them open):
  * Script 1.5 is what is served today. Nothing here reads a question's number except to pick the invented person's answer by id; every pin is by question
    id, so the same tests describe script version 2's mappings (N13: a part's Keep runs the mappings of the questions it holds, and touches no other field).
  * Session 7 is kept after Sessions 4 to 6, which this slice cannot build. Those tests write `Settings.setup_kept` by hand (the key of Session 5 is
    `5:<goal id>`), as 5c's `completion_store` does.
  * The centre's JSON parts are compared with their null parts dropped: whether an unanswered part is absent or `null` is the builder's choice.
"""

import json
import sys
import textwrap
from datetime import date

from support_record_and_patch import NOW_MON, new_key
from support_setup_drafts_and_tools import (
    ANSWERS,
    PAGE,
    SESSION_OF,
    blank_store,
    body,
    body_of,
    connect_who,
    plain,
    save,
    set_setting,
    settings_of,
)

from conftest import mod
from intendora.ops import OpError  # noqa: F401  (re-exported for the tests)

TZ = "Europe/London"
REPLAY = "intendora-replay"
CENTRE_QUERY = "MATCH (g:Goal {centre: true}) WHERE g.archived_at IS NULL RETURN properties(g) AS p"


# ---------------------------------------------------------------- the invented person's answers
def fixture_entry(qid, nth=0, **where):
    """The `nth` fixture entry of a question whose keys include `where` (for the variants the plain run leaves out)."""
    found = [e for e in ANSWERS if e["id"] == qid and all(e.get(k) == v for k, v in where.items())]
    return found[nth]


def answer(qid, draft_item="0"):
    """The plain-run value of one question's answer at one draft item, as `save_draft` is given it (the loaded grid's `g-a` is not used here)."""
    for e in plain():
        if e["id"] == qid and e["draft_item"] == draft_item and "value" in e:
            return e["value"]
    raise KeyError((qid, draft_item))


def answer_in(run, qid, draft_item="0"):
    """The value of one answer the fixture gives only in a variant run (`run` is a prefix of its `run` key, e.g. `variant: Session 7`), as `answer` does for the plain run."""
    for e in ANSWERS:
        if e["id"] == qid and e["draft_item"] == draft_item and "value" in e and str(e.get("run", "")).startswith(run):
            return e["value"]
    raise KeyError((run, qid, draft_item))


def session_entries(session):
    """The main run's saves for one session, in the fixture's order; Session 7 is the fixture's variant, which the plain run leaves out."""
    if int(session) == 7:
        return [e for e in ANSWERS if SESSION_OF[e["id"]] == 7]
    return plain(sessions={int(session)})


def ai_store(path, name=REPLAY):
    """A store with nothing in it and one approved AI connection, as the replay client is. Returns `(store, who)`."""
    store = blank_store(path)
    return store, connect_who(store, name)


def save_fixture(store, session, who=None, skip=(), only=None):
    """Save the invented person's answers of one session as drafts through the AI `who`, then what only the page may answer.

    `skip` leaves some question ids out; `only` keeps just those. Session 1's 1.6b is skipped (the fixture says so) and its 1.4b is answered `Yes` by the
    page; Session 3's 3.8b is answered `Keep my date` by the page.
    """
    for e in session_entries(session):
        if e["id"] in skip or (only is not None and e["id"] not in only):
            continue
        save(store, body_of(e), who)
    if int(session) == 1:
        if "1.6b" not in skip and only is None:
            save(store, body("1.6b", skip=True))
        if "1.4b" not in skip and only is None:
            save(store, body("1.4b", "Yes"))
    if int(session) == 3 and "3.8b" not in skip and only is None:
        save(store, body("3.8b", {"choice": "Keep my date"}))


# ---------------------------------------------------------------- one Keep, as the page makes it
def keep(store, session, lines=None, time_zone=TZ, dry_run=False, scope="centre", now=NOW_MON, who=PAGE, **more):
    """`keep_session` as the person on the page. `time_zone` is sent every time (it only matters on a store with no Settings)."""
    payload = {"session": str(session), "scope": scope, "lines": lines or [], "idempotency_key": new_key()}
    if time_zone is not None:
        payload["time_zone"] = time_zone
    if dry_run:
        payload["dry_run"] = True
    return mod("ops.keep").keep_session(store, payload, now=now, **who, **more)


def inner(out):
    """The Keep's own result, whether or not the 8.1 envelope is around it."""
    return out["result"] if isinstance(out, dict) and "result" in out and "kept" not in out else out


def keep_in_order(store, upto, who=None):
    """Save the answers of Sessions 1 to `upto` (1, 2 or 3) and keep each. Returns the Keep results."""
    out = []
    for s in range(1, upto + 1):
        save_fixture(store, s, who)
        out.append(inner(keep(store, s)))
    return out


def mark_sessions_kept(store, keys=("1", "2", "3", "4", "5:g-ring", "6")):
    """Settings.setup_kept as it stands after Sessions 1 to 6; Session 4 to 6 are other slices' work (derived)."""
    set_setting(store, "setup_kept", list(keys))


# ---------------------------------------------------------------- what the store holds
def _decode(props):
    out = dict(props)
    for field in ("look_back_json", "obstacles_json"):
        if isinstance(out.get(field), str):
            out[field[: -len("_json")]] = json.loads(out[field])
    return out


def centre(store):
    """The centre Goal's stored properties, with `look_back` and `obstacles` decoded beside their `_json` text. Fails when there is not exactly one."""
    rows = store.query(CENTRE_QUERY)
    assert len(rows) == 1, f"expected one centre Goal, found {len(rows)}"
    return _decode(rows[0]["p"])


def centre_id(store):
    return centre(store)["id"]


def has_centre(store):
    return len(store.query(CENTRE_QUERY)) == 1


def node(store, node_id):
    rows = store.query("MATCH (n:Node {id: $id}) RETURN properties(n) AS p", {"id": node_id})
    assert len(rows) == 1, node_id
    return _decode(rows[0]["p"])


def settings(store):
    found = settings_of(store)
    assert found is not None, "the store has no Settings record"
    return found


def settings_count(store):
    return store.query("MATCH (s:Settings) RETURN count(s) AS n")[0]["n"]


def node_count(store):
    return store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]


def link_count(store):
    return store.query("MATCH (:Node)-[r:SUPPORTS]->(:Node) RETURN count(r) AS n")[0]["n"]


def look_back(store):
    """`look_back_json` decoded, its null parts dropped."""
    record = centre(store).get("look_back") or {}
    return {k: v for k, v in record.items() if v is not None}


def obstacles(store):
    return centre(store).get("obstacles")


def revisit(store):
    return sorted(settings(store).get("revisit_at_first_monthly") or [])


def keys_of_drafts(store):
    return {r["k"]: r["s"] for r in store.query("MATCH (d:Draft) RETURN d.key AS k, d.status AS s")}


def written_state(store):
    """What a refused or dry Keep must leave exactly as it was: events, `Meta.seq`, nodes, supports links, drafts, Settings records, and the drafts' keys."""
    events = store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    seq = store.query("MATCH (m:Meta {key:'schema'}) RETURN m.seq AS seq")[0]["seq"]
    return (
        events,
        seq,
        node_count(store),
        link_count(store),
        settings_count(store),
        sorted(keys_of_drafts(store).items()),
    )


def _decoded_list(value):
    if isinstance(value, str):
        return json.loads(value)
    return list(value) if value else []


def node_events(store):
    """Every `keep_session` event written ON a node (a node's change or a link's, which rides on its source node), oldest first."""
    rows = store.query(
        "MATCH (e:Event)-[:ON]->(:Node) WHERE e.op = 'keep_session' "
        "RETURN e.id AS id, e.seq AS seq, e.kind AS kind, e.actor AS actor, e.via AS via, e.came_through AS came_through ORDER BY e.seq"
    )
    return [{**r, "came_through": _decoded_list(r["came_through"])} for r in rows]


def keep_events(store):
    """Every event with op `keep_session`, whatever it is ON (nodes, links, the Settings)."""
    return store.query(
        "MATCH (e:Event) WHERE e.op = 'keep_session' "
        "RETURN e.id AS id, e.seq AS seq, e.kind AS kind, e.actor AS actor, e.via AS via ORDER BY e.seq"
    )


def settings_keep_events(store):
    return store.query(
        "MATCH (e:Event)-[:ON]->(:Settings) WHERE e.op = 'keep_session' RETURN e.id AS id, e.kind AS kind, e.actor AS actor, e.via AS via"
    )


def supports_links(store, from_id=None, to_id=None):
    """Every SUPPORTS link (filtered by end), its properties and the type of its source node."""
    rows = store.query(
        "MATCH (a:Node)-[r:SUPPORTS]->(b:Node) RETURN a.id AS frm, b.id AS to, labels(a) AS labels, properties(r) AS p"
    )
    return [r for r in rows if (from_id is None or r["frm"] == from_id) and (to_id is None or r["to"] == to_id)]


def leaves(value):
    """Every string leaf of a JSON-like value; dates become their ISO text."""
    if isinstance(value, str):
        return {value}
    if isinstance(value, date):
        return {value.isoformat()}
    if isinstance(value, dict):
        return set().union(*[leaves(v) for v in value.values()]) if value else set()
    if isinstance(value, (list, tuple)):
        return set().union(*[leaves(v) for v in value]) if value else set()
    return set()


def everything_stored(store):
    """Every string leaf the store holds on a node, a link or the Settings: what an answer must be found in when it is not left as a draft."""
    found = set()
    for r in store.query("MATCH (n:Node) RETURN properties(n) AS p"):
        found |= leaves(_decode(r["p"]))
    for r in store.query("MATCH (:Node)-[r]->(:Node) RETURN properties(r) AS p"):
        found |= leaves(r["p"])
    found |= leaves(settings(store))
    return found


# ---------------------------------------------------------------- a copy of the sessions package, as r-split's tests copy a routes package
_copies = iter(range(1, 10_000))


def make_sessions_package(tmp_path, files):
    """Write a package of Keep session modules under `tmp_path`, put it on `sys.path`, return its import name.

    `files` is `{"name.py": source}`. Each module declares `SESSIONS`; the build function it names returns an empty write, so a Keep through it
    writes nothing but the Settings record's `setup_kept`.
    """
    name = f"keep_copy_{next(_copies)}"
    folder = tmp_path / name
    folder.mkdir()
    (folder / "__init__.py").write_text("", encoding="utf-8")
    for fname, source in files.items():
        (folder / fname).write_text(textwrap.dedent(source), encoding="utf-8")
    sys.path.insert(0, str(tmp_path))
    return name


def forget_package(tmp_path, name):
    sys.path[:] = [p for p in sys.path if p != str(tmp_path)]
    for key in list(sys.modules):
        if key == name or key.startswith(name + "."):
            del sys.modules[key]


EMPTY_BUILD = textwrap.dedent(
    """
    def build(tx, ctx, drafts, lines, helpers):
        return {"nodes": [], "links": [], "settings": {}, "held_back": [], "parked": [], "proposed_reasons": []}
"""
)
