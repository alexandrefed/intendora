"""The page a person meets when an AI app first connects: Intendora's look and plain words, in place of the sign-in library's own (night plan E).

`install()` puts `consent_html` where the library looks for its consent page; the library still owns everything around it (the transaction, the
cross-site token, the cookie, the redirect to GitHub and back). The form posts exactly what the library reads: `txn_id`, `csrf_token`,
`submit=true` and `action=approve` or `deny`, to the page's own address. The page keeps the two facts that protect the person: which app asks,
and where its credentials will be sent. The words are a draft for his veto.
"""

import html

from fastmcp.server.auth.oauth_proxy import consent as _library_consent
from fastmcp.utilities.ui import create_page

TITLE = "Connect an AI to Intendora"
STYLES = """
    :root { color-scheme: light dark; --page: #F6F5F2; --panel: #FFFFFF; --ink: #20292B; --soft: #58676A; --line: #B5C0C3; --focus: #1E4F75;
            --go: #1E4F75; --go-ink: #FFFFFF; }
    @media (prefers-color-scheme: dark) { :root { --page: #14171A; --panel: #1D2527; --ink: #F2F5F4; --soft: #B7C4C4; --line: #687677;
            --focus: #B3DEFA; --go: #B3DEFA; --go-ink: #14171A; } }
    body { background: var(--page); color: var(--ink); font: 16px/1.5 system-ui, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif; }
    .container { background: var(--panel); border: 1px solid var(--line); border-radius: 14px; max-width: 30rem; margin: 2rem auto; padding: 1.5rem; }
    .brand { font-weight: 700; letter-spacing: .02em; color: var(--soft); margin: 0 0 .5rem; }
    h1 { font-size: 1.4rem; line-height: 1.25; margin: 0 0 1rem; color: var(--ink); }
    p { margin: 0 0 .9rem; }
    .where { border: 1px solid var(--line); border-radius: 10px; padding: .7rem .8rem; margin: 0 0 1.1rem; }
    .where span { display: block; color: var(--soft); font-size: .9rem; }
    .where code { word-break: break-all; font-size: .9rem; }
    .buttons { display: flex; gap: .6rem; flex-wrap: wrap; }
    button { font: inherit; min-height: 44px; padding: .55rem 1.1rem; border-radius: 10px; border: 1px solid var(--line); background: var(--panel); color: var(--ink); cursor: pointer; }
    button.connect { background: var(--go); color: var(--go-ink); border-color: var(--go); font-weight: 600; }
    button:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
    .small { color: var(--soft); font-size: .9rem; margin-top: 1.1rem; }
"""


def consent_html(
    client_id,
    redirect_uri,
    scopes,
    txn_id,
    csrf_token,
    client_name=None,
    title=TITLE,
    server_name=None,
    server_icon_url=None,
    server_website_url=None,
    client_website_url=None,
    csp_policy=None,
    is_cimd_client=False,
    cimd_domain=None,
):
    """The consent page, with the library's arguments; the page's content policy follows the library's rule for `csp_policy`."""
    del (
        title,
        server_name,
        server_icon_url,
        server_website_url,
        client_website_url,
        is_cimd_client,
    )  # the library's; this page has its own
    app = html.escape(client_name or client_id)
    where = html.escape(redirect_uri)
    verified = f"<p>Its address is verified: <strong>{html.escape(cimd_domain)}</strong>.</p>" if cimd_domain else ""
    asked = ", ".join(html.escape(s) for s in scopes) if scopes else ""
    content = f"""
        <div class="container">
            <p class="brand">Intendora</p>
            <h1>Let {app} help with your Intendora?</h1>
            <p>{app} asks to read your setup and save your answers as drafts, so it can take you through your questions. It sees only what
            Intendora lets an AI see, nothing becomes final until you keep it in Intendora, and you can disconnect it any time under Connected AIs.</p>
            {verified}
            <div class="where"><span>If you connect it, {app} gets its key at:</span><code>{where}</code></div>
            <form id="consentForm" method="POST" action="">
                <input type="hidden" name="txn_id" value="{txn_id}" />
                <input type="hidden" name="csrf_token" value="{csrf_token}" />
                <input type="hidden" name="submit" value="true" />
                <div class="buttons">
                    <button type="submit" name="action" value="approve" class="connect">Connect</button>
                    <button type="submit" name="action" value="deny">Deny</button>
                </div>
            </form>
            <p class="small">Intendora asks once for each AI app, so that no one can connect one in your name.{f" It asks for: {asked}." if asked else ""}</p>
        </div>
    """
    if csp_policy is None:  # the library's own default policy for this page, unchanged
        return create_page(content=content, title=TITLE, additional_styles=STYLES)
    return create_page(content=content, title=TITLE, additional_styles=STYLES, csp_policy=csp_policy)


def install():
    """Serve this page wherever the sign-in library shows its consent page (it looks the function up in its consent module at each request)."""
    _library_consent.create_consent_html = consent_html
