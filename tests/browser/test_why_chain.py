"""Step 16a: from any square he follows the reasons up to his centre goal and its why (Story 11.1; EXPERIENCE.md `Why`: "The chain from a square up to the centre Goal, with each reason and
the centre Goal's why at the top"; view "Single square in full, with its Why chain" of views-2026-11-24/daily.html). BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/.
Marked `browser`, skipped unless INTENDORA_BROWSER=1. Run: INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_why_chain.py

Pins what a person sees at 390 and 1280 wide (backticked words are product copy, verbatim; the DOM hooks are derived, the story names the words and not the hooks):
  * the panel's `Why` row (already listed by the day's actions) opens the single square `[data-view="square"]` showing `section[data-why]` with the heading `Why`; it writes nothing;
  * one `[data-chain-path]` (an ordered list) per path from the square up to the centre Goal, the centre Goal FIRST ("at the top") and the chosen square last; each item is `[data-chain-node="<id>"]`
    holding its title; "every path from that node up to the centre Goal" means two parents give two paths;
  * the centre item says `Why, in my own words` and then the centre's purposes (the four `purpose_for_*` sentences); the person's own page is not filtered (the connector's privacy filter takes them
    out for an AI only, which is the server's half, pinned in the goal_chain tests);
  * every other item says `Why it supports <the title of the item above it>` and holds one `[data-reason]` with the link's reason and, when the reason is not the person's own, beside it
    `Suggested by Intendora` (setup's), `Suggested by <name>` (an agent's) or `Carried from <predecessor>`; a reason answered `Not yet known` reads `Not yet known`; the person's own carries no note;
  * tapping an item opens the grid at that node's position: the one visible view is the block that holds its cell on the main grid (`data-block`), as the single square's other links do;
  * no sideways scroll, and each item is a key at least 44 px tall on a phone.
Fixture: support_grid_pages's grid (g-pantry `suggested:system`, g-meals `suggested:agent:orchestrator`, g-health `not_yet_known`) and one more link, m-shop-list -> g-guests, so that a Milestone has two paths.
"""

import json

import pytest
import support_grid_pages
from support_grid_pages import (
    at_view,
    block_of,
    browser_only,
    choose,
    chromium,
    dialogs,
    get_day,
    open_page,
    open_panel,
    sel,
    serve,
    wait_until,
)

pytestmark = browser_only

TWO = "It also clears room for the guests' groceries."
WHY = "Why, in my own words"
PURPOSES = [
    "I eat better and spend less.",
    "The quiet of an evening spent cooking.",
    "Guests are fed well.",
    "A table people like to sit at.",
]
VIEWPORTS = ["phone", "desktop"]


@pytest.fixture(scope="module")
def base_url(tmp_path_factory):
    original = support_grid_pages.edit_grid

    def with_two_paths(data):
        data = original(data)
        data["links"].append(
            {"type": "SUPPORTS", "from": "m-shop-list", "to": "g-guests", "reason": TWO, "position": 1, "rank": 20}
        )
        return data

    support_grid_pages.edit_grid = with_two_paths
    try:
        with serve(tmp_path_factory.mktemp("s16a")) as url:
            yield url
    finally:
        support_grid_pages.edit_grid = original


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


CHAINS = """() => [...document.querySelectorAll('[data-view="square"] [data-why] [data-chain-path]')].map((path) =>
  [...path.querySelectorAll('[data-chain-node]')].map((li) => ({
    node: li.dataset.chainNode, text: li.innerText.replace(/\\s+/g, ' ').trim(),
    reason: (li.querySelector('[data-reason]') || {innerText: null}).innerText,
  })))"""


def is_a_met_note(url, body):
    """A `note_shown` whose `what` is `met`: the page recording that the person has met a kind of square."""
    try:
        return url.endswith("/note_shown") and json.loads(body).get("what") == "met"
    except ValueError:
        return False


def why(browser, base_url, node_id, viewport):
    """Open the panel of a square on the overview, choose `Why`, wait for the chain, return `(context, page, paths)`."""
    phone = viewport == "phone"
    context, page = open_page(browser, base_url, viewport)
    writes = []
    page.on("request", lambda r: writes.append((r.url, r.post_data or "")) if r.method != "GET" else None)
    cell = next(c["cell"] for c in get_day(base_url)["cells"] if c["node_id"] == node_id)
    open_panel(page, f'[data-view="overview"] [data-cell="{cell}"]', phone)
    choose(page, "Why", phone)
    at_view(page, "square")
    assert wait_until(lambda: page.locator('[data-view="square"] [data-why] [data-chain-node]').count() > 0), (
        "choosing Why shows no chain"
    )
    return context, page, page.evaluate(CHAINS), writes


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_why_on_a_step_shows_one_chain_from_the_centre_goal_down_to_the_square_with_each_reason(
    browser, base_url, viewport
):
    context, page, paths, writes = why(browser, base_url, "m-cook-three", viewport)
    try:
        assert len(paths) == 1, paths
        assert [n["node"] for n in paths[0]] == ["g-kitchen", "g-meals", "m-cook-three"]
        assert "A kitchen I cook in every day" in paths[0][0]["text"]
        assert "Cooking suppers" in paths[0][1]["text"] and "Three suppers cooked in a week" in paths[0][2]["text"]
        assert paths[0][0]["reason"] is None, "the centre has no reason, it has its why"
        assert "Why it supports Cooking suppers" in paths[0][2]["text"]
        assert "Why it supports A kitchen I cook in every day" in paths[0][1]["text"]
        assert "Three suppers a week is the first real sign." in paths[0][2]["reason"]
        assert "Supper is where most of a kitchen's use happens." in paths[0][1]["reason"]
        # the page may note that a kind of square was met (that is its own record, one per kind); any other write is a change
        others = [url for url, body in writes if "/api/ops/" in url and not is_a_met_note(url, body)]
        assert others == [], "choosing Why wrote something"
        assert (
            page.locator('[data-view="square"] [data-why] h3, [data-view="square"] [data-why] h2')
            .first.inner_text()
            .strip()
            == "Why"
        )
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_centre_goal_comes_first_with_its_purposes_in_the_persons_own_words(browser, base_url, viewport):
    context, page, paths, _ = why(browser, base_url, "g-pantry", viewport)
    try:
        top = paths[0][0]
        assert top["node"] == "g-kitchen" and WHY in top["text"], top
        missing = [p for p in PURPOSES if p not in top["text"]]
        assert not missing, f"the centre's why is cut short, missing {missing}: {top['text']}"
        assert all(WHY not in n["text"] for n in paths[0][1:]), "only the centre says `in my own words`"
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
@pytest.mark.parametrize(
    "node_id,hop,note",
    [
        ("g-pantry", "g-pantry", "Suggested by Intendora"),
        ("m-cook-three", "g-meals", "Suggested by your AI"),
    ],
)
def test_a_reason_that_is_not_the_persons_carries_who_it_is_from_beside_it(
    browser, base_url, viewport, node_id, hop, note
):
    context, page, paths, _ = why(browser, base_url, node_id, viewport)
    try:
        item = next(n for n in paths[0] if n["node"] == hop)
        assert note in item["text"], item
        own = next(n for n in paths[0] if n["node"] == node_id)
        assert "Suggested by" not in own["text"] or hop == node_id, (
            f"a note on a reason that is the person's own: {own}"
        )
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_persons_own_reason_carries_no_note_and_a_reason_not_yet_known_says_so(browser, base_url, viewport):
    context, page, paths, _ = why(browser, base_url, "m-cook-three", viewport)
    try:
        own = paths[0][2]
        assert "Suggested by" not in own["text"] and "Carried from" not in own["text"], own
        context.close()
        context, page, paths, _ = why(browser, base_url, "g-health", viewport)
        item = paths[0][1]
        assert item["node"] == "g-health" and item["reason"].strip() == "Not yet known", item
        assert "Suggested by" not in item["text"]
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_a_square_with_two_parents_shows_every_path_with_the_reason_on_each_link(browser, base_url, viewport):
    context, page, paths, _ = why(browser, base_url, "m-shop-list", viewport)
    try:
        ways = sorted([n["node"] for n in p] for p in paths)
        assert ways == sorted(
            [["g-kitchen", "g-guests", "m-shop-list"], ["g-kitchen", "g-meals", "m-cook-three", "m-shop-list"]]
        ), paths
        for p in paths:
            assert p[0]["node"] == "g-kitchen" and p[-1]["node"] == "m-shop-list"
        reasons = sorted(p[-1]["reason"].strip() for p in paths)
        assert reasons == sorted(["With no list, the week falls apart.", TWO]), reasons
    finally:
        context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_tapping_a_node_of_the_chain_opens_the_grid_at_its_position(browser, base_url, viewport):
    phone = viewport == "phone"
    day = get_day(base_url)
    cell_of = {c["node_id"]: c["cell"] for c in day["cells"] if c["node_id"]}
    for target in ("g-meals", "g-kitchen"):  # a related goal, then the centre
        context, page, paths, _ = why(browser, base_url, "m-cook-three", viewport)
        try:
            item = page.locator(f'[data-view="square"] [data-chain-node="{target}"]')
            assert item.count() == 1
            item.tap() if phone else item.click()
            at_view(page, "block", block_of(cell_of[target]))
        finally:
            context.close()


@pytest.mark.parametrize("viewport", VIEWPORTS)
def test_the_chain_adds_no_sideways_scroll_and_each_item_is_a_key_at_least_44_px_tall_on_a_phone(
    browser, base_url, viewport
):
    context, page, paths, _ = why(browser, base_url, "m-shop-list", viewport)
    try:
        over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert over <= 0, f"sideways scroll of {over}px"
        heights = page.eval_on_selector_all(
            '[data-view="square"] [data-chain-node]', "els => els.map(e => e.getBoundingClientRect().height)"
        )
        assert heights and (viewport != "phone" or min(heights) >= 44), heights
        assert dialogs(page) == 0, "the panel is still open over the chain"
        assert sel("square")
    finally:
        context.close()
