# ruff: noqa: F811  (the fixtures `browser` and `service` come from support_page_steps and are used by name)
"""`Ask my AI` from an empty square, the page half (the plan of 29 Nov 2026 "Ask my AI from an empty square", `the lead's conditions`). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_ask_ai_square_page.py

The server half is `tests/service/test_ask_ai_square_service.py` (`square_prompt`, the square form of `propose`, the `app` of each connection). Here the page reads them through the doors the plan names:
`POST /api/ops/square_prompt {parent_id, position}` answers `{result: {linked, full}}` (derived, as in the service file), and `GET /api/connections` lists each AI with its `app`.
The page is tested apart from where the server stores the app: the test rewrites the answer of `GET /api/connections` to carry the `app` it wants, so a page that guesses the app from the name fails.
No test contacts chatgpt.com or claude.ai: both are routed to a stub, and a new tab is caught with `context.expect_page`.

DOM contract (derived: the plan names the words and not the DOM; "derived" marks the tester's reading, every other word is the plan's):
  * The empty square at g-pantry, position 4 (the cell `2-6`) opens the panel with the keys `Add here` and, beside it, one of:
      `Ask ChatGPT` / `Ask Claude`   when an AI is connected (live, not disconnected) and its `app` is `chatgpt` or `claude`; the AI shown is the one connected most recently (derived),
      `Copy the prompt`              otherwise: no AI, only disconnected ones, or one whose `app` is null (derived: the page cannot know its address).
    Never both. A filled square's panel has neither, and no `Your AI proposes...` line.
  * Under the key, in the same panel, the line `Your AI proposes; you confirm it here.`
  * `Ask ChatGPT` sends ONE `square_prompt` and opens a new tab at `https://chatgpt.com/?q=` + the percent-encoded `linked` form (`Ask Claude`: `https://claude.ai/new?q=`); the link is under 2,000 characters,
    holds none of the private words, and writes nothing.
  * `Copy the prompt` sends ONE `square_prompt` and puts the `full` form on the clipboard, byte for byte; it opens no tab and writes nothing.
  * A proposal waiting for that square shows in Menu > Proposals (the row's count is 1, the square stays empty) and confirming it with the person's words fills the square.
  * Keys at least 44 px tall; no sideways scroll at 390 px.
Each refusal-shaped case (no AI, a disconnected AI, an AI of no known app, a filled square) sits beside the case that does show the key.
"""

import re
import urllib.parse

import pytest
from support_grid_pages import dialogs, wait_until
from support_page_steps import (  # noqa: F401  (`browser` is a fixture used by name)
    BROWSER,
    MONDAY,
    PHONE,
    Page,
    browser,
    service,
    tall_enough,
)
from test_move_between_blocks import goal_block

from conftest import mod

pytestmark = [pytest.mark.browser, BROWSER]

GOAL = "g-pantry"
GOAL_TITLE = "Pantry in order"
TEST_OF_DONE = "Every shelf has a label and nothing is past its date."
POSITION = 4
CELL = "2-6"  # block 2, position 4 (the right side, middle row), as the grid file numbers them
FILLED = "s-clean-out"
HINT = "Your AI proposes; you confirm it here."
WHY = "MKASK-why-private-x77"
OBSTACLE = "MKASK-obstacle-x77"
CHATGPT_CLIENT = "https://chatgpt.com/oauth/client-ask.json"
CLAUDE_CLIENT = "https://claude.ai/oauth/client-ask.json"
REASON = "Because the shelves are the part I keep putting off."
APPS = {"ChatGPT": "chatgpt", "Claude": "claude"}  # name -> app, as the rewritten `GET /api/connections` carries it


# ---------------------------------------------------------------- the stores
def plant(store, reads_why=False):
    """Private words on the goal, and the switch: the link and the copy must hold none of them while the switch is off."""
    done = store.query(
        f"MATCH (n:Node {{id:'{GOAL}'}}) SET n.purpose_for_me_counted = $why, n.why_more = $why, n.obstacles_json = $ob RETURN count(n) AS n",
        {"why": WHY, "ob": '[{"when": "%s", "i_will": "%s"}]' % (OBSTACLE, OBSTACLE)},  # noqa: UP031
    )
    assert done[0]["n"] == 1
    store.query("MATCH (s:Settings {key:'settings'}) SET s.ai_reads_why = $v RETURN s.key AS k", {"v": reads_why})


def sign_in(store, name, client, now):
    """A signed-in AI of the person's, approved: how a connected ChatGPT or Claude is in the store."""
    ops = mod("ops.connections")
    made = ops.ensure_oauth_connection(
        store, client_id=client, subject=f"s-{name}", name=name, provider=ops.provider_for(client, name), now=now
    )
    ops.approve_connection(store, {"connection_id": made["id"], "read_only": False}, actor="person", via="web", now=now)
    return made["id"]


def nobody(store):
    plant(store)


def chatgpt(store):
    plant(store)
    sign_in(store, "ChatGPT", CHATGPT_CLIENT, MONDAY.replace(hour=8))


def claude_newer(store):
    plant(store)
    sign_in(store, "ChatGPT", CHATGPT_CLIENT, MONDAY.replace(hour=8))
    sign_in(store, "Claude", CLAUDE_CLIENT, MONDAY.replace(hour=9))


def disconnected_only(store):
    plant(store)
    cid = sign_in(store, "ChatGPT", CHATGPT_CLIENT, MONDAY.replace(hour=8))
    mod("ops.connections").revoke_ai(store, {"connection_id": cid}, actor="person", via="web", now=MONDAY)


def unknown_app(store):
    plant(store)
    out = mod("ops.connections").connect_ai(store, {"name": "My own helper"}, actor="person", via="web", now=MONDAY)
    assert out["ok"]


def why_allowed(store):
    plant(store, reads_why=True)
    sign_in(store, "ChatGPT", CHATGPT_CLIENT, MONDAY.replace(hour=8))


def waiting_square_proposal(store):
    plant(store)
    out = mod("ops.connections").connect_ai(store, {"name": "Walker"}, actor="person", via="web", now=MONDAY)
    made = out["result"]["connection"]
    who = {"actor": f"agent:{made['slug']}", "via": f"ai:{made['id']}", "connection": made["id"]}
    sent = mod("ops.proposals").propose(
        store,
        {
            "parent_id": GOAL,
            "position": POSITION,
            "type": "Step",
            "title": "Label the shelves",
            "reason": "A label is the first thing that has to be there.",
            "fields": {},
        },
        now=MONDAY,
        **who,
    )
    assert sent["ok"] is True, sent
    waiting_square_proposal.id = sent["result"]["proposals"][0]["id"]


# ---------------------------------------------------------------- the page
def open_page(browser, svc, with_apps=True):
    """A phone on the app. `GET /api/connections` is answered by the real service with the `app` of each AI set from its name: the page is tested apart from the server's storage of it."""
    p = Page(browser, svc.url, PHONE)
    seen = []

    def stub(route):
        response = route.fetch()
        body = response.json()
        for c in body.get("connections", []):
            c["app"] = APPS.get(c.get("name")) if with_apps else None
        route.fulfill(response=response, json=body)

    p.page.route("**/api/connections", stub)
    p.context.route(
        re.compile(r"^https://(chatgpt\.com|claude\.ai)/"),
        lambda route: (
            seen.append(route.request.url),
            route.fulfill(status=200, content_type="text/html", body="<html>stub</html>"),
        )[1],
    )
    p.reload()
    p.contacted = seen
    return p


def to_the_square(p, cell=CELL):
    """Travel into the goal's 3x3 and tap the empty square: its panel opens and comes to rest."""
    goal_block(p.page, GOAL)
    square = p.page.locator(f'[data-view="block"] [data-cell="{cell}"]')
    assert square.count() == 1 and square.get_attribute("data-node") is None, "the square is not empty"
    p.hit(square)
    assert wait_until(lambda: dialogs(p.page) == 1), "no panel opened for the empty square"
    p.page.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(r, 400))))")
    return p.page.locator('[role="dialog"]')


def key(p, name):
    """The one key of the panel with this name; a missing key fails as that, listing the keys there are."""
    found = p.page.locator('[role="dialog"]').get_by_role("button", name=name, exact=True)
    assert p.poll(lambda: found.count() == 1, 2.0), f"no key {name!r} in the panel; its keys: {keys(p)}"
    return found


def keys(p):
    return p.page.eval_on_selector_all(
        '[role="dialog"] button:not(.grab)', "els => els.map(e => e.textContent.replace(/\\s+/g, ' ').trim())"
    )


def served(svc, which):
    out = mod("ops.paste").square_prompt(
        svc.store, {"parent_id": GOAL, "position": POSITION}, actor="person", via="web", now=MONDAY
    )
    assert out["ok"] is True, out
    return out["result"][which]


def stores_unchanged(svc):
    return svc.store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]


# ================================================================ the keys of the panel
def test_with_no_ai_the_empty_square_offers_copy_the_prompt_and_add_here_and_no_ask_key(browser):
    with service(seed=nobody) as svc:
        p = open_page(browser, svc)
        try:
            to_the_square(p)
            names = keys(p)
            assert "Add here" in names and "Copy the prompt" in names, names
            assert not [n for n in names if n.startswith("Ask ")], names
            assert tall_enough(key(p, "Copy the prompt").bounding_box()) and tall_enough(
                key(p, "Add here").bounding_box()
            )
            assert p.no_sideways_scroll()
        finally:
            p.close()


def test_with_chatgpt_connected_the_square_offers_ask_chatgpt_beside_add_here_and_no_copy_key(browser):
    with service(seed=chatgpt) as svc:
        p = open_page(browser, svc)
        try:
            to_the_square(p)
            names = keys(p)
            assert "Add here" in names and "Ask ChatGPT" in names, names
            assert "Copy the prompt" not in names, names
            assert tall_enough(key(p, "Ask ChatGPT").bounding_box())
            add, ask = key(p, "Add here").bounding_box(), key(p, "Ask ChatGPT").bounding_box()
            assert abs(add["y"] - ask["y"]) < add["height"] * 2, "the Ask key sits beside Add here, not far off"
            assert p.no_sideways_scroll()
        finally:
            p.close()


def test_the_ai_connected_most_recently_is_the_one_asked(browser):
    """derived (the plan: `the key opens the AI that was connected most recently`)."""
    with service(seed=claude_newer) as svc:
        p = open_page(browser, svc)
        try:
            to_the_square(p)
            names = keys(p)
            assert "Ask Claude" in names and "Ask ChatGPT" not in names, names
        finally:
            p.close()


@pytest.mark.parametrize(
    "seed, with_apps",
    [(disconnected_only, True), (unknown_app, True), (chatgpt, False)],
    ids=["disconnected", "token-ai", "app-unknown"],
)
def test_an_ai_that_cannot_be_asked_leaves_copy_the_prompt_beside_the_one_that_can(browser, seed, with_apps):
    """derived: a disconnected AI, one that is not a ChatGPT or a Claude, and one whose `app` the server does not know are not asked; the twin above (`chatgpt`, app known) is."""
    with service(seed=seed) as svc:
        p = open_page(browser, svc, with_apps=with_apps)
        try:
            to_the_square(p)
            names = keys(p)
            assert "Copy the prompt" in names and not [n for n in names if n.startswith("Ask ")], names
        finally:
            p.close()


def test_a_filled_square_offers_neither_key_and_no_line_beside_the_empty_one_that_does(browser):
    with service(seed=chatgpt) as svc:
        p = open_page(browser, svc)
        try:
            panel = p.open_panel(FILLED)
            names = keys(p)
            assert not [n for n in names if n.startswith("Ask ") or n == "Copy the prompt"], names
            assert HINT not in panel.inner_text()
            p.page.keyboard.press("Escape")
            assert wait_until(lambda: dialogs(p.page) == 0)
            to_the_square(p)
            assert "Ask ChatGPT" in keys(p) and HINT in p.page.locator('[role="dialog"]').inner_text()
        finally:
            p.close()


@pytest.mark.parametrize("seed", [nobody, chatgpt], ids=["no-ai", "chatgpt"])
def test_the_line_says_your_ai_proposes_you_confirm_it_here_under_the_key(browser, seed):
    with service(seed=seed) as svc:
        p = open_page(browser, svc)
        try:
            panel = to_the_square(p)
            assert panel.get_by_text(HINT, exact=True).count() == 1, panel.inner_text()
            line = panel.get_by_text(HINT, exact=True).bounding_box()
            ask = key(p, "Ask ChatGPT" if seed is chatgpt else "Copy the prompt").bounding_box()
            assert line["y"] >= ask["y"] + ask["height"] - 1, "the line is under the key"
            assert p.no_sideways_scroll()
        finally:
            p.close()


# ================================================================ Ask ChatGPT opens a new tab with the linked form and nothing private
def tap_and_catch_the_tab(p, name):
    with p.context.expect_page() as opened:
        p.hit(key(p, name))
    return opened.value


def test_ask_chatgpt_opens_a_new_tab_with_the_linked_form_and_asks_the_server_once(browser):
    with service(seed=chatgpt) as svc:
        p = open_page(browser, svc)
        try:
            to_the_square(p)
            nodes = stores_unchanged(svc)
            tab = tap_and_catch_the_tab(p, "Ask ChatGPT")
            assert p.poll(lambda: tab.url.startswith("https://chatgpt.com/?q="), 5.0), tab.url
            query = urllib.parse.parse_qs(urllib.parse.urlparse(tab.url).query)
            assert query["q"][0] == served(svc, "linked"), (
                "the link carries the linked form exactly as the server serves it"
            )
            assert len(tab.url) < 2000, len(tab.url)
            assert len(p.posts("square_prompt")) == 1, "one tap, one request for the words"
            sent = p.body_of(p.posts("square_prompt")[0])
            assert sent["parent_id"] == GOAL and sent["position"] == POSITION, sent
            assert p.page.url.endswith("/app") or "/app" in p.page.url, "the first tab stays on Intendora"
            assert stores_unchanged(svc) == nodes and p.posts("create_node") == [] and p.posts("decide_proposal") == []
            assert p.errors == []
        finally:
            p.close()


@pytest.mark.parametrize("seed", [chatgpt, why_allowed], ids=["why-private", "why-allowed"])
def test_the_link_holds_no_private_words_whatever_the_switch_says(browser, seed):
    """Beside the first twin: with the switch off and with it on, the address the browser keeps holds the goal's title at most, never its test of done, its why or its obstacle plan."""
    with service(seed=seed) as svc:
        p = open_page(browser, svc)
        try:
            to_the_square(p)
            tab = tap_and_catch_the_tab(p, "Ask ChatGPT")
            assert p.poll(lambda: tab.url.startswith("https://chatgpt.com/?q="), 5.0), tab.url
            text = urllib.parse.unquote(urllib.parse.urlparse(tab.url).query)
            assert WHY not in text and OBSTACLE not in text, "private words in the address"
            assert TEST_OF_DONE not in text, "the test of done is carried by the connector's reads, not by the link"
            assert GOAL in text, "twin: the link does name the square it is for"
            assert all("chatgpt.com" in u or "claude.ai" in u for u in p.contacted) and len(p.contacted) == 1
        finally:
            p.close()


def test_ask_claude_opens_claude_dot_ai_new_not_chatgpt(browser):
    with service(seed=claude_newer) as svc:
        p = open_page(browser, svc)
        try:
            to_the_square(p)
            tab = tap_and_catch_the_tab(p, "Ask Claude")
            assert p.poll(lambda: tab.url.startswith("https://claude.ai/new?q="), 5.0), tab.url
            assert not any(u.startswith("https://chatgpt.com") for u in p.contacted), p.contacted
        finally:
            p.close()


# ================================================================ Copy the prompt copies the full text
def test_copy_the_prompt_puts_the_full_text_on_the_clipboard_and_opens_no_tab(browser):
    with service(seed=nobody) as svc:
        p = open_page(browser, svc)
        try:
            p.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=svc.url)
            to_the_square(p)
            pages_before = len(p.context.pages)
            nodes = stores_unchanged(svc)
            p.hit(key(p, "Copy the prompt"))
            want = served(svc, "full")
            assert p.poll(lambda: p.page.evaluate("navigator.clipboard.readText()") == want, 5.0), (
                "the clipboard does not hold the full text as the server serves it"
            )
            assert len(p.posts("square_prompt")) == 1
            assert len(p.context.pages) == pages_before and p.contacted == [], (
                "copying opens no tab and contacts nobody"
            )
            assert stores_unchanged(svc) == nodes and p.posts("create_node") == []
            assert TEST_OF_DONE in want and GOAL_TITLE in want, "twin: the copy is the whole prompt, not an empty one"
        finally:
            p.close()


def test_the_copied_text_holds_no_why_while_the_switch_is_off(browser):
    with service(seed=nobody) as svc:
        p = open_page(browser, svc)
        try:
            p.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=svc.url)
            to_the_square(p)
            p.hit(key(p, "Copy the prompt"))
            assert p.poll(lambda: bool(p.page.evaluate("navigator.clipboard.readText()")), 5.0)
            text = p.page.evaluate("navigator.clipboard.readText()")
            assert WHY not in text and OBSTACLE not in text
            assert TEST_OF_DONE in text, "twin: what the AI may read is in the copy"
        finally:
            p.close()


# ================================================================ the proposal waits, then keeping it fills the square
def count_of(p):
    p.open_menu()
    p.need('#main-menu [data-item="proposals"] .count')
    return p.menu_count("proposals")


def test_a_proposal_for_the_square_waits_in_proposals_and_keeping_it_fills_the_square(browser):
    with service(seed=waiting_square_proposal) as svc:
        p = Page(browser, svc.url, PHONE)
        try:
            overview = '[data-view="overview"] [data-cell="%s"]' % CELL  # noqa: UP031
            p.need('[role="gridcell"][data-node]')
            assert p.page.locator(overview).get_attribute("data-node") is None, "a waiting proposal is in no square"
            assert count_of(p) == 1
            p.choose("proposals")
            one = '[data-list="proposals"] [data-proposal]'
            p.need(one)
            assert "Label the shelves" in p.page.locator(one).first.inner_text()
            p.page.locator(f"{one} >> role=textbox").fill(REASON)
            answer = p.hit_and_wait_for(
                p.page.locator(one).get_by_role("button", name="Confirm", exact=True), "decide_proposal"
            )
            assert answer["ok"] is True, answer
            sent = p.body_of(p.posts("decide_proposal")[0])
            assert sent["proposal_id"] == waiting_square_proposal.id and sent["reason"] == REASON, sent
            node = svc.store.query("MATCH (n:Node {title:'Label the shelves'}) RETURN n.id AS id")
            assert len(node) == 1, "keeping it made the node"
            assert p.poll(lambda: p.page.locator(overview).get_attribute("data-node") == node[0]["id"], 5.0), (
                "the square did not fill"
            )
            assert p.errors == []
        finally:
            p.close()
