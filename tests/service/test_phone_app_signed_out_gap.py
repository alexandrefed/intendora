"""Gap of the shell swap: under the phone door, a signed-out browser navigation to `/app` goes to sign-in like `/` does.
Written by the tester; the builder never edits tests/.

Today `/` answers 303 to `/signin` for a phone with no session, and `/app` answers 401 JSON `sign_in_on_this_phone`. Once the shell is the page at both
paths, a person who opens `/app` (a bookmark made before the swap) must land on the sign-in page too. Rule: a navigation (Accept: text/html) to a page
path gets the 303; an API call (Accept JSON, or any `/api/*` path) keeps the 401 JSON. Must-allow and must-refuse sit side by side.
"""

from test_phone_door import (  # noqa: F401  (the phone world of the door's own tests)
    RULE_SIGN_IN,
    env,
    make,
    refused,
    sign_in,
)

HTML = {"Accept": "text/html,application/xhtml+xml"}
JSON = {"Accept": "application/json"}


def test_a_signed_out_browser_navigation_to_the_page_paths_is_sent_to_sign_in(env):  # noqa: F811
    for path in ("/", "/app"):
        r = env.req("GET", path, headers=HTML)
        assert r.status_code == 303 and r.headers["location"] == "/signin", (
            path,
            r.status_code,
            r.headers.get("location"),
        )


def test_a_signed_out_api_call_still_gets_the_401_json_and_never_the_redirect(env):  # noqa: F811
    for path in ("/api/day", "/api/health"):
        refused(env.req("GET", path, headers=JSON), 401, RULE_SIGN_IN)
        r = env.req("GET", path, headers=HTML)  # even asked for html, an API path is JSON and 401
        assert r.status_code == 401, (path, r.status_code)
    r = env.req("GET", "/app", headers=JSON)  # a script asking the page path for JSON is not a navigation
    assert r.status_code == 401, r.status_code


def test_a_signed_in_phone_is_served_both_page_paths_and_the_redirect_is_not_for_it(env):  # noqa: F811
    s = sign_in(env)
    for path in ("/", "/app"):
        r = env.req("GET", path, cookie=s.cookie, headers=HTML)
        assert r.status_code == 200, (path, r.status_code)
