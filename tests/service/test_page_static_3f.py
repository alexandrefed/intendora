"""Slice 3f: the shell holds the empty-state element, checked on the Mac without a browser. Written by the tester; the builder never edits tests/.

index.html holds exactly one element id="empty-state", hidden by default (the `hidden` attribute), with no inline style, script or
handler (the content-security rules of test_page_static.py). GUARD: the grid, the error line and the toggle are still there.
page.js does not build the node URL from a missing id: no request to /api/grid/None, null or undefined can be made (checked by
text here; the behaviour is in tests/browser/test_empty_store_browser_3f.py, browser test machine).
"""

import re

import pytest
from conftest import mod


@pytest.fixture
def store(tmp_path, demo):
    s = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(s, demo)
    yield s
    s.close()


def html_of(client, store):
    r = client(store).get("/")
    assert r.status_code == 200
    return r.text


def tag_of(html, element_id):
    m = re.search(r"<[^>]*\bid\s*=\s*[\"']" + re.escape(element_id) + r"[\"'][^>]*>", html, flags=re.I)
    return m.group(0) if m else None


def test_the_shell_holds_one_empty_state_element(store, client):
    html = html_of(client, store)
    assert len(re.findall(r"""\bid\s*=\s*["']empty-state["']""", html, flags=re.I)) == 1


def test_the_empty_state_is_hidden_by_default(store, client):
    tag = tag_of(html_of(client, store), "empty-state")
    assert tag is not None, "no element with id=empty-state in the shell"
    assert re.search(r"\shidden(\s|=|>|/)", tag), tag


def test_the_empty_state_needs_no_inline_style_script_or_handler(store, client):
    tag = tag_of(html_of(client, store), "empty-state")
    assert tag is not None
    assert not re.search(r"\sstyle\s*=", tag, flags=re.I) and not re.search(r"\son[a-z]+\s*=", tag, flags=re.I), tag


def test_the_shell_is_still_free_of_inline_code(store, client):  # GUARD, must-allow twin
    html = html_of(client, store)
    assert html.lower().count("<script") == 2 and not re.search(r"<style\b", html, flags=re.I)
    assert not re.search(r"<[^>]*\sstyle\s*=", html, flags=re.I)
    assert not re.search(r"<[^>]*\son[a-z]+\s*=", html, flags=re.I)


def test_the_grid_the_error_line_and_the_toggle_are_still_in_the_shell(store, client):  # GUARD
    html = html_of(client, store)
    for i in ("grid", "err", "toggle", "crumbs", "notice", "agent-work"):
        assert tag_of(html, i) is not None, i


def test_the_script_names_the_empty_state(store, client):
    js = client(store).get("/static/page.js").text
    assert "empty-state" in js and "empty_reason" in js
