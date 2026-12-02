# ruff: noqa: F811  (the fixtures `world` and `pages` come from sibling files and are used by name)
"""Gap of the shell swap: Settings shows the public address exactly as the server gives it, and has the `Connected AIs` heading.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_connect_address_gap.py

Two faults of the shell's `Connect your AI` screen that the old page did not have:
  * the server's public address already ends with `/mcp` (`GET /api/connector` gives `public_address`), and the screen adds `/mcp` again,
    so the person reads `.../mcp/mcp`. The test of the screen in `test_connect_ai_app.py` looks for a substring and passes anyway;
  * the server's own words send the person to `Connected AIs` (the connector instructions, the sign-in's waiting page), and no screen of
    the shell carries that heading.
Ported from `test_connections_browser_12a.py` (the public address, the heading, the heading while an AI waits). These tests open `/app`,
so they hold before and after the shell takes `/`.
"""

import pytest
from support_setup_app import BROWSER, DESKTOP, PHONE, pages, squash  # noqa: F401
from test_connect_ai_app import PUBLIC, open_settings, waiting, world  # noqa: F401

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [pytest.param(PHONE, id="phone"), pytest.param(DESKTOP, id="desktop")]


def address_texts(p):
    return [squash(t) for t in p.page.locator(".cai-address code").all_inner_texts()]


@pytest.mark.parametrize("size", SIZES)
def test_the_public_address_is_shown_exactly_as_the_server_gave_it_and_the_private_one_beside_it(world, pages, size):
    url, _store, _ = world(sign_in=True)
    p = pages(url, size=size)
    open_settings(p)
    api = p.page.request.get(url + "/api/connector").json()
    assert api["public_address"] == f"{PUBLIC}/mcp", api  # the premise: the server already ends it with /mcp
    assert address_texts(p) == [f"{url}/mcp", api["public_address"]], address_texts(p)  # twin: private first, each once
    texts = p.page.locator("body").inner_text()
    assert "/mcp/mcp" not in texts, "an address was shown with /mcp twice"  # must-refuse
    assert not [t for t in address_texts(p) if t.endswith("/mcp/mcp")]


def test_without_the_public_sign_in_only_the_private_address_shows_once(world, pages):
    url, _store, _ = world(sign_in=False)
    p = pages(url)
    open_settings(p)
    assert address_texts(p) == [f"{url}/mcp"], address_texts(
        p
    )  # must-allow beside the pair above: the private one is not the one at fault


@pytest.mark.parametrize("size", SIZES)
def test_settings_has_the_heading_connected_ais_the_server_words_name(world, pages, size):
    url, _store, _ = world()
    p = pages(url, size=size)
    open_settings(p)
    heading = p.page.get_by_role("heading", name="Connected AIs", exact=True)
    p.expect(heading).to_have_count(1)
    heading.scroll_into_view_if_needed()
    p.expect(heading).to_be_visible()
    assert p.console_errors == [], p.console_errors


@pytest.mark.parametrize("size", SIZES)
def test_the_heading_is_reachable_while_an_ai_waits(world, pages, size):
    url, _store, waiting_id = world(seed=lambda store: waiting(store)["id"])
    p = pages(url, size=size)
    open_settings(p)
    p.expect(p.page.locator(f'[data-connection="{waiting_id}"]')).to_be_visible()  # the premise: an AI is waiting
    heading = p.page.get_by_role("heading", name="Connected AIs", exact=True)
    p.expect(heading).to_have_count(1)
    heading.scroll_into_view_if_needed()
    p.expect(heading).to_be_visible()
    assert p.console_errors == [], p.console_errors
