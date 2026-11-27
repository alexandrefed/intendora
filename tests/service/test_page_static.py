"""Slice 2e: what the plain page must carry for Done and Undo, checked on the Mac without a browser.
Written by the tester; the builder never edits tests/. The real behaviour is in tests/browser/test_done_undo.py (the browser test machine).

Pinned here, each a failing check today unless it is marked GUARD (it passes today and must keep passing):
    shell   : an element id="notice" with role="status" (the polite live region that says `Recorded. Undo`);
              GUARD the grid container and the error line are still there.
    page.js : it fetches /api/day, posts /api/ops/record_event and /api/ops/reverse_event, makes a key with
              crypto.randomUUID, and speaks of base_seq (the patch is applied only when it follows the page's seq).
              GUARD /api/grid is still fetched; no http:// or https:// URL; no eval or Function constructor;
              (derived, architecture 9.4: a POST is never queued) no service worker, IndexedDB or web storage.
    CSP     : GUARD the policy is still default-src 'self' with no unsafe-* and no outside source, and the shell has no
              inline script, style or handler (the new notice must not need one).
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


def shell(client, store):
    r = client(store).get("/")
    assert r.status_code == 200
    return r


def script(client, store):
    r = client(store).get("/static/page.js")
    assert r.status_code == 200
    return r.text


def tag_of(html, element_id):
    m = re.search(r"<[^>]*\bid\s*=\s*[\"']" + re.escape(element_id) + r"[\"'][^>]*>", html, flags=re.I)
    return m.group(0) if m else None


def test_the_shell_holds_a_polite_status_region_called_notice(store, client):
    notice = tag_of(shell(client, store).text, "notice")
    assert notice is not None, "no element with id=notice in the shell"
    assert re.search(r"""\brole\s*=\s*["']status["']""", notice, flags=re.I), notice


def test_the_notice_is_in_the_shell_once(store, client):  # derived: two live regions with one id would split the words
    assert len(re.findall(r"""\bid\s*=\s*["']notice["']""", shell(client, store).text, flags=re.I)) == 1


def test_the_grid_container_and_the_error_line_are_still_in_the_shell(store, client):  # GUARD, must-allow twin
    html = shell(client, store).text
    assert tag_of(html, "grid") is not None and tag_of(html, "err") is not None


@pytest.mark.parametrize(
    "needle",
    ["/api/day", "/api/ops/record_event", "/api/ops/reverse_event", "crypto.randomUUID", "base_seq"],
)
def test_the_script_names_what_done_and_undo_need(store, client, needle):
    assert needle in script(client, store), needle


def test_the_script_still_fetches_the_grid_layout(store, client):  # GUARD, must-allow twin
    assert "/api/grid" in script(client, store)


def test_the_script_names_no_outside_address(store, client):  # GUARD
    js = script(client, store)
    assert not re.search(r"https?://", js, flags=re.I), re.findall(r".{20}https?://.{20}", js)[:3]


def test_the_script_runs_no_code_from_text(store, client):  # GUARD, derived: the CSP has no unsafe-eval
    js = script(client, store)
    assert not re.search(r"\beval\s*\(|new\s+Function\b", js)


def test_a_post_is_never_queued_so_the_script_keeps_no_offline_store(
    store, client
):  # GUARD, derived (architecture 9.4)
    js = script(client, store)
    for banned in ("serviceWorker", "indexedDB", "localStorage", "sessionStorage"):
        assert banned not in js, banned


def test_the_policy_is_still_default_src_self_with_nothing_loosened(store, client):  # GUARD
    csp = shell(client, store).headers["content-security-policy"]
    assert "default-src 'self'" in csp
    for loosening in ("unsafe-inline", "unsafe-eval", "*", "http:", "https:"):
        assert loosening not in csp, csp


def test_the_shell_still_has_one_external_script_and_no_inline_code(store, client):  # GUARD
    html = shell(client, store).text
    scripts = re.findall(r"<script\b([^>]*)>(.*?)</script\s*>", html, flags=re.I | re.S)
    assert len(scripts) == 2 and html.lower().count("<script") == 2, scripts  # r-split: page.js and /page-modules.js
    attrs, body = scripts[0]
    assert re.search(r"""\bsrc\s*=\s*["']/static/page\.js["']""", attrs) and body.strip() == ""
    assert re.search(r"""\bsrc\s*=\s*["']/page-modules\.js["']""", scripts[1][0]) and scripts[1][1].strip() == ""
    assert not re.search(r"<style\b", html, flags=re.I)
    assert not re.search(r"<[^>]*\sstyle\s*=", html, flags=re.I)
    assert not re.search(r"<[^>]*\son[a-z]+\s*=", html, flags=re.I)


# ---------------------------------------------------------------- slice 2f-fix: the page follows the day (review findings 2 and 3)
# Each needle below is a failing check today; the real behaviour is in tests/browser/test_day_change_and_retry.py.
@pytest.mark.parametrize(
    "needle",
    ["next_day_start_at", "visibilitychange", "patch.cells"],
    ids=["a timer for the next day start", "a refetch when the page is visible again", "the patch's cells are applied"],
)
def test_the_script_follows_the_day_and_applies_the_whole_patch(store, client, needle):
    assert needle in script(client, store)


def test_the_script_still_applies_a_patch_only_when_it_follows_the_pages_seq(store, client):  # GUARD, must-allow twin
    js = script(client, store)
    assert "base_seq" in js and "/api/day" in js
