"""Slice one-message (server side): the connector says its name and where the setup starts. Written by the tester; the builder never edits tests/.

Claude's apps ignore a server's `instructions`, so the connector's name and the first tool's description do the steering. Pinned through FastMCP's own client:
  * the server announces itself as exactly `Intendora` (a guard: it already does, and must keep doing so);
  * `read_setup` says in plain documentation words that it is where the setup starts when the person says "Set up my Intendora", and stays plain
    (no session numbers, none of the words aimed at the model's own decisions, under 300 characters);
  * no other tool's description changes (pinned byte for byte);
  * a prompt `setup` titled "Set up my Intendora" asks the AI to start the setup with `read_setup`.
"""

import re

import pytest
from support_connector_serve import connect, live_app, raw_post, rpc, run_client
from support_g_world import READ_SETUP_DESCRIPTION
from support_onecmd import INIT
from support_store import blank_store

NUMBERED = re.compile(r"session\s*\d|\d\s*to\s*\d|sessions?\s+\d", re.IGNORECASE)
INSTRUCTION = re.compile(r"\b(allowed|classifier|must|never|only|outcome)\b", re.IGNORECASE)

UNCHANGED = {"read_method_guide": "Read the Intendora method guide"}
GONE = ("read_session_script", "save_draft", "open_session", "skip_session")  # replaced by read_setup, save and remove


@pytest.fixture
def world(tmp_path):
    store = blank_store(tmp_path / "store")
    token, _ = connect(store, name="Walker")
    live = live_app(store)
    try:
        yield live, token
    finally:
        live.stop()
        store.close()


def described(world):
    live, token = world
    return {t.name: t.description or "" for t in run_client(live, token, lambda c: c.list_tools())}


def test_the_server_announces_its_name_as_exactly_Intendora(world):  # noqa: N802
    live, token = world
    assert rpc(raw_post(live, INIT, token))["result"]["serverInfo"]["name"] == "Intendora"


def test_the_first_setup_tool_says_it_is_where_the_setup_starts_when_the_person_says_set_up_my_intendora(world):
    text = described(world)["read_setup"]
    assert "set up my intendora" in text.lower(), text


def test_that_description_stays_plain_documentation(world):
    text = described(world)["read_setup"]
    assert "set up my intendora" in text.lower(), text  # twin: it is the new text that is being judged
    assert text.strip() == READ_SETUP_DESCRIPTION, text  # the wording lives in one place, support_g_world
    assert 0 < len(text.strip()) < 300, (len(text), text)
    assert not NUMBERED.search(text), text
    assert not INSTRUCTION.search(text), INSTRUCTION.search(text).group(0)


@pytest.mark.parametrize("name", sorted(UNCHANGED))
def test_no_other_tools_description_changes(world, name):
    assert described(world)[name] == UNCHANGED[name]


@pytest.mark.parametrize("name", GONE)
def test_the_old_setup_tools_are_gone(world, name):
    assert name not in described(world)


def test_the_checks_see_what_they_forbid():
    """Twin: the plain-words patterns match text aimed at the model and pass a plain sentence."""
    assert INSTRUCTION.search("You must start here") and NUMBERED.search("Session 3")
    plain = "Where the setup starts, for example when the person says Set up my Intendora."
    assert not NUMBERED.search(plain) and not INSTRUCTION.search(plain)


# ---------------------------------------------------------------- the MCP prompt (the builder may report that FastMCP 4.2.5 cannot serve prompts cleanly)
def test_a_prompt_named_setup_titled_set_up_my_intendora_is_offered(world):
    live, token = world
    prompts = run_client(live, token, lambda c: c.list_prompts())
    found = {p.name: p for p in prompts}
    assert "setup" in found, sorted(found)
    assert found["setup"].title == "Set up my Intendora"


def test_the_setup_prompt_asks_the_ai_to_start_with_read_setup(world):
    live, token = world

    async def fetch(c):
        return await c.get_prompt("setup")

    got = run_client(live, token, fetch)
    text = " ".join(getattr(m.content, "text", "") for m in got.messages)
    assert "read_setup" in text and "Intendora" in text, text
