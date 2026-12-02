"""Slice 5c: the four session tools of the connector, the script route and the three operations at the door. Written by the tester; the builder never edits tests/.

Pins acceptance checks 15 (the five tools, their hints, and no tool that makes a draft final or takes a query), 16 (the blank store's
first read), 17 (every question object of the 72 ids comes through unchanged), 25 (a save through the connector is the person's words
relayed), 37 and 62 (a suggestion, a question only the page answers), 61 (`skip_session` through an AI), and the connector half of 124/125.

Ported to script 2.0 by slice 5a-position: the sessions are the file's parts (`centre`, `morning-1`, `help`...), the tools take a part id as text, Session 7
is the optional part `help`, a part is read once its `needs` are kept (N20), and the 72 ids are the 83 of the file (one, L.0, is a capture that belongs to
no part, so no read returns it). The tool titles and argument descriptions in `mcp/setup_tools.py` still speak of Session 7 and "1 to 8"; their wording is
the owner's and the orchestrator's, not pinned here.

Names the builder must implement (the plan's section 3 and the 5c brief):

    intendora.mcp.setup_tools           TOOLS: read_session_script, save_draft, open_session, skip_session
                                     (read_method_guide is m-split's, in mcp/guide_tools.py)
    intendora.web.routes.setup    ROUTES: GET /api/setup/script?session=&scope=;  OPERATIONS: save_draft, open_session, skip_session
    tool arguments   read_session_script(session?, scope?)   save_draft(session, question, item="0", scope="centre", value, suggestion,
                     skip, that_is_all, base_rev=0)   open_session(session, scope?)   skip_session(session)
    hints, titles    as the plan's table in section 3

Choices of the tester (the brief left them open):
  * The plan's tool table lists no `use_suggestion` argument for `save_draft`, but ruling 7 and the contract say the AI saves the adopted
    suggestion with `use_suggestion: true`. The tests pin the argument as present (a superset of the table's names is allowed).
  * The plan says the read returns "the twelve Session 1 question objects"; the file gives fifteen for Session 1 (its detour questions
    1.d1 to 1.d3 included), which is what 5a's read already returns. The tests pin the first twelve and the whole list against the file.
  * A hidden tool called anyway is refused with the connection's own rule (as m-split's own test pins for a writing tool).
  * Tool results are read through the store when the exact shape of `result["draft"]` is not the point.
"""

import json
from dataclasses import dataclass

import pytest
from support_connector_serve import call_json, connect, live_app, refusal_in, run_client, tool_names
from support_record_and_patch import CLOCK_MON, ORIGIN, bad, counts, post
from support_setup_drafts_and_tools import (
    GOAL,
    MARK,
    QUESTION,
    SCRIPT,
    blank_store,
    body,
    draft,
    draft_count,
    loaded_store,
    plain,
    read,
    save,
    save_all,
    set_setting,
    settings_events,
    settings_of,
)

from conftest import mod
from script_v2_walk import approved_v2

FIVE = [
    "goal_chain", "note_daily_question_asked", "open_session", "propose", "read_audits", "read_daily_question", "read_day",
    "read_grid", "read_history", "read_method_guide", "read_node", "read_proposals", "read_reflections", "read_rules",
    "read_session_script", "read_settings", "read_traceability", "record_event", "reverse_last", "save_draft",
    "set_low_capacity", "skip_session",
]  # fmt: skip  # 5a1 read_day, read_settings; 5a2 read_node, read_grid; 5a3 goal_chain, read_history, read_reflections; 5a4 read_rules, read_traceability; 5c4 propose, read_proposals; 5b1 record_event, reverse_last; 5b2 the four others
FORBIDDEN = [
    "keep_session", "decide_proposal", "approve_connection", "acknowledge", "confirm_achieved", "keep_reason", "edit_node",
    "archive_node", "connect_ai", "revoke_ai",
]  # fmt: skip
LABEL = {p["id"]: p["label"] for p in approved_v2()["sessions"]}
CENTRE_IDS = [q["id"] for q in approved_v2()["sessions"][0]["questions"]] + [
    q["id"] for b in approved_v2()["sessions"][0]["branches"] for q in b["questions"]
]
HINTS = {
    "read_method_guide": ({"readOnlyHint": True, "openWorldHint": False}, "Read the Intendora method guide"),
    "read_session_script": (
        {"readOnlyHint": True, "openWorldHint": False},
        "Read the setup session and where it stands",
    ),
    "save_draft": (
        {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "Save an answer as a draft",
    ),
    "open_session": ({"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True}, "Open a setup session"),
    "skip_session": (
        {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": True},
        "Pass the optional Session 7",
    ),
}
ARGUMENTS = {
    "read_method_guide": set(),
    "read_session_script": {"session", "scope"},
    "save_draft": {"session", "question", "item", "scope", "value", "suggestion", "skip", "that_is_all", "base_rev", "use_suggestion"},
    "open_session": {"session", "scope"},
    "skip_session": {"session"},
}  # fmt: skip


@dataclass
class World:
    store: object
    live: object
    token: str
    connection_id: str
    slug: str


@pytest.fixture
def world(tmp_path):
    """`make(...)` -> World: a store, one private-token connection (`Walker`, actor `agent:walker`) and the real app serving `/mcp`."""
    made = []

    def make(read_only=False, reads_why=None, blank=False):
        path = tmp_path / f"store-{len(made)}"
        store = blank_store(path) if blank else loaded_store(path, reads_why)
        token, connection_id = connect(store, name="Walker", read_only=read_only)
        live = live_app(store)
        made.append((live, store))
        return World(store, live, token, connection_id, "walker")

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()


def listed(w):
    return {t.name: t for t in run_client(w.live, w.token, lambda c: c.list_tools())}


def hints_of(tool):
    return tool.annotations.model_dump(by_alias=True, exclude_none=True) if tool.annotations is not None else {}


def refusal(w, name, arguments):
    """The error body a refused call carries (the one shape of 8.1); fails when the call was not refused."""

    async def go(client):
        try:
            await client.call_tool(name, arguments)
        except Exception as exc:
            return exc
        return None

    exc = run_client(w.live, w.token, go)
    assert exc is not None, f"{name} was not refused"
    assert w.token not in str(exc)
    return refusal_in(exc)


def call(w, name, arguments=None):
    return call_json(w.live, w.token, name, arguments or {})


# ---------------------------------------------------------------- the tools that exist (check 15)
def test_a_writing_connection_sees_exactly_the_five_tools_of_the_session(world):
    w = world()
    names = sorted(listed(w))
    assert names == FIVE
    assert not set(names) & set(FORBIDDEN) and not [n for n in names if "delete" in n]  # no AI can make a draft final


def test_each_tool_has_its_hints_and_its_title(world):
    tools = listed(world())
    for name, (wanted, title) in HINTS.items():
        found = hints_of(tools[name])
        assert {k: found.get(k) for k in wanted} == wanted, (name, found)
        assert title in (tools[name].title, found.get("title")), (name, tools[name].title)


def test_each_tool_takes_the_arguments_of_the_plan_and_none_takes_a_query(world):
    tools = listed(world())
    for name, wanted in ARGUMENTS.items():
        have = set((tools[name].inputSchema or {}).get("properties") or {})
        assert wanted <= have, (name, sorted(wanted - have))
        assert not have & {"query", "cypher", "statement"}, (name, sorted(have))
    assert set((tools["read_method_guide"].inputSchema or {}).get("properties") or {}) == {
        "session"
    }  # one step at a time (30 Nov): a part's own guide sections, optional


def test_a_read_only_connection_sees_only_the_two_read_tools(world):
    w = world(read_only=True)
    assert tool_names(w.live, w.token) == [
        "goal_chain",
        "read_audits",
        "read_daily_question",
        "read_day",
        "read_grid",
        "read_history",
        "read_method_guide",
        "read_node",
        "read_proposals",
        "read_reflections",
        "read_rules",
        "read_session_script",
        "read_settings",
        "read_traceability",
    ]
    assert call(w, "read_session_script")["position"]["question_id"] == "1.1"  # it may read the session


def test_a_read_only_connection_that_calls_a_writing_tool_anyway_is_refused_and_nothing_is_stored(world):
    w = world(read_only=True)
    before = counts(w.store)
    for name, arguments in (
        ("save_draft", {"session": "centre", "question": "1.1", "value": "A text."}),
        ("open_session", {"session": "morning-1"}),
        ("skip_session", {"session": "help"}),
    ):
        assert refusal(w, name, arguments)["rule"] == "this_connection_is_read_only", name
    assert draft_count(w.store) == 0 and counts(w.store) == before
    assert not settings_of(w.store).get("setup_skipped") and not settings_of(w.store).get("setup_opened")


# ---------------------------------------------------------------- reading the session (checks 16, 17)
def test_the_first_read_on_a_blank_store_is_the_first_part_at_its_first_question(world):
    """Check 16: no part named, nothing drafted."""
    w = world(blank=True)
    out = call(w, "read_session_script")
    assert out["position"]["question_id"] == "1.1" and out["position"]["label"] == LABEL["centre"]
    assert out["drafts"] == [] and out["ai_reads_why"] is True
    page = read(
        w.store, session="centre"
    )  # the whole part is the page's read now; the connector's tool serves one step (test_one_step_connector.py)
    ids = [q["id"] for q in page["questions"]]
    assert ids == CENTRE_IDS and page["questions"] == mod("content").questions(
        SCRIPT, "centre"
    )  # the file's own, object for object
    assert out["how_to_run"].strip() and out["how_to_run"] == mod("content").connector_text()


def test_every_question_object_of_the_file_comes_through_the_connector_unchanged(world):
    """Check 17: each of the 23 parts, branch questions included, compared id by id with deep equality. L.0 belongs to no part."""

    w = world()
    set_setting(
        w.store,
        "setup_kept",
        ["centre", "ring", "start", "cost-and-obstacles", f"block:{GOAL}", f"routine:{GOAL}", "ring-check:1"],
    )
    w.store.query("MATCH (n:Node {id: 'g-c'}) SET n.ongoing = true RETURN n.id AS id")
    scope_of = {
        "block": GOAL,
        "routine": GOAL,
        "after-this-goal": GOAL,
        "next-step-unclear": GOAL,
        "ongoing-target": "g-c",
        "ring-check": "1",
    }
    seen = {}

    def read_all():
        # The whole part is the page's read; the connector's tool serves one step at a time (test_one_step_connector.py).
        page_only = {
            "offered",
            "say_once",
            "offered_items",
            "foundations",  # 4.9's areas, which the page shows once (the old connector stripped it too)
        }  # what the page's read adds to a question and the connector never served
        return [
            {
                "questions": [
                    {k: v for k, v in x.items() if k not in page_only}
                    for x in read(w.store, session=part["id"], scope=scope_of.get(part["id"]))["questions"]
                ]
            }
            for part in SCRIPT["sessions"]
        ]

    returned = {}  # question id -> [(part id, served object, whether that part asks it also)]
    for part, out in zip(SCRIPT["sessions"], read_all(), strict=True):
        asked_also = set((part.get("asks_also") or {}).get("questions") or [])
        for q in out["questions"]:
            returned.setdefault(q["id"], []).append((part["id"], q, q["id"] in asked_also))
    for qid, found in returned.items():
        # a question id comes back for a second part only when that part's `asks_also.questions` names it, and then it is the owning part's object exactly
        owners = [part_id for part_id, _, also in found if not also]
        assert len(owners) == 1, f"{qid} is returned for {len(owners)} parts that do not ask it also: {owners}"
        for part_id, q, _ in found:
            assert q == QUESTION[qid], f"{qid} served to {part_id} differs from the file's object"
        seen[qid] = next(q for _, q, also in found if not also)
    assert len(QUESTION) == 85  # 6.7c, the sharpest hours (2.0.4); 4.8b, the least kept up (2.0.6)
    differing = sorted(i for i in QUESTION if i != "L.0" and seen.get(i) != QUESTION[i])
    assert not differing, f"these ids differ or are missing: {differing}"
    assert set(seen) == set(QUESTION) - {"L.0"}  # none extra


def test_the_read_through_the_connector_leaves_private_drafts_out_while_the_switch_is_off(world):
    """The connector half of the read: the AI's reading is the privacy-filtered one, the page's is whole (route test below)."""
    w = world(reads_why=False)
    save(w.store, body("2.1", "I will have a boat that floats."))
    save(w.store, body("1.4a", "Me in the boat at Cawsand."))
    assert [d["key"] for d in call(w, "read_session_script", {"session": "centre"})["drafts"]] == [
        "centre|1.4a|0"
    ]  # 2.1 is private, 1.4a is not


# ---------------------------------------------------------------- saving (checks 25, 37, 62)
def test_save_draft_through_the_connector_is_the_persons_words_relayed(world):
    w = world()
    before = counts(w.store)
    call(w, "save_draft", {"session": "centre", "question": "1.1", "value": "A text."})
    d = draft(w.store, "centre|1.1|0")
    assert (d["value"], d["rev"], d["status"]) == ("A text.", 1, "open")
    assert (d["written_by"], d["written_via"]) == ("person", f"ai:{w.connection_id}")
    assert counts(w.store) == before  # no event, Meta.seq unchanged


def test_a_dict_saved_through_the_connector_on_3_7_is_stored_as_the_dict(world):
    w = world()
    value = {"when": "the garage is too cold to work", "i_will": "put the heater lamp on and do fifteen minutes"}
    call(w, "save_draft", {"session": "cost-and-obstacles", "question": "3.7", "item": "1", "value": value})
    assert draft(w.store, "centre|3.7|1")["value"] == value


def test_a_question_only_the_page_answers_is_refused_through_the_connector_in_the_one_error_shape(world):
    w = world()
    error = refusal(w, "save_draft", {"session": "centre", "question": "1.4b", "value": "Yes"})
    assert {"code", "rule", "message", "field", "fix", "nothing_written"} <= set(error)
    assert error["rule"] == "an_ai_cannot_answer_this_question" and error["nothing_written"] is True
    assert draft_count(w.store) == 0
    save(w.store, body("1.4b", "Yes"))  # the twin: the page saves it
    assert draft(w.store, "centre|1.4b|0")["value"] == "Yes"


def test_a_save_that_names_no_revision_counts_as_revision_0(world):
    """`base_rev` defaults to 0: a second save that did not read the first is kept as a version, not lost."""
    w = world()
    call(w, "save_draft", {"session": "centre", "question": "1.1", "value": "First."})
    call(w, "save_draft", {"session": "centre", "question": "1.1", "value": "Second."})
    d = draft(w.store, "centre|1.1|0")
    assert d["value"] == "First." and [a["value"] for a in d["alts"]] == ["Second."]
    call(w, "save_draft", {"session": "centre", "question": "1.1", "value": "Third.", "base_rev": d["rev"]})
    assert draft(w.store, "centre|1.1|0")["value"] == "Third."  # the twin: naming the revision replaces


def test_a_suggestion_is_saved_and_then_adopted_through_the_connector(world):
    """Check 37 and ruling 7, through the tools."""
    w = world()
    save_all(w.store, plain(qids={"5.1"}))
    save_all(w.store, plain(qids={"6.1"}))
    item, words = "draft:g-a|5.1|3", "Open the shed and do five minutes."
    call(w, "save_draft", {"session": "routine", "question": "6.3", "item": item, "scope": GOAL, "suggestion": words})
    held = draft(w.store, f"{GOAL}|6.3|{item}")
    assert held["suggestion"] == words and held["suggested_by"] == "agent:walker" and held["value"] is None
    call(
        w, "save_draft", {"session": "routine", "question": "6.3", "item": item, "scope": GOAL, "use_suggestion": True}
    )
    d = draft(w.store, f"{GOAL}|6.3|{item}")
    assert d["value"] == words and d["value_source"] == "suggested_adopted"
    assert (
        refusal(w, "save_draft", {"session": "centre", "question": "1.1", "suggestion": "x"})["rule"]
        == "an_ai_cannot_suggest_here"
    )


def test_the_marker_is_refused_where_it_is_not_an_answer_and_taken_where_it_is(world):
    w = world()
    assert (
        refusal(w, "save_draft", {"session": "centre", "question": "1.4a", "value": MARK})["rule"]
        == "not_yet_known_is_not_an_answer_here"
    )
    assert draft(w.store, "centre|1.4a|0") is None
    call(w, "save_draft", {"session": "how-possible", "question": "1.7", "value": MARK})
    assert draft(w.store, "centre|1.7|0")["value"] == MARK


# ---------------------------------------------------------------- passing and opening a session (checks 61, 125)
def test_skip_session_help_through_the_connector_is_one_event_by_the_person_via_the_ai(world):
    w = world()
    before = counts(w.store)
    call(w, "skip_session", {"session": "help"})
    assert settings_of(w.store)["setup_skipped"] == ["help"]
    events = settings_events(w.store, "skip_session")
    assert len(events) == 1 and events[0]["actor"] == "person" and events[0]["via"] == f"ai:{w.connection_id}"
    after = counts(w.store)
    assert after[0] == before[0] + 1
    call(w, "skip_session", {"session": "help"})  # a second call
    assert counts(w.store) == after


def test_skip_session_of_a_part_that_is_not_optional_through_the_connector_is_refused(world):
    w = world()
    before = counts(w.store)
    assert refusal(w, "skip_session", {"session": "block"})["rule"] == "only_an_optional_part_is_passed"
    assert counts(w.store) == before


def test_open_session_through_the_connector_records_the_part_and_returns_where_it_stands(world):
    w = world()
    set_setting(w.store, "setup_kept", ["centre"])
    out = call(w, "open_session", {"session": "morning-1"})
    assert LABEL["morning-1"] in json.dumps(out, ensure_ascii=False)
    assert settings_of(w.store)["setup_opened"] == ["morning-1"]
    assert (
        refusal(w, "open_session", {"session": "how-possible"})["rule"] == "this_part_needs_another_first"
    )  # N20, through the tool too


# ---------------------------------------------------------------- the page's route and the three operations at the door
@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "page")
    yield s
    s.close()


@pytest.fixture
def app(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def test_the_script_route_is_the_read_for_the_persons_page(app, store):
    r = app.get("/api/setup/script")
    assert r.status_code == 200, r.text
    assert r.json() == json.loads(json.dumps(read(store)))
    assert r.json()["position"]["question_id"] == "1.1"


@pytest.mark.parametrize("query", ["session=ring", "session=block&scope=g-a"])
def test_the_script_route_takes_a_session_and_a_scope(app, store, query):
    set_setting(store, "setup_kept", ["centre", "ring"])  # the parts the page reads below need these kept (N20)
    r = app.get(f"/api/setup/script?{query}")
    assert r.status_code == 200, r.text
    parts = dict(p.split("=") for p in query.split("&"))
    expected = read(store, session=parts["session"], scope=parts.get("scope"))
    assert r.json() == json.loads(json.dumps(expected))
    assert r.json()["session"]["id"] == parts["session"]


def test_the_script_route_names_a_session_that_does_not_exist(app):
    bad(app.get("/api/setup/script?session=no-such-part"), 404, "no_such_session")
    bad(app.get("/api/setup/script?session=9"), 404, "no_such_session")  # a number is no part


def test_the_script_route_shows_the_page_every_draft_while_the_connector_hides_the_private_ones(tmp_path, client):
    s = loaded_store(tmp_path / "off", reads_why=False)
    save(s, body("2.1", "I will have a boat that floats."))
    r = client(s, allowed_origins=[ORIGIN], clock=CLOCK_MON).get("/api/setup/script?session=centre")
    assert [d["key"] for d in r.json()["drafts"]] == ["centre|2.1|0"]  # the person's own page reads everything
    s.close()


def test_save_draft_at_the_door_is_the_persons_save_through_the_web(app, store):
    r = post(app, "save_draft", body("1.1", "A text."))
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True and r.json()["result"]["rev"] == 1
    d = draft(store, "centre|1.1|0")
    assert (d["written_by"], d["written_via"]) == ("person", "web")


def test_a_refusal_at_the_door_is_the_one_error_shape(app, store):
    bad(post(app, "save_draft", body("1.2", "31 August 2027")), 422, "a_draft_value_has_the_wrong_shape", field="value")
    assert draft_count(store) == 0


def test_skip_and_open_session_at_the_door(app, store):
    set_setting(store, "setup_kept", ["centre"])  # `morning-1` is opened once the centre is kept (N20)
    assert post(app, "open_session", {"session": "morning-1"}).status_code == 200
    assert post(app, "skip_session", {"session": "help"}).status_code == 200
    s = settings_of(store)
    assert s["setup_opened"] == ["morning-1"] and s["setup_skipped"] == ["help"]
    r = post(app, "skip_session", {"session": "ring"})
    assert r.status_code in (409, 422) and r.json()["error"]["rule"] == "only_an_optional_part_is_passed"
