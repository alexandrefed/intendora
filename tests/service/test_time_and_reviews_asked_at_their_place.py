"""The time a day can give is asked where the first steps are sized, and the two reviews are offered near the end of the first sitting and made only after a yes.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_time_and_reviews_asked_at_their_place.py -q -p no:cacheprovider
"""

from support_setup_end import sitting


def review_habits(world):
    return sorted(
        n["role"]
        for n in world.state()["nodes"]
        if n["type"] == "Habit" and n.get("role") in ("weekly_review", "monthly_revision")
    )


def the_field(nxt):
    return (nxt or {}).get("save", {}).get("field")


def test_the_daily_time_is_asked_once_after_the_first_steps_are_sized_and_not_before(tmp_path):
    made = sitting(tmp_path, name="time-place", stop_at="daily_time")
    assert made.stopped is not None, f"the daily time was never asked: {made.asked}"
    before = made.asked[:-1]
    assert "daily_time" not in before
    assert "Step" in before, f"the time was asked before any first Step existed: {before}"
    assert before.count("Milestone") >= 1
    made.world.close()


def test_a_person_who_gave_the_time_in_an_older_setup_is_not_asked_it_again(tmp_path):
    made = sitting(tmp_path, name="time-early", stop_at=None, tomorrow_first=True)
    assert made.asked.count("daily_time") == 1
    asked_again = made.world.needs("ai")["next"]
    assert the_field(asked_again) != "daily_time"
    made.world.close()
    from support_g_world import World  # a store that already holds the answer, as an older setup left it

    world = World.open(tmp_path / "older")
    try:
        world.clock = made.world.clock
        world.ai({"id": "settings", "fields": {"daily_time": "Half an hour on weekdays"}})
        world.ai(
            {
                "type": "Goal",
                "fields": {
                    "title": "Row across the lake",
                    "role": "centre",
                    "test_of_done": "The boat touches the far jetty",
                },
            }
        )
        seen = []
        for _ in range(60):
            nxt = world.needs("ai")["next"]
            if nxt is None:
                break
            seen.append(the_field(nxt))
            if the_field(nxt) == "daily_time":
                break
            from support_g_world import answer_next

            answer_next(world, made.rng, made.person)
        assert "daily_time" not in seen
    finally:
        world.close()


def test_the_reviews_are_offered_near_the_end_and_nothing_is_made_before_the_answer(tmp_path):
    made = sitting(tmp_path, name="offer", stop_at="reviews_offered")
    try:
        assert made.stopped is not None, f"the offer of the reviews never came: {made.asked}"
        assert review_habits(made.world) == []
        assert "review_weekday" not in made.asked, "the review day was asked before the offer"
        assert "grid_chosen_on" not in made.asked, "the offer came after the end of the sitting"
    finally:
        made.world.close()


def test_a_yes_asks_the_day_and_makes_both_reviews(tmp_path):
    made = sitting(tmp_path, name="yes", stop_at="reviews_offered")
    world = made.world
    try:
        world.ai({"id": "settings", "fields": {"reviews_offered": "yes"}})
        assert the_field(world.needs("ai")["next"]) == "review_weekday"
        world.ai({"id": "settings", "fields": {"review_weekday": "monday"}})
        assert review_habits(world) == ["monthly_revision", "weekly_review"]
    finally:
        world.close()


def test_a_no_makes_nothing_asks_no_day_and_the_offer_is_not_repeated(tmp_path):
    made = sitting(tmp_path, name="no", stop_at="reviews_offered")
    world = made.world
    try:
        world.ai({"id": "settings", "fields": {"reviews_offered": "no"}})
        seen = []
        for _ in range(40):
            nxt = world.needs("ai")["next"]
            if nxt is None:
                break
            seen.append(the_field(nxt))
            from support_g_world import answer_next

            if the_field(nxt) in ("grid_chosen_on",):
                world.ai({"id": "settings", "fields": {"grid_chosen_on": world.clock.date().isoformat()}})
            elif the_field(nxt) == "grid_time_and_place":
                world.ai({"id": "settings", "fields": {"grid_time_and_place": "Not yet known"}})
            else:
                answer_next(world, made.rng, made.person)
        assert "reviews_offered" not in seen and "review_weekday" not in seen, seen
        assert review_habits(world) == []
    finally:
        world.close()


def test_an_existing_store_with_its_review_habits_is_not_offered_them_again(tmp_path):
    made = sitting(tmp_path, name="existing")  # the whole setup, the offer answered yes by the drive
    world = made.world
    try:
        assert review_habits(world) == ["monthly_revision", "weekly_review"]
        assert the_field(world.needs("ai")["next"]) not in ("reviews_offered", "review_weekday")
    finally:
        world.close()
