"""Slice fix-rehearsal-2: what a ChatGPT rehearsal on the served app showed after the first goal's block and routine were kept. Written by the tester; the builder never edits tests/.

Measured in the rehearsal:
  * the offer of another goal (part `another-goal`, question 4.11) was saved under the scope the AI sent, the goal just finished, so the position never found
    the pick, treated the loop as done and fell back to the first question of the script (centre, 1.1);
  * the connection of the owner's ChatGPT was stored with the GitHub account number as its client id and so was never named after the registered client.

Contract pinned (derived from the measurements and the owner's brief; "assumed" marks what the tester chose):
  1. a part that is not for a goal and not per moment keeps its drafts under the scope `centre`, whatever scope the caller sends, and reads them there;
  2. after the first goal's block and routine the position is `another-goal`, 4.11 item "1"; once 4.11 item 1 names a related goal, by its handle or by its id, the
     position is `block` for THAT goal: its scope and item are the node's id (never the handle) and the label carries the goal's title (assumed: the label is the part's
     label for that goal, so it contains the title);
  3. opening `another-goal` without answering 4.11 does not end the loop;
  4. every part of the first sitting done: no session, `question_id` none, `done` true, label "First sitting done", no questions; never centre/1.1;
  4b. a part waiting at its moment is returned instead when there is one. ASSUMED, the app has no rule for this yet: `morning-1` is due from the day after the
      day the first sitting was finished (the script's own `moment` is `morning_day_1_to_3`); the same day nothing is due;
  5. a signed-in call is named after the registered client and stored under the registered client's id, read through the REAL provider (see `signed_in`);
  6. the instructions carry the line about `position.done`, verbatim, in both copies, at the end of the section "The end of a part".
"""

import asyncio
import time
from datetime import timedelta

import pytest
from fastmcp.server.auth.auth import AccessToken
from mcp.shared.auth import OAuthClientInformationFull
from support_connector_serve import serve_copy
from support_keepv2 import TITLES, Sitting
from support_public_sign_in import CHATGPT_REDIRECTS, OWNER_ID, PROBE_TOOLS, oauth_connections
from support_setup_drafts_and_tools import NOW_MON, all_drafts, body, open_, read
from support_setup_drafts_and_tools import save as raw_save
from test_public_sign_in import real, session  # noqa: F401  (the fixtures)

from conftest import mod

NOW_TUE = NOW_MON + timedelta(days=1)
DONE_POSITION = {"session": None, "question_id": None, "done": True, "label": "First sitting done"}


@pytest.fixture
def sitting(tmp_path):
    s = Sitting(tmp_path / "sitting")
    s.through("routine:new:4.1.1")  # the first goal's block and routine kept for real
    yield s
    s.close()


def keys(store, question):
    return sorted(k for k, d in all_drafts(store).items() if d["question"] == question)


def where(sitting, **kw):
    return read(sitting.store, who=sitting.who, **kw)


# ================================================================ 1. a part for no goal keeps its drafts under `centre`
def test_4_11_saved_with_the_scope_of_the_goal_just_finished_lands_under_centre(sitting):
    hull = sitting.ids["new:4.1.1"]
    raw_save(sitting.store, body("4.11", {"item": "new:4.1.4"}, item="1", scope=hull), sitting.who)
    assert keys(sitting.store, "4.11") == ["centre|4.11|1"]


def test_4_11_saved_with_the_scope_centre_also_lands_under_centre_and_a_goal_part_keeps_its_goal_scope(sitting):
    """The twin: the correct scope still works, and a part that IS for a goal (block) still keeps its drafts under the goal."""
    hull = sitting.ids["new:4.1.1"]
    raw_save(sitting.store, body("4.11", {"choice": "Go to my grid"}, item="1", scope="centre"), sitting.who)
    assert keys(sitting.store, "4.11") == ["centre|4.11|1"]
    held = [d["scope"] for d in all_drafts(sitting.store).values() if d["session"] == "block"]
    assert held and set(held) == {hull}  # the block's own answers were saved under the goal's id and still are


# ================================================================ 2. the loop: another goal, then its block
def test_after_the_first_routine_the_position_is_another_goal_4_11_item_1(sitting):
    position = where(sitting)["position"]
    assert (position["session"], position["question_id"], position["item"]) == ("another-goal", "4.11", "1")


@pytest.mark.parametrize("naming", ["handle", "id"])
def test_a_related_goal_named_at_4_11_opens_its_block_by_its_id_whichever_way_it_was_named(sitting, naming):
    learn = sitting.ids["new:4.1.4"]
    named = "new:4.1.4" if naming == "handle" else learn
    # the AI sends the scope of the goal it has just finished, as in the rehearsal
    raw_save(sitting.store, body("4.11", {"item": named}, item="1", scope=sitting.ids["new:4.1.1"]), sitting.who)
    position = where(sitting)["position"]
    assert position["session"] == "block"
    assert position["scope"] == learn
    assert position["item"] in (None, learn) and not str(position["item"] or "").startswith("new:")
    assert TITLES["new:4.1.4"] in position["label"]


def test_go_to_my_grid_at_4_11_sent_with_a_goal_scope_goes_to_the_first_day(sitting):
    """The twin: the other answer, sent with the same wrong scope, ends the loop (so a fix that always opens a block cannot pass)."""
    raw_save(
        sitting.store, body("4.11", {"choice": "Go to my grid"}, item="1", scope=sitting.ids["new:4.1.1"]), sitting.who
    )
    assert where(sitting)["position"]["session"] == "first-day"


# ================================================================ 3. opening the offer does not end the loop
def test_opening_another_goal_without_answering_4_11_keeps_the_position_on_it(sitting):
    open_(sitting.store, "another-goal", who=sitting.who)
    position = where(sitting)["position"]
    assert (position["session"], position["question_id"], position["item"]) == ("another-goal", "4.11", "1")


def test_opening_another_goal_then_answering_go_to_my_grid_goes_on(sitting):
    """The twin of the one above: once answered, the opened offer is over."""
    open_(sitting.store, "another-goal", who=sitting.who)
    raw_save(sitting.store, body("4.11", {"choice": "Go to my grid"}, item="1"), sitting.who)
    assert where(sitting)["position"]["session"] == "first-day"


# ================================================================ 4. the first sitting done: never the first question
def finish_the_first_sitting(sitting):
    raw_save(sitting.store, body("4.11", {"choice": "Go to my grid"}, item="1"), sitting.who)
    open_(sitting.store, "first-day", who=sitting.who)


def test_when_every_part_of_the_first_sitting_is_done_the_position_says_so_and_asks_nothing(sitting):
    finish_the_first_sitting(sitting)
    out = where(sitting)
    position = out["position"]
    for field, value in DONE_POSITION.items():
        assert position[field] == value, field
    assert out["questions"] == []
    assert position["question_id"] != "1.1" and position["session"] != "centre"


def test_before_the_first_sitting_is_done_the_position_is_not_done(sitting):
    """The twin: `done` never shows while a part of the sitting is still to do."""
    position = where(sitting)["position"]
    assert (
        position.get("done") in (None, False)
        and position["session"] is not None
        and position["label"] != "First sitting done"
    )


# ================================================================ 4b. a part waiting at its moment wins over "done"
def test_first_sitting_done_and_a_morning_part_due_gives_that_part(sitting):
    finish_the_first_sitting(sitting)
    out = where(sitting, now=NOW_TUE)
    assert out["position"]["session"] == "morning-1"
    assert out["position"].get("done") in (None, False)
    assert out["questions"]


def test_first_sitting_done_and_nothing_due_gives_done(sitting):
    """The twin, the same sitting read the same day."""
    finish_the_first_sitting(sitting)
    assert where(sitting, now=NOW_MON)["position"]["session"] is None


# ================================================================ 5. the connection is named from its registered client
CHATGPT_REDIRECT = CHATGPT_REDIRECTS[0]
REGISTERED_ID = "registered-chatgpt-client-0001"


@pytest.fixture
def signed_in(real, tmp_path, monkeypatch):  # noqa: F811
    """The REAL provider, as the proxy produces its tokens (read in fastmcp 4.2.5, `OAuthProxy.load_access_token`):

      * the bearer the AI sends is the proxy's own JWT; its payload `client_id` is the client that registered (here `REGISTERED_ID`) and a JTI maps it to the stored upstream
        (GitHub) token;
      * what the tools receive is NOT the JWT's data but the upstream verifier's token: `client_id` and `subject` are the GitHub account number, `claims` hold `sub`, `login`,
        `name`, `email`, `avatar_url` and `github_user_data` (`GitHubTokenVerifier`), and `MultiAuth` then sets `original_client_id` to that same number.
        The registered client's id is in no field of it; the connector has to bring it from the JWT, whatever it calls it.

    So the test registers a client with the real provider, issues the proxy's own JWT for it, stores the mappings as `exchange_authorization_code` does, answers the upstream
    check with the GitHub-shaped token, and serves the real connector with that auth. Returns `serve(name=...)`: `(store, live, jwt, provider)`.
    """
    store, _app, env = real()
    auth = mod("mcp.auth").build_auth(store, env=env, owner_github_id=OWNER_ID)
    provider = auth.server
    models = __import__("fastmcp.server.auth.oauth_proxy.models", fromlist=["x"])

    async def setup(client_name):
        await provider.register_client(
            OAuthClientInformationFull(
                client_id=REGISTERED_ID,
                client_name=client_name,
                redirect_uris=[CHATGPT_REDIRECT],
                token_endpoint_auth_method="none",
                grant_types=["authorization_code", "refresh_token"],
                response_types=["code"],
            )
        )
        jti, upstream = "jti-fixreh2-0001", "up-fixreh2-0001"
        await provider._upstream_token_store.put(
            key=upstream,
            value=models.UpstreamTokenSet(
                upstream_token_id=upstream,
                access_token="gho_invented",
                refresh_token=None,
                refresh_token_expires_at=None,
                expires_at=time.time() + 3600,
                token_type="Bearer",
                scope="read:user",
                client_id=REGISTERED_ID,
                created_at=time.time(),
            ),
            ttl=3600,
        )
        await provider._jti_mapping_store.put(
            key=jti, value=models.JTIMapping(jti=jti, upstream_token_id=upstream, created_at=time.time()), ttl=3600
        )
        return provider.jwt_issuer.issue_access_token(
            client_id=REGISTERED_ID, scopes=["read:user"], jti=jti, expires_in=3600, upstream_claims=None
        )

    async def github_says_yes(_token):
        return AccessToken(
            token="gho_invented",
            client_id=OWNER_ID,
            scopes=["read:user"],
            expires_at=None,
            claims={
                "sub": OWNER_ID,
                "login": "invented-owner",
                "name": None,
                "email": None,
                "avatar_url": None,
                "github_user_data": {"id": int(OWNER_ID), "login": "invented-owner"},
            },
        )

    monkeypatch.setattr(provider._token_validator, "verify_token", github_says_yes)
    lives = []

    def serve(client_name="ChatGPT"):
        provider.get_routes(
            "/mcp"
        )  # the provider builds its token issuer when its routes are made, as the served app does
        jwt = asyncio.run(setup(client_name))
        live, _ = serve_copy(store, tmp_path, {"probe_fixreh2.py": PROBE_TOOLS}, auth=auth)
        lives.append(live)
        return store, live, jwt, provider

    yield serve
    for live in lives:
        getattr(live, "stop", lambda: None)()


def one_call(live, jwt):
    (first,) = session(live, jwt, "peek")
    assert not isinstance(first, Exception), first
    return first


def test_the_token_the_real_proxy_hands_to_tools_carries_the_github_account_in_every_client_field(signed_in):
    """Grounds the next tests in the measurement: the real provider's token names the person's GitHub id as its client, which is the rehearsal's `oauth_client_id`."""
    store, live, jwt, provider = signed_in()
    token = asyncio.run(
        mod("mcp.auth").build_auth(store, env={}, public_auth=provider, owner_github_id=OWNER_ID).verify_token(jwt)
    )
    assert token is not None and token.original_client_id == OWNER_ID and token.claims["sub"] == OWNER_ID


def test_a_call_signed_in_through_the_real_provider_makes_a_connection_named_after_the_registered_client(signed_in):
    store, live, jwt, _ = signed_in()
    first = one_call(live, jwt)
    (made,) = oauth_connections(store)
    assert first["caller"]["connection"] == made["id"]
    assert made["name"] == "ChatGPT"
    assert made["provider"] != "AI" and made["provider"] in ("ChatGPT", "OpenAI")
    assert made["oauth_client_id"] == REGISTERED_ID != made["oauth_subject"]
    assert made["oauth_subject"] == OWNER_ID


def test_a_client_that_registered_under_another_name_is_named_by_it_not_chatgpt(signed_in):
    """The twin: the name comes from what the client registered, so a fix that hard-codes ChatGPT cannot pass."""
    store, live, jwt, _ = signed_in(client_name="Some Other Assistant")
    one_call(live, jwt)
    (made,) = oauth_connections(store)
    assert made["name"] == "Some Other Assistant" and made["oauth_client_id"] == REGISTERED_ID


def test_two_calls_make_one_connection_not_two(signed_in):
    store, live, jwt, _ = signed_in()
    first = one_call(live, jwt)
    second = one_call(live, jwt)
    assert first["caller"]["connection"] == second["caller"]["connection"] and len(oauth_connections(store)) == 1


def test_an_existing_connection_named_ai_for_that_client_is_renamed_on_its_next_call(signed_in):
    store, live, jwt, _ = signed_in()
    ops = mod("ops.connections")
    old = ops.ensure_oauth_connection(store, client_id=REGISTERED_ID, subject=OWNER_ID, name="AI", provider="AI")
    ops.approve_connection(store, {"connection_id": old["id"], "read_only": False}, actor="person", via="web")
    first = one_call(live, jwt)
    (made,) = oauth_connections(store)
    assert made["id"] == old["id"] == first["caller"]["connection"]  # the same connection, not a second one
    assert made["name"] == "ChatGPT" and made["provider"] != "AI"
    assert made.get("approved_at")  # what the person approved stays approved


def test_a_connection_with_a_name_the_person_may_have_chosen_is_not_renamed(signed_in):
    """The twin: only the last-resort name "AI" is replaced."""
    store, live, jwt, _ = signed_in()
    ops = mod("ops.connections")
    old = ops.ensure_oauth_connection(
        store, client_id=REGISTERED_ID, subject=OWNER_ID, name="My assistant", provider="OpenAI"
    )
    one_call(live, jwt)
    (made,) = oauth_connections(store)
    assert made["id"] == old["id"] and made["name"] == "My assistant"


def test_a_row_keyed_by_the_github_number_is_never_handed_to_a_newly_registered_client(signed_in):
    """Must-refuse: a row whose client id is the GitHub number (the old shape) says nothing about WHICH AI made it, so a newly registered client of the same person
    does not inherit its approval or its write access: it gets a new connection, read-only and waiting for approval, and the old row is untouched."""
    store, live, jwt, _ = signed_in()
    ops = mod("ops.connections")
    old = ops.ensure_oauth_connection(store, client_id=OWNER_ID, subject=OWNER_ID, name="AI", provider="AI")
    ops.approve_connection(store, {"connection_id": old["id"], "read_only": False}, actor="person", via="web")
    before = next(c for c in oauth_connections(store) if c["id"] == old["id"])
    assert before.get("approved_at") and not before.get("read_only")
    first = one_call(live, jwt)
    rows = {c["id"]: c for c in oauth_connections(store)}
    assert len(rows) == 2 and first["caller"]["connection"] != old["id"]
    new = rows[first["caller"]["connection"]]
    assert new["oauth_client_id"] == REGISTERED_ID and new["name"] == "ChatGPT"
    assert new["read_only"] is True and not new.get("approved_at")  # waiting for the person's approval
    kept = rows[old["id"]]
    for field in ("name", "oauth_client_id", "oauth_subject", "approved_at", "read_only", "provider"):
        assert kept.get(field) == before.get(field), field  # the old row is untouched


# ================================================================ 6. the instructions carry the line about `position.done`
LINE = "When `position.done` is true, nothing waits now: say so in one sentence and stop."


@pytest.mark.parametrize("name", ["connector.md", "connector-v2.md"])
def test_the_instructions_carry_the_done_line_verbatim_in_the_end_of_a_part_section_and_stay_short(name):
    from pathlib import Path

    text = (Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / name).read_text(encoding="utf-8")
    assert text.count(LINE) == 1
    # one step at a time (30 Nov): the instructions are the loop and the rules, so the line closes the loop's last step, beside the done sentence
    assert text.index("Open Intendora and tap Keep these answers.") < text.index(LINE)
    assert len(text.split()) < 1700


def test_the_two_copies_of_the_instructions_are_still_the_same_bytes():
    from pathlib import Path

    folder = Path(__file__).resolve().parents[2] / "src" / "intendora" / "content"
    assert (folder / "connector.md").read_bytes() == (folder / "connector-v2.md").read_bytes()
