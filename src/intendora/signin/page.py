"""The sign-in page of own sign-in: `/consent`, where the person types the code Intendora showed on its own page or in its terminal.

GET shows the form (and has the code shown on the Intendora page and printed in the terminal when none is live); POST answers it. The rule: nothing on a POST is trusted unless
the double-submit token matches the cookie and the sign-in's own record and the `Origin`, when sent, is this address (or `null` together with `Sec-Fetch-Site: same-origin`, as a top-level navigation from another site arrives) and any `Sec-Fetch-Site` sent is `same-origin`; a refused request
changes nothing and spends no try. Every value shown is escaped, and the page never carries the code.
"""

import hmac
import html
import math
from urllib.parse import urlsplit

from starlette.responses import HTMLResponse, RedirectResponse
from starlette.routing import Route

COOKIE = "__Host-intendora-signin"
PLAIN_COOKIE = "intendora-signin"  # on plain http (a test on loopback) a __Host- cookie would be refused by the browser
COOKIE_SECONDS = 600
CSP = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"
EXPIRED = "This sign-in has expired. Start again from your AI app."
SPENT = "That code no longer works. Open the sign-in again from your AI app; a new code will appear on your Intendora page or in the terminal."
FORGED = "This request did not come from the sign-in page. Open the sign-in again from your AI app."
STYLE = (
    # Intendora's own look (Quiet relief, one material): a board in dusk light, a slab cut from it, a code field pressed into the
    # slab, one green key that goes down when pressed, a low key beside it. System fonts only; nothing is fetched.
    ":root{--ink:#20292B;--mute:#58676A;--a:#F1E4DA;--b:#D6E2E4;--green:#3FC168;--green-d:#2a8a48;--focus:#1E4F75;"
    "--mark:color-mix(in oklab,#F7AC4D,#3FC168);color-scheme:light}"
    "*{box-sizing:border-box}"
    "html{min-height:100%;background:linear-gradient(160deg,var(--a),color-mix(in srgb,var(--a),var(--b)) 55%,var(--b)) fixed}"
    "body{margin:0;min-height:100vh;display:grid;place-items:center;"
    "padding:max(24px,env(safe-area-inset-top)) 16px max(24px,env(safe-area-inset-bottom));"
    "color:var(--ink);font:16px/1.5 system-ui,-apple-system,'Segoe UI',sans-serif;-webkit-font-smoothing:antialiased}"
    "main{width:100%;max-width:26rem;padding:26px 24px 24px;border-radius:18px;"
    "background:linear-gradient(160deg,color-mix(in srgb,var(--a),#fff 38%),color-mix(in srgb,var(--b),#fff 30%));"
    "box-shadow:0 1px 0 rgba(255,255,255,.9) inset,4px 6px 0 color-mix(in srgb,var(--b),#000 16%),12px 20px 34px -14px rgba(40,30,50,.35)}"
    ".brand{display:flex;align-items:center;gap:10px;margin:0 0 22px;font-size:17px;font-weight:680;letter-spacing:-.02em}"
    ".mark{width:22px;height:22px;border-radius:5px;background:var(--mark);"
    "background-image:linear-gradient(135deg,rgba(255,255,255,.35),rgba(255,255,255,0) 55%);"
    "box-shadow:2px 2.5px 0 color-mix(in oklab,var(--mark),#000 30%);transform:translate(-2px,-2.5px)}"
    "h1{margin:0 0 10px;font-size:26px;line-height:1.15;letter-spacing:-.02em;font-weight:680;text-wrap:balance}"
    "p{margin:0 0 14px}"
    "label{display:block;margin:20px 0 8px;font-size:15px;color:var(--mute)}"
    ".pit{display:block;width:100%;min-height:56px;padding:0 16px;border:0;border-radius:10px;color:var(--ink);"
    "font:600 22px/1 ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.18em;text-transform:uppercase;"
    "background:rgba(0,0,0,.035);box-shadow:inset 1.5px 2px 4px rgba(0,0,0,.18),inset -1px -1px 0 rgba(255,255,255,.6)}"
    ".pit:focus{outline:3px solid var(--focus);outline-offset:2px}"
    ".keys{display:flex;gap:12px;margin-top:22px}"
    "button{font:inherit;min-height:44px;border:0;cursor:pointer;touch-action:manipulation;-webkit-tap-highlight-color:transparent;"
    "user-select:none;-webkit-user-select:none;transition:transform .09s ease-out,box-shadow .09s ease-out}"
    "button:focus-visible{outline:3px solid var(--focus);outline-offset:3px}"
    ".go{flex:1;min-height:56px;border-radius:12px;font-size:18px;font-weight:700;letter-spacing:-.01em;color:#0d2a17;"
    "background:var(--green);background-image:linear-gradient(135deg,rgba(255,255,255,.3),rgba(255,255,255,0) 55%);"
    "box-shadow:3.2px 4px 0 var(--green-d),7px 10px 14px rgba(40,60,45,.25);transform:translate(-3.2px,-4px)}"
    ".low{min-height:56px;padding:0 22px;border-radius:12px;font-size:16px;font-weight:600;color:var(--ink);"
    "background:rgba(255,255,255,.55);box-shadow:1.6px 2px 0 color-mix(in srgb,var(--b),#000 18%);transform:translate(-1.6px,-2px)}"
    ".go:active,.low:active{transform:none;box-shadow:none}"
    ".small{margin:18px 0 0;font-size:14px;color:var(--mute)}"
    ".note{padding:10px 14px;border-radius:10px;background:rgba(0,0,0,.06);font-size:15px;font-weight:600}"
    "@media (prefers-color-scheme: dark){"
    ":root{--ink:#F2F5F4;--mute:#B7C4C4;--a:#2A2530;--b:#182A2C;--green:#00853C;--green-d:#005c29;--focus:#B3DEFA;color-scheme:dark}"
    "main{background:linear-gradient(160deg,#322c39,#22363a);"
    "box-shadow:0 1px 0 rgba(255,255,255,.14) inset,4px 6px 0 #0f1a1c,12px 20px 34px -14px rgba(0,0,0,.6)}"
    ".pit{background:rgba(0,0,0,.2);box-shadow:inset 1.5px 2px 4px rgba(0,0,0,.5),inset -1px -1px 0 rgba(255,255,255,.06)}"
    ".go{color:#f4fbf6}.low{background:rgba(255,255,255,.07);box-shadow:1.6px 2px 0 #0f1a1c}.note{background:rgba(255,255,255,.08)}}"
    "@media (prefers-reduced-motion: reduce){button{transition:none}}"
)
NO_STORE = {"Cache-Control": "no-store"}


def _document(status, body, cookie=None, secure=False):
    page = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Sign in to Intendora</title><style>{STYLE}</style></head>"
        f'<body><main><div class="brand"><span class="mark" aria-hidden="true"></span>Intendora</div>{body}</main></body></html>'
    )
    headers = {"Content-Security-Policy": CSP, "X-Frame-Options": "DENY", "Referrer-Policy": "same-origin", **NO_STORE}
    response = HTMLResponse(page, status_code=status, headers=headers)
    if cookie is not None:
        response.set_cookie(
            COOKIE if secure else PLAIN_COOKIE,
            cookie,
            max_age=COOKIE_SECONDS,
            path="/",
            secure=secure,
            httponly=True,
            samesite="lax",
        )
    return response


def _plain(status, text):
    return _document(status, f"<h1>Sign in to Intendora</h1><p>{html.escape(text)}</p>")


def _form(txn_id, token, asker, note=None):
    name, host = asker
    said = f'<p class="note">{html.escape(note)}</p>' if note else ""
    return (
        "<h1>Sign in to Intendora</h1>"
        f"<p>{html.escape(name)} ({html.escape(host)}) asks to read and save your Intendora answers.</p>"
        f"{said}"
        '<form method="post" action="/consent">'
        f'<input type="hidden" name="txn_id" value="{html.escape(txn_id, quote=True)}">'
        f'<input type="hidden" name="csrf_token" value="{html.escape(token, quote=True)}">'
        '<label for="code">Type the code shown on your Intendora page or in the terminal where Intendora runs.</label>'
        '<input id="code" name="code" class="pit" type="text" autocomplete="one-time-code" autocapitalize="characters"'
        ' spellcheck="false" enterkeyhint="go" maxlength="12" autofocus>'
        '<div class="keys"><button class="go" type="submit" name="action" value="connect">Connect</button>'
        '<button class="low" type="submit" name="action" value="deny">Deny</button></div></form>'
        '<p class="small">The code works once, for 10 minutes.</p>'
    )


def _origin_of(base_url):
    parts = urlsplit(base_url)
    return f"{parts.scheme}://{parts.netloc}"


def came_from_elsewhere(request, base):
    """True when a POST did not come from this address: the `Origin` is another one, `Sec-Fetch-Site` is not `same-origin`, or the
    `Origin` is `null` without the browser's own `Sec-Fetch-Site: same-origin` (a top-level navigation from another site can arrive
    with `Origin: null`). Both sign-in pages call it, so the rule is written once."""
    origin = request.headers.get("origin")
    fetch_site = request.headers.get("sec-fetch-site")
    foreign = (fetch_site is not None and fetch_site != "same-origin") or (
        origin is not None and origin != "null" and origin != _origin_of(base)
    )
    if origin == "null" and fetch_site != "same-origin":
        foreign = True
    return foreign


def routes(provider):
    base = provider.settings.base_url.rstrip("/")
    secure = base.startswith("https://")
    cookie_name = COOKIE if secure else PLAIN_COOKIE

    async def show(request):
        txn_id = request.query_params.get("txn_id", "")
        asker = provider.asker(txn_id)
        if asker is None:
            return _plain(400, EXPIRED)
        status, seconds = provider.issue_code(txn_id)
        if status == "wait":
            return _plain(429, f"Too many sign-in attempts. Try again in {max(1, math.ceil(seconds / 60))} minutes.")
        if status == "unknown":
            return _plain(400, EXPIRED)
        token = provider.new_csrf(txn_id)
        return _document(200, _form(txn_id, token, asker), cookie=token, secure=secure)

    async def answer(request):
        form = await request.form()

        def field(name):
            value = form.get(name)
            return value if isinstance(value, str) else ""

        txn_id, token = field("txn_id"), field("csrf_token")
        asker = provider.asker(txn_id)
        if asker is None:
            return _plain(400, EXPIRED)
        sent = request.cookies.get(cookie_name, "")
        same = bool(token) and bool(sent) and hmac.compare_digest(token.encode(), sent.encode())
        foreign = came_from_elsewhere(request, base)
        if foreign or not same or not provider.csrf_ok(txn_id, token):
            return _plain(403, FORGED)
        if field("action") == "deny":
            back = provider.deny(txn_id)
            return RedirectResponse(back, status_code=302, headers=NO_STORE) if back else _plain(400, EXPIRED)
        result = provider.approve(txn_id, field("code"))
        if result.status == "ok":
            return RedirectResponse(result.redirect, status_code=302, headers=NO_STORE)
        if result.status == "unknown":
            return _plain(400, EXPIRED)
        if result.status in ("spent", "none"):
            return _plain(200, SPENT)
        note = f"That code is not right. {result.tries_left} tries left."
        return _document(200, _form(txn_id, token, asker, note), cookie=token, secure=secure)

    return [Route("/consent", show, methods=["GET"]), Route("/consent", answer, methods=["POST"])]
