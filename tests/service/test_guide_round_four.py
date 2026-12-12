"""Round four of what an AI is told and what a save does with it: a Done pressed inside the sitting (two beats), the first Step early, things saved where they
are said, one line of where things stand, plain words for a reason, and a look at the page after the pillars. Every setup is invented, on a known clock.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_guide_round_four.py -q -p no:cacheprovider
"""

import pytest
from support_g_world import World, leaks_in
from support_setup_end import WEDNESDAY

from conftest import mod

HERE = "http://127.0.0.1:8771"
CENTRE = {"title": "Row across the lake", "role": "centre", "test_of_done": "The boat touches the far jetty"}
TODAY = WEDNESDAY.date().isoformat()
ASK = "Is it done? Press Done on the page now, I will wait"


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    made.store.addresses = {"app": None, "connector": None, "graph": str(made.store.path), "here": HERE}
    yield made
    made.close()


def known(world):
    world.store.addresses = {"app": None, "connector": None, "graph": str(world.store.path), "here": HERE}


def started(world):
    """The path is kept as it is and the goal has its words, as in a walk: only then is a note an aside."""
    made = centre(world)
    world.ai({"id": "settings", "fields": {"path": "kept_as_it_is"}})
    world.ai({"id": made, "fields": {"told_as": "I want to cross the lake"}})
    return made


def for_you(world):
    return world.needs("ai")["guide"]["for_you"]


def first_reminder(world):
    """The first reminder after the time line, which comes before every other while no time is saved."""
    return next(r for r in for_you(world)["reminders"] if not r.startswith("No time is saved yet"))


def stand(world):
    """The where-things-stand line, now handed in `say`: the one line that speaks of a pillar and its reason, or None."""
    return next((x for x in world.needs("ai")["guide"]["say"] if "pillar" in x and "reason" in x), None)


def said(world):
    return " ".join(for_you(world)["reminders"])


def centre(world):
    return world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]


def pillar(world, title="Strength", reason=True):
    body = {"type": "Goal", "fields": {"title": title, "role": "pillar", "lasting": True}}
    if reason:
        body["reason"] = f"{title} holds the crossing up"
    return world.ai(body)["result"]["node"]["id"]


def step(world, under, title="Put the box on the table", **fields):
    return world.ai({"type": "Step", "under": under, "fields": {"title": title, **fields}, "reason": "It must start"})[
        "result"
    ]["node"]["id"]


def a_note(world, words="Something said in passing"):
    return world.ai({"type": "Note", "fields": {"title": words}})


def person_done(world, node_id):
    mod("ops.record").record_event(
        world.store,
        {"kind": "done", "node_id": node_id, "idempotency_key": "k-" + node_id},
        actor="person",
        via="web",
        now=world.clock,
    )


# ---------------------------------------------------------------- 1: a Done inside the sitting, in two beats
def test_1a_right_after_the_step_for_today_is_saved_the_link_and_the_ask_come_in_the_same_answer(world):
    centre(world)
    step(world, pillar(world), due_date=TODAY)
    text = said(world)
    assert HERE + "/#see=today" in text and "press Done" in text and "never record that Done for them" in text
    assert ASK not in text  # the question is the next answer's, not this one's


def test_1b_in_the_next_answer_one_plain_question_comes_before_anything_else(world):
    centre(world)
    step(world, pillar(world), due_date=TODAY)
    a_note(world)  # the AI's next answer saves something else
    first = first_reminder(world)
    assert ASK in first and "before anything else" in first
    assert "never record" in said(world) and "where the key is" in said(world)
    assert leaks_in(said(world), ai_only=True) == []


def test_1c_once_asked_the_question_is_not_repeated_but_the_key_is_still_told(world):
    centre(world)
    step(world, pillar(world), due_date=TODAY)
    a_note(world)
    a_note(world, "Another thing said later")
    text = said(world)
    assert ASK not in text and "where the key is" in text and "never record" in text


def test_1d_once_a_done_exists_today_both_beats_are_gone(world):
    centre(world)
    made = step(world, pillar(world), due_date=TODAY)
    a_note(world)
    person_done(world, made)
    text = said(world)
    assert ASK not in text and "press Done" not in text and "where the key is" not in text
    assert HERE + "/#see=today" not in text


# ---------------------------------------------------------------- 2: the first Step comes early
def test_2_with_two_pillars_the_ai_is_told_to_take_one_to_a_first_step_before_the_other_reasons(world):
    centre(world)
    assert "which pillar to start with" not in said(world)
    pillar(world, "Strength", reason=False)
    assert "which pillar to start with" not in said(world)  # one pillar: nothing to choose between
    pillar(world, "Boat", reason=False)
    text = said(world)
    assert "which pillar to start with" in text and "one Step" in text
    assert "before collecting the other pillars' reasons" in text and "asked afterwards" in text
    assert "refuse" in text and "their order" in text
    missing = for_you(world)["still_missing"]
    assert "a first step under the pillar to start with" in missing
    assert missing.index("a first step under the pillar to start with") < missing.index(
        next(m for m in missing if m.startswith("the reason for"))
    )


def test_2_the_reminder_goes_once_a_first_step_exists(world):
    centre(world)
    one = pillar(world, "Strength")
    pillar(world, "Boat")
    step(world, one)
    assert "which pillar to start with" not in said(world)
    assert "a first step under the pillar to start with" not in for_you(world)["still_missing"]


# ---------------------------------------------------------------- 3: saved where said
@pytest.mark.parametrize(
    ("type_", "fields"),
    [
        ("Milestone", {"title": "Rowlocks fitted", "target_date": "2027-02", "test_of_done": "Both rowlocks hold"}),
        ("Habit", {"title": "Row at dawn", "minimum": "ten minutes", "schedule": ["tuesday"]}),
        ("Step", {"title": "Buy the oars"}),
    ],
)
def test_3_an_item_given_with_its_pillar_is_saved_there_at_once_whatever_the_start_pillar(world, type_, fields):
    centre(world)
    one = pillar(world, "Strength")
    pillar(world, "Boat")
    assert not world.state()["settings"].get("start_goal")
    out = world.ai({"type": type_, "fields": fields, "under": one, "reason": "It is the bulk of the crossing"})
    assert out["ok"] is True and "Strength" in out["result"]["saved"]
    assert [n for n in world.state()["nodes"] if n["type"] == type_ and n["title"] == fields["title"]]


def test_3_an_answer_saved_as_squares_does_not_stay_a_note_and_the_line_is_not_in_the_last_answer(world):
    started(world)
    a_note(world, "Take lessons and book an exam date")
    pillar(world, "Take lessons", reason=False)
    last = pillar(world, "Book an exam date", reason=False)
    assert last
    assert not [n for n in world.state()["nodes"] if n["type"] == "Note"]
    assert not world.state()["settings"].get("kept_for_later_note")
    assert "kept that for after" not in " ".join(world.needs("ai")["guide"]["say"])


def test_3_the_ai_is_told_not_to_keep_squares_as_a_note(world):
    centre(world)
    assert "never also as a note" in said(world) and "never called kept for later" in said(world)


def test_3_a_note_with_words_the_squares_did_not_take_stays(world):
    started(world)
    a_note(world, "Take lessons, and my aunt thinks the whole business will take me three more tries at least")
    pillar(world, "Take lessons", reason=False)
    assert [n for n in world.state()["nodes"] if n["type"] == "Note"]


def test_3_a_note_unrelated_to_a_square_stays_and_carries_its_line_in_its_own_answer(world):
    started(world)
    out = a_note(world, "What should be on the menu")
    assert "kept that for after" in " ".join(out["result"]["guide"]["say"])
    pillar(world, "Strength", reason=False)
    assert [n for n in world.state()["nodes"] if n["type"] == "Note"]


def test_3_the_read_back_of_a_note_says_it_is_a_note_and_not_on_the_grid(world):
    centre(world)
    out = a_note(world, "One day a sail")
    assert "note" in out["result"]["saved"].lower() and "not on the grid" in out["result"]["saved"]
    placed = pillar(world, "Strength")
    assert "under" in step_saved(world, placed)


def step_saved(world, under):
    return world.ai({"type": "Step", "under": under, "fields": {"title": "Wax the hull"}, "reason": "x"})["result"][
        "saved"
    ]


# ---------------------------------------------------------------- 4: one line of where things stand
def test_4_the_line_names_what_is_done_and_what_is_left_without_a_count_across_days(world):
    centre(world)
    assert stand(world) is None
    pillar(world, "Strength")
    pillar(world, "Boat", reason=False)
    pillar(world, "Food", reason=False)
    line = stand(world)
    assert line == "One pillar has its reason, two to go."
    one = pillar(world, "Rest")
    step(world, one)
    line = stand(world)
    assert line == "Two pillars have their reason, two to go; your first step is ready."
    assert leaks_in(line) == [] and not any(c.isdigit() for c in line)


def test_4_when_every_reason_is_in_the_line_says_so(world):
    centre(world)
    one = pillar(world, "Strength")
    step(world, one)
    assert stand(world) == "Your pillar has its reason; your first step is ready."


# ---------------------------------------------------------------- 5: plain words for a reason
def test_5_the_reason_is_asked_in_the_persons_words_not_the_apps_nouns(world):
    centre(world)
    assert "why does this help" not in said(world)
    pillar(world, "Strength", reason=False)
    text = said(world)
    assert "why does this help" in text and "person's own words" in text and "app's own nouns" in text
    assert leaks_in(text, ai_only=True) == []


def test_5_the_stance_keeps_its_humour_and_its_cap():
    text = mod("ops.setup_needs").__file__
    text = (__import__("pathlib").Path(text).parents[1] / "content" / "connector.md").read_text(encoding="utf-8")
    assert "be playful" in text and len(text.split()) <= 1700


# ---------------------------------------------------------------- 6: a look at the page after the pillars
def test_6_after_the_pillars_the_ai_gives_the_link_and_asks_what_they_see_before_the_next_question(world):
    centre(world)
    assert "what do you see" not in said(world).lower()
    pillar(world, "Strength")
    pillar(world, "Boat")
    known(world)
    text = said(world)
    assert "what do you see" in text.lower() and "before your next question" in text
    assert HERE + "/" in text
    a_note(world)  # said: the next save records the point as shown
    assert "what do you see" not in said(world).lower()
    assert leaks_in(text, ai_only=True) == []


# ---------------------------------------------------------------- 7: a sitting is not closed on a guess
def test_7_without_any_step_the_first_reminder_forbids_closing_without_one_for_tomorrow(world):
    centre(world)
    pillar(world)
    first = first_reminder(world)
    assert "do not close this sitting without one small Step for tomorrow" in first and "in their words" in first
    step(world, pillar(world, "Boat"))
    assert "do not close this sitting" not in said(world)


def test_7_only_a_plain_stop_is_a_goodbye(world):
    centre(world)
    pillar(world)
    text = said(world)
    assert "says plainly" in text and "I am looking" in text and "not a goodbye" in text
    assert "little time" in text and "two or three short Steps" in text  # the reminder for leaving is kept


# ---------------------------------------------------------------- 8: the two review Habits are announced and carry the person's language
REVIEWS = "The person said yes to the two small recurring reviews, weekly and monthly."


def test_8_the_ai_is_given_the_sentence_to_say_before_the_reviews_are_created(world):
    centre(world)
    assert REVIEWS not in said(world)
    pillar(world)
    assert REVIEWS not in said(world)  # nothing is said about the reviews before the person's yes
    world.ai({"id": "settings", "fields": {"reviews_offered": "yes"}})
    text = said(world)
    assert REVIEWS in text and "titles in the person's language" in text and leaks_in(text, ai_only=True) == []
    fields = " ".join(f.name for f in mod("ops.setup_schema").fields_of("Settings"))
    assert (
        "weekly_review_title" in fields and "monthly_revision_title" in fields
    )  # the tool's own field list names them
    world.ai({"id": "settings", "fields": {"review_weekday": "sunday"}})
    assert REVIEWS not in said(world)


def test_8_the_review_habits_take_the_titles_the_ai_passes(world):
    centre(world)
    pillar(world)
    world.ai(
        {
            "id": "settings",
            "fields": {
                "reviews_offered": "yes",
                "review_weekday": "sunday",
                "weekly_review_title": "Bilan de la semaine",
                "monthly_revision_title": "Revision du mois",
            },
        }
    )
    habits = {n["role"]: n for n in world.state()["nodes"] if n["type"] == "Habit"}
    assert habits["weekly_review"]["title"] == "Bilan de la semaine"
    assert habits["monthly_revision"]["title"] == "Revision du mois"
    assert "weekly_review_title" not in world.state()["settings"]


def test_8_without_titles_the_habits_keep_the_defaults(world):
    centre(world)
    pillar(world)
    world.ai({"id": "settings", "fields": {"reviews_offered": "yes", "review_weekday": "sunday"}})
    habits = {n["role"]: n["title"] for n in world.state()["nodes"] if n["type"] == "Habit"}
    assert habits == {"weekly_review": "Weekly review", "monthly_revision": "Monthly revision"}
