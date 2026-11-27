"""Slice 12a, the service half: the connected AIs on the plain page, as files. Written by the tester; the builder never edits tests/.

Pins acceptance checks 3, 4 and 5 (all but the History link) and 11 (its disconnect half); the browser half is
tests/browser/test_connections_browser_12a.py.

What the builder must implement (only these two files; index.html, page.js and page.css stay as they are):
    src/intendora/web/static/modules/connections_12a.js    a page module: mounts <section id="connections"> and <div id="ai-waiting" hidden>
                                                           inside #modules, adds its stylesheet with a <link>, reads GET /api/connections
                                                           once on load and GET /api/connector, writes through POST /api/ops/connect_ai,
                                                           approve_connection and revoke_ai with an idempotency_key in each body
    src/intendora/web/static/modules/connections_12a.css   its own styles; every button of the module at least 44 px high and wide
Derived (the plan is silent): the module keeps no token anywhere but the page (no storage, no cookie), builds text with the DOM (no
HTML from a name), and carries no style or handler in markup.
"""

import re

import pytest
from support_2d import CLOCK_MON, ORIGIN, open_loaded

from conftest import ROOT, mod

STATIC = ROOT / "src" / "intendora" / "web" / "static"
MODULE = STATIC / "modules" / "connections_12a.js"
STYLE = STATIC / "modules" / "connections_12a.css"
WEB, AGENT = {"Origin": ORIGIN}, {"Intendora-Agent": "helper"}
SHELL_FILES = ("index.html", "page.js", "page.css")
OWN_WORDS = (
    "connections_12a",
    "ai-waiting",
    "Connect your AI",
    "wants to connect",
    "Make a key",
    "/api/connections",
    "/api/connector",
)


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    mod("schema").ensure(s)
    yield s
    s.close()


@pytest.fixture
def empty_store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "empty"))
    mod("schema").ensure(s)  # what `serve` makes and nobody has loaded
    yield s
    s.close()


def source():
    assert MODULE.is_file(), f"{MODULE} does not exist yet"
    return MODULE.read_text(encoding="utf-8")


# ---------------------------------------------------------------- the module is loaded by the page
def test_the_page_modules_file_imports_the_connections_module(client, store):
    r = client(store, clock=CLOCK_MON).get("/page-modules.js")
    assert r.status_code == 200 and "text/javascript" in r.headers["content-type"], r.text
    assert '"/static/modules/connections_12a.js"' in r.text or "'/static/modules/connections_12a.js'" in r.text, r.text


def test_the_module_and_its_stylesheet_are_served_as_the_right_kinds_of_file(client, store):
    c = client(store, clock=CLOCK_MON)
    js, css = c.get("/static/modules/connections_12a.js"), c.get("/static/modules/connections_12a.css")
    assert js.status_code == 200 and "javascript" in js.headers["content-type"], (js.status_code, js.headers)
    assert css.status_code == 200 and "text/css" in css.headers["content-type"], (css.status_code, css.headers)
    assert (
        c.get("/static/modules/connections_12b.js").status_code == 404
    )  # must-refuse twin: a file that is not there is not served


def test_the_module_adds_its_stylesheet_with_a_link_and_names_the_endpoints_it_uses():
    js = source()
    assert "connections_12a.css" in js and re.search(r"""createElement\(\s*['"]link['"]""", js), (
        "the stylesheet is added with a <link>"
    )
    for name in (
        "/api/connections",
        "/api/connector",
        "approve_connection",
        "revoke_ai",
        "connect_ai",
        "idempotency_key",
        "ai-waiting",
    ):
        assert name in js, name
    assert "modules" in js and re.search(r"""['"]connections['"]""", js), (
        "mounts <section id=connections> inside #modules"
    )


def test_the_module_says_the_words_the_plan_quotes():
    js = source()
    for words in (
        "wants to connect",
        "Approve, read only",
        "Can save answers",
        "Make a key",
        "Copy this key now. It is shown only once.",
        "Disconnect",
        "Keep",
        "For an AI on your own computer or phone, such as Claude Code.",
        "For ChatGPT: add it in ChatGPT as a connector and sign in with GitHub.",
        "Everything this AI reads from Intendora, your why and your look back included, goes to ",
    ):
        assert words in js, words


# ---------------------------------------------------------------- derived: no inline code, no HTML from a name, no stored token
FORBIDDEN_IN_THE_MODULE = (
    (
        r"""\.innerHTML|\.outerHTML|insertAdjacentHTML|document\.write""",
        "HTML built from text (an AI's name is not trusted)",
    ),
    (r"""\beval\s*\(|new\s+Function\b""", "code built from text"),
    (r"""setAttribute\(\s*['"](style|on[a-z]+)['"]""", "an inline style or handler"),
    (r"""\.style\b|cssText""", "an inline style"),
    (r"""<\s*(script|style)\b|javascript:""", "inline code in a string"),
    (r"""\bon(click|change|input|submit)\s*=\s*['"]""", "a handler in markup"),
    (r"""localStorage|sessionStorage|indexedDB|document\.cookie""", "a token kept anywhere but the page"),
)


@pytest.mark.parametrize("pattern,why", FORBIDDEN_IN_THE_MODULE, ids=[w for _p, w in FORBIDDEN_IN_THE_MODULE])
def test_the_module_has_none_of_the_forbidden_forms(pattern, why):
    js = source()
    assert re.search(r"textContent|createTextNode", js), (
        "the module writes text through the DOM: its own twin of the ban"
    )
    assert not re.search(pattern, js), why


def test_the_stylesheet_asks_for_buttons_of_at_least_44_px():
    assert STYLE.is_file(), f"{STYLE} does not exist yet"
    css = STYLE.read_text(encoding="utf-8")
    assert re.search(r"min-height\s*:\s*44px", css) and re.search(r"min-width\s*:\s*44px", css), css
    assert "@import" not in css and "url(http" not in css  # nothing fetched from elsewhere


# ---------------------------------------------------------------- the shell is unchanged and the page's own files do not know this module
def test_the_three_page_files_do_not_hold_the_module_s_words():
    for name in SHELL_FILES:
        text = (STATIC / name).read_text(encoding="utf-8")
        for words in OWN_WORDS:
            assert words not in text, f"{name} must not hold {words!r}: a page part has its own file"


def test_the_shell_is_still_free_of_inline_code_with_the_modules_container(
    client, store
):  # the guard of 3f and r-split, kept
    html = client(store, clock=CLOCK_MON).get("/").text
    assert len(re.findall(r"""\bid\s*=\s*["']modules["']""", html)) == 1, html
    assert re.findall(r"<script\b[^>]*>(.*?)</script\s*>", html, flags=re.I | re.S) == ["", ""]
    assert not re.search(r"<style\b|<[^>]*\sstyle\s*=|<[^>]*\son[a-z]+\s*=", html, flags=re.I)
    assert 'id="connections"' not in html and 'id="ai-waiting"' not in html  # the module mounts them, never the shell


# ---------------------------------------------------------------- the doors the page uses (the person sees and acts; an agent does not)
def test_the_person_reads_the_list_and_the_addresses_and_an_agent_reads_neither(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    listed, address = c.get("/api/connections", headers=WEB), c.get("/api/connector", headers=WEB)
    assert listed.status_code == 200 and listed.json() == {"ok": True, "connections": []}, listed.text
    assert address.status_code == 200 and address.json()["private_path"] == "/mcp", address.text
    for path in ("/api/connections", "/api/connector"):
        refused = c.get(path, headers=AGENT)
        assert refused.status_code == 403 and refused.json()["ok"] is False, (path, refused.text)


def test_an_agent_cannot_connect_approve_or_disconnect_and_the_person_can(client, store):
    c = client(store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    mod("ops.connections").ensure_oauth_connection(
        store,
        client_id="https://chatgpt.com/oauth/client.json",
        subject="s-1",
        name="ChatGPT",
        provider="OpenAI",
        now=CLOCK_MON,
    )
    (waiting,) = c.get("/api/connections", headers=WEB).json()["connections"]
    refused = [
        c.post("/api/ops/connect_ai", json={"name": "Helper", "idempotency_key": "k-1"}, headers=AGENT),
        c.post(
            "/api/ops/approve_connection",
            json={"connection_id": waiting["id"], "idempotency_key": "k-2"},
            headers=AGENT,
        ),
        c.post("/api/ops/revoke_ai", json={"connection_id": waiting["id"], "idempotency_key": "k-3"}, headers=AGENT),
    ]
    assert all(r.status_code >= 400 and r.json()["ok"] is False for r in refused), [r.text for r in refused]
    (still,) = c.get("/api/connections", headers=WEB).json()["connections"]
    assert still["waiting_for_approval"] is True and not still.get("revoked_at"), still  # nothing changed
    ok = c.post(
        "/api/ops/approve_connection", json={"connection_id": waiting["id"], "idempotency_key": "k-4"}, headers=WEB
    )
    assert ok.status_code == 200 and ok.json()["ok"] is True, ok.text


def test_on_an_empty_store_the_list_is_empty_and_the_connector_answers(client, empty_store):
    c = client(empty_store, clock=CLOCK_MON, allowed_origins=[ORIGIN])
    assert c.get("/api/connections", headers=WEB).json() == {"ok": True, "connections": []}
    made = c.post(
        "/api/ops/connect_ai", json={"name": "walker", "idempotency_key": "k-1"}, headers=WEB
    )  # connecting needs no grid
    assert made.status_code == 200 and made.json()["result"]["token"].startswith("itd_"), made.text
