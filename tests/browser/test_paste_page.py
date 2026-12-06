"""Copy and paste on the setup screen, for a person with no connector (PRD, the second route): the app gives the prompt, the person pastes the AI's JSON answer back, and the server turns it into ordinary `save` calls.
BROWSER TEST MACHINE ONLY. Marked `browser`, skipped unless INTENDORA_BROWSER=1.
Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_paste_page.py

The page parses nothing. Its region `[data-paste]` on `#setup` holds:
  * `button[data-action="copy-prompt"]`: one tap sends ONE `read_paste_prompt` and puts `result.prompt` on the clipboard, byte for byte;
  * `textarea[data-paste-area]` and ONE key `button[data-action="accept-paste"]` (`Use these`): it sends ONE `paste_answer` with the text and no dry run; the server saves drafts and answers with what it stored, in words (`result.saved`), listed as `[data-saved]`;
  * a paste the server refuses shows its own plain words in `[data-paste] [role="alert"]`, keeps the text in the area, writes nothing.
"""

import json

import pytest
from support_setup_app import BROWSER, DESKTOP, PHONE, blank, clean, eventually

pytestmark = [pytest.mark.browser, BROWSER]

SIZES = [PHONE, DESKTOP]
GOOD = json.dumps(
    {
        "saves": [
            {
                "type": "Goal",
                "fields": {"title": "Sailing skills for the crossing", "role": "centre"},
            }
        ]
    }
)
MESSY = f"Here is my answer:\n```json\n{GOOD}\n```\nTell me if you want changes."
NOT_A_BLOCK = "This is not an answer block."


def area(p):
    return p.page.locator("#setup [data-paste] textarea[data-paste-area]")


def key(p, name):
    return p.page.locator(f'#setup [data-paste] button[data-action="{name}"]')


def pastes(p):
    return [json.loads(w) if isinstance(w, str) else w for w in p.writes("paste_answer")]


def nodes(store):
    return store.query("MATCH (n) WHERE n:Goal OR n:Milestone OR n:Quest OR n:Step OR n:Habit RETURN count(n) AS n")[0][
        "n"
    ]


@pytest.mark.parametrize("size", SIZES)
def test_the_setup_screen_offers_copy_and_paste(service, pages, size):
    url, _store, _ = service(blank)
    p = pages(url, size=size)
    p.expect(p.page.locator("#setup [data-paste]")).to_have_count(1)
    p.expect(key(p, "copy-prompt")).to_have_count(1)
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_copying_gives_the_prompt_exactly_as_the_server_serves_it(service, pages, size):
    url, _store, _ = service(blank)
    p = pages(url, size=size)
    p.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=url)
    key(p, "copy-prompt").wait_for(state="visible")
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/read_paste_prompt")) as info:
        p.tap(key(p, "copy-prompt"))
    served = info.value.json()["result"]["prompt"]
    assert eventually(lambda: p.page.evaluate("navigator.clipboard.readText()") == served)
    assert len(p.writes("read_paste_prompt")) == 1


@pytest.mark.parametrize("size", SIZES)
def test_using_the_pasted_block_sends_it_once_and_shows_what_was_stored_in_words(service, pages, size):
    url, store, _ = service(blank)
    p = pages(url, size=size)
    before = nodes(store)
    area(p).fill(MESSY)
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/paste_answer")):
        p.tap(key(p, "accept-paste"))
    sent = pastes(p)
    assert len(sent) == 1 and sent[0]["text"] == MESSY and "dry_run" not in sent[0]
    p.expect(p.page.locator("#setup [data-saved]").first).to_be_visible()
    assert nodes(store) > before
    clean(p)


@pytest.mark.parametrize("size", SIZES)
def test_a_paste_that_cannot_be_read_says_so_in_the_servers_words_and_writes_nothing(service, pages, size):
    url, store, _ = service(blank)
    p = pages(url, size=size)
    before = nodes(store)
    area(p).fill(NOT_A_BLOCK)
    with p.page.expect_response(lambda r: r.url.endswith("/api/ops/paste_answer")):
        p.tap(key(p, "accept-paste"))
    alert = p.page.locator('#setup [data-paste] [role="alert"]')
    p.expect(alert).to_be_visible()
    assert alert.inner_text().strip() and not any(c.isdigit() for c in alert.inner_text()[:3])
    assert area(p).input_value() == NOT_A_BLOCK
    assert nodes(store) == before
