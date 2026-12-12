"""The sheet: a Milestone is reached in two presses with one line and one Undo in the notice; a Step's size changes in one press."""

import os

import pytest
from support_polling import poll_until
from test_confirm_sheet import RECEIPT, Page

from support_confirm_sheet import get_json, serve_9d

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1", reason="browser test machine only (INTENDORA_BROWSER=1)"
    ),
]

NODE = "m-dinner-party"
STEP = "s-clean-out"
NOTICE = "#notice"
FIRST_LINE = "Montaigne: my life has been full of misfortunes, most of which never happened. This one is finished."


@pytest.fixture
def url(tmp_path):
    with serve_9d(tmp_path) as served:
        yield served


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture(params=["phone", "desktop"])
def both(request, browser, url):
    p = Page(browser, url, request.param)
    yield p
    p.close()


def test_a_milestone_is_marked_reached_only_through_reached(both):
    both.open_panel(NODE)
    both.expand_panel()
    keys = both.page.eval_on_selector_all(
        '[role="dialog"] button:not(.x)', "els => els.map(e => [e.dataset.action || '', e.textContent.trim()])"
    )
    assert ["confirm_achieved", "Reached?"] in keys, keys
    marking = [
        k
        for k in keys
        if k[0] in ("done", "confirm_achieved") or k[1].lower().startswith(("done", "reached", "confirm"))
    ]
    assert all(k[1] in ("Reached?", "Done next step") for k in marking), keys
    assert not any("confirm achieved" in k[1].lower() for k in keys), keys


def test_yes_reached_shows_one_line_with_one_undo_and_undo_reopens(both, monkeypatch):
    errors = []
    both.page.on("pageerror", lambda e: errors.append(str(e)))
    both.page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    both.open_confirm(NODE)
    assert both.key("Yes, reached").count() == 1
    both.press(both.key("Yes, reached"))
    assert both.wait(lambda: both.page.locator(RECEIPT).count() == 1 or errors), "no receipt"
    assert not errors, errors
    receipt = both.page.locator(RECEIPT)
    assert "Reached" in receipt.inner_text()
    assert receipt.get_by_role("button", name="Undo", exact=True).count() == 0, "the receipt has no Undo of its own"
    assert "no longer be undone" not in receipt.inner_text()
    notice = both.page.locator(NOTICE)
    both.page.wait_for_function("document.querySelector('#notice').textContent.includes('Undo')")
    words = notice.inner_text()
    assert any(frag in words for frag in ("finished", "finish", "Honey", "Dictionary", "Beethoven", "Leonardo")), words
    assert notice.get_by_role("button", name="Undo", exact=True).count() == 1
    assert get_json(both.url, f"/api/node/{NODE}")["node"]["status"] == "achieved"
    both.press(notice.get_by_role("button", name="Undo", exact=True))
    assert poll_until(lambda: get_json(both.url, f"/api/node/{NODE}")["node"].get("status") != "achieved", 5), (
        "Undo did not reopen"
    )
    assert both.wait(lambda: both.on_grid(NODE) >= 1)


def test_a_steps_sheet_changes_its_size_in_one_press(both):
    both.open_panel(STEP)
    both.expand_panel()
    row = both.page.locator('[role="dialog"] [data-sizes]')
    tiles = row.locator("button[data-size]")
    assert [t.inner_text() for t in tiles.all()] == ["5 min", "15 min", "30 min", "1 h"]
    for t in tiles.all():
        assert t.bounding_box()["height"] >= 44
    before = [t.get_attribute("aria-pressed") for t in tiles.all()]
    assert before.count("true") <= 1
    target = row.locator('button[data-size="30"]')
    both.press(target)
    assert both.wait(lambda: target.get_attribute("aria-pressed") == "true"), "the pressed size did not follow"
    assert [t.get_attribute("aria-pressed") for t in tiles.all()] == ["false", "false", "true", "false"]
    assert "30 min" in both.page.locator('[role="dialog"] .who .size').inner_text()
    assert get_json(both.url, f"/api/node/{STEP}")["node"]["minutes"] == 30
    today_key = both.page.locator(f'[data-tray] [data-tray-node="{STEP}"] [data-tray-size]')
    assert both.wait(lambda: today_key.count() == 1 and today_key.inner_text().strip() == "30 min"), (
        "the Today key shows no new size"
    )
    assert both.page.evaluate("window.__same_page") is True
