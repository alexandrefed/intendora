"""Graph setup: the simulated AI on random valid routes, and proof that each of its checks can fail. Written by the tester (g-tester); the builder never edits it.

Run (the gate, 20 seeds per path):
    lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_g_random_walk.py
One seed, to replay a failure printed by the walker (`seed=7 path=one_goal`):
    ... uv run pytest -q -p no:cacheprovider tests/service/test_g_random_walk.py -k "one_goal-7"
At night (200 seeds per path): INTENDORA_G_NIGHTLY=1 in front of `uv run`.

The walk is in `support_g_walker.py`, the twelve checks in `support_g_checks.py`. The first half of this file proves the checks can fail: each one is given a store (or a result) that breaks its rule, and the same
check is given the corrected one beside it. A check that cannot fail proves nothing (coding standard 4.7).
"""

import pytest
from support_g_checks import (
    Snap,
    Violation,
)
from support_g_checks import (
    check_1_nothing_lost as c1,
)
from support_g_checks import (
    check_2_centre_only_by_the_page as c2,
)
from support_g_checks import (
    check_3_no_id_as_text as c3,
)
from support_g_checks import (
    check_4_one_role_one_goal as c4,
)
from support_g_checks import (
    check_5_saved_is_the_stored_node as c5,
)
from support_g_checks import (
    check_6_flags_on_the_centre as c6,
)
from support_g_checks import (
    check_7_agree as c7,
)
from support_g_checks import (
    check_8_no_code as c8,
)
from support_g_checks import (
    check_9_habit_has_a_goal as c9,
)
from support_g_checks import (
    check_14_finished_means_complete as c14,
)
from support_g_checks import (
    check_15_part_never_moves_back as c15,
)
from support_g_checks import (
    check_16_answered_not_asked_again as c16,
)
from support_g_checks import (
    check_17_the_answer_fits_what_next_asks as c17,
)
from support_g_checks import (
    check_19_closing_words as c19,
)
from support_g_walker import MAX_TO_FINISH, SEEDS, Walk
from support_g_world import PATHS, field_of


def snap(nodes=(), links=(), other=()):
    return Snap(nodes=[dict(n) for n in nodes], links=[dict(k) for k in links], other=[dict(o) for o in other])


def goal(node_id, **more):
    return {"id": node_id, "type": "Goal", "title": node_id.replace("-", " ").title(), "status": "draft", **more}


def habit(node_id, **more):
    return {"id": node_id, "type": "Habit", "title": "Read ten pages", "status": "draft", **more}


def supports(child, parent):
    return {"kind": "SUPPORTS", "from": child, "to": parent}


def breaks(number, fn, *args):
    with pytest.raises(Violation) as found:
        fn(*args)
    assert found.value.number == number, found.value


# ---------------------------------------------------------------- every check can fail, and passes on the corrected input beside it
def test_check_1_a_lost_answer_fails_and_a_stored_one_passes():
    said = {("a", "text"): "I would know because it is on paper (3)"}
    breaks(1, c1, snap([goal("a", title="Something else")]), said)
    c1(snap([goal("a", said="I would know because it is on paper (3)")]), said)
    c1(
        snap(
            [goal("a", title="x")],
            other=[{"label": "Draft", "value_json": '{"v": "I would know because it is on paper (3)"}'}],
        ),
        said,
    )


def test_check_1b_a_habit_the_person_named_that_is_not_a_habit_node_fails_and_a_stored_one_passes():
    from support_g_checks import check_1b_named_habits_exist as c1b

    intent = [{"title": "Paint fifteen minutes after dinner", "minimum": "One small wash of colour"}]
    only_goal = [goal("art-club", role="later")]
    breaks(1, c1b, snap(only_goal), intent)  # walks F8 and G7: told to the person, saved nowhere
    no_minimum = snap([*only_goal, habit("h", title=intent[0]["title"])], [supports("h", "art-club")])
    breaks(1, c1b, no_minimum, intent)
    no_goal = snap([habit("h", title=intent[0]["title"], minimum=intent[0]["minimum"])])
    breaks(9, c1b, no_goal, intent)
    whole = snap(
        [*only_goal, habit("h", title=intent[0]["title"], minimum=intent[0]["minimum"])], [supports("h", "art-club")]
    )
    c1b(whole, intent)
    c1b(snap(only_goal), [])


def test_check_13_a_milestone_the_person_named_that_was_not_saved_fails_and_the_saved_ones_pass():
    from support_g_checks import check_13_named_steps_saved as c13

    named = [{"title": "Outline the plot", "type": "Milestone"}, {"title": "Write the first half", "type": "Milestone"}]
    ms = lambda i, title: {"id": i, "type": "Milestone", "title": title, "status": "draft"}  # noqa: E731
    base = [goal("novel")]
    only_one = snap([*base, ms("m1", "Outline the plot")], [supports("m1", "novel")])
    breaks(13, c13, only_one, named)  # walk L3: three named, one saved
    whole = snap(
        [*base, ms("m1", "Outline the plot"), ms("m2", "Write the first half")],
        [supports("m1", "novel"), supports("m2", "novel")],
    )
    c13(whole, named)
    no_goal = snap([*base, ms("m1", "Outline the plot"), ms("m2", "Write the first half")], [supports("m1", "novel")])
    breaks(13, c13, no_goal, named)
    c13(snap(base), [])


def test_check_2_a_centre_moved_by_the_ai_fails_and_by_the_page_passes():
    breaks(2, c2, "a", "b", "ai")
    c2("a", "b", "page")
    c2("a", "a", "ai")
    c2(None, "a", "ai")  # the first centre is made, not changed


def test_check_3_an_id_stored_as_an_answer_fails():
    breaks(3, c3, snap([goal("pass-the-bar-exam"), goal("b", target_date="pass-the-bar-exam")]))
    breaks(3, c3, snap([goal("a"), habit("h", minimum="a")]))
    c3(snap([goal("pass-the-bar-exam"), goal("b", target_date="2027-03-15")]))


def test_check_4_a_goal_twice_or_live_and_set_aside_fails():
    breaks(4, c4, snap([goal("a", title="Walk the coast"), goal("b", title="walk the coast ")]))
    breaks(4, c4, snap([goal("a", live=True, role="later")]))
    c4(snap([goal("a", title="Walk the coast"), goal("b", title="Run a marathon", live=True, role="pillar")]))


def test_check_5_a_saved_line_about_another_node_or_without_the_title_fails():
    stored = habit("h", title="Walk after supper")
    breaks(5, c5, "You saved Read ten pages.", stored, ["Read ten pages"])
    breaks(5, c5, None, stored, [])
    breaks(5, c5, "You saved something.", stored, [])
    c5("You saved the Habit Walk after supper.", stored, ["Read ten pages"])


def test_check_6_flags_that_are_not_on_the_centre_fail():
    flags = ["the date is fixed by someone else", "other people depend on this goal"]
    breaks(6, c6, snap([goal("a", role="centre")]), flags)
    breaks(6, c6, snap([goal("a", role="centre", flags=flags[:1])]), flags)
    breaks(6, c6, snap([goal("a", role="pillar", flags=flags)]), flags)
    c6(snap([goal("a", role="centre", flags=flags)]), flags)
    c6(snap([goal("a", role="centre")]), [])


def test_check_7_two_different_next_steps_fail_and_the_same_one_passes():
    nxt = {"say": "What is the goal?", "save": {"type": "Goal"}}
    breaks(7, c7, nxt, {"say": "What is the date?", "save": {"id": "a", "field": "target_date"}})
    breaks(7, c7, nxt, nxt, "Something else")
    c7(nxt, nxt, "What is the goal?")
    c7(None, None, None)
    c7(nxt, nxt)


@pytest.mark.parametrize(
    "text",
    [
        "Question 1.1 asks for the goal",
        "saved at new:4.1.1",
        "Your [centre goal] is set",
        "the rule is an_item_names_a_thing",
        "the date is undefined",
        "date NaN",
        "value is null",
        "L.0 is parked",
    ],
)
def test_check_8_a_code_in_a_sentence_fails_and_plain_words_pass(text):
    breaks(8, c8, [text])
    c8(["Saved the Habit Read ten pages under Pass the bar exam. Next: when do you want to take it?"])


def test_check_9_a_habit_with_no_goal_fails():
    breaks(9, c9, snap([goal("g"), habit("h")]))
    breaks(9, c9, snap([goal("g"), habit("h")], [supports("h", "nowhere")]))
    c9(snap([goal("g"), habit("h")], [supports("h", "g")]))


def test_check_14_finished_without_a_piece_of_the_setup_fails_and_the_whole_setup_passes():
    centre = goal("c", role="centre", told_as="In my words")
    ring = goal("r", role="pillar")
    own, review = habit("h"), habit("w", role="weekly_review")
    settings = {"path": "kept_as_it_is", "start_goal": "r"}
    whole = snap([centre, ring, own, review])
    c14(whole, settings, True)
    c14(snap([centre, ring]), {}, False)  # not finished: nothing is claimed
    breaks(14, c14, snap([centre, ring, own, review]), {**settings, "start_goal": None}, True)  # the start never asked
    breaks(14, c14, snap([goal("c", role="centre"), ring, own, review]), settings, True)
    breaks(14, c14, whole, {"start_goal": "r"}, True)
    breaks(14, c14, snap([centre, ring, review]), settings, True)
    breaks(14, c14, snap([centre, ring, own]), settings, True)
    c14(snap([centre, own, review]), {"path": "kept_as_it_is"}, True)  # no ring goal: no start goal to set
    after_a_change = snap([centre, goal("r", role="pillar", was_centre=True), own, review])
    c14(
        after_a_change, {"path": "kept_as_it_is"}, True
    )  # GR8: the start goal went with the old main goal; the read falls back to the first ring goal


def test_check_19_a_finished_read_without_the_closing_words_fails_and_the_closing_passes():
    closing = 'Say this, in these words: "Open https://x.example on your phone and add it to your home screen." Say once, in these words: "You can connect other agents to Intendora."'
    no_address = 'Intendora does not know its own address yet. Say once, in these words: "You can connect other agents to Intendora."'
    c19(closing, True, False)
    c19(no_address, True, False)
    c19("Not finished.", False, False)  # nothing is claimed
    c19("The setup is saved.", True, True)  # an earlier read already said them
    breaks(19, c19, "The setup is saved.", True, False)
    breaks(19, c19, "Open https://x.example and add it to your home screen.", True, False)  # no other agents sentence
    breaks(19, c19, None, True, False)


def test_check_15_a_part_asked_after_a_later_part_fails_and_a_re_ask_after_a_centre_change_passes():
    order = ["Your goal", "The goals around it", "The one to start with", "One goal, broken down"]
    farthest = c15(None, "Your goal. What is it?", order)
    farthest = c15(farthest, "One goal, broken down. The first step?", order)
    breaks(15, c15, farthest, "The one to start with. Which goal?", order)  # the part order of the guide, broken
    assert c15(farthest, "One goal, broken down. Another?", order) == "One goal, broken down"
    assert c15(farthest, "For Fix the van: when?", order) == farthest  # a question of no part is left alone
    assert (
        c15(None, "The goals around it. Why?", order) == "The goals around it"
    )  # the walker resets at a centre change


def test_check_16_a_question_asked_again_after_its_answer_fails():
    answered = {("g", "reason"), ("settings", "path")}
    breaks(16, c16, answered, {"id": "g", "field": "reason"})
    c16(answered, {"id": "g", "field": "target_date"})
    c16(answered, {"type": "Goal"})
    c16(answered, None)


def test_check_17_an_answer_that_does_not_fit_what_next_asks_fails():
    role = field_of("Goal", "role")
    nxt = {"save": {"id": "g", "field": "role"}, "kind": "choice", "choices": ["x"] * len(role.choices)}
    c17(nxt, {"fields": {"role": role.choices[0]}}, role)
    breaks(17, c17, {**nxt, "kind": "text"}, {"fields": {"role": role.choices[0]}}, role)
    breaks(17, c17, {**nxt, "choices": ["x"]}, {"fields": {"role": role.choices[0]}}, role)
    breaks(17, c17, nxt, {"fields": {"role": "not-a-choice"}}, role)


def test_the_walker_stops_a_build_that_asks_a_question_twice(tmp_path):
    walk = Walk(tmp_path, 1, "one_goal")
    try:
        walk.ai_next()
        key = next(iter(walk.answered))
        walk.answered.add(("g", "x"))
        import support_g_checks

        with pytest.raises(Violation):
            support_g_checks.ALL[16](walk.answered, {"id": key[0], "field": key[1]})
    finally:
        walk.close()


# ---------------------------------------------------------------- the walk itself
@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("seed", list(SEEDS))
def test_the_simulated_ai_walks_a_whole_setup_and_every_check_holds_after_every_call(tmp_path, path, seed):
    walk = Walk(tmp_path, seed, path, http=(seed % 5 == 0))  # the page's own door is read over HTTP on one seed in five
    try:
        walk.run(calls=60)
        assert walk.world.needs("ai")["finished"] is True, "the end game stops only at `finished`"
        assert len(walk.world.calls) > 10, "a walk of ten calls says nothing"
    finally:
        walk.close()


def test_the_walk_is_the_same_walk_twice_for_one_seed(tmp_path):
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    one, two = Walk(tmp_path / "one", 3, "many_goals"), Walk(tmp_path / "two", 3, "many_goals")
    try:
        one.run(calls=25)
        two.run(calls=25)
        assert [c[1:] for c in one.world.calls] == [c[1:] for c in two.world.calls], (
            "the same seed made two different walks"
        )
    finally:
        one.close()
        two.close()


def test_the_walk_has_a_stop_and_a_limit():
    assert MAX_TO_FINISH == 300
    assert len(list(SEEDS)) in (20, 200)
