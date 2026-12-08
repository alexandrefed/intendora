"""The page where a phone signs in and out: `/signin` and `/signout` (plan 2.1 to 2.4, 3).

The rule: a GET never prints a code and never changes anything; a POST is trusted only when the double-submit token matches the pair
cookie (the same forgery rule as `/consent`, `page.came_from_elsewhere`) and, for `/signout`, the CSRF value of the phone's own session.
A refused request changes nothing and spends nothing. The label of the phone, its address and the user agent are never put in the page,
and no code, token or CSRF value is logged: this module does not log.
"""

import hmac
import html
import math
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path

from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.routing import Route

from intendora.ops import Invalid, NotFound
from intendora.ops.result import HTTP_STATUS, error_body
from intendora.signin import OwnSignin, page
from intendora.signin.phone import COOKIE, PAIR_COOKIE, PLAIN_COOKIE, PLAIN_PAIR_COOKIE, SESSION_PREFIX, PhoneSessions

NINETY_DAYS = 90 * 24 * 3600
HEADING = "Sign in to Intendora on this phone"
SENTENCE = "Intendora runs on your computer. To open it here, ask it for a one-time code; the code shows on your Intendora page on that computer, or in its terminal."
SMALL = "The code works once, for 10 minutes. You sign in once on this phone."
CAP = "Ten phones are signed in already. On your computer, run `intendora phones` to sign one out."
NO_LONGER = "That code no longer works. Ask for a new one."
CLEAR_SITE_DATA = '"cache", "storage"'
LOCAL = ("127.0.0.1", "::1")


def _headers():
    return {
        "Content-Security-Policy": page.CSP,
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "same-origin",
        **page.NO_STORE,
    }


def _html(status, body):
    document = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>Sign in to Intendora</title><style>{page.STYLE}</style></head>"
        '<body><main><div class="brand"><span class="mark" aria-hidden="true"></span>Intendora</div>'
        f"{body}</main></body></html>"
    )
    return HTMLResponse(document, status_code=status, headers=_headers())


def _start_form(token, note=None):
    said = f'<p class="note">{html.escape(note)}</p>' if note else ""
    return (
        f"<h1>{html.escape(HEADING)}</h1>{said}<p>{html.escape(SENTENCE)}</p>"
        '<form method="post" action="/signin">'
        f'<input type="hidden" name="csrf_token" value="{html.escape(token, quote=True)}">'
        '<input type="hidden" name="action" value="start">'
        '<div class="keys"><button class="go" type="submit">Show a code on my computer</button></div></form>'
    )


def _code_form(token, note=None):
    said = f'<p class="note">{html.escape(note)}</p>' if note else ""
    return (
        f"<h1>{html.escape(HEADING)}</h1>{said}"
        '<form method="post" action="/signin">'
        f'<input type="hidden" name="csrf_token" value="{html.escape(token, quote=True)}">'
        '<input type="hidden" name="action" value="code">'
        '<label for="code">One-time code</label>'
        '<input id="code" name="code" class="pit" type="text" autocomplete="one-time-code" autocapitalize="characters"'
        ' spellcheck="false" enterkeyhint="go" maxlength="12" autofocus>'
        '<div class="keys"><button class="go" type="submit">Sign in</button></div></form>'
        f'<p class="small">{html.escape(SMALL)}</p>'
    )


def _plain(status, text):
    return _html(status, f"<h1>{html.escape(HEADING)}</h1><p>{html.escape(text)}</p>")


def iso(seconds):
    """An epoch time as ISO text (UTC)."""
    return datetime.fromtimestamp(float(seconds), UTC).isoformat()


class FolderPhones(PhoneSessions):
    """The phones of a sign-in folder read as they are, for the command line: it does not know the public address, so it never
    sweeps a record of another address or an idle one away, and it lists and signs out whatever the folder holds."""

    def _alive(self, _record, now):
        del now  # unused: the signature is fixed by its callers
        return True


def folder_phones(state_dir):
    """A `FolderPhones` over `state_dir`, or None when the folder does not exist (nothing is created)."""
    folder = Path(state_dir)
    if not folder.is_dir():
        return None
    return FolderPhones(OwnSignin(base_url="https://folder.invalid", state_dir=folder))


def listing_rows(rows):
    """The list of `GET /api/phones` for the keeper's listing."""
    return [
        {
            "id": r["id"],
            "label": r["label"],
            "signed_in_at": iso(r["created_at"]),
            "last_used_at": iso(r["last_seen_at"]),
        }
        for r in rows
    ]


class _PhonePages:
    """The handlers of the phone sign-in page and the keeper's phone routes, over one `PhoneSessions`."""

    def __init__(self, phones):
        self.phones = phones
        self.base = phones.settings.base_url.rstrip("/")
        self.secure = self.base.startswith("https://")
        self.pair_name = PAIR_COOKIE if self.secure else PLAIN_PAIR_COOKIE
        self.phone_name = COOKIE if self.secure else PLAIN_COOKIE

    def with_pair(self, response, token):
        response.set_cookie(
            self.pair_name, token, max_age=page.COOKIE_SECONDS, path="/", secure=self.secure, httponly=True,
            samesite="strict",
        )  # fmt: skip
        return response

    async def session_of(self, request):
        token = request.cookies.get(self.phone_name, "")
        if token.startswith(SESSION_PREFIX) and await self.phones.verify(token) is not None:
            return token
        return None

    async def show(self, request):
        if await self.session_of(request) is not None:
            return RedirectResponse("/", status_code=303, headers=_headers())
        token = secrets.token_urlsafe(32)
        return self.with_pair(_html(200, _start_form(token)), token)

    async def answer(self, request):
        form = await request.form()

        def field(name):
            value = form.get(name)
            return value if isinstance(value, str) else ""

        token, sent = field("csrf_token"), request.cookies.get(self.pair_name, "")
        same = bool(token) and bool(sent) and hmac.compare_digest(token.encode(), sent.encode())
        if page.came_from_elsewhere(request, self.base) or not same:
            return _plain(403, page.FORGED)
        if field("action") == "code":
            return await self.take_code(token, field("code"))
        return self.start(request, token)

    async def take_code(self, token, code):
        """The code the person typed on the phone: sign it in, or say why not."""
        status, left, minted = await self.phones.check(token, code)
        if status == "ok":
            return await self.signed_in(minted)
        if status == "wrong":
            return self.with_pair(_html(200, _code_form(token, f"That code is not right. {left} tries left.")), token)
        if status == "full":
            return self.with_pair(_html(409, _start_form(token, CAP)), token)
        return self.with_pair(_html(200, _start_form(token, NO_LONGER)), token)

    async def signed_in(self, minted):
        phone = await self.phones.verify(minted)
        done = RedirectResponse("/", status_code=303, headers=_headers())
        done.set_cookie(
            self.phone_name, minted, max_age=NINETY_DAYS, path="/", secure=self.secure, httponly=True, samesite="lax"
        )
        done.delete_cookie(self.pair_name, path="/", secure=self.secure, httponly=True, samesite="strict")
        if phone is not None:
            where = re.sub(r", from [^)]*", "", phone.label)
            self.phones.settings.show(f"Signed in: {where}. Sign it out any time with: intendora phones")
        return done

    def start(self, request, token):
        """A phone asks to sign in: show the code form, or refuse when it must wait or the keeper's list is full."""
        status, seconds = self.phones.start(token, _device_of(request), request.headers.get("user-agent", ""))
        if status in ("wait", "busy"):
            minutes = max(1, math.ceil(seconds / 60))
            refused = _plain(429, f"Too many sign-in attempts. Try again in {minutes} minutes.")
            refused.headers["Retry-After"] = str(
                max(1, math.ceil(seconds))
            )  # the standard header, in seconds, beside the words
            return refused
        if status == "full":
            return _plain(409, CAP)
        return self.with_pair(_html(200, _code_form(token)), token)

    async def signout(self, request):
        form = await request.form()
        if page.came_from_elsewhere(request, self.base):
            return _plain(403, page.FORGED)
        token = await self.session_of(request)
        done = RedirectResponse("/signin", status_code=303, headers=_headers())
        if token is None:
            return done
        value = form.get("csrf_token")
        value = value if isinstance(value, str) and value else request.headers.get("intendora-csrf", "")
        if not self.phones.csrf_ok(token, value):
            return _plain(403, page.FORGED)
        phone = await self.phones.verify(token)
        await self.phones.revoke(phone.id)
        done.delete_cookie(self.phone_name, path="/", secure=self.secure, httponly=True, samesite="lax")
        done.headers["Clear-Site-Data"] = CLEAR_SITE_DATA
        return done

    async def list_phones(self, _request):
        return JSONResponse({"ok": True, "phones": listing_rows(await self.phones.listing())})

    async def sign_out_phones(self, request):
        try:
            return await self.sign_out_asked(request)
        except (Invalid, NotFound) as exc:
            body = error_body(exc)
            return JSONResponse(body, status_code=HTTP_STATUS[body["error"]["code"]])

    async def sign_out_asked(self, request):
        try:
            body = await request.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise Invalid("a_body_is_a_json_object", "The body must be a JSON object.")
        phone_id = body.get("id")
        if body.get("all") is True:
            return JSONResponse({"ok": True, "signed_out": await self.phones.revoke_all()})
        if not isinstance(phone_id, str) or not phone_id:
            raise Invalid("name_a_phone_or_all", "Name a phone with 'id', or sign every phone out with 'all'.", "id")
        if not await self.phones.revoke(phone_id):
            raise NotFound("no_such_phone", f"No phone '{phone_id}' is signed in.", "id")
        return JSONResponse({"ok": True, "signed_out": 1})


def _device_of(request):
    """The phone's own address: the peer, or, when the peer is this machine, the last address it forwarded."""
    client = request.scope.get("client")
    peer = client[0] if client else ""
    if peer in LOCAL:
        forwarded = request.headers.get("x-forwarded-for", "")
        return forwarded.split(",")[-1].strip() if forwarded else ""
    return peer


def routes(phones):
    pages = _PhonePages(phones)
    return [
        Route("/api/phones", pages.list_phones, methods=["GET"]),
        Route("/api/phones/sign-out", pages.sign_out_phones, methods=["POST"]),
        Route("/signin", pages.show, methods=["GET"]),
        Route("/signin", pages.answer, methods=["POST"]),
        Route("/signout", pages.signout, methods=["POST"]),
    ]
