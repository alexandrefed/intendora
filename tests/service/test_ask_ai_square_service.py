# ruff: noqa: F811
"""`Ask my AI` from an empty square, the server half: the prompt for a square, `propose` for a square, and the app of each connection. Written by the tester; the builder never edits tests/.

Contract: the plan of 29 Nov 2026 "Ask my AI from an empty square", section "the lead's conditions" (1 to 3). Product words are quoted in backticks.

Names the builder implements. The plan names the operations and their fields but not every spelling; "derived" marks the tester's reading and the builder follows it or says so first.
    intendora.ops.paste.square_prompt(store, body, *, actor, via, now=None, connection=None, centre=None)          (derived: the module, as `read_paste_prompt` lives there)
        body   {parent_id, position}
        result {"ok": True, "result": {"linked": <text>, "full": <text>}}                                          (derived: the two forms, by these keys)
        the person in the app only, like `read_paste_prompt`; also on the web door as the operation `square_prompt`   (derived)
        `linked` is the text a link carries: parent id, position, the goal's title at most, and the instructions. The page builds
        `https://chatgpt.com/?q=` + the percent-encoded `linked`; that URL is pinned under 2,000 characters.
        `full` is the text `Copy the prompt` copies: the goal, its test of done and its why, what is already in the 3x3, the instructions; built through
        `view.ai_filter`, the filter the connector's reads use, never a check of its own.
        refused (derived): a position that is not 1 to 8, an unknown parent, a square that is not empty.
    intendora.ops.proposals.propose(...)   the square form {parent_id, position, type, title, reason, fields}, with no `session` and no `question`; the same
        result shape as today ({"batch_id", "proposals": [{"id", "kind", "status": "waiting"}]}); it only waits (no node, no link). The connector tool accepts it too.
    intendora.ops.proposals.decide_proposal   `confirm` of a square proposal, with the person's own reason: makes the node and its SUPPORTS link under `parent_id`
        at `position`, through the same check as `Add here` (`create_node`); a position filled meanwhile is refused with the placement sentence, nothing written.
    intendora.ops.connections.list_connections (and `GET /api/connections`)   each item carries `app`: "chatgpt", "claude" or None, read from the host of the
        redirect address its OAuth client registered (derived: `chatgpt.com` and its subdomains, `claude.ai` and its subdomains), never from the name.

Every must-refuse case sits beside the must-allow twin that proves it is not a blanket refusal; every refusal checks that nothing was written.
"""

import urllib.parse

import pytest
from support_connector_serve import call_json, connect, live_app, refusal_in, run_client
from support_decide_proposal import decide, proposal
from support_note_shown import refused_somehow
from support_place_move_retire import USED, link_count, node_count
from support_privacy import FIELD_MARKERS, OBSTACLE_MARKERS, PURPOSE_FIELDS, leaks
from support_public_sign_in import PLAIN_CLIENT, oauth_connections
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, counts, good, new_key, post
from support_store import connect_who, loaded_store, set_setting

# the fixtures `stand` and `real` and the helpers of the registration tests, reused so the app is read from a real client registration
from test_connection_named_after_client import CHATGPT_REDIRECT, ELSEWHERE_REDIRECT, PLAIN_TOKEN, registered, source_for
from test_public_sign_in import session, stand  # noqa: F401  (the fixture)

from conftest import mod
from intendora.ops import OpError

PARENT = "g-b"  # a related Goal with positions 2 and 4 to 8 free; h-both is at 1 and h-b-only at 3
FREE, TAKEN = 2, 1
TITLE = "Sell the little boat"
TEST_OF_DONE = "TOD-MARK the boat is handed over and paid for"
LINK_BASE = "https://chatgpt.com/?q="


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def plant_goal(store, reads_why):
    """Give `g-b` a title and a test of done to look for, and put a marker in every private field of it (and an obstacle plan, which no AI ever reads)."""
    sets = ", ".join(f"n.{f} = ${f}" for f in FIELD_MARKERS)
    params = {
        **FIELD_MARKERS,
        "title": TITLE,
        "tod": TEST_OF_DONE,
    }
    done = store.query(
        f"MATCH (n:Node {{id: '{PARENT}'}}) SET {sets}, n.title = $title, n.test_of_done = $tod RETURN count(n) AS n",
        params,
    )
    assert done[0]["n"] == 1
    store.query(
        f"MATCH (g:Goal {{id: '{PARENT}'}}) CREATE (o:Obstacle {{id: 'o-planted', when_words: $w, i_will_words: $i, position: 1}})-[:OBSTACLE_OF]->(g) RETURN o.id AS id",
        {"w": OBSTACLE_MARKERS[0], "i": OBSTACLE_MARKERS[1]},
    )
    set_setting(store, "ai_reads_why", reads_why)


def prompt(store, position=FREE, parent=PARENT, actor="person", via="web", **more):
    return mod("ops.paste").square_prompt(
        store, {"parent_id": parent, "position": position, **more}, actor=actor, via=via, now=NOW_MON
    )


def forms(store, **kw):
    out = prompt(store, **kw)
    assert out["ok"] is True, out
    result = out["result"]
    assert isinstance(result["linked"], str) and result["linked"].strip()
    assert isinstance(result["full"], str) and result["full"].strip()
    return result["linked"], result["full"]


def link_of(text, base=LINK_BASE):
    return base + urllib.parse.quote(text, safe="")


# ---------------------------------------------------------------- 1. the prompt for a square (condition 1)
def test_the_linked_form_names_the_square_and_the_instructions_and_nothing_private(store):
    plant_goal(store, reads_why=True)  # even with the switch ON the link carries no why: a URL lands in history
    linked, _ = forms(store)
    assert PARENT in linked and str(FREE) in linked
    assert "propose" in linked, "the instructions end with `propose` for that square"
    assert leaks(linked, list(FIELD_MARKERS.values())) == [], "no why in the linked form, whatever the switch says"
    assert leaks(linked, OBSTACLE_MARKERS) == []
    assert TEST_OF_DONE not in linked, "the goal's title at most, not its test of done"


def test_the_linked_form_names_neither_the_sibling_squares_nor_the_test_of_done(store):
    plant_goal(store, reads_why=True)
    linked, full = forms(store)
    assert "h-both" not in linked and "h-b-only" not in linked, (
        "what is in the 3x3 is read by the connector, not carried by the link"
    )
    assert "h-both" in full and "h-b-only" in full, "twin: the full text does say what is already in the 3x3 (derived)"
    assert TEST_OF_DONE in full and TITLE in full, "twin: the full text names the goal and its test of done"


def test_a_chatgpt_link_made_of_the_linked_form_is_under_2000_characters(store):
    plant_goal(store, reads_why=True)
    linked, _ = forms(store)
    assert len(link_of(linked)) < 2000, len(link_of(linked))
    assert len(link_of(linked, "https://claude.ai/new?q=")) < 2000


def test_the_linked_form_stays_short_even_for_a_long_title(store):
    """derived: the link holds the title at most, so a very long title must not push it over the limit (the server cuts it, or leaves it out)."""
    plant_goal(store, reads_why=True)
    store.query(
        f"MATCH (n:Node {{id: '{PARENT}'}}) SET n.title = $t RETURN n.id AS id", {"t": "A very long title " * 40}
    )
    linked, _ = forms(store)
    assert len(link_of(linked)) < 2000, len(link_of(linked))


def test_with_the_why_private_neither_form_holds_the_why(store):
    plant_goal(store, reads_why=False)
    linked, full = forms(store)
    assert leaks(linked, list(FIELD_MARKERS.values())) == []
    assert leaks(full, list(FIELD_MARKERS.values())) == [], (
        f"the full form leaked: {leaks(full, list(FIELD_MARKERS.values()))}"
    )
    assert leaks(full, OBSTACLE_MARKERS) == [] and leaks(linked, OBSTACLE_MARKERS) == []
    assert TEST_OF_DONE in full, "twin: the full form is not simply empty, it still says the goal and its test of done"


def test_with_the_why_allowed_the_full_text_holds_it_and_the_obstacle_plans_never(store):
    """derived: the plan says the full text `may` hold the why; pinned that it does, or the privacy test above could pass by a form that holds nothing."""
    plant_goal(store, reads_why=True)
    _, full = forms(store)
    held = leaks(full, list(FIELD_MARKERS.values()))
    assert held, "with the switch on, the full text carries at least part of the why"
    assert len(held) <= len(PURPOSE_FIELDS)
    assert leaks(full, OBSTACLE_MARKERS) == [], "the obstacle plans never reach an AI, nor a text meant for one"


def test_the_full_form_is_built_by_the_connector_filter_not_by_a_check_of_its_own(store, monkeypatch):
    """derived: pinned by the seam, since the plan says the rule lives once. A filter that drops one more key makes that key vanish from the full text."""
    plant_goal(store, reads_why=True)
    from intendora import view

    real_filter = view.ai_filter
    called = []

    def spy(result, ai_reads_why, private_questions):
        called.append(ai_reads_why)
        return real_filter(result, ai_reads_why, private_questions)

    monkeypatch.setattr(view, "ai_filter", spy)
    forms(store)
    assert called, "`square_prompt` must go through `intendora.view.ai_filter` (looked up at call time)"


@pytest.mark.parametrize(
    "more, rule",
    [
        ({"position": 9}, "a_position_is_1_to_8"),
        ({"position": 0}, "a_position_is_1_to_8"),
        ({"parent": "g-nosuch"}, None),
        ({"position": TAKEN}, None),
    ],
    ids=["nine", "zero", "unknown-parent", "occupied-square"],
)
def test_a_prompt_is_refused_for_what_is_not_an_empty_square_beside_the_square_that_is(store, more, rule):
    """derived: the four refusals; the rule id is pinned only where the file's own rule exists."""
    before = counts(store)
    with pytest.raises(OpError) as caught:
        prompt(store, **more)
    if rule:
        assert caught.value.rule == rule
    assert counts(store) == before
    assert prompt(store, position=FREE)["ok"] is True


def test_a_prompt_for_a_square_is_the_persons_in_the_app_beside_the_person(store):
    before = counts(store)
    with pytest.raises(OpError):
        prompt(store, actor="agent:chatgpt", via="ai:c-x")
    assert counts(store) == before
    assert prompt(store)["ok"] is True


def test_the_prompt_is_on_the_web_door_beside_the_unknown_operation(mon, store):
    """derived: the page asks for the words through `POST /api/ops/square_prompt`, like `read_paste_prompt`."""
    r = post(mon, "square_prompt", {"parent_id": PARENT, "position": FREE, "idempotency_key": new_key()})
    assert r.status_code == 200, r.text
    assert r.json()["result"]["linked"] and r.json()["result"]["full"]
    gone = post(mon, "square_prompt_no_such", {"parent_id": PARENT, "position": FREE, "idempotency_key": new_key()})
    assert gone.status_code in (404, 422)


# ---------------------------------------------------------------- 2. `propose` for a square (condition 2)
def square_body(**more):
    body = {
        "parent_id": PARENT,
        "position": FREE,
        "type": "Step",
        "title": "Book the survey",
        "reason": "The sale cannot go ahead without it.",
        "fields": {},
    }
    body.update(more)
    return body


@pytest.fixture
def ai(store):
    return connect_who(store, name="ChatGPT")


def refuses(call):
    """An operation called in-process that refuses: it raises the one refusal type (the exact rule id is the tester's invention here)."""
    with pytest.raises(OpError) as caught:
        call()
    assert caught.value.rule and caught.value.rule != "no_such_operation"
    return caught.value


def propose(store, who, body, now=NOW_MON):
    return mod("ops.proposals").propose(store, body, now=now, **who.kw)


def waiting(store):
    return store.query(
        "MATCH (p:Proposal) WHERE p.status = 'waiting' RETURN properties(p) AS p ORDER BY p.created_at, p.id"
    )


def test_a_square_proposal_outside_the_setup_only_waits_in_proposals(store, ai):
    nodes, links = node_count(store), link_count(store)
    out = propose(store, ai, square_body())
    assert out["ok"] is True
    (made,) = out["result"]["proposals"]
    assert made["status"] == "waiting"
    (stored,) = [r["p"] for r in waiting(store)]
    assert stored["id"] == made["id"] and "Book the survey" in stored["payload_json"]
    assert node_count(store) == nodes and link_count(store) == links, "an AI never places: no node and no square"
    listed = mod("ops.proposals").read_proposals(store, status="waiting", now=NOW_MON, **ai.kw)["proposals"]
    assert [p["id"] for p in listed] == [made["id"]]
    assert store.query("MATCH (n:Node {title: 'Book the survey'}) RETURN count(n) AS n")[0]["n"] == 0


@pytest.mark.parametrize(
    "more",
    [
        {"position": 9},
        {"position": 0},
        {"parent_id": "g-nosuch"},
        {"type": "Planet"},
        {"title": "  "},
    ],
    ids=["nine", "zero", "unknown-parent", "unknown-type", "blank-title"],
)
def test_a_square_proposal_that_is_not_a_square_is_refused_beside_the_one_that_is(store, ai, more):
    before = counts(store)
    refuses(lambda: propose(store, ai, square_body(**more)))
    assert counts(store) == before and waiting(store) == []
    assert propose(store, ai, square_body())["ok"] is True


def test_the_old_form_still_needs_its_session_and_question(store, ai):
    """guard: loosening `session` must not turn `propose` into a tool that accepts a body that names neither a square nor a part."""
    before = counts(store)
    refuses(lambda: propose(store, ai, {"nodes": [{"type": "Step", "title": "Loose"}]}))
    assert counts(store) == before and waiting(store) == []
    assert propose(store, ai, square_body())["ok"] is True


def test_a_read_only_connection_cannot_propose_for_a_square_beside_the_writer(store):
    before = counts(store)
    reader = connect_who(store, name="Reader", read_only=True)
    refuses(lambda: propose(store, reader, square_body()))
    assert counts(store) == before and waiting(store) == []
    writer = connect_who(store, name="Writer")
    assert propose(store, writer, square_body())["ok"] is True


def test_the_connector_takes_the_square_form_without_session_or_question(tmp_path):
    """The real connector: the tool's own schema must let the square form through, not only the operation under it."""
    from support_connector_serve import make_store

    s = make_store(tmp_path / "c")
    token, _ = connect(s)
    live = live_app(s)
    try:
        tools = {t.name: t for t in run_client(live, token, lambda c: c.list_tools())}
        schema = tools["propose"].inputSchema
        assert {"parent_id", "position", "type", "title", "reason"} <= set(schema["properties"]), sorted(
            schema["properties"]
        )
        assert "session" not in schema.get("required", []) and "question" not in schema.get("required", [])
        out = call_json(live, token, "propose", square_body())
        found = out.get("result", out)
        assert found["proposals"][0]["status"] == "waiting", out
        with pytest.raises(Exception) as caught:
            call_json(live, token, "propose", {"parent_id": "g-b"})  # twin: a body that names a parent and nothing else
        assert refusal_in(caught.value)
    finally:
        live.stop()
        s.close()


# ---------------------------------------------------------------- keeping it places it, through the check `Add here` meets
REASON = "The survey is what lets this goal move, in my words."


def one_waiting(store, ai, **more):
    (made,) = propose(store, ai, square_body(**more))["result"]["proposals"]
    return made["id"]


def positions_under(store, parent):
    rows = store.query(
        "MATCH (c:Node)-[l:SUPPORTS]->(p:Node {id:$p}) WHERE l.ended_at IS NULL AND l.position IS NOT NULL RETURN c.id AS c, l.position AS pos",
        {"p": parent},
    )
    return {r["c"]: r["pos"] for r in rows}


def test_keeping_it_places_it_in_the_square_with_the_persons_reason(mon, store, ai):
    pid = one_waiting(store, ai)
    nodes, links = node_count(store), link_count(store)
    good(decide(mon, pid, "confirm", reason=REASON))
    assert proposal(store, pid)["status"] == "confirmed"
    node_id = proposal(store, pid)["result_id"]
    assert node_count(store) == nodes + 1 and link_count(store) == links + 1
    assert positions_under(store, PARENT)[node_id] == FREE
    made = store.query("MATCH (n:Node {id:$id}) RETURN properties(n) AS p", {"id": node_id})[0]["p"]
    assert made["title"] == "Book the survey"
    link = store.query(
        "MATCH (:Node {id:$id})-[l:SUPPORTS]->(:Node {id:$p}) RETURN properties(l) AS l", {"id": node_id, "p": PARENT}
    )[0]["l"]
    assert link["reason"] == REASON and link["position"] == FREE, (
        "the words are the person's, never the AI's suggestion"
    )


def test_a_position_filled_in_between_is_refused_at_keep_with_the_placement_sentence_and_nothing_is_placed(
    mon, store, ai
):
    pid = one_waiting(store, ai)
    good(
        post(
            mon,
            "create_node",
            {
                "type": "Step",
                "title": "Mine, by hand",
                "parent_id": PARENT,
                "position": FREE,
                "reason": "It helps.",
                "idempotency_key": new_key(),
            },
        )
    )
    before, nodes, links = counts(store), node_count(store), link_count(store)
    r = decide(mon, pid, "confirm", reason=REASON)
    assert r.status_code == 409, r.text
    err = r.json()["error"]
    assert (
        err["rule"] == "one_node_per_position_under_a_parent"
        and err["message"].startswith(USED)
        and err["nothing_written"] is True
    )
    assert counts(store) == before and node_count(store) == nodes and link_count(store) == links
    assert proposal(store, pid)["status"] == "waiting", (
        "it stays waiting: the person may still reject it or edit the position"
    )
    twin = one_waiting(store, ai, position=4, title="Another one")
    good(decide(mon, twin, "confirm", reason=REASON))


def test_an_ai_cannot_keep_its_own_square_proposal_but_the_person_can(mon, store, ai):
    pid = one_waiting(store, ai)
    before, nodes = counts(store), node_count(store)
    r = mon.post(
        "/api/ops/decide_proposal",
        json={"proposal_id": pid, "decision": "confirm", "reason": REASON, "idempotency_key": new_key()},
        headers={"Intendora-Agent": "helper"},
    )
    assert r.status_code == 409, r.text
    assert counts(store) == before and node_count(store) == nodes and proposal(store, pid)["status"] == "waiting"
    good(decide(mon, pid, "confirm", reason=REASON))


def test_keeping_with_no_reason_is_refused_beside_keeping_with_one(mon, store, ai):
    pid = one_waiting(store, ai)
    before, nodes = counts(store), node_count(store)
    refused_somehow(decide(mon, pid, "confirm", reason="  "))
    assert counts(store) == before and node_count(store) == nodes
    good(decide(mon, pid, "confirm", reason=REASON))


# ---------------------------------------------------------------- 3. each connection carries its app (condition 3)
def app_of(store, connection_id):
    listed = {c["id"]: c for c in mod("ops.connections").list_connections(store)}
    assert "app" in listed[connection_id], f"a connection in the list carries `app`: {sorted(listed[connection_id])}"
    return listed[connection_id]["app"]


def made(stand, client):
    """`(store, connection)`: the first call of a signed-in AI whose client registered as `client` (None: it registered nothing), as the connector makes it."""
    s, live = stand(public=source_for(PLAIN_CLIENT, PLAIN_TOKEN, client))
    session(live, PLAIN_TOKEN, "peek")
    (connection,) = oauth_connections(s)
    return s, connection


def test_a_client_registered_on_chatgpt_com_is_the_app_chatgpt_whatever_its_name(stand):
    s, connection = made(stand, registered("My helper", CHATGPT_REDIRECT))
    assert app_of(s, connection["id"]) == "chatgpt"


@pytest.mark.parametrize(
    "redirect, name, expected",
    [
        ("https://claude.ai/api/mcp/auth_callback", "Anything at all", "claude"),
        (ELSEWHERE_REDIRECT, "ChatGPT", None),
        (ELSEWHERE_REDIRECT, "Claude", None),
        ("https://chatgpt.com.evil.example/cb", "ChatGPT", None),
        ("https://notclaude.ai/cb", "Claude", None),
    ],
    ids=["claude-host", "chatgpt-name-elsewhere", "claude-name-elsewhere", "lookalike-chatgpt", "lookalike-claude"],
)
def test_the_app_comes_from_the_redirect_host_never_from_the_name(stand, redirect, name, expected):
    """Beside the two allowed twins above and below: a name that says ChatGPT or Claude is not enough, and a host that merely contains the word is not the host."""
    s, connection = made(stand, registered(name, redirect))
    assert app_of(s, connection["id"]) == expected


def test_a_client_that_registered_nothing_has_no_app(stand):
    s, connection = made(stand, None)
    assert app_of(s, connection["id"]) is None


def test_renaming_the_connection_does_not_change_its_app(stand):
    """There is no rename operation yet, so the name is rewritten in the store, as a rename would."""
    s, connection = made(stand, registered("ChatGPT", CHATGPT_REDIRECT))
    assert app_of(s, connection["id"]) == "chatgpt"
    s.query(
        "MATCH (c:Connection {id:$id}) SET c.name = 'Claude', c.slug = 'claude' RETURN c.id AS id",
        {"id": connection["id"]},
    )
    assert app_of(s, connection["id"]) == "chatgpt", "the app is the registration's, not the display name's"


def test_a_private_token_connection_called_chatgpt_has_no_app(store):
    """No registration, no app: the name `ChatGPT` typed by the person says nothing about the host."""
    out = mod("ops.connections").connect_ai(store, {"name": "ChatGPT"}, actor="person", via="web", now=NOW_MON)
    assert app_of(store, out["result"]["connection"]["id"]) is None


def test_the_connections_route_carries_the_app_beside_the_ones_that_have_none(mon, store):
    mod("ops.connections").connect_ai(store, {"name": "Claude"}, actor="person", via="web", now=NOW_MON)
    r = mon.get("/api/connections", headers={"Origin": ORIGIN})
    assert r.status_code == 200, r.text
    listed = r.json()["connections"]
    assert listed and all("app" in c for c in listed), listed
    assert [c["app"] for c in listed] == [None], "a token connection named `Claude` still has no app"
