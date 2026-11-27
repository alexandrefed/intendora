"""Slice 2l: what the plain page must carry for the 9x9 around a centre and the acknowledgement list, checked on the Mac without a
browser. Written by the tester; the builder never edits tests/. The real behaviour is in tests/browser/test_below_the_grid_browser.py
(the browser test machine).

Pinned here, each a failing check today unless it is marked GUARD (it passes today and must keep passing):
    shell   : an element `<section id="agent-work">` (once), carrying `hidden` (the list is empty until the page fills it).
    page.js : it names `centre=`, `/api/agent_work`, `/api/ops/acknowledge`, `data-event` and the words `Awaiting your acknowledgement`;
              GUARD no http:// or https:// URL.
    page.css: no rule with `min-height:32px` (the Undo button of the notice was 56 by 32 px; 44 px is the floor, NFR-4).
              GUARD a 44 px minimum is still there for the square's buttons.
    CSP     : GUARD the policy is still default-src 'self'.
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


def get(client, store, path):
    r = client(store).get(path)
    assert r.status_code == 200, (path, r.status_code)
    return r


def tags_with_id(html, element_id):
    return re.findall(r"<[^>]*\bid\s*=\s*[\"']" + re.escape(element_id) + r"[\"'][^>]*>", html, flags=re.I)


def test_the_shell_holds_the_agent_work_section_once_and_it_starts_hidden(store, client):
    tags = tags_with_id(get(client, store, "/").text, "agent-work")
    assert len(tags) == 1, tags
    assert tags[0].lower().startswith("<section"), tags[0]
    assert re.search(r"\bhidden\b", tags[0], flags=re.I), tags[0]


def test_the_grid_the_notice_and_the_error_line_are_still_in_the_shell(store, client):  # GUARD, must-allow twin
    html = get(client, store, "/").text
    for element_id in ("grid", "notice", "err"):
        assert len(tags_with_id(html, element_id)) == 1, element_id


@pytest.mark.parametrize(
    "needle",
    ["centre=", "/api/agent_work", "/api/ops/acknowledge", "data-event", "Awaiting your acknowledgement"],
)
def test_the_script_names_what_the_nested_grid_and_the_list_need(store, client, needle):
    assert needle in get(client, store, "/static/page.js").text, needle


def test_the_script_still_names_no_outside_address(store, client):  # GUARD
    js = get(client, store, "/static/page.js").text
    assert not re.search(r"https?://", js, flags=re.I), re.findall(r".{20}https?://.{20}", js)[:3]


def test_the_script_still_names_the_day_and_the_ops_it_had(store, client):  # GUARD, must-allow twin of the needles above
    js = get(client, store, "/static/page.js").text
    for needle in ("/api/day", "/api/grid", "/api/ops/", "base_seq"):
        assert needle in js, needle


def test_no_rule_gives_a_button_a_minimum_height_of_32px(store, client):
    css = get(client, store, "/static/page.css").text
    assert "min-height:32px" not in re.sub(r"\s+", "", css)


def test_the_squares_buttons_keep_their_44px_minimum(store, client):  # GUARD, must-allow twin
    css = re.sub(r"\s+", "", get(client, store, "/static/page.css").text)
    assert "min-height:44px" in css and "min-width:44px" in css


def test_the_policy_is_still_default_src_self(store, client):  # GUARD
    csp = get(client, store, "/").headers["content-security-policy"]
    assert "default-src 'self'" in csp
    for loosening in ("unsafe-inline", "unsafe-eval", "http:", "https:"):
        assert loosening not in csp, csp
