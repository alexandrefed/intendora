"""The sign-in page in Intendora's own look. Written by the tester; the builder never edits tests/.

Only the markup is pinned here; behaviour, security and the content-security policy stay pinned by test_signin_page.py. The page has two
actions (connect first, so Enter submits it), a code field tuned for a phone keyboard and a one-time code, no outside resource at all, and
one inline style with dark mode, safe-area padding and tap targets of at least 44px. The plain message pages share that style.
Everything here is invented.
"""

import re

import pytest
from support_connector_serve import make_store
from support_signin import ASKS, EXPIRED, open_page, page_client, page_world, read_page, start_sign_in


@pytest.fixture
def world(tmp_path):
    store = make_store(tmp_path / "store")
    yield page_world(store, tmp_path)
    store.close()


def form_page(world, c):  # noqa: ARG001
    _client, txn = start_sign_in(c)
    return read_page(open_page(c, txn), txn)


def expired_html(world, c):  # noqa: ARG001
    r = open_page(c, "no-such-sign-in")
    assert r.status_code == 400 and EXPIRED in r.text
    return r.text


def style_of(html_text):
    found = re.findall(r"<style\b[^>]*>(.*?)</style>", html_text, flags=re.S | re.I)
    assert len(found) == 1, f"expected exactly one inline <style>, found {len(found)}"
    return found[0]


def tag_with(html_text, name, value):
    for tag in re.findall(r"<(?:input|button)\b[^>]*>", html_text, flags=re.I):
        if re.search(rf"""\b{name}=["']?{re.escape(value)}["']?(?=[\s/>])""", tag):
            return tag
    return None


def buttons(html_text):
    return re.findall(r"<button\b([^>]*)>(.*?)</button>", html_text, flags=re.S | re.I)


# ---------------------------------------------------------------- 1. the two actions
def test_the_two_actions_are_submit_buttons_connect_first(world):
    with page_client(world) as c:
        page = form_page(world, c)
        found = [(attrs, re.sub(r"<[^>]+>", "", text).strip()) for attrs, text in buttons(page.html)]
        assert len(found) == 2, found
        (first_attrs, first_text), (second_attrs, second_text) = found
        for attrs in (first_attrs, second_attrs):
            assert re.search(r"""\btype=["']?submit["']?""", attrs) and re.search(r"""\bname=["']?action["']?""", attrs)
        assert re.search(r"""\bvalue=["']?connect["']?""", first_attrs) and first_text == "Connect"
        assert re.search(r"""\bvalue=["']?deny["']?""", second_attrs) and second_text == "Deny"
        assert not re.search(
            r"<input\b[^>]*type=[\"']?submit", page.html, flags=re.I
        )  # twin: no bare submit input remains


# ---------------------------------------------------------------- 2. the code field
def test_the_code_field_is_tuned_for_a_one_time_code(world):
    with page_client(world) as c:
        page = form_page(world, c)
        tag = tag_with(page.html, "id", "code")
        assert tag and re.search(r"""\bname=["']?code["']?""", tag), tag
        for want in (
            'autocomplete="one-time-code"',
            'autocapitalize="characters"',
            'spellcheck="false"',
            'enterkeyhint="go"',
        ):
            assert want in tag, (want, tag)
        assert re.search(r"\bautofocus\b", tag), tag
        limit = re.search(r"""\bmaxlength=["']?(\d+)""", tag)
        assert limit and 9 <= int(limit.group(1)) <= 16, tag
        assert "Type the code shown in the terminal where Intendora runs." in page.html


# ---------------------------------------------------------------- 3. nothing from outside
def test_the_page_carries_no_outside_resource(world):
    with page_client(world) as c:
        page = form_page(world, c)
        for html_text in (page.html, expired_html(world, c)):
            assert not re.search(r"\bsrc\s*=", html_text, flags=re.I)
            assert not re.search(r"<link\b", html_text, flags=re.I)
            assert not re.search(r"<script\b", html_text, flags=re.I)
            assert not re.search(r"url\(\s*['\"]?\s*https?:", html_text, flags=re.I)
            assert not re.search(r"@import", html_text, flags=re.I)


# ---------------------------------------------------------------- 4. the style
def test_the_style_has_dark_mode_safe_area_and_phone_sized_buttons(world):
    with page_client(world) as c:
        css = re.sub(r"\s+", "", style_of(form_page(world, c).html))
        assert "@media(prefers-color-scheme:dark)" in css
        assert "env(safe-area-inset" in css
        button_rules = [body for sel, body in re.findall(r"([^{}]*button[^{}]*)\{([^{}]*)\}", css)]
        assert button_rules, "no rule for buttons"
        joined = ";".join(button_rules)
        assert "touch-action:manipulation" in joined
        assert "-webkit-tap-highlight-color:transparent" in joined
        heights = re.findall(r"min-height:([\d.]+)(px|rem|em)", joined)
        assert heights, "no min-height on buttons"
        assert any(float(n) * (1 if u == "px" else 16) >= 44 for n, u in heights), heights


# ---------------------------------------------------------------- 5. the message pages
def test_the_message_pages_share_the_style_and_keep_the_heading(world):
    with page_client(world) as c:
        form_style = style_of(form_page(world, c).html)
        message = expired_html(world, c)
        assert style_of(message) == form_style
        assert "prefers-color-scheme:dark" in re.sub(
            r"\s+", "", form_style
        )  # the shared style is the new look, not the bare one
        assert "Sign in to Intendora" in re.search(r"<h1\b[^>]*>(.*?)</h1>", message, flags=re.S).group(1)


# ---------------------------------------------------------------- 6. what stays
def test_the_hidden_fields_heading_and_asker_sentence_stay(world):
    with page_client(world) as c:
        page = form_page(world, c)
        assert page.csrf and tag_with(page.html, "name", "txn_id") and tag_with(page.html, "name", "csrf_token")
        assert re.search(r"<h1\b[^>]*>Sign in to Intendora</h1>", page.html)
        assert ASKS in page.html
