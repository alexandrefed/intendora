"""Slice 5b: each connected AI has its own record. Written by the tester; the builder never edits tests/.

Pins acceptance check 7 (the service half: a token that is unknown or revoked is refused, and a revocation is felt on the very next
call) and check 11 (a disconnected AI is refused at once, nothing is written, its drafts and History stay), and the service half of
checks 2 and 4 (an unapproved or read-only AI is refused with the plan's own sentences; after approval it writes). Stories 4.1, 4.8
(service half) and 7.1 (service half); architecture 7.5 `:Connection` and AD-13. The rules are the owner's: only an approved AI
writes, a signed-in AI is read-only until he approves it, a token is shown once and never stored in clear, a disconnected AI is
refused at once.

Names the builder must implement (all from the plan's section 3 and the 5b brief; "derived" marks the tester's reading where the
brief is silent):

    intendora.ops.ids.connection_id()                          `c-` plus 8 characters of the file's base32 alphabet
    intendora.ops.connections                                  connect_ai, ensure_oauth_connection, approve_connection, revoke_ai,
                                                               list_connections, connection_for_token, writer_check
    intendora.ops.run.service_write(store, *, actor, via, connection=None, work, now=None)   work(tx, ctx) -> returned
    intendora.web.routes.connections                        GET /api/connections; POST /api/ops/connect_ai, approve_connection,
                                                               revoke_ai (OPERATIONS)
    intendora connect-ai --name <name> [--read-only] --store <folder>
    token       `itd_` + secrets.token_urlsafe(32)  (47 characters); the store keeps `token_hash` = SHA-256 hex of the token text
    rule ids    connecting_an_ai_happens_in_the_app, approving_an_ai_happens_in_the_app, an_ai_name_is_already_used,
                an_ai_name_is_1_to_40_characters, this_connection_is_unknown, this_connection_was_disconnected,
                this_connection_is_read_only
    constraints a_connection_has_one_id, a_token_is_used_once (their names are the rule an integrity refusal reports)

Choices of the tester: `ensure_oauth_connection` takes `provider` as the plan's signature says, so the provider rule of section 3
is pinned only as far as the value passed is the value stored (the derivation from a client id is not pinned: see the report);
`list_connections` may or may not list a disconnected AI, so a test that reads a disconnected one reads the store itself; a revoke
of an already revoked one may answer ok or refuse, the tests pin only that it writes nothing.
"""

import hashlib
import json
import logging
import re
from unittest.mock import patch

import pytest
from support_cli import HELD, all_events, loaded_path, rows, run
from support_record_and_patch import CLOCK_MON, NOW_MON, NOW_TUE, ORIGIN, counts, open_loaded

from conftest import mod
from intendora.ops import OpError

TOKEN_FORM = re.compile(r"^itd_[A-Za-z0-9_-]{43}$")
ID_FORM = re.compile(r"^c-[0-9abcdefghjkmnpqrstvwxyz]{8}$")
CHATGPT = "https://chatgpt.com/oauth/client.json"
UNKNOWN_ID = "c-zzzzzzzz"
UNAPPROVED = "This AI is not approved yet, so nothing was saved. Open your Intendora app, Settings, Connected AIs, approve it, then say go on."
READ_ONLY_TEXT = "This AI may read but not write, so nothing was saved. Open your Intendora app, Settings, Connected AIs, to let it write."
DISCONNECTED_TEXT = "This AI was disconnected in Intendora."
RO, GONE, UNKNOWN = "this_connection_is_read_only", "this_connection_was_disconnected", "this_connection_is_unknown"
WEB, CLI, AGENT = {"Origin": ORIGIN}, {"Intendora-Client": "cli"}, {"Intendora-Agent": "helper"}


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    mod("schema").ensure(s)  # the constraints of this slice, whether or not the loader ran them
    yield s
    s.close()


@pytest.fixture
def app(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


# ---------------------------------------------------------------- helpers
def ask(store, operation, body, *, actor="person", via="web", now=NOW_MON):
    """One operation of `intendora.ops.connections`, as the door would call it."""
    return getattr(mod("ops.connections"), operation)(store, body, actor=actor, via=via, now=now)


def make_token(store, name="Claude Code", **more):
    out = ask(store, "connect_ai", {"name": name, **more})
    assert out["ok"] is True, out
    return out["result"]


def make_oauth(store, subject="subject-1", name="ChatGPT", client_id=CHATGPT, provider="OpenAI", now=NOW_MON):
    """An old record, read-only and waiting for approval, as every sign-in made one before GR30 (the owner's sign-in now approves at once)."""
    with patch.object(mod("signin"), "PAIRING_APPROVES_WRITES", False):
        return make_owner_oauth(store, subject, name, client_id, provider, now)


def make_owner_oauth(store, subject="subject-1", name="ChatGPT", client_id=CHATGPT, provider="OpenAI", now=NOW_MON):
    """What the owner's own sign-in makes today (GR30): approved at once and not read-only."""
    return mod("ops.connections").ensure_oauth_connection(
        store, client_id=client_id, subject=subject, name=name, provider=provider, now=now
    )


def by_id(store):
    return {r["id"]: r for r in mod("ops.connections").list_connections(store)}


def stored(store, connection_id):
    """The one :Connection as the store holds it (every property), whatever the service lists."""
    found = store.query("MATCH (c:Connection {id: $id}) RETURN properties(c) AS p", {"id": connection_id})
    assert len(found) == 1, (connection_id, found)
    return found[0]["p"]


def all_stored(store):
    return [r["p"] for r in store.query("MATCH (c:Connection) RETURN properties(c) AS p")]


def refuse(call, rule):
    """The refusal `call` raises; its rule id is `rule`. Returns it."""
    with pytest.raises(OpError) as caught:
        call()
    assert caught.value.rule == rule, (caught.value.rule, caught.value.message)
    return caught.value


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def prepare(store, state):
    """A connection in one of the states the writer check tells apart. Returns its id (None for no connection)."""
    if state == "none":
        return None
    if state == "unknown":
        return UNKNOWN_ID
    if state == "token":
        return make_token(store)["connection"]["id"]
    if state == "token_read_only":
        return make_token(store, read_only=True)["connection"]["id"]
    cid = make_oauth(store)["id"]
    if state == "waiting":
        return cid
    ask(store, "approve_connection", {"connection_id": cid, "read_only": state == "read_only"})
    if state == "revoked":
        ask(store, "revoke_ai", {"connection_id": cid})
    return cid


REFUSED = {
    "unknown": (UNKNOWN, None),
    "waiting": (RO, UNAPPROVED),
    "read_only": (RO, READ_ONLY_TEXT),
    "token_read_only": (RO, READ_ONLY_TEXT),
    "revoked": (GONE, DISCONNECTED_TEXT),
}
ALLOWED = ("approved", "token", "none")


def event_body(key="k-5b-1", node="h-daily"):
    return {"kind": "done", "node_id": node, "idempotency_key": key}


def agent_record(store, connection_id, body, now=NOW_MON):
    """`record_event` as an AI would reach it: the agent's name, `ai:<id>` as the door, the connection named."""
    return mod("ops.record").record_event(
        store, body, actor="agent:chatgpt", via=f"ai:{connection_id}", now=now, connection=connection_id
    )


# ================================================================ ids
def test_a_connection_id_is_c_dash_and_eight_base32_characters_and_ids_differ():
    ids = mod("ops.ids")
    made = [ids.connection_id() for _ in range(40)]
    assert all(ID_FORM.match(i) for i in made), made
    assert len(set(made)) == 40  # a counter or a constant would fail here


def test_the_id_of_a_made_connection_has_that_shape(store):
    assert ID_FORM.match(make_token(store)["connection"]["id"])
    assert ID_FORM.match(make_oauth(store)["id"])


# ================================================================ connect_ai: the token, shown once, kept as a hash
def test_connect_ai_returns_a_private_token_once_and_the_record_without_any_secret(store):
    out = make_token(store)
    assert TOKEN_FORM.match(out["token"]), "a token is `itd_` plus secrets.token_urlsafe(32)"
    record = out["connection"]
    assert {"token", "token_hash"}.isdisjoint(record), sorted(record)
    assert (record["name"], record["slug"], record["kind"]) == ("Claude Code", "claude-code", "token")
    assert record["provider"] == "Claude Code"  # derived: with no client id the provider is the name (section 3)
    assert record["read_only"] is False and record["approved_at"] and record["created_at"]
    assert not record.get("revoked_at")


def test_two_tokens_differ(store):
    first, second = make_token(store, "One")["token"], make_token(store, "Two")["token"]
    assert TOKEN_FORM.match(first) and TOKEN_FORM.match(second) and first != second


def test_the_store_holds_the_sha256_of_the_token_and_never_the_token(store):
    out = make_token(store)
    token, cid = out["token"], out["connection"]["id"]
    assert stored(store, cid)["token_hash"] == sha(token)
    everything = json.dumps(all_stored(store), default=str) + json.dumps(
        mod("ops.backup").export_all(store), default=str
    )
    assert len(all_stored(store)) == 1  # the search below looked at a real record
    assert token not in everything
    assert token[4:] not in everything  # nor the random part alone


def test_connect_ai_writes_no_event_and_does_not_move_the_sequence(store):
    before = counts(store)
    make_token(store)
    make_oauth(store)
    assert counts(store) == before


def test_the_list_shows_a_token_connection_approved_and_never_a_hash(store):
    out = make_token(store)
    listed = mod("ops.connections").list_connections(store)
    assert len(listed) == 1
    (record,) = listed
    assert (record["name"], record["slug"], record["kind"]) == ("Claude Code", "claude-code", "token")
    assert record["approved_at"] and record["waiting_for_approval"] is False
    assert "token_hash" not in record and "token" not in record
    assert out["token"] not in json.dumps(record, default=str) and sha(out["token"]) not in json.dumps(
        record, default=str
    )


def test_read_only_is_false_by_default_and_true_when_asked(store):
    assert make_token(store, "Open")["connection"]["read_only"] is False
    assert make_token(store, "Watcher", read_only=True)["connection"]["read_only"] is True
    assert {r["name"]: r["read_only"] for r in mod("ops.connections").list_connections(store)} == {
        "Open": False, "Watcher": True,
    }  # fmt: skip


# ---------------------------------------------------------------- the name
def test_a_second_connection_with_the_same_name_is_refused_and_a_different_name_is_not(store):
    make_token(store, "Claude Code")
    refuse(lambda: ask(store, "connect_ai", {"name": "Claude Code"}), "an_ai_name_is_already_used")
    assert len(all_stored(store)) == 1
    make_token(store, "Claude Desktop")  # must-allow twin
    assert sorted(r["name"] for r in all_stored(store)) == ["Claude Code", "Claude Desktop"]


def test_a_name_that_gives_the_same_slug_is_taken_too(
    store,
):  # derived: the actor `agent:claude-code` would be the same
    make_token(store, "Claude Code")
    refuse(lambda: ask(store, "connect_ai", {"name": "claude code"}), "an_ai_name_is_already_used")
    assert len(all_stored(store)) == 1


@pytest.mark.parametrize("name", ["", "x" * 41])
def test_a_name_of_no_characters_or_41_is_refused(store, name):
    refuse(lambda: ask(store, "connect_ai", {"name": name}), "an_ai_name_is_1_to_40_characters")
    assert all_stored(store) == []


@pytest.mark.parametrize("length", [1, 40])
def test_a_name_of_1_or_40_characters_is_accepted(store, length):  # the twin of the refusals above
    record = make_token(store, "n" * length)["connection"]
    assert len(record["name"]) == length and len(all_stored(store)) == 1


@pytest.mark.parametrize(
    "name,slug",
    [("Claude Code", "claude-code"), ("ChatGPT", "chatgpt"), ("Mr. Helper 2", "mr-helper-2"), ("Walker!", "walker")],
)
def test_the_slug_is_the_name_in_lowercase_with_spaces_as_dashes_and_other_characters_dropped(store, name, slug):
    assert make_token(store, name)["connection"]["slug"] == slug


# ---------------------------------------------------------------- who may connect
def test_an_agent_cannot_connect_an_ai_and_the_person_may_through_the_page_or_the_command_line(store):
    err = refuse(
        lambda: ask(store, "connect_ai", {"name": "Sneaky"}, actor="agent:helper", via="cli"),
        "connecting_an_ai_happens_in_the_app",
    )
    assert err.message
    assert all_stored(store) == []
    assert make_token(store, "Via web")["connection"]["id"]
    out = ask(store, "connect_ai", {"name": "Via cli"}, via="cli")  # must-allow twin
    assert out["ok"] is True and len(all_stored(store)) == 2


def test_an_ai_cannot_connect_an_ai_through_its_own_door(
    store,
):  # derived: via `ai:<id>` is never the person's page or command line
    cid = prepare(store, "approved")
    refuse(
        lambda: ask(store, "connect_ai", {"name": "Offspring"}, actor="agent:chatgpt", via=f"ai:{cid}"),
        "connecting_an_ai_happens_in_the_app",
    )
    assert len(all_stored(store)) == 1


# ================================================================ connection_for_token (acceptance check 7, service half)
def test_the_right_token_finds_its_connection_and_no_other_text_does(store):
    out = make_token(store)
    token, cid = out["token"], out["connection"]["id"]
    other = make_token(store, "Second")
    found = mod("ops.connections").connection_for_token(store, token)
    assert found is not None and found["id"] == cid
    assert mod("ops.connections").connection_for_token(store, other["token"])["id"] == other["connection"]["id"]
    flipped = token[:-1] + ("A" if token[-1] != "A" else "B")
    for wrong in (flipped, token[:-1], token + "x", "", "itd_", sha(token), stored(store, cid)["token_hash"]):
        assert mod("ops.connections").connection_for_token(store, wrong) is None, (
            wrong
        )  # the hash itself is not a token


def test_after_a_revoke_the_token_finds_nothing_on_the_next_call(store):
    out = make_token(store)
    cid = out["connection"]["id"]
    assert mod("ops.connections").connection_for_token(store, out["token"]) is not None
    ask(store, "revoke_ai", {"connection_id": cid})
    assert mod("ops.connections").connection_for_token(store, out["token"]) is None
    assert stored(store, cid)["revoked_at"]  # the record stays: History and drafts name it


def test_an_oauth_connection_has_no_token_and_nothing_finds_it(store):
    make_oauth(store)
    assert "token_hash" not in stored(store, next(iter(by_id(store))))  # no hash at all, not an empty one
    for text in ("", "itd_", "None"):
        assert mod("ops.connections").connection_for_token(store, text) is None


# ================================================================ oauth connections
def test_gr30_the_owners_first_sign_in_is_approved_at_once_and_can_save(store):
    record = make_owner_oauth(store)
    assert record["read_only"] is False and record["approved_at"] and record["waiting_for_approval"] is False
    assert stored(store, record["id"])["approved_at"] == record["approved_at"]
    out = mod("ops.run").service_write(
        store,
        actor="agent:chatgpt",
        via=f"ai:{record['id']}",
        connection=record["id"],
        work=lambda tx, _ctx: tx.query("CREATE (:Probe {k: 'x'})") or "done",
        now=NOW_MON,
    )
    assert out and store.query("MATCH (p:Probe) RETURN count(p) AS n")[0]["n"] == 1


def test_gr30_the_owners_sign_in_and_the_code_pairing_decide_by_the_same_rule(store):
    owner = make_owner_oauth(store)
    paired = mod("ops.connections").pair_connection(
        store,
        client_id="https://claude.ai/x",
        name="Claude",
        provider="Anthropic",
        read_only=not mod("signin").PAIRING_APPROVES_WRITES,
    )
    assert (owner["read_only"], bool(owner["approved_at"])) == (paired["read_only"], bool(paired["approved_at"]))


def test_gr30_an_old_read_only_record_still_refuses_with_the_plain_sentence(store):
    cid = make_oauth(store)["id"]
    err = refuse(lambda: store.transaction(lambda tx: mod("ops.connections").writer_check(tx.query, cid)), RO)
    assert err.message == UNAPPROVED


def test_the_first_sign_in_creates_a_read_only_unapproved_oauth_connection(
    store,
):  # an old record: GR30 made new ones approved
    record = make_oauth(store)
    assert ID_FORM.match(record["id"])
    assert (record["name"], record["slug"], record["kind"]) == ("ChatGPT", "chatgpt", "oauth")
    assert record["read_only"] is True and not record.get("approved_at")
    raw = stored(store, record["id"])
    assert (raw["oauth_client_id"], raw["oauth_subject"], raw["provider"]) == (CHATGPT, "subject-1", "OpenAI")
    assert "token_hash" not in raw


def test_the_same_client_and_subject_give_the_same_record_and_one_row(store):
    first = make_oauth(store)
    second = make_oauth(store, now=NOW_TUE)
    assert second["id"] == first["id"]
    assert len(all_stored(store)) == 1
    assert len(mod("ops.connections").list_connections(store)) == 1


def test_a_second_subject_is_a_second_connection_with_the_next_slug(store):
    first, second, third = make_oauth(store, "s-1"), make_oauth(store, "s-2"), make_oauth(store, "s-3")
    assert len({first["id"], second["id"], third["id"]}) == 3 and len(all_stored(store)) == 3
    assert [r["name"] for r in (first, second, third)] == ["ChatGPT"] * 3
    assert [r["slug"] for r in (first, second, third)] == ["chatgpt", "chatgpt-2", "chatgpt-3"]


def test_a_slug_a_token_connection_already_has_is_not_given_again(store):
    make_token(store, "Claude Code")
    assert (
        make_oauth(
            store, "s-1", name="Claude Code", client_id="https://connector.example.org/c.json", provider="Other"
        )["slug"]
        == "claude-code-2"
    )


def test_the_slug_of_a_disconnected_connection_is_free_again(store):  # derived: the plan says "another LIVE connection"
    first = make_oauth(store, "s-1")
    ask(store, "approve_connection", {"connection_id": first["id"], "read_only": False})
    ask(store, "revoke_ai", {"connection_id": first["id"]})
    assert make_oauth(store, "s-2")["slug"] == "chatgpt"


def test_the_provider_passed_is_the_provider_stored(store):
    other = make_oauth(store, "s-9", name="Walker", client_id="https://connector.example.org/c.json", provider="Walker")
    assert stored(store, other["id"])["provider"] == "Walker"


# ================================================================ approve_connection
def test_the_person_on_the_page_approves_an_ai_and_the_list_no_longer_waits_for_it(store):
    cid = make_oauth(store)["id"]
    assert by_id(store)[cid]["waiting_for_approval"] is True
    out = ask(store, "approve_connection", {"connection_id": cid, "read_only": False})
    assert out["ok"] is True
    after = by_id(store)[cid]
    assert after["approved_at"] and after["read_only"] is False and after["waiting_for_approval"] is False


def test_approval_keeps_the_first_approval_time_and_can_make_it_read_only(store):
    cid = make_oauth(store)["id"]
    ask(store, "approve_connection", {"connection_id": cid, "read_only": False}, now=NOW_MON)
    first = stored(store, cid)["approved_at"]
    assert first
    ask(store, "approve_connection", {"connection_id": cid, "read_only": True}, now=NOW_TUE)
    again = stored(store, cid)
    assert again["approved_at"] == first and again["read_only"] is True


@pytest.mark.parametrize(
    "actor,via",
    [("person", "cli"), ("agent:helper", "cli"), ("person", "ai:c-aaaaaaaa"), ("agent:chatgpt", "web")],
    ids=["person-on-the-command-line", "agent", "person-via-an-ai-door", "agent-claiming-the-page"],
)
def test_only_the_person_on_the_page_approves(store, actor, via):
    cid = make_oauth(store)["id"]
    refuse(
        lambda: ask(store, "approve_connection", {"connection_id": cid, "read_only": False}, actor=actor, via=via),
        "approving_an_ai_happens_in_the_app",
    )
    raw = stored(store, cid)
    assert not raw.get("approved_at") and raw["read_only"] is True  # nothing changed
    assert by_id(store)[cid]["waiting_for_approval"] is True
    ask(store, "approve_connection", {"connection_id": cid, "read_only": False})  # must-allow twin: the page
    assert stored(store, cid)["approved_at"]


def test_a_disconnected_ai_cannot_be_approved(store):
    cid = make_oauth(store)["id"]
    ask(store, "revoke_ai", {"connection_id": cid})
    refuse(lambda: ask(store, "approve_connection", {"connection_id": cid, "read_only": False}), GONE)
    assert not stored(store, cid).get("approved_at")


def test_an_unknown_connection_cannot_be_approved_or_disconnected(
    store,
):  # derived: the same rule id as the writer check
    make_oauth(store)
    refuse(lambda: ask(store, "approve_connection", {"connection_id": UNKNOWN_ID, "read_only": False}), UNKNOWN)
    refuse(lambda: ask(store, "revoke_ai", {"connection_id": UNKNOWN_ID}), UNKNOWN)
    assert len(all_stored(store)) == 1 and not all_stored(store)[0].get("approved_at")


# ================================================================ revoke_ai (acceptance check 11, service half)
def test_revoke_sets_the_time_and_keeps_the_record(store):
    out = make_token(store)
    cid = out["connection"]["id"]
    before = counts(store)
    assert not stored(store, cid).get("revoked_at")
    ask(store, "revoke_ai", {"connection_id": cid})
    assert stored(store, cid)["revoked_at"] and stored(store, cid)["name"] == "Claude Code"
    assert counts(store) == before  # a connection change writes no event
    assert by_id(store).get(cid, {}).get("waiting_for_approval", False) is False


def test_a_second_revoke_writes_nothing(store):
    cid = make_token(store)["connection"]["id"]
    ask(store, "revoke_ai", {"connection_id": cid}, now=NOW_MON)
    first = stored(store, cid)["revoked_at"]
    try:  # noqa: SIM105
        ask(store, "revoke_ai", {"connection_id": cid}, now=NOW_TUE)
    except OpError:
        pass  # the plan says only "a second call writes nothing"
    assert stored(store, cid)["revoked_at"] == first


@pytest.mark.parametrize("via", ["web", "cli"])
def test_the_person_disconnects_from_the_page_or_the_command_line(store, via):
    cid = make_token(store)["connection"]["id"]
    ask(store, "revoke_ai", {"connection_id": cid}, via=via)
    assert stored(store, cid)["revoked_at"]


@pytest.mark.parametrize(
    "actor,via",
    [("agent:helper", "cli"), ("agent:chatgpt", "ai:c-aaaaaaaa")],
    ids=["agent", "ai-door"],
)
def test_an_agent_cannot_disconnect_an_ai(
    store, actor, via
):  # derived: connecting and approving are the person's, and so is this
    cid = make_token(store)["connection"]["id"]
    with pytest.raises(OpError):
        ask(store, "revoke_ai", {"connection_id": cid}, actor=actor, via=via)
    assert not stored(store, cid).get("revoked_at")
    ask(store, "revoke_ai", {"connection_id": cid})  # must-allow twin
    assert stored(store, cid)["revoked_at"]


# ================================================================ list_connections
def test_waiting_for_approval_is_true_only_for_an_unapproved_oauth_one_that_is_not_disconnected(store):
    token = make_token(store)["connection"]["id"]
    waiting = make_oauth(store, "s-1")["id"]
    approved = make_oauth(store, "s-2")["id"]
    gone = make_oauth(store, "s-3")["id"]
    ask(store, "approve_connection", {"connection_id": approved, "read_only": False})
    ask(store, "revoke_ai", {"connection_id": gone})
    listed = by_id(store)
    assert listed[waiting]["waiting_for_approval"] is True
    assert listed[token]["waiting_for_approval"] is False
    assert listed[approved]["waiting_for_approval"] is False
    assert gone not in listed or listed[gone]["waiting_for_approval"] is False
    assert [r["id"] for r in listed.values() if r["waiting_for_approval"]] == [waiting]


def test_the_list_never_carries_a_hash_or_a_token(store):
    make_token(store, "One")
    make_token(store, "Two")
    make_oauth(store)
    listed = mod("ops.connections").list_connections(store)
    assert len(listed) == 3
    for record in listed:
        assert "token_hash" not in record and "token" not in record, sorted(record)


# ================================================================ the writer check, and the one place that runs it
@pytest.mark.parametrize("state", sorted(REFUSED))
def test_the_writer_check_refuses_with_the_plans_rule_and_words(store, state):
    cid = prepare(store, state)
    rule, message = REFUSED[state]
    err = refuse(lambda: store.transaction(lambda tx: mod("ops.connections").writer_check(tx.query, cid)), rule)
    if message is not None:
        assert err.message == message
    assert mod("ops.result").error_body(err)["error"]["nothing_written"] is True


@pytest.mark.parametrize("state", ALLOWED[:2])
def test_the_writer_check_lets_an_approved_ai_and_a_token_through(store, state):  # the twins of the refusals
    cid = prepare(store, state)
    store.transaction(lambda tx: mod("ops.connections").writer_check(tx.query, cid))


def test_a_disconnected_ai_is_told_so_before_anything_about_approval_or_read_only(
    store,
):  # derived: the order of the plan's list
    waiting = make_oauth(store, "s-1")["id"]
    ask(store, "revoke_ai", {"connection_id": waiting})
    err = refuse(lambda: store.transaction(lambda tx: mod("ops.connections").writer_check(tx.query, waiting)), GONE)
    assert err.message == DISCONNECTED_TEXT


def test_a_new_oauth_one_is_read_only_by_default_yet_is_told_it_is_not_approved_not_that_it_is_read_only(store):
    cid = make_oauth(store)["id"]
    assert (
        stored(store, cid)["read_only"] is True
    )  # both rules hold; the plan's order says "not approved yet" comes first
    err = refuse(lambda: store.transaction(lambda tx: mod("ops.connections").writer_check(tx.query, cid)), RO)
    assert err.message == UNAPPROVED


# ---------------------------------------------------------------- service_write
@pytest.mark.parametrize("state", sorted(REFUSED))
def test_service_write_refuses_and_writes_nothing_and_never_runs_the_work(store, state):
    cid = prepare(store, state)
    rule, message = REFUSED[state]
    log = []

    def work(tx, ctx):
        log.append(ctx)
        tx.query("CREATE (:Probe {k: 'x'})")
        return "done"

    err = refuse(
        lambda: mod("ops.run").service_write(
            store, actor="agent:chatgpt", via=f"ai:{cid}", connection=cid, work=work, now=NOW_MON
        ),
        rule,
    )
    if message is not None:
        assert err.message == message
    assert log == [] and store.query("MATCH (p:Probe) RETURN count(p) AS n")[0]["n"] == 0
    if cid in by_id(store):
        assert not by_id(store)[cid].get("last_write_at")


@pytest.mark.parametrize("state", ALLOWED)
def test_service_write_runs_the_work_in_one_transaction_for_an_approved_ai_a_token_and_no_connection(store, state):
    cid = prepare(store, state)
    seen = []

    def work(tx, ctx):
        seen.append((ctx.actor, ctx.via, ctx.connection))
        tx.query("CREATE (:Probe {k: 'x'})")
        return {"made": 1}

    out = mod("ops.run").service_write(
        store, actor="agent:chatgpt", via=f"ai:{cid}", connection=cid, work=work, now=NOW_MON
    )
    assert out == {"made": 1}  # it returns what `work` returned
    assert seen == [("agent:chatgpt", f"ai:{cid}", cid)]
    assert store.query("MATCH (p:Probe) RETURN count(p) AS n")[0]["n"] == 1
    if cid is not None:
        assert by_id(store)[cid]["last_write_at"]


def test_service_write_rolls_back_when_the_work_fails_and_does_not_mark_the_write(store):
    cid = prepare(store, "approved")

    def work(tx, ctx):
        tx.query("CREATE (:Probe {k: 'x'})")
        raise RuntimeError("the work failed")

    with pytest.raises(RuntimeError):
        mod("ops.run").service_write(
            store, actor="agent:chatgpt", via=f"ai:{cid}", connection=cid, work=work, now=NOW_MON
        )
    assert store.query("MATCH (p:Probe) RETURN count(p) AS n")[0]["n"] == 0
    assert not by_id(store)[cid].get("last_write_at")


def test_last_write_at_moves_with_each_write_and_not_with_a_refused_one(store):
    cid = prepare(store, "approved")

    def write(now):
        return mod("ops.run").service_write(
            store,
            actor="agent:chatgpt",
            via=f"ai:{cid}",
            connection=cid,
            work=lambda tx, ctx: None,  # noqa: ARG005
            now=now,
        )

    assert not by_id(store)[cid].get("last_write_at")
    write(NOW_MON)
    first = by_id(store)[cid]["last_write_at"]
    assert first
    write(NOW_TUE)
    second = by_id(store)[cid]["last_write_at"]
    assert second and second != first
    kept = stored(store, cid)["last_write_at"]
    ask(store, "revoke_ai", {"connection_id": cid})
    refuse(lambda: write(NOW_MON), GONE)
    assert stored(store, cid)["last_write_at"] == kept  # a refused write leaves it where it was


# ---------------------------------------------------------------- run.write, through record_event on the loaded fixture
@pytest.mark.parametrize("state", sorted(REFUSED))
def test_a_refused_ai_leaves_the_event_count_and_the_sequence_where_they_were(store, state):
    cid = prepare(store, state)
    rule, message = REFUSED[state]
    before = counts(store)
    err = refuse(lambda: agent_record(store, cid, event_body()), rule)
    if message is not None:
        assert err.message == message
    assert counts(store) == before


@pytest.mark.parametrize("state", ["approved", "token"])
def test_an_approved_ai_writes_one_event_and_the_connection_is_marked(store, state):
    cid = prepare(store, state)
    events, seq = counts(store)
    out = agent_record(store, cid, event_body())
    assert out["ok"] is True and len(out["events"]) == 1
    assert counts(store) == (events + 1, seq + 1)
    assert by_id(store)[cid]["last_write_at"]


def test_no_connection_at_all_still_writes_as_before(
    store,
):  # the twin: connection=None is the page, the command line and every old caller
    events, _ = counts(store)
    out = mod("ops.record").record_event(store, event_body(), actor="person", via="web", now=NOW_MON)
    assert out["ok"] is True and counts(store)[0] == events + 1


def test_a_refusal_burns_no_key_so_the_same_command_runs_once_the_person_approves(store):
    cid = prepare(store, "waiting")
    before = counts(store)
    refuse(lambda: agent_record(store, cid, event_body("k-same")), RO)
    assert counts(store) == before
    ask(store, "approve_connection", {"connection_id": cid, "read_only": False})
    out = agent_record(store, cid, event_body("k-same"))
    assert out["ok"] is True and counts(store)[0] == before[0] + 1


def test_a_disconnected_ai_is_refused_even_when_it_retries_a_key_it_used_before_and_its_history_stays(store):
    # derived: "refused at once" holds for a replay too; check 11: nothing new is written, what it wrote stays
    cid = prepare(store, "approved")
    agent_record(store, cid, event_body("k-old"))
    events_after_write = counts(store)
    ask(store, "revoke_ai", {"connection_id": cid})
    refuse(lambda: agent_record(store, cid, event_body("k-old")), GONE)
    refuse(lambda: agent_record(store, cid, event_body("k-new", "h-count2")), GONE)
    assert counts(store) == events_after_write  # its one event is still there, and nothing was added
    assert stored(store, cid)["revoked_at"]


# ================================================================ the schema
def raw_create(store, **props):
    return store.query("CREATE (c:Connection) SET c = $props RETURN c.id AS id", {"props": props})


def test_a_connection_has_one_id(store):
    raw_create(store, id="c-aaaaaaaa", token_hash="h-1")
    with pytest.raises(Exception) as caught:
        raw_create(store, id="c-aaaaaaaa", token_hash="h-2")
    assert mod("ops.result").error_body(caught.value)["error"]["rule"] == "a_connection_has_one_id"
    raw_create(store, id="c-bbbbbbbb", token_hash="h-3")  # must-allow twin: another id, another hash
    assert len(all_stored(store)) == 2


def test_a_token_is_used_once(store):
    raw_create(store, id="c-aaaaaaaa", token_hash="h-1")
    with pytest.raises(Exception) as caught:
        raw_create(store, id="c-bbbbbbbb", token_hash="h-1")
    assert mod("ops.result").error_body(caught.value)["error"]["rule"] == "a_token_is_used_once"
    assert len(all_stored(store)) == 1


def test_connections_with_no_hash_do_not_collide(store):  # a guard: two oauth connections have no token_hash
    raw_create(store, id="c-aaaaaaaa")
    raw_create(store, id="c-bbbbbbbb")
    assert len(all_stored(store)) == 2


# ================================================================ the page's routes
def post(c, operation, body, headers=WEB):
    return c.post(f"/api/ops/{operation}", json=body, headers=headers)


def rule_of(response):
    body = response.json()
    assert body["ok"] is False and body["error"]["nothing_written"] is True, body
    return body["error"]["rule"]


def test_the_person_lists_connections_and_sees_the_one_that_waits(store, app):
    make_oauth(store)
    r = app.get("/api/connections", headers=WEB)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and len(body["connections"]) == 1, body
    (waiting,) = body["connections"]
    assert (waiting["name"], waiting["provider"], waiting["kind"]) == ("ChatGPT", "OpenAI", "oauth")
    assert waiting["waiting_for_approval"] is True and "token_hash" not in waiting


def test_the_command_line_person_may_list_too_and_an_agent_may_not(store, app):
    make_oauth(store)
    assert app.get("/api/connections", headers=CLI).status_code == 200  # the person on the command line is the person
    refused = app.get("/api/connections", headers=AGENT)
    assert refused.status_code == 403 and rule_of(refused) == "connecting_an_ai_happens_in_the_app", refused.text
    assert "ChatGPT" not in refused.text  # the refusal tells an agent nothing about the list


def test_the_list_over_http_never_shows_a_token_or_its_hash(store, app):
    made = post(app, "connect_ai", {"name": "Claude Code"}).json()["result"]
    make_oauth(store)
    r = app.get("/api/connections", headers=WEB)
    assert len(r.json()["connections"]) == 2
    assert made["token"] not in r.text and sha(made["token"]) not in r.text and "token_hash" not in r.text


def test_connect_ai_over_http_shows_the_token_once_and_stores_its_hash(store, app):
    r = post(app, "connect_ai", {"name": "Claude Code", "read_only": True})
    assert r.status_code == 200, r.text
    body = r.json()
    token = body["result"]["token"]
    assert body["ok"] is True and TOKEN_FORM.match(token) and r.text.count(token) == 1
    record = body["result"]["connection"]
    assert "token_hash" not in record and record["read_only"] is True
    assert stored(store, record["id"])["token_hash"] == sha(token)


def test_connect_ai_over_http_is_the_persons_only(store, app):
    for headers in (AGENT, {}):  # an agent, and a write with no door at all
        r = post(app, "connect_ai", {"name": "Sneaky"}, headers)
        assert r.status_code >= 400
        assert rule_of(r) in ("connecting_an_ai_happens_in_the_app", "a_write_names_its_door")
    assert all_stored(store) == []
    assert rule_of(post(app, "connect_ai", {"name": "Sneaky"}, AGENT)) == "connecting_an_ai_happens_in_the_app"
    assert post(app, "connect_ai", {"name": "Via cli"}, CLI).status_code == 200  # twins: the command line, and the page
    assert post(app, "connect_ai", {"name": "Via web"}, WEB).status_code == 200
    assert len(all_stored(store)) == 2


def test_approve_over_http_works_from_the_page_only(store, app):
    cid = make_oauth(store)["id"]
    body = {"connection_id": cid, "read_only": False}
    for headers in (CLI, AGENT):
        r = post(app, "approve_connection", body, headers)
        assert r.status_code >= 400 and rule_of(r) == "approving_an_ai_happens_in_the_app", r.text
    assert by_id(store)[cid]["waiting_for_approval"] is True
    r = post(app, "approve_connection", body, WEB)
    assert r.status_code == 200 and r.json()["ok"] is True, r.text
    assert by_id(store)[cid]["waiting_for_approval"] is False


def test_revoke_over_http_from_the_page_and_the_command_line_not_from_an_agent(store, app):
    one, two = make_token(store, "One")["connection"]["id"], make_token(store, "Two")["connection"]["id"]
    assert post(app, "revoke_ai", {"connection_id": one}, AGENT).status_code >= 400
    assert not stored(store, one).get("revoked_at")
    assert post(app, "revoke_ai", {"connection_id": one}, WEB).status_code == 200
    assert post(app, "revoke_ai", {"connection_id": two}, CLI).status_code == 200
    assert stored(store, one)["revoked_at"] and stored(store, two)["revoked_at"]


def test_the_first_signed_in_ai_reads_as_waiting_and_after_approval_its_write_goes_through_end_to_end(store, app):
    cid = make_oauth(store)["id"]
    assert app.get("/api/connections", headers=WEB).json()["connections"][0]["waiting_for_approval"] is True
    refuse(lambda: agent_record(store, cid, event_body()), RO)
    assert post(app, "approve_connection", {"connection_id": cid, "read_only": False}).status_code == 200
    assert agent_record(store, cid, event_body())["ok"] is True
    assert post(app, "revoke_ai", {"connection_id": cid}).status_code == 200
    refuse(lambda: agent_record(store, cid, event_body("k-after", "h-count2")), GONE)


# ================================================================ a token value appears in no other place
def test_the_token_is_in_one_response_and_nowhere_else(store, app, caplog):
    caplog.set_level(logging.DEBUG)
    created = post(app, "connect_ai", {"name": "Claude Code"})
    token = created.json()["result"]["token"]
    assert TOKEN_FORM.match(token) and created.text.count(token) == 1
    other = make_oauth(store)["id"]
    responses = [
        app.get("/api/connections", headers=WEB),
        app.get("/api/connections", headers=AGENT),
        app.get("/api/export", headers=WEB),
        app.get("/api/day", headers=WEB),
        post(app, "approve_connection", {"connection_id": other, "read_only": False}),
        post(app, "connect_ai", {"name": "Claude Code"}),  # a refusal: the name is taken
        post(app, "revoke_ai", {"connection_id": created.json()["result"]["connection"]["id"]}),
    ]
    assert responses[0].status_code == 200 and responses[-2].status_code >= 400
    for r in responses:
        assert token not in r.text, r.request.url
    assert token not in caplog.text
    assert token not in json.dumps(all_stored(store), default=str)
    assert token not in json.dumps(mod("ops.backup").export_all(store), default=str)
    assert (
        store.query(
            "MATCH (e:Event) WHERE e.after_json CONTAINS $t OR e.note CONTAINS $t RETURN count(e) AS n", {"t": token}
        )[0]["n"]
        == 0
    )


@pytest.mark.parametrize("operation", ["approve_connection", "revoke_ai", "connect_ai"])
def test_a_token_pasted_where_an_id_or_a_name_goes_is_not_echoed_in_the_refusal(store, app, operation):
    token = post(app, "connect_ai", {"name": "Claude Code"}).json()["result"]["token"]
    body = {"name": token} if operation == "connect_ai" else {"connection_id": token, "read_only": False}
    r = post(app, operation, body)
    assert r.status_code >= 400 and token not in r.text, r.text
    assert rule_of(r) in (UNKNOWN, "an_ai_name_is_1_to_40_characters")


def test_the_token_in_a_direct_refusal_is_not_echoed_either(store):
    token = make_token(store)["token"]
    for call in (
        lambda: ask(store, "approve_connection", {"connection_id": token, "read_only": False}),
        lambda: ask(store, "revoke_ai", {"connection_id": token}),
        lambda: ask(store, "connect_ai", {"name": token}),
    ):
        with pytest.raises(OpError) as caught:
            call()
        assert token not in " ".join([repr(caught.value), str(caught.value), caught.value.message, caught.value.path])


# ================================================================ the command line
@pytest.fixture
def path(tmp_path):
    return loaded_path(tmp_path)


def connections_on_disk(path):
    return rows(
        path,
        "MATCH (c:Connection) RETURN c.name AS name, c.slug AS slug, c.kind AS kind, c.read_only AS read_only, "
        "c.approved_at AS approved_at, c.token_hash AS token_hash, c.created_at AS created_at",
    )


def token_lines(r):
    return [line for line in r.out.splitlines() if line.startswith("itd_")]


def test_connect_ai_prints_its_token_once_on_its_own_line_and_the_store_holds_only_the_hash(path, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDECODE", "1")
    before = all_events(path)
    r = run(capsys, "connect-ai", "--name", "walker", "--store", path, "--as-person")
    assert r.code == 0, r.text
    (line,) = token_lines(r)
    assert TOKEN_FORM.match(line), line  # the whole line is the token and nothing else
    assert r.text.count(line) == 1 and line not in r.err
    (record,) = connections_on_disk(path)
    assert (record["name"], record["slug"], record["kind"], record["read_only"]) == ("walker", "walker", "token", False)
    assert record["approved_at"] and record["token_hash"] == sha(line)
    assert line not in json.dumps(record, default=str)
    assert all_events(path) == before  # a connection writes no event


def test_connect_ai_in_a_claude_session_without_as_person_exits_2_naming_the_rule_and_makes_nothing(
    path, capsys, monkeypatch
):
    monkeypatch.setenv("CLAUDECODE", "1")
    r = run(capsys, "connect-ai", "--name", "walker", "--store", path)
    assert r.code == 2 and "a_claude_session_names_its_agent" in r.err, r.text
    assert token_lines(r) == [] and connections_on_disk(path) == []
    # the twin is the test above: the same command with --as-person exits 0


def test_connect_ai_outside_a_claude_session_needs_no_flag_and_read_only_is_kept(path, capsys):
    r = run(capsys, "connect-ai", "--name", "Claude Code", "--read-only", "--store", path)
    assert r.code == 0, r.text
    assert len(token_lines(r)) == 1
    (record,) = connections_on_disk(path)
    assert (record["name"], record["slug"], record["read_only"]) == ("Claude Code", "claude-code", True)


@pytest.mark.parametrize("how", ["flag", "environment"])
def test_an_agent_cannot_connect_an_ai_from_the_command_line(path, capsys, monkeypatch, how):
    argv = ["connect-ai", "--name", "walker", "--store", path]
    if how == "flag":
        argv += ["--agent", "helper"]
    else:
        monkeypatch.setenv("INTENDORA_AGENT", "helper")
    r = run(capsys, *argv)
    assert r.code == 2 and "connecting_an_ai_happens_in_the_app" in r.err, r.text
    assert token_lines(r) == [] and connections_on_disk(path) == []


def test_connect_ai_refuses_a_name_that_is_taken_or_too_long_with_exit_2(path, capsys):
    assert run(capsys, "connect-ai", "--name", "walker", "--store", path).code == 0
    r = run(capsys, "connect-ai", "--name", "walker", "--store", path)
    assert r.code == 2 and "an_ai_name_is_already_used" in r.err and token_lines(r) == [], r.text
    r = run(capsys, "connect-ai", "--name", "x" * 41, "--store", path)
    assert r.code == 2 and "an_ai_name_is_1_to_40_characters" in r.err and token_lines(r) == [], r.text
    assert [c["name"] for c in connections_on_disk(path)] == ["walker"]


def test_connect_ai_while_the_service_holds_the_store_prints_the_held_message_and_exits_5(path, capsys):
    held = mod("store").open_store(str(path))  # held by this process, as the service would hold it
    try:
        r = run(capsys, "connect-ai", "--name", "walker", "--store", path)
        assert r.code == 5, r.text
        assert HELD in r.err and "Traceback" not in r.text and token_lines(r) == []
        assert held.query("MATCH (c:Connection) RETURN count(c) AS n")[0]["n"] == 0
    finally:
        held.close()
    assert (
        run(capsys, "connect-ai", "--name", "walker", "--store", path).code == 0
    )  # must-allow twin: once it is let go
    assert [c["name"] for c in connections_on_disk(path)] == ["walker"]


def test_a_token_printed_by_the_command_line_finds_its_connection(path, capsys):
    r = run(capsys, "connect-ai", "--name", "walker", "--store", path)
    (line,) = token_lines(r)
    s = mod("store").open_store(str(path))
    try:
        found = mod("ops.connections").connection_for_token(s, line)
        assert found is not None and found["name"] == "walker"
        assert mod("ops.connections").connection_for_token(s, line[:-1] + ("A" if line[-1] != "A" else "B")) is None
    finally:
        s.close()
