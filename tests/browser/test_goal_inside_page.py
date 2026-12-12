"""A Goal placed inside another Goal can be opened as its own 9x9 and filled by hand.
BROWSER TEST MACHINE ONLY. Written by the tester; the builder never edits tests/. Marked `browser`, skipped unless INTENDORA_BROWSER=1.

Run:  INTENDORA_BROWSER=1 uv run --group browser pytest -q tests/browser/test_goal_inside_page.py

The situation: `g-inside` (`Knife skills`) is a Goal placed at position 4 of the 3x3 of `g-meals` (`Cooking suppers`). On the main 9x9 it
has no 3x3 of its own (it is not the centre of any of the nine blocks there), and the server offers `Open this pillar's grid` only to a Goal that
already has a placed grandchild, so a person could not open it to put anything under it. The fixture is in `support_goal_inside.py`.
`g-meals` already has a grandchild in the demo grid, so its own `Open this pillar's grid` exists. Tests marked GUARD pass on today's main: they
pin what must stay true (and sit beside the tests that fail until the key exists, so a page that adds the key everywhere cannot pass).

DOM contract the builder implements:
  * The panel of a Goal that has no 3x3 on the grid shown (it is not the centre of any of the nine blocks there) and is not that grid's own
    centre carries one `button` with `data-action="open_goal_grid"` and the text `Open this pillar's grid`, unless the server already lists
    `open_goal_grid` for it (then there is exactly one such key, the server's).
  * Choosing it closes the panel and makes exactly one `GET /api/day?centre=g-inside`; the nested 9x9 shows
    `[role=grid][data-view="overview"][data-centre="g-inside"]` with `g-inside` at `5-5`, a visible `Back`, and the breadcrumb
    `Overview / Knife skills`.
  * In that grid the existing `Add here` works under `g-inside`: the write is `POST /api/ops/create_node?centre=g-inside` with
    `parent_id: "g-inside"`, and the new square appears in its 3x3 without a reload.
"""

import re

import pytest
from support_goal_inside import (
    INSIDE,
    INSIDE_TITLE,
    NEED_REASON,
    STILL_SUPPORTS,
    Sent,
    block5_cell,
    one_key,
    read_node,
    serve_inside,
    to_overview,
    travel_to_block,
    travel_to_block_at,
)
from support_grid_pages import (
    at_view,
    browser_only,
    chromium,
    dialogs,
    get_day,
    open_page,
    panel_buttons,
    sel,
    tap,
    wait_until,
)
from support_panel_and_notice_pages import keys, open_goal_panel, open_panel_of, press_key, server_actions

pytestmark = browser_only

BOTH = pytest.mark.parametrize("phone", [True, False], ids=["390x844", "1280x800"])
INSIDE_NODE = f'[data-view="block"] [data-node="{INSIDE}"]'
NESTED = f'[data-view="overview"][data-centre="{INSIDE}"]'


@pytest.fixture(scope="module")
def browser():
    with chromium() as b:
        yield b


@pytest.fixture(scope="module")
def plain_url(tmp_path_factory):
    """`g-inside` has no children (the server does not offer it `Open this pillar's grid`). Only tests that write nothing share it."""
    with serve_inside(tmp_path_factory.mktemp("gi-plain")) as url:
        yield url


@pytest.fixture(scope="module")
def grandchild_url(tmp_path_factory):
    """`g-inside` has a Milestone and, under it, a Step (the server itself offers it `Open this pillar's grid`). Read-only tests only."""
    with serve_inside(tmp_path_factory.mktemp("gi-gc"), grandchild=True) as url:
        yield url


def page_for(browser, url, phone):
    return open_page(browser, url, viewport="phone" if phone else "desktop")


def open_inside_panel(page, phone=True):
    """The panel of `g-inside`, opened by tapping it inside the 3x3 of `g-meals` (decision 0013: a goal with no 3x3 opens its panel on a press)."""
    travel_to_block(page, "g-meals", phone)
    return open_panel_of(page, INSIDE_NODE, phone)


def open_inside_grid(page, phone=True):
    """From the overview: `g-meals`'s 3x3, `g-inside`'s panel, `Open this pillar's grid`; wait for its nested 9x9."""
    open_inside_panel(page, phone)
    press_key(page, "open_goal_grid", phone)
    at_view(page, "overview")
    assert wait_until(lambda: page.locator(NESTED).count() == 1), "the nested 9x9 of g-inside did not open"


def create_form(page, cell, phone=True):
    """Tap the empty square at `cell` of the block shown, then `Add here`: the form is open."""
    open_panel_of(page, f'[data-view="block"] [data-cell="{cell}"]', phone)
    assert "Empty position" in page.locator('[role="dialog"]').inner_text()
    assert "Add here" in panel_buttons(page), panel_buttons(page)
    tap(page, dlg_key(page, "Add here"), phone)
    assert wait_until(lambda: title_field(page).count() == 1), "Add here did not open a form with a Title"


def dlg_key(page, name):
    from support_grid_pages import CARD_WORDS, reveal

    word = CARD_WORDS.get(name, name)
    key = page.locator('[role="dialog"] button').filter(has_text=re.compile(rf"^\s*{re.escape(word)}\s*$"))
    if key.count() == 1:
        reveal(page, key)  # a key behind `More` is reached through it
    return key


def pick_type(page, word, phone=True):
    d = page.locator('[role="dialog"]')
    for role in ("radio", "button"):
        found = d.get_by_role(role, name=word, exact=True)
        if found.count() == 1:
            tap(page, found, phone)
            return
    d.get_by_label(re.compile(r"^Type$")).select_option(label=word)


def title_field(page):
    return page.locator('[role="dialog"]').get_by_label(re.compile(r"^Title$"))


def reason_field(page, goal_title=INSIDE_TITLE):
    return page.locator('[role="dialog"]').get_by_label(re.compile(rf"^How does this help {re.escape(goal_title)}\?$"))


def actions_of_panel(page):
    return [a for a, _ in keys(page)]


# ======================================================================= 1. which panels offer the key


@BOTH
def test_no_other_panel_offers_open_goal_grid_the_centre_a_goal_with_its_3x3_and_a_step(browser, plain_url, phone):
    """GUARD: passes on main. Must-refuse beside the allow test below: a page that adds the key to every panel fails here.
    `g-pantry` is a Goal around the centre with no grandchild (its 3x3 is on the grid), `g-kitchen` the centre, `s-clean-out` a Step."""
    context, page = page_for(browser, plain_url, phone)
    try:
        for node_id in ("g-pantry", "g-kitchen", "s-clean-out"):
            to_overview(page, phone)
            if node_id == "s-clean-out":
                open_panel_of(page, f'[data-view="overview"] [data-node="{node_id}"]', phone)
            else:
                open_goal_panel(page, node_id, phone)
            assert one_key(page, "open_goal_grid") == 0, (node_id, keys(page))
            assert "Open this pillar's grid" not in panel_buttons(page), (node_id, panel_buttons(page))
    finally:
        context.close()


@BOTH
def test_a_goal_with_no_3x3_on_the_grid_shown_offers_open_goal_grid_once(browser, plain_url, phone):
    """The key `Open this pillar's grid` is missing on main (the server lists it only for a Goal with a grandchild, and `g-inside` has none)."""
    assert "open_goal_grid" not in server_actions(plain_url, INSIDE), "the fixture: the server does not offer it here"
    context, page = page_for(browser, plain_url, phone)
    try:
        open_inside_panel(page, phone)
        assert one_key(page, "open_goal_grid") == 1, keys(page)
        assert panel_buttons(page).count("Open this pillar's grid") == 1, panel_buttons(page)
    finally:
        context.close()


# ======================================================================= 2. the server already offers it: one key, not two


@BOTH
def test_when_the_server_lists_the_key_the_panel_has_exactly_one(browser, grandchild_url, phone):
    """GUARD: passes on main (the server's own key). Must-allow beside the refusals: the page adds none beside the server's."""
    assert "open_goal_grid" in server_actions(grandchild_url, INSIDE), (
        "the fixture: the server offers it with a grandchild"
    )
    context, page = page_for(browser, grandchild_url, phone)
    try:
        open_inside_panel(page, phone)
        assert one_key(page, "open_goal_grid") == 1, keys(page)
        assert panel_buttons(page).count("Open this pillar's grid") == 1, panel_buttons(page)
    finally:
        context.close()


# ======================================================================= 3. choosing it opens the nested 9x9


def test_choosing_it_reads_the_day_centred_on_the_goal_once_and_draws_its_9x9(browser, plain_url):
    context, page = page_for(browser, plain_url, True)
    try:
        open_inside_panel(page)
        sent = Sent(page)
        press_key(page, "open_goal_grid")
        at_view(page, "overview")
        assert wait_until(lambda: page.locator(NESTED).count() == 1), "the nested 9x9 did not open"
        assert wait_until(lambda: dialogs(page) == 0), "the panel stayed open"
        reads = sent.day_reads()
        assert len(reads) == 1 and f"centre={INSIDE}" in reads[0], reads
        want = {c["cell"]: c["node_id"] for c in get_day(plain_url, INSIDE)["cells"]}
        assert want["5-5"] == INSIDE
        got = page.eval_on_selector_all(
            f"{NESTED} [role=gridcell]", "els => els.map(e => [e.dataset.cell, e.dataset.node || null])"
        )
        assert len(got) == 81 and {c: n for c, n in got} == want
        back = page.get_by_role("button", name="Back")
        assert back.count() == 1 and back.is_visible()
        crumb = page.locator("[data-breadcrumb]:visible")
        assert crumb.count() == 1
        text = re.sub(r"\s+", " ", crumb.inner_text())
        assert re.search(r"Overview\s*/\s*Knife skills", text), text
        assert crumb.locator('[aria-current="page"]').inner_text().strip() == INSIDE_TITLE
    finally:
        context.close()


# ======================================================================= 4. filling it by hand


def test_add_here_in_the_nested_grid_makes_a_milestone_under_the_goal_with_the_typed_reason(browser, tmp_path):
    reason = "Dicing well is the first sign of the skill"
    with serve_inside(tmp_path) as url:
        context, page = page_for(browser, url, True)
        try:
            open_inside_grid(page)
            travel_to_block_at(page, "5-5", INSIDE)  # tapping the Goal at the centre of its own grid opens its 3x3
            cell = block5_cell(1)
            sent = Sent(page)
            page.evaluate("window.__stayed = true")  # a reload would lose it
            create_form(page, cell)
            pick_type(page, "Milestone")
            title_field(page).fill("Dice an onion")
            d = page.locator('[role="dialog"]')
            d.get_by_label(re.compile("test of done", re.I)).fill("An onion diced in under two minutes")
            d.get_by_label("Target date (YYYY-MM-DD)").fill("2027-02-01")
            assert reason_field(page).count() == 1, "the field is named `How does this help Knife skills?`"
            reason_field(page).fill(reason)
            assert not sent.writes(), "asking writes nothing"
            tap(page, dlg_key(page, "Add"))
            assert wait_until(lambda: len(sent.writes("create_node")) == 1), sent.writes()
            (write,) = sent.writes()
            assert "centre=g-inside" in write.url, write.url
            body = write.post_data_json
            assert body["parent_id"] == INSIDE and body["position"] == 1 and body["reason"] == reason, body
            assert body["type"] == "Milestone" and body["title"] == "Dice an onion", body
            cells = {c["cell"]: c["node_id"] for c in get_day(url, INSIDE)["cells"]}
            made = cells.get(cell)
            assert made, f"the server's day centred on g-inside has nothing at {cell}: {cells}"
            assert read_node(url, made)["node"]["title"] == "Dice an onion"
            assert wait_until(lambda: dialogs(page) == 0)
            square = page.locator(f'[data-view="block"] [data-cell="{cell}"]')
            assert wait_until(lambda: square.get_attribute("data-node") == made), "the square did not appear"
            assert "Dice an onion" in square.inner_text()
            assert page.evaluate("window.__stayed === true"), "the page was reloaded"
        finally:
            context.close()


def test_a_blank_reason_sends_nothing_and_the_typed_title_stays_until_one_is_given(browser, tmp_path):
    with serve_inside(tmp_path) as url:
        context, page = page_for(browser, url, True)
        try:
            open_inside_grid(page)
            travel_to_block_at(page, "5-5", INSIDE)
            cell = block5_cell(1)
            sent = Sent(page)
            create_form(page, cell)
            pick_type(page, "Step")
            title_field(page).fill("Sharpen the knives")
            reason_field(page).fill("   ")
            tap(page, dlg_key(page, "Add"))
            assert wait_until(lambda: NEED_REASON in page.locator('[role="dialog"]').inner_text()), page.locator(
                '[role="dialog"]'
            ).inner_text()
            page.wait_for_load_state(
                "networkidle"
            )  # the network falls quiet: a write sent by the tap would have gone by now
            assert not sent.writes(), [w.url for w in sent.writes()]
            assert dialogs(page) == 1 and title_field(page).input_value() == "Sharpen the knives"
            assert {c["cell"] for c in get_day(url, INSIDE)["cells"] if c["node_id"]} == {"5-5"}
            reason_field(page).fill("A sharp knife is a safe knife")  # must-allow: the same form with a reason
            tap(page, dlg_key(page, "Add"))
            assert wait_until(lambda: len(sent.writes("create_node")) == 1), "the form with a reason sent nothing"
        finally:
            context.close()


# ======================================================================= 5. a Step added there is its child
# (a Habit cannot be added by `Add here` anywhere today: the form has no field for its minimum and the server answers
#  `a habit needs a minimum`; that is outside this slice)


def test_a_step_added_in_the_nested_grid_is_listed_as_a_child_with_the_persons_reason(browser, tmp_path):
    reason = "Daily practice is how the cuts get fast"
    with serve_inside(tmp_path) as url:
        context, page = page_for(browser, url, True)
        try:
            open_inside_grid(page)
            travel_to_block_at(page, "5-5", INSIDE)
            sent = Sent(page)
            create_form(page, block5_cell(2))
            pick_type(page, "Step")
            title_field(page).fill("Practise one cut")
            reason_field(page).fill(reason)
            tap(page, dlg_key(page, "Add"))
            assert wait_until(lambda: len(sent.writes("create_node")) == 1), sent.writes()
            assert wait_until(lambda: dialogs(page) == 0), page.locator('[role="dialog"]').inner_text()
            got = read_node(url, INSIDE)
            titles = got["titles"]
            kids = [
                link for link in got["links"]
                if link["type"] == "SUPPORTS" and link["to"] == INSIDE and titles.get(link["from"]) == "Practise one cut"
            ]  # fmt: skip
            assert len(kids) == 1, (got["links"], titles)
            assert kids[0]["reason"] == reason and kids[0]["reason_source"] == "person", kids[0]
        finally:
            context.close()


# ======================================================================= 6. Back, and the key stays on the main grid


def test_back_returns_to_the_overview_and_the_goal_still_offers_one_key_there(browser, plain_url):
    context, page = page_for(browser, plain_url, True)
    try:
        open_inside_grid(page)
        tap(page, page.get_by_role("button", name="Back"))
        at_view(page, "overview")
        assert page.locator(f"{sel('overview')}[data-centre]").count() == 0
        assert page.locator(f'{sel("overview")} [data-cell="5-5"]').get_attribute("data-node") == "g-kitchen"
        open_inside_panel(page)  # it still has no 3x3 on the main grid
        assert one_key(page, "open_goal_grid") == 1, keys(page)
        assert panel_buttons(page).count("Open this pillar's grid") == 1, panel_buttons(page)
    finally:
        context.close()


# ======================================================================= 7. what the panel still offers


@pytest.mark.parametrize("grandchild", [False, True], ids=["no-children", "with-grandchild"])
def test_its_panel_in_the_3x3_keeps_move_retire_and_archive_and_archive_is_refused_when_something_supports_it(
    browser, tmp_path, grandchild
):
    """GUARD: passes on main. Without a child, `Move`, `Retire` and `Archive` are offered; with a Milestone under it, `Archive` is
    refused in the panel with the server's sentence and nothing is archived."""
    with serve_inside(tmp_path, grandchild=grandchild) as url:
        context, page = page_for(browser, url, True)
        try:
            open_inside_panel(page)
            names = set(panel_buttons(page))
            assert {"Move to another place", "Take it out of its place", "Put it away"} <= names, panel_buttons(
                page
            )  # the card's words for Move, Retire and Archive
            if grandchild:
                tap(page, dlg_key(page, "Archive"))
                assert wait_until(lambda: STILL_SUPPORTS in page.locator('[role="dialog"]').inner_text()), page.locator(
                    '[role="dialog"]'
                ).inner_text()
                assert not read_node(url, INSIDE)["node"].get("archived_at")
                assert get_day(url)["cells"] and any(c["node_id"] == INSIDE for c in get_day(url)["cells"])
        finally:
            context.close()


# ======================================================================= 8. in g-meals's own 9x9 it has a 3x3, so no key is added


@pytest.mark.parametrize("grandchild", [False, True], ids=["no-children", "with-grandchild"])
def test_in_the_9x9_of_the_parent_goal_the_goal_is_a_block_centre_and_the_page_adds_no_key(
    browser, plain_url, grandchild_url, grandchild
):
    """GUARD: passes on main. On `g-meals`'s own 9x9 `g-inside` is the centre of a block (its 3x3 is on that grid), so the page adds nothing:
    the panel has the server's key when the server lists it for that grid, and no key when it does not."""
    url = grandchild_url if grandchild else plain_url
    centre_cells = [
        c["cell"]
        for c in get_day(url, "g-meals")["cells"]
        if c["node_id"] == INSIDE and c["cell"] in {"5-8", "2-5", "5-2", "8-5"}
    ]
    assert centre_cells == ["5-8"], centre_cells  # the fixture: its block centre on that grid
    listed = "open_goal_grid" in server_actions(url, INSIDE, "g-meals")
    assert listed is grandchild, "the fixture: the server lists it for g-meals's grid only with a grandchild"
    context, page = page_for(browser, url, True)
    try:
        open_goal_panel(page, "g-meals")
        press_key(page, "open_goal_grid")
        at_view(page, "overview")
        assert wait_until(lambda: page.locator('[data-view="overview"][data-centre="g-meals"]').count() == 1)
        travel_to_block_at(page, "5-8", "g-meals")  # tapping a block centre travels to its 3x3
        open_panel_of(page, f'[data-view="block"] [data-node="{INSIDE}"]')
        assert one_key(page, "open_goal_grid") == (1 if grandchild else 0), keys(page)
        assert actions_of_panel(page).count("open_goal_grid") == (1 if grandchild else 0)
    finally:
        context.close()


# ======================================================================= 9. a Habit can be made by hand, here and in a plain 3x3
# The server refuses a Habit with no minimum (`A habit needs a minimum.`), so the form for a Habit must ask for it. The words are the
# setup's question 6.3, `What is the smallest version that still counts on a bad day?`, and EXPERIENCE's name for it, a Habit's
# minimum, its smallest version (derived: the field's label holds `smallest version`, case aside, and only the Habit form has it).
# A blank minimum is said in the form's alert line (`[role=alert]`) with the word `minimum` or `smallest version`, and nothing is sent.

MINIMUM = re.compile(r"smallest version", re.I)
WHERE = pytest.mark.parametrize("where", ["plain-3x3", "nested-grid"])


def open_form_in(page, where):
    """The `Add here` form at an empty position: in `g-meals`'s own 3x3, or in the 3x3 of the nested grid of `g-inside`.
    Returns the title of the goal it serves."""
    if where == "plain-3x3":
        travel_to_block(page, "g-meals")
        create_form(page, "3-3")  # position 5 of the first block is free in the demo grid
        return "Cooking suppers"
    open_inside_grid(page)
    travel_to_block_at(page, "5-5", INSIDE)
    create_form(page, block5_cell(5))
    return INSIDE_TITLE


def minimum_fields(page):
    return page.locator('[role="dialog"]').get_by_label(MINIMUM)


def dialog_text(page):
    return page.locator('[role="dialog"]').inner_text()


@WHERE
def test_the_form_asks_for_the_minimum_of_a_habit_and_of_no_other_type(browser, tmp_path, where):
    with serve_inside(tmp_path) as url:
        context, page = page_for(browser, url, True)
        try:
            open_form_in(page, where)
            for other in ("Step", "Quest", "Milestone", "Goal"):  # must-refuse: only a Habit asks for a minimum
                pick_type(page, other)
                assert minimum_fields(page).count() == 0, other
            pick_type(page, "Habit")  # must-allow beside them
            assert wait_until(lambda: minimum_fields(page).count() == 1), dialog_text(page)
            assert minimum_fields(page).first.bounding_box()["height"] >= 40
        finally:
            context.close()


@WHERE
def test_a_habit_made_by_hand_is_saved_with_the_typed_minimum_and_shows_as_a_habit(browser, tmp_path, where):
    minimum = "Put the pan on the stove"
    with serve_inside(tmp_path) as url:
        context, page = page_for(browser, url, True)
        try:
            goal = open_form_in(page, where)
            sent = Sent(page)
            pick_type(page, "Habit")
            title_field(page).fill("Cook a simple supper")
            assert wait_until(lambda: minimum_fields(page).count() == 1), dialog_text(page)
            minimum_fields(page).first.fill(minimum)
            reason_field(page, goal).fill("A routine is how a skill sticks")
            tap(page, dlg_key(page, "Add"))
            assert wait_until(lambda: len(sent.writes("create_node")) == 1), dialog_text(page)
            (write,) = sent.writes()
            body = write.post_data_json
            assert body["type"] == "Habit" and (body.get("fields") or body).get("minimum") == minimum, body
            assert wait_until(lambda: dialogs(page) == 0), dialog_text(page)
            day = get_day(url, INSIDE if where == "nested-grid" else None)
            made = [n["node_id"] for n in day["nodes"] if n.get("title") == "Cook a simple supper"]
            assert len(made) == 1, made
            node = read_node(url, made[0])["node"]
            assert node["type"] == "Habit" and node["minimum"] == minimum, node
            square = page.locator(f'[data-view="block"] [data-node="{made[0]}"]')
            assert wait_until(lambda: square.count() == 1), "the Habit did not appear in the 3x3"
            assert square.get_attribute("data-type") == "habit", square.get_attribute("data-type")
        finally:
            context.close()


@WHERE
def test_a_habit_with_no_minimum_sends_nothing_and_the_form_says_what_is_missing(browser, tmp_path, where):
    with serve_inside(tmp_path) as url:
        context, page = page_for(browser, url, True)
        try:
            goal = open_form_in(page, where)
            sent = Sent(page)
            pick_type(page, "Habit")
            title_field(page).fill("Cook a simple supper")
            reason_field(page, goal).fill("A routine is how a skill sticks")
            assert wait_until(lambda: minimum_fields(page).count() == 1), dialog_text(page)
            minimum_fields(page).first.fill("   ")
            tap(page, dlg_key(page, "Add"))
            alert = page.locator('[role="dialog"] [role="alert"]')

            def said():
                return re.search("minimum|smallest version", " ".join(alert.all_inner_texts()), re.I) is not None

            assert wait_until(said), dialog_text(page)
            page.wait_for_load_state(
                "networkidle"
            )  # the network falls quiet: a write sent by the tap would have gone by now
            assert not sent.writes(), [w.url for w in sent.writes()]
            assert dialogs(page) == 1 and title_field(page).input_value() == "Cook a simple supper"
            minimum_fields(page).first.fill("Put the pan on the stove")  # must-allow: the same form with a minimum
            tap(page, dlg_key(page, "Add"))
            assert wait_until(lambda: len(sent.writes("create_node")) == 1), "the form with a minimum sent nothing"
        finally:
            context.close()
