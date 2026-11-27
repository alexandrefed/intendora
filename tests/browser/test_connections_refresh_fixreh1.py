# ruff: noqa: F811
"""Slice fix-rehearsal-1, finding 4: after Approve, ChatGPT sees only the read tools until the person refreshes the connector's tools in ChatGPT.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Skipped unless INTENDORA_BROWSER=1.

Run on the browser test machine:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_connections_refresh_fixreh1.py

The words (chosen by the tester, as the orchestrator allowed; derived, not the owner's): after `Approve` the Connected AIs section says, in one sentence,
    `Done. In ChatGPT, refresh this connector's tools so it can save your answers.`     (the AI's own name in place of ChatGPT)
after `Approve, read only` it does NOT say that (a read-only AI has no tool to wait for; it says nothing about refreshing).
The sentence stays on the page after the banner is gone, is text and never markup, and a failed approval (the server refuses) does not show it.
"""

import os

import pytest
from test_connections_browser_12a import (  # noqa: F401  (fixtures and helpers of the page's own tests)
    OTHER_CLIENT,
    pages,
    service,
    size,
    stored,
    waiting,
)

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]


def sentence(name):
    return f"Done. In {name}, refresh this connector's tools so it can save your answers."


def modules_text(p):
    return " ".join(p.page.locator("#modules").inner_text().split())


def test_approving_an_ai_tells_the_person_to_refresh_the_tools_in_that_ai(service, pages, size):
    url, store, seeded = service(seed=lambda s: waiting(s))
    p = pages(url, size)
    p.expect(p.banner).to_be_visible()
    p.button(p.waiting_block(seeded["id"]), "Approve").click()
    p.expect(p.banner).to_be_hidden()
    p.expect(p.page.locator("#modules")).to_contain_text(sentence("ChatGPT"))
    assert modules_text(p).count("refresh") == 1, "said once, in one sentence"
    assert p.console_errors == [], p.console_errors


def test_the_sentence_names_the_ai_that_was_approved_not_always_chatgpt(service, pages):
    url, _store, seeded = service(seed=lambda s: waiting(s, "Claude Code", client=OTHER_CLIENT, subject="sub-2"))
    p = pages(url)
    p.button(p.waiting_block(seeded["id"]), "Approve").click()
    p.expect(p.page.locator("#modules")).to_contain_text(sentence("Claude Code"))
    assert "In ChatGPT" not in modules_text(p)


def test_approving_read_only_says_nothing_about_refreshing_the_tools(service, pages):
    """The twin of the first: a read-only AI gains no tool, so the sentence would be false."""
    url, store, seeded = service(seed=lambda s: waiting(s))
    p = pages(url)
    p.button(p.waiting_block(seeded["id"]), "Approve, read only").click()
    p.expect(p.banner).to_be_hidden()
    assert stored(store)["ChatGPT"]["read_only"] is True  # the click landed before we read the page
    assert "refresh" not in modules_text(p).lower()


def test_nothing_says_to_refresh_before_any_approval(service, pages):
    url, _store, _seeded = service(seed=lambda s: waiting(s))
    p = pages(url)
    p.expect(p.banner).to_be_visible()
    assert "refresh" not in modules_text(p).lower()


def test_the_name_in_the_sentence_is_text_never_markup(service, pages):
    url, _store, seeded = service(seed=lambda s: waiting(s, '<b id="pwn">x</b>', subject="sub-3"))
    p = pages(url)
    p.button(p.waiting_block(seeded["id"]), "Approve").click()
    p.expect(p.page.locator("#modules")).to_contain_text(sentence('<b id="pwn">x</b>'))
    assert p.page.locator("#pwn").count() == 0
