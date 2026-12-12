"""A pillar is never called a goal in any text a person reads (the owner: "goal is the golden center square, pillars are good").

The eight squares around the centre are pillars; the one in the middle is the main goal; a goal inside a pillar is a goal. On the board, in a pillar's
3x3 and on a pillar's card, nothing a person can read (the words on the page, the names read out for each square, the keys' own labels) says "goal"
except "main goal" and "middle goal". Run on both demo grids. BROWSER TEST MACHINE ONLY.
"""

import json
import re
import urllib.request

import pytest
from support_card import serve_sheets, sheets_grid
from support_grid_pages import at_view, browser_only, chromium, demo_grid, dialogs, open_page, serve, tap, wait_until
from support_panel_and_notice_pages import settle

pytestmark = browser_only

ALLOWED = re.compile(r"\b(main|middle)\s+goals?\b", re.I)
GOAL = re.compile(r"\bgoals?\b", re.I)
READ = """() => {
  const out = [document.body.innerText];
  for (const e of document.querySelectorAll('[aria-label], [title]')) {
    const r = e.getBoundingClientRect();
    if (r.width && r.height) out.push(e.getAttribute('aria-label') || '', e.getAttribute('title') || '');
  }
  return out.join('\\n');
}"""


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


def grids(tmp_path):
    yield "the sheets grid", serve_sheets(tmp_path / "a")
    yield "the demo grid", serve(tmp_path / "b")


def pillars(url):
    nodes = json.load(urllib.request.urlopen(f"{url}/api/day"))["nodes"]
    out = [n["node_id"] for n in nodes if n.get("goal_kind") in ("lasting", "finishing")]
    assert out, "the grid has no pillar"
    return out


def own_words(url, pillar):
    """Every string the person's own grid holds (titles, reasons, tests of done): their words, not the page's."""
    found = set()

    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        elif isinstance(x, str) and len(x) > 8:
            found.add(x)

    walk(sheets_grid())
    walk(demo_grid())  # the links' reasons are in the grids' own files
    for path in ("/api/day", f"/api/node/{pillar}", f"/api/chain?node={pillar}"):
        walk(json.load(urllib.request.urlopen(url + path)))
    return sorted(found, key=len, reverse=True)


def said_goal(page, loose=(), own=()):
    """The lines that say goal; the person's own reasons (`Why it matters:`) are theirs and are not read; `loose` are the titles of goals the fixture leaves neither lasting nor finishing, which the page cannot know are pillars."""
    text = page.evaluate(READ)
    for words in own:
        text = text.replace(words, "")
    text = ALLOWED.sub("", text)
    return [
        line.strip()
        for line in text.splitlines()
        if GOAL.search(line)
        and not line.startswith("Why it matters:")
        and not any(line.startswith(f"{t}, Goal") for t in loose)
    ]


def loose_goals(url):
    nodes = json.load(urllib.request.urlopen(f"{url}/api/day"))["nodes"]
    return [n["title"] for n in nodes if n["type"] == "goal" and n.get("goal_kind") is None]


@pytest.mark.parametrize("which", [0, 1])
@pytest.mark.parametrize("viewport", ["phone", "desktop"])
def test_nothing_a_person_reads_calls_a_pillar_a_goal(browser, tmp_path, which, viewport):
    name, ctx_manager = list(grids(tmp_path))[which]
    phone = viewport == "phone"
    with ctx_manager as url:
        pillar = pillars(url)[0]
        loose = loose_goals(url)
        own = own_words(url, pillar)
        context, page = open_page(browser, url, viewport)
        try:
            page.wait_for_selector('[data-view="overview"] [data-node]')
            page.wait_for_timeout(800)
            assert said_goal(page, loose, own) == [], f"{name}, the board: {said_goal(page, loose, own)}"
            tile = page.locator(f'[data-view="overview"] [data-node="{pillar}"]').first
            assert tile.get_attribute("aria-label").split(",")[1].strip().startswith("Pillar"), tile.get_attribute(
                "aria-label"
            )
            tap(page, tile, phone)
            at_view(page, "block")
            page.wait_for_timeout(900)
            key = page.locator('[data-view="block"] [data-action="goal_panel"]:visible')
            assert (
                key.inner_text().strip() == "Pillar" and key.get_attribute("aria-label") == "Open this pillar's panel"
            )
            assert said_goal(page, loose, own) == [], f"{name}, a pillar's 3x3: {said_goal(page, loose, own)}"
            tap(page, key.first, phone)
            assert wait_until(lambda: dialogs(page) == 1)
            settle(page)
            page.wait_for_timeout(600)
            assert said_goal(page, loose, own) == [], f"{name}, a pillar's card: {said_goal(page, loose, own)}"
        finally:
            context.close()
