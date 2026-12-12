"""Gap of the shell swap: every same-origin request of the shell carries `ngrok-skip-browser-warning: 1`.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless
INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_ngrok_header_gap.py

The old plain page loaded a phone-door module that wrapped `window.fetch` once: every same-origin request carried
`ngrok-skip-browser-warning: 1`, every same-origin write carried `Intendora-CSRF` when the page held the meta, and nothing
cross-origin was touched (decision: the default tunnel is a free ngrok address that answers a browser with a warning page unless
the request says it has seen it). The shell has the CSRF half in `js/api.js` but not the ngrok half, and some of its reads
(`/api/day?centre=`, `/api/node/...`) are raw `fetch` calls that never pass through `api.js`.

These tests open `/app`, so they hold before and after the shell takes `/`. The fetch and XHR requests of the page are recorded from
before the first load: a request that left before the header was in place is a failure too.
"""

import re
from urllib.parse import urlsplit

import pytest
from support_grid_pages import at_view, browser_only, chromium, dialogs, open_panel, sel, serve, wait_until
from support_panel_and_notice_pages import open_goal_panel, press_key

pytestmark = browser_only

NGROK = "ngrok-skip-browser-warning"
CSRF_VALUE = "csrf-value-of-this-phone"
STEP = '[data-node="s-clean-out"]'
OTHER = "http://other-origin.example.test:9"


@pytest.fixture
def base_url(tmp_path):  # one service per test: each test records a Done on the same Step
    with serve(tmp_path) as url:
        yield url


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def new_page(browser, url, csrf=None):
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.set_default_timeout(10000)
    page = context.new_page()
    seen = []
    page.on(
        "request",
        lambda r: (
            seen.append((r.method, r.url, r.resource_type, dict(r.headers)))
            if r.resource_type in ("fetch", "xhr")
            else None
        ),
    )
    if csrf is not None:

        def inject(route):
            resp = route.fetch()
            body = resp.text().replace(
                '<meta name="color-scheme"',
                f'<meta name="intendora-csrf" content="{csrf}"><meta name="color-scheme"',
                1,
            )
            headers = {k: v for k, v in resp.headers.items() if k.lower() != "content-length"}
            route.fulfill(status=resp.status, headers=headers, body=body)

        page.route(re.compile(r".*/app(\?.*)?$"), inject)
    page.goto(url + "/app", wait_until="load", timeout=15000)
    page.wait_for_selector('[role="gridcell"][data-node]', timeout=15000)
    return context, page, seen


def go_back(page):
    page.get_by_role("button", name="Back").first.click()


def use_the_page(page):
    """Read a nested grid, read a node's details, write a Done: the three kinds of request the brief names."""
    open_goal_panel(page, "g-meals")
    press_key(page, "open_goal_grid")
    at_view(page, "overview")
    assert wait_until(lambda: page.locator(f"{sel('overview')}[data-centre]").count() == 1), (
        "the nested grid did not open"
    )
    go_back(page)
    at_view(page, "overview")
    open_panel(page, STEP)
    press_key(page, "details")
    at_view(page, "square")
    go_back(page)
    open_panel(page, STEP)
    press_key(page, "done")
    assert wait_until(lambda: "Recorded" in page.locator("#notice").inner_text(), 6.0), "the Done did not go through"
    assert dialogs(page) == 1, "the card stays open after a Done"
    page.keyboard.press("Escape")
    assert wait_until(lambda: dialogs(page) == 0)


def same_origin(seen, url):
    base = urlsplit(url)
    return [s for s in seen if urlsplit(s[1]).netloc == base.netloc]


def path_of(entry):
    return urlsplit(entry[1]).path


def test_every_same_origin_request_after_load_carries_the_ngrok_header_and_a_write_keeps_its_csrf_value(
    browser, base_url
):
    context, page, seen = new_page(browser, base_url, csrf=CSRF_VALUE)
    try:
        use_the_page(page)
        mine = same_origin(seen, base_url)
        kinds = {
            "a nested grid read": [s for s in mine if path_of(s) == "/api/day" and "centre=g-meals" in s[1]],
            "a node read": [s for s in mine if path_of(s).startswith("/api/node/")],
            "a Done": [s for s in mine if s[0] == "POST" and path_of(s) == "/api/ops/record_event"],
        }
        for what, found in kinds.items():
            assert found, f"the page made no {what}: {[(s[0], path_of(s)) for s in mine]}"
        missing = [(s[0], s[1]) for s in mine if s[3].get(NGROK) != "1"]
        assert missing == [], f"same-origin requests without {NGROK}: 1: {missing}"
        done = kinds["a Done"][0]
        assert done[3].get("intendora-csrf") == CSRF_VALUE, "the write lost the Intendora-CSRF header"
        assert done[3].get("content-type", "").startswith("application/json"), (
            "the caller's own headers did not survive"
        )
        for what in ("a nested grid read", "a node read"):
            assert "intendora-csrf" not in kinds[what][0][3], f"{what} carried the CSRF value (it is for writes only)"
    finally:
        context.close()


def test_without_the_csrf_meta_a_write_carries_the_ngrok_header_and_no_csrf_header(browser, base_url):
    context, page, seen = new_page(browser, base_url)
    try:
        open_panel(page, STEP)
        press_key(page, "done")
        assert wait_until(lambda: "Recorded" in page.locator("#notice").inner_text(), 6.0)
        writes = [s for s in same_origin(seen, base_url) if s[0] == "POST" and path_of(s) == "/api/ops/record_event"]
        assert len(writes) == 1, writes
        assert writes[0][3].get(NGROK) == "1", f"the write carried no {NGROK}: {writes[0][3]}"
        assert "intendora-csrf" not in writes[0][3], "a CSRF header was invented when the page holds no meta"
    finally:
        context.close()


RECORDER = """
(() => {
  const real = window.fetch.bind(window);
  window.__seen = [];
  window.fetch = (input, init) => {
    const url = new URL(input instanceof Request ? input.url : String(input), location.href);
    const headers = new Headers(input instanceof Request ? input.headers : undefined);
    if (init && init.headers) for (const [k, v] of new Headers(init.headers)) headers.set(k, v);
    window.__seen.push({ url: url.href, headers: Object.fromEntries(headers) });
    if (url.origin !== location.origin) return Promise.resolve(new Response("{}", { status: 200 }));
    return real(input, init);
  };
})();
"""


def test_a_request_to_another_origin_is_left_alone_and_one_to_the_same_origin_is_not(browser, base_url):
    """The page's CSP keeps a real cross-origin fetch from leaving, so a recorder stands under the page's own fetch (the wrapper, when it
    exists, wraps the recorder): what reaches the recorder is what the wrapper sent on."""
    context = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True)
    context.add_init_script(RECORDER)
    page = context.new_page()
    try:
        page.goto(base_url + "/app", wait_until="load", timeout=15000)
        page.wait_for_selector('[role="gridcell"][data-node]', timeout=15000)
        page.evaluate("window.__seen = []")  # only what this test sends from here
        page.evaluate(
            """async (origin) => {
              await fetch(origin + "/read");
              await fetch(origin + "/write", {method: "POST", headers: {"X-Own": "kept"}, body: "{}"});
              await fetch("/api/day");
            }""",
            OTHER,
        )
        seen = page.evaluate("window.__seen")
        assert [s["url"] for s in seen] == [f"{OTHER}/read", f"{OTHER}/write", f"{base_url}/api/day"], seen
        read, write, same = seen
        for other in (read, write):
            assert NGROK not in other["headers"], f"another origin was sent {NGROK}: {other}"
            assert "intendora-csrf" not in other["headers"], f"another origin was sent the CSRF value: {other}"
        assert write["headers"].get("x-own") == "kept", "the caller's own header did not survive"
        assert same["headers"].get(NGROK) == "1", (
            f"the same-origin request was not marked: {same}"
        )  # must-allow beside the refusals
    finally:
        context.close()
