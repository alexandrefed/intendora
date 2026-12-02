"""The consent page a person meets when an AI app first connects is Intendora's, in plain words; it still posts what the sign-in library reads.
Written by the lead.

The night plan of 30 Nov (E): the sign-in library's bare page said "Application Access Request" and "FastMCP". The words below are a draft for his
end page to veto; the form (txn_id, csrf_token, submit, action=approve or deny) and the safety facts (which app, where its credentials go) stay.
"""

import inspect
import re

from support_public_sign_in import BASE, CHATGPT_REDIRECTS, door_client
from test_public_sign_in import PUBLIC, authorize_params, real, register  # noqa: F401  (the fixture)

from conftest import mod


def page_of(real):  # noqa: F811
    _s, app, _env = real()
    with door_client(app) as c:
        cid = register(c, [CHATGPT_REDIRECTS[0]]).json()["client_id"]  # registered as "test client"
        r = c.get("/authorize", params=authorize_params(cid, BASE + "/mcp"), headers=PUBLIC)
        assert r.status_code == 302, r.text
        page = c.get(r.headers["location"].replace(BASE, ""), headers=PUBLIC)
    assert page.status_code == 200
    return page


def test_the_consent_page_is_intendoras_and_says_what_is_asked_in_plain_words(real):  # noqa: F811
    text = page_of(real).text
    assert "Intendora" in text  # must-match
    assert "FastMCP" not in text and "Application Access Request" not in text, "the library's own page is still served"
    assert "test client" in text, "the page does not name the app that asks"
    assert re.search(re.escape(CHATGPT_REDIRECTS[0]).replace("&", "&amp;"), text) or CHATGPT_REDIRECTS[0] in text, (
        "where the credentials go is not said"
    )


def test_the_form_still_posts_what_the_sign_in_library_reads(real):  # noqa: F811
    text = page_of(real).text
    assert re.search(r'name="txn_id" value="[^"]+"', text) and re.search(r'name="csrf_token" value="[^"]+"', text)
    assert 'name="submit" value="true"' in text
    assert 'name="action" value="approve"' in text and 'name="action" value="deny"' in text
    assert 'method="POST" action=""' in text


def test_our_page_takes_every_argument_the_library_passes():
    ours = inspect.signature(mod("mcp._consent_page").consent_html).parameters
    theirs = inspect.signature(
        __import__("fastmcp.server.auth.oauth_proxy.ui", fromlist=["x"]).create_consent_html
    ).parameters
    assert set(theirs) <= set(ours), sorted(
        set(theirs) - set(ours)
    )  # a library upgrade that adds one fails here, not on his phone


def test_the_keys_say_connect_and_deny_as_on_the_shared_page(real):  # noqa: F811
    # Alexandre, 1 Dec: "use Connect and Deny on both pages" (the page of `intendora share` already says them); the values posted are unchanged.
    text = page_of(real).text
    assert re.search(r'value="approve"[^>]*>Connect</button>', text), (
        "the approve key does not say Connect"
    )  # must-match
    assert re.search(r'value="deny"[^>]*>Deny</button>', text), "the deny key does not say Deny"
    words = re.sub(r"<[^>]+>", " ", text)
    assert not re.search(r"\ballow", words, re.I), "a line still says allow"
