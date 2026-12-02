"""Slice setup-skill: the connector also offers one agent skill, so a host that supports skills starts the setup reliably. Written by the tester; the builder never edits tests/.

MCP's Skills extension (`io.modelcontextprotocol/skills`) is pinned through FastMCP's own client, on the real wire:
  * the connector declares the extension when it answers a client that asks for it;
  * `skills/list` returns exactly one skill, `set-up-my-intendora`, whose description says "Set up my Intendora";
  * reading it gives a SKILL.md with frontmatter (`name`, `description`) and a body that starts with `read_session_script` and says to confirm each answer;
  * it needs the same token as the tools (no token and an unknown token are refused with 401; a private token gets it);
  * the text holds nothing private (the publication scan's patterns, no loopback address, no user path);
  * the `setup` prompt is still offered, unchanged.
Where FastMCP looks for skill files: a `SkillsDirectoryProvider` or `SkillCatalogProvider` added to the server; this file does not care which.
"""

import importlib.util
import pathlib
import re

import httpx2 as httpx
import pytest
from fastmcp.skills.client import SkillsClientExtension
from support_connector_serve import UNKNOWN_TOKEN, connect, live_app, run_client
from support_setup_drafts_and_tools import blank_store

SKILLS = "io.modelcontextprotocol/skills"
NAME = "set-up-my-intendora"
HERE = pathlib.Path(__file__).resolve().parent
SCAN = HERE.parent / "unit" / "test_no_forbidden_words.py"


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


def with_skills(live, token, fn):
    """Run `await fn(client)` as `token`, with a client that opted into the Skills extension."""
    import asyncio

    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    async def go():
        transport = StreamableHttpTransport(live.mcp_url, auth=token)
        async with Client(transport, extensions=[SkillsClientExtension()]) as client:
            return await fn(client)

    return asyncio.run(go())


def skill_md(world):
    """The SKILL.md text, read the way a host reads it: `list_skills`, then `read_skill(uri)`."""
    live, token = world

    async def fetch(c):
        listed = await c.list_skills()
        assert [s.frontmatter.name for s in listed] == [NAME], listed
        return (await c.read_skill(listed[0].uri)).files["SKILL.md"].decode("utf-8")

    return with_skills(live, token, fetch)


def frontmatter_and_body(text):
    found = re.match(r"\A---\n(.*?)\n---\n(.*)\Z", text, re.DOTALL)
    assert found, text[:200]
    return found.group(1), found.group(2)


# ---------------------------------------------------------------- 1 and 2: declared and listed
def test_the_connector_declares_the_skills_extension_to_a_client_that_asks(world):
    live, token = world

    async def look(c):
        extensions = c.server_capabilities.extensions if c.server_capabilities else None
        return sorted(extensions or {})

    assert SKILLS in with_skills(live, token, look)


def test_exactly_one_skill_is_listed_and_it_is_named_set_up_my_intendora(world):
    live, token = world
    listed = with_skills(live, token, lambda c: c.list_skills())
    assert [s.frontmatter.name for s in listed] == [NAME], listed
    assert "Set up my Intendora" in listed[0].frontmatter.description


# ---------------------------------------------------------------- 3: the SKILL.md
def test_the_skill_md_has_frontmatter_with_the_name_and_a_description(world):
    front, _ = frontmatter_and_body(skill_md(world))
    assert re.search(rf"^name:\s*{NAME}\s*$", front, re.MULTILINE), front
    assert re.search(r"^description:\s*\S", front, re.MULTILINE), front


def test_the_skill_body_starts_with_read_session_script_and_says_to_confirm_every_answer(world):
    _, body = frontmatter_and_body(skill_md(world))
    assert "read_session_script" in body, body
    assert "confirm" in body.lower(), body
    assert body.index("read_session_script") < len(body) // 2, "the start of the setup is not near the top of the text"


# ---------------------------------------------------------------- 4: the same token as the tools
def post_list(live, token=None):
    headers = {"Accept": "text/event-stream, application/json", "MCP-Protocol-Version": "2026-07-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    with httpx.Client(base_url=live.url, follow_redirects=False) as client:
        return client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "skills/list", "params": {}}, headers=headers
        )


def test_a_skills_request_without_a_token_or_with_an_unknown_one_is_refused_like_a_tool_call(world):
    live, _ = world
    for token in (None, UNKNOWN_TOKEN):
        refused = post_list(live, token)
        assert refused.status_code == 401, (token, refused.status_code, refused.text[:200])
        assert "www-authenticate" in refused.headers
        assert "set-up-my-intendora" not in refused.text


def test_a_private_token_client_gets_the_skill_and_still_gets_the_tools(world):
    live, token = world
    assert [s.frontmatter.name for s in with_skills(live, token, lambda c: c.list_skills())] == [NAME]
    assert "read_session_script" in {t.name for t in run_client(live, token, lambda c: c.list_tools())}


# ---------------------------------------------------------------- 5: nothing private
def test_the_skill_md_holds_no_private_pattern_loopback_address_or_user_path(world):
    text = skill_md(world)
    spec = importlib.util.spec_from_file_location("forbidden_words_scan", SCAN)
    scan = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scan)
    hits = [
        what
        for what, pattern in scan.PRIVATE_PATTERNS.items()
        for m in pattern.finditer(text)
        if m.group(0) != scan.INVENTED_ADDRESS
    ]
    hits += [word for word in scan.FORBIDDEN if word in text.lower()]
    hits += [bad for bad in ("http://127.0.0.1", "/Users/", "/home/", "C:\\Users") if bad in text]
    assert hits == [], hits


# ---------------------------------------------------------------- 6: the prompt stays
def test_the_setup_prompt_is_still_offered_with_its_title_and_start(world):
    live, token = world

    async def look(c):
        found = {p.name: p for p in await c.list_prompts()}
        got = await c.get_prompt("setup")
        return found, " ".join(getattr(m.content, "text", "") for m in got.messages)

    found, text = run_client(live, token, look)
    assert found["setup"].title == "Set up my Intendora"
    assert "read_session_script" in text and "Intendora" in text
