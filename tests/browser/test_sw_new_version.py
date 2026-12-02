"""A deploy reaches the page after the person's first normal reload, and never costs the person the offline view.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_sw_new_version.py

The fault (found in a rehearsal): after a new version is deployed, a normal reload kept showing the old page, because the old worker answers the page's
script and styles cache-first from its kept copy and the new worker only installs after that reload was served. Only a hard reload showed the new version.

The bound pinned here (decided by the lead): the person reloads ONCE. The page may show the old version for a moment, then reloads ITSELF exactly once when
the new worker takes over, and shows the new version within 10 s with nothing more for the person to do. Never a second self-reload (no loop), and never a
self-reload on the first install. Counted as main-frame navigations: the person's reload plus one self-reload = 2.

How a deploy is simulated: the real app and its real worker behind the front the offline tests use. `deploy()` makes the front answer `/sw.js` with the
real worker text carrying a different `VERSION` and the shell's script `/static/js/main.js` with the real script plus one line that stamps
`data-build="B"` on the page. Nothing in the repo is edited. Before the deploy the page carries no stamp.

A page "has settled" when its document has been alive for 1.5 s (`performance.now()`): a condition on the page, not a sleep, and a self-reload restarts it.

Tests:
  1. (must-refuse) after the deploy and the person's one reload, build B shows within 10 s with no further action, after exactly one self-reload.
  2. (must-refuse) no loop: once settled on B, the person's reload plus one self-reload are the only navigations, and the page stays put.
  3. (must-allow) first install: no self-reload (the page loaded once is still the only navigation after 1.5 s).
  4. (must-allow) after the deploy, the person's reload and the self-reload (if any) settling, the network cut: the kept grid still shows, read only.
  5. (must-allow) with no deploy, a reload re-downloads none of the shell's static files and does not reload itself.
  6. (must-refuse) after the deploy, the offline copy is build B, not a stale copy from the browser's HTTP cache.
"""

import json
import os
import re
import urllib.request

import pytest
from playwright.sync_api import Error as PlaywrightError
from test_offline_worker import BANNER, Front, service  # noqa: F401  (the same real app behind the same front)

pytestmark = [
    pytest.mark.browser,
    pytest.mark.skipif(
        os.environ.get("INTENDORA_BROWSER") != "1",
        reason="browser test: browser test machine only (INTENDORA_BROWSER=1)",
    ),
]

GRID = '[role="gridcell"][data-node]'
SCRIPT = "/static/js/main.js"
STAMP_B = 'document.documentElement.dataset.build = "B";\n'
STATIC_NAMES = "async () => (await caches.keys()).filter((n) => n.startsWith('intendora-static-'))"
CONTROLLED = "() => !!navigator.serviceWorker.controller"
# Condition waits that run inside the page (a promise is awaited by evaluate; wait_for_function would take a pending promise as true).
WAIT_KEPT = """async (ms) => {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const k = (await caches.keys()).find((n) => n.startsWith('intendora-static-'));
    if (k && (await (await caches.open(k)).keys()).length > 3) return true;
    await new Promise((r) => setTimeout(r, 50));
  }
  return false;
}"""
WAIT_NEW = """async ([old, ms]) => {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const k = (await caches.keys()).filter((n) => n.startsWith('intendora-static-'));
    if (k.length === 1 && !old.includes(k[0]) && (await (await caches.open(k[0])).keys()).length > 3) return true;
    await new Promise((r) => setTimeout(r, 50));
  }
  return false;
}"""
BUILD = "() => document.documentElement.dataset.build || null"


@pytest.fixture(scope="module")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def real(url, path):
    with urllib.request.urlopen(url + path, timeout=5) as r:
        return r.read().decode("utf-8"), r.headers.get("content-type", "")


def deploy(url, front):
    """Version B: a changed worker text (new VERSION) and a shell script that stamps the page. Served by the front, repo files untouched."""
    worker, _ = real(url, "/sw.js")
    assert re.search(r'const VERSION = "[^"]+";', worker), (
        "the worker no longer carries a VERSION constant: update this test"
    )
    new_worker = re.sub(r'const VERSION = "[^"]+";', 'const VERSION = "deploy-b";', worker, count=1)
    script, _ = real(url, SCRIPT)
    js = {"content-type": "text/javascript"}
    front.rules["/sw.js"] = (
        200,
        {**js, "cache-control": "no-cache", "service-worker-allowed": "/"},
        new_worker.encode(),
    )
    front.rules[SCRIPT] = (200, {**js, "cache-control": "no-cache"}, (script + "\n" + STAMP_B).encode())


def phone(browser, url):  # noqa: ARG001
    context = browser.new_context(
        viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True,
        service_workers="allow", timezone_id="Europe/Lisbon", locale="en-GB",
    )  # fmt: skip
    return context, context.new_page()


def seed(page, url):
    """Version A settled: the worker installed, controlling the page, its static copy and its read copy kept. Condition waits only."""
    page.goto(url + "/app", wait_until="load")
    page.wait_for_selector(GRID)
    page.evaluate("navigator.serviceWorker.ready.then(() => true)")
    page.reload(wait_until="load")
    page.wait_for_selector(GRID)
    page.wait_for_function(CONTROLLED, timeout=8000)
    assert page.evaluate(WAIT_KEPT, 8000), "the worker never kept its static files"
    assert page.evaluate(BUILD) is None, "build A already carries the build B stamp"


SETTLED = "() => performance.now() > 1500"
BUILD_IS_B = "() => document.documentElement.dataset.build === 'B'"


def watch(page):
    """The main-frame navigations from now on (the person's reload and any self-reload each add one)."""
    navs = []
    page.on("framenavigated", lambda f: navs.append(f.url) if f == page.main_frame else None)
    return navs


def settle(page):
    """Wait until the page's document has been alive 1.5 s (a self-reload restarts the wait), then until the new worker has replaced the old kept copy."""
    for _ in range(6):
        page.wait_for_function(SETTLED, timeout=10000)
        page.wait_for_selector(GRID)
        try:
            return page.evaluate(WAIT_NEW, [OLD[0], 10000])
        except PlaywrightError:
            continue  # the page reloaded itself while we asked: settle again
    return False


OLD = [[]]


def after_deploy(page, front, url):
    """Version A settled, then the deploy, then the person's ONE normal reload. Returns the navigations since."""
    seed(page, url)
    OLD[0] = page.evaluate(STATIC_NAMES)
    navs = watch(page)
    deploy(url, front)
    page.reload(wait_until="load")
    return navs


def test_after_a_deploy_one_reload_by_the_person_shows_the_new_version_after_one_self_reload(browser):
    with service() as (url, front):
        context, page = phone(browser, url)
        try:
            navs = after_deploy(page, front, url)
            try:
                page.wait_for_function(
                    BUILD_IS_B, timeout=10000
                )  # no action from the person; the wait survives the self-reload
            except PlaywrightError:
                pytest.fail(
                    "after a deploy and one normal reload, the new version (build B) never showed within 10 s: the page did not replace itself"
                )
            page.wait_for_function(SETTLED, timeout=10000)
            assert len(navs) == 2, (
                f"expected the person's reload plus exactly one self-reload, saw {len(navs)} navigations: {navs}"
            )
        finally:
            context.close()


def test_no_second_self_reload_after_a_deploy(browser):
    with service() as (url, front):
        context, page = phone(browser, url)
        try:
            navs = after_deploy(page, front, url)
            assert settle(page), "the new version's worker never replaced the old kept copy"
            page.wait_for_function(SETTLED, timeout=10000)
            assert len(navs) <= 2, f"the page reloaded itself more than once (a loop): {navs}"
        finally:
            context.close()


def test_the_first_install_does_not_reload_the_page(browser):
    with service() as (url, front):
        context, page = phone(browser, url)
        try:
            navs = watch(page)
            page.goto(url + "/app", wait_until="load")
            page.wait_for_selector(GRID)
            page.evaluate("navigator.serviceWorker.ready.then(() => true)")
            page.wait_for_function(SETTLED, timeout=10000)
            assert len(navs) == 1, f"the first install reloaded the page: {navs}"
        finally:
            context.close()


def test_after_a_deploy_the_offline_view_still_shows(browser):
    with service() as (url, front):
        context, page = phone(browser, url)
        try:
            after_deploy(page, front, url)
            assert settle(page), "the new version's worker never replaced the old kept copy"
            context.set_offline(True)
            page.reload(wait_until="load")
            page.wait_for_selector(GRID, timeout=5000)
            assert BANNER in page.evaluate("document.body.innerText"), (
                "offline after a deploy: the page did not say it is a view only"
            )
            squares = page.eval_on_selector_all(".board [data-node]", "els => els.length")
            assert squares > 0, "offline after a deploy: no grid shows"
        finally:
            context.close()


def test_without_a_deploy_a_reload_downloads_none_of_the_shells_static_files_again(browser):
    with service() as (url, front):
        context, page = phone(browser, url)
        try:
            seed(page, url)
            statics = lambda: [  # noqa: E731
                p
                for m, p in front.log
                if m == "GET" and (p.startswith("/static/") or p.startswith("/app-features")) and p != "/sw.js"
            ]  # noqa: E731
            before = len(statics())
            navs = watch(page)
            page.reload(wait_until="load")
            page.wait_for_selector(GRID)
            assert page.evaluate(CONTROLLED)
            page.wait_for_function(SETTLED, timeout=10000)
            again = statics()[before:]
            assert again == [], (
                f"a reload with no deploy fetched static files from the server again: {json.dumps(again)}"
            )
            assert len(navs) == 1, f"a reload with no deploy reloaded the page again: {navs}"
            assert (
                page.evaluate(BUILD) is None
            )  # still the page it was, so a check that refuses everything cannot pass here
        finally:
            context.close()


def test_after_a_deploy_what_the_worker_keeps_for_offline_is_the_new_version(browser):
    """The new worker's install must keep the files the server serves now, not copies the browser's own HTTP cache still holds from the old version
    (the app's static files carry no Cache-Control). After the person's reload and the self-reload, offline, build B shows."""
    with service() as (url, front):
        context, page = phone(browser, url)
        try:
            after_deploy(page, front, url)
            try:
                page.wait_for_function(BUILD_IS_B, timeout=10000)
            except PlaywrightError:
                pytest.fail("the new version never showed within 10 s of the person's reload")
            assert settle(page), "the new version's worker never replaced the old kept copy"
            context.set_offline(True)
            page.reload(wait_until="load")
            page.wait_for_selector(GRID, timeout=5000)
            assert page.evaluate(BUILD) == "B", (
                "offline after a deploy: the kept copy of the shell script is still the old version"
            )
        finally:
            context.close()
