"""The sign-in paths keep their own content policy: the app's `form-action 'self'` never lands on them. Written by the lead (no tester could run on 30 Nov).

The fault, seen in the ChatGPT rehearsal of 30 Nov: after a Disconnect, ChatGPT's Reconnect opened the sign-in library's consent page, `Allow Access`
did nothing, and a second press said "Invalid or expired consent token". The library leaves `form-action` out of its page on purpose (Chrome enforces
form-action across the whole redirect chain, and the consent form redirects to GitHub and then to the AI app); our headers middleware added its own
policy, `form-action 'self'` included, because the page carries its policy in the HTML, not as a header. So Chrome blocked the redirect.
"""

import asyncio

from intendora.web.app import CSP, SecurityHeaders


def headers_for(path, inner_headers=()):
    async def app(scope, receive, send):  # noqa: ARG001
        await send({"type": "http.response.start", "status": 200, "headers": list(inner_headers)})
        await send({"type": "http.response.body", "body": b""})

    sent = []

    async def send(message):
        sent.append(message)

    async def receive():
        return {"type": "http.request"}

    scope = {"type": "http", "path": path, "method": "GET", "headers": []}
    asyncio.run(SecurityHeaders(app)(scope, receive, send))
    return {k.decode().lower(): v.decode() for k, v in sent[0]["headers"]}


def test_a_sign_in_path_that_sets_no_policy_header_is_not_given_form_action_self():
    for path in ("/consent", "/authorize", "/auth/callback"):
        got = headers_for(path)
        assert "form-action" not in got.get("content-security-policy", ""), (path, got)
        assert got["x-content-type-options"] == "nosniff"  # the other companions stay


def test_a_page_still_gets_the_whole_policy():  # twin: the policy is not dropped anywhere else
    got = headers_for("/")
    assert got["content-security-policy"] == CSP and "form-action 'self'" in CSP


def test_a_sign_in_page_that_sets_its_own_policy_keeps_it():
    own = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"
    got = headers_for("/consent", [(b"content-security-policy", own.encode())])
    assert got["content-security-policy"] == own
