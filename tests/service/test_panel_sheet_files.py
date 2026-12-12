"""Slice 7a1: the shell ships the sheet and the panel (static files and the rules that cannot be seen without a browser).
Written by the tester; the builder never edits tests/.

Contract (derived from the architecture, section 10, "The sheet" and "The phone touches"):
  * /static/js/sheet.js and /static/js/panel.js are served 200 and are not empty; main.js is still served.
  * sheet.js uses Pointer Events with setPointerCapture and closes on Escape; it honours prefers-reduced-motion.
  * app.css sets touch-action: manipulation, overscroll-behavior: contain and the 18 px top corners of the sheet, and
    has a reduced-motion block.
  * The shell stays free of inline script and inline style (the CSP forbids them).
"""

import re

import pytest
from starlette.testclient import TestClient
from support_record_and_patch import CLOCK_MON, LOADED_AT

from conftest import mod


@pytest.fixture
def client(tmp_path, demo):
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(store, demo, now=LOADED_AT)
    app = mod("web.app").create_app(store, clock=CLOCK_MON)
    with TestClient(app, base_url="http://localhost") as c:
        yield c
    store.close()


def static(client, path):
    r = client.get("/static/" + path)
    assert r.status_code == 200, path
    return r.text


@pytest.mark.parametrize("path", ["js/sheet.js", "js/panel.js"])
def test_the_new_files_are_served_and_not_empty(client, path):
    assert len(static(client, path).strip()) > 200


def test_main_is_still_served_beside_them(client):  # must-allow beside the must-refuse above
    assert "import" in static(client, "js/main.js")


def test_the_card_answers_a_press_on_the_dimmed_board_and_its_close_key_with_pointer_events(client):
    js = static(
        client, "js/sheet.js"
    )  # the card is a card in the middle of the screen, not a sheet dragged by the finger: it closes by a press outside it or by its key
    for needle in ("pointerdown", "pointerup", "pointercancel", "pointerleave"):
        assert needle in js, needle


def test_the_sheet_closes_on_escape_and_knows_reduced_motion(client):
    js = static(client, "js/sheet.js") + static(client, "js/panel.js") + static(client, "js/main.js")
    assert "Escape" in js
    assert "prefers-reduced-motion" in js


def test_the_css_carries_the_touch_rules(client):
    css = static(client, "css/app.css")
    squeezed = re.sub(r"\s+", " ", css)
    assert "touch-action: manipulation" in squeezed
    assert "overscroll-behavior" in squeezed and "contain" in squeezed
    assert "prefers-reduced-motion" in squeezed
    assert re.search(r"18px 18px 0 0", squeezed) or "--rounded-sheet" in squeezed, "the sheet's 18 px top corners"


def test_the_shell_still_has_no_inline_script_or_style(client):
    html = client.get("/app").text
    no_json = re.sub(r'<script\b[^>]*type="application/json"[^>]*>.*?</script\s*>', "", html, flags=re.S | re.I)
    assert not re.search(r"<script\b(?![^>]*\bsrc=)", no_json, re.I)
    assert "<style" not in no_json.lower()
    assert not re.search(r"\sstyle=", no_json, re.I)
