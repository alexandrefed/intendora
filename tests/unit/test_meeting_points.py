"""The meeting points: which page view is due to be linked next, from the graph and what is already shown. Pure, no store."""

import re

from conftest import mod

LOCAL = "http://127.0.0.1:8771"
PUBLIC = "https://quiet-otter-17.ngrok-free.dev"
HERE = {"app": None, "here": LOCAL}


def meeting():
    return mod("ops.meeting_points")


def graph(*, pillars=(), children=(), centre=True, habits=(), settings=None):
    """A `_Graph` from plain dicts: a centre goal, pillars linked to it, children linked to a pillar, habits."""
    nodes, links = [], []
    if centre:
        nodes.append({"id": "g-centre", "type": "Goal", "title": "Open a pastry shop", "role": "centre"})
    for pid, title in pillars:
        nodes.append({"id": pid, "type": "Goal", "title": title, "role": "pillar"})
        links.append({"type": "SUPPORTS", "from_id": pid, "to_id": "g-centre", "reason": "It holds the goal up."})
    for cid, parent in children:
        nodes.append({"id": cid, "type": "Milestone", "title": f"Step {cid}"})
        links.append({"type": "SUPPORTS", "from_id": cid, "to_id": parent, "reason": "It moves the pillar."})
    for hid in habits:
        nodes.append({"id": hid, "type": "Habit", "title": "Weekly look-back", "role": "weekly_review"})
        links.append({"type": "SUPPORTS", "from_id": hid, "to_id": "g-centre", "reason": "It keeps the week."})
    return mod("ops.setup_needs")._Graph(nodes, links, settings or {})


TWO = (("g-dough", "Dough and ovens"), ("g-shop", "The shop"))


def test_an_empty_graph_has_nothing_due():
    assert meeting().due(graph(centre=False), {}, HERE) is None


ONE = TWO[:1]


def test_a_centre_alone_is_an_empty_grid_and_nothing_is_due():
    assert meeting().due(graph(), {}, HERE) is None


def test_one_pillar_has_no_whole_board_to_look_at_yet():
    assert meeting().due(graph(pillars=ONE), {}, HERE) is None


def test_two_pillars_are_the_first_link_on_the_computers_own_address_naming_what_to_look_at():
    got = meeting().due(graph(pillars=TWO), {}, HERE)
    assert got["key"] == "pillars_around_it"
    assert got["link"] == LOCAL + "/"
    assert got["link_on_phone"] is None
    assert got["link"] in got["words"]
    assert "your pillars around your goal" in got["words"]


def test_the_public_address_is_the_link_when_there_is_one_and_the_loopback_address_never_is():
    got = meeting().due(graph(pillars=TWO), {}, {"app": PUBLIC, "here": LOCAL})
    assert got["link"] == PUBLIC + "/"
    assert got["link_on_phone"] is None


def test_the_public_address_alone_is_the_base_and_no_second_link():
    got = meeting().due(graph(pillars=TWO), {}, {"app": PUBLIC, "here": None})
    assert got["link"] == PUBLIC + "/"
    assert got["link_on_phone"] is None


def test_no_address_known_means_nothing_due():
    assert meeting().due(graph(), {}, {"app": None, "here": None}) is None
    assert meeting().due(graph(), {}, {}) is None


def test_two_linked_pillars_are_due_and_the_goal_point_is_written_with_them():
    g = graph(pillars=TWO)
    got = meeting().due(g, {}, HERE)
    assert got["key"] == "pillars_around_it"
    assert meeting().recorded({}, got) == {"app_shown": ["goal_in_the_middle", "pillars_around_it"]}


def test_the_start_pillars_first_child_opens_its_three_by_three():
    g = graph(pillars=TWO, children=(("m-oven", "g-dough"),), settings={"start_goal": "g-dough"})
    got = meeting().due(g, {"start_goal": "g-dough"}, HERE)
    assert got["key"] == "first_three_by_three"
    assert got["link"] == LOCAL + "/#open=g-dough"
    assert "Dough and ovens" in got["words"]
    assert meeting().recorded({}, got)["app_shown"] == [
        "first_three_by_three",
        "goal_in_the_middle",
        "pillars_around_it",
    ]


def test_a_first_square_makes_today_and_done_due_and_it_is_asked_for_only_until_shown():
    g = graph(pillars=TWO, children=(("m-oven", "g-dough"),), settings={"start_goal": "g-dough"})
    settings = {"start_goal": "g-dough"}
    assert meeting().needs_first_square(g, settings) is True
    got = meeting().due(g, settings, HERE, first_square="Call the pastry school")
    assert got["key"] == "today_and_done"
    assert got["link"] == LOCAL + "/#see=today"
    assert "Call the pastry school" in got["words"]
    after = {**settings, **meeting().recorded(settings, got)}
    assert meeting().needs_first_square(g, after) is False
    assert meeting().due(g, after, HERE, first_square="Call the pastry school") is None or (
        meeting().due(g, after, HERE, first_square="Call the pastry school")["key"] != "today_and_done"
    )


def test_a_weekly_review_habit_makes_settings_and_menu_due_once_the_earlier_ones_are_shown():
    g = graph(pillars=TWO, habits=("h-review",), settings={"start_goal": "g-dough"})
    shown = {"start_goal": "g-dough", "app_shown": ["goal_in_the_middle", "pillars_around_it"]}
    got = meeting().due(g, shown, HERE)
    assert got["key"] == "settings_and_menu"
    assert got["link"] == LOCAL + "/#see=settings"


def test_a_finished_setup_also_makes_settings_and_menu_due():
    g = graph(pillars=TWO)
    shown = {
        "start_goal": "g-dough",
        "setup_complete_on": "2026-12-10",
        "app_shown": ["goal_in_the_middle", "pillars_around_it"],
    }
    assert meeting().due(g, shown, HERE)["key"] == "settings_and_menu"


def test_a_key_already_shown_is_never_returned_again_and_a_further_pillar_has_its_own_key():
    kids = (("m-oven", "g-dough"), ("m-lease", "g-shop"))
    g = graph(pillars=TWO, children=kids, settings={"start_goal": "g-dough"})
    base = {"start_goal": "g-dough", "app_shown": ["goal_in_the_middle", "pillars_around_it", "first_three_by_three"]}
    got = meeting().due(g, base, HERE)
    assert got["key"] == "another_three_by_three:g-shop"
    assert got["link"] == LOCAL + "/#open=g-shop"
    assert "The shop" in got["words"]
    done = {**base, "app_shown": base["app_shown"] + ["another_three_by_three:g-shop"]}
    assert meeting().due(g, done, HERE) is None


def test_the_weekly_review_point_waits_for_a_review_day_after_the_setup():
    g = graph(pillars=TWO)
    shown = [
        "goal_in_the_middle", "pillars_around_it", "first_three_by_three", "today_and_done", "settings_and_menu",
    ]  # fmt: skip
    quiet = {"start_goal": "g-dough", "setup_complete_on": "2026-12-10", "app_shown": shown}
    assert meeting().due(g, quiet, HERE) is None
    due = meeting().due(g, {**quiet, "review_due_today": True}, HERE)
    assert due["key"] == "weekly_review" and due["link"] == LOCAL + "/#see=weekly-review"


def test_no_sentence_scores_or_scolds():
    banned = re.compile(r"\d\s*%|streak|\blate\b|missed|great job", re.I)
    for key, they_see, it_teaches, words in meeting().POINTS:
        for text in (they_see, it_teaches, words):
            assert not banned.search(text), (key, text)
