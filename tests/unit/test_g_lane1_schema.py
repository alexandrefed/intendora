"""Lane 1: the schema table and its checker."""

from intendora.ops import setup_schema as s


def test_a_habit_without_a_goal_is_refused_with_a_question():
    found = s.problems("Habit", {"title": "Read ten pages"}, None, None)
    assert [p["field"] for p in found] == ["under"]
    assert found[0]["question"]


def test_parse_reads_the_persons_words():
    values, found = s.parse(
        "Habit", {"schedule": ["Monday", "friday"], "daily_target": 2, "month_result": "Not yet known"}
    )
    assert found == []
    assert values == {
        "schedule": ["monday", "friday"],
        "daily_target": 2,
        "not_yet_known": ["month_result"],
    }
    assert s.parse("Habit", {"minimum": "Not yet known"})[1][0]["field"] == "minimum"
    assert s.parse("Step", {"square": "Top left"})[0] == {"square": 1}


def test_new_id_is_the_slug_of_the_first_title_and_never_collides():
    taken = {"pass-the-bar-exam"}
    query = lambda _statement, params: [params["id"]] if params["id"] in taken else []  # noqa: E731
    assert s.new_id(query, "Pass the Bar Exam!", "Goal") == "pass-the-bar-exam-2"
    assert s.new_id(query, "?", "Goal") == "goal-1"


def test_a_successor_needs_no_parent_and_a_list_may_be_free():
    assert s.problems("Goal", {"title": "Next", "role": "pillar", "predecessor_id": "old"}, None, None) == []


def test_a_month_stays_a_month():
    for words in ("March 2027", "Mar 2027", "2027-03"):
        assert s.parse("Goal", {"target_date": words})[0] == {"target_date": "2027-03"}
    assert s.parse("Goal", {"target_date": "15 March 2027"})[0] == {"target_date": "2027-03-15"}


def test_a_fallback_id_takes_the_next_number_when_taken():
    taken = {"goal-1", "goal-2"}
    query = lambda _statement, params: [params["id"]] if params["id"] in taken else []  # noqa: E731
    assert s.new_id(query, "?", "Goal") == "goal-3"
    assert s.new_id(query, "??", "Goal") == "goal-3"


def test_the_days_may_be_one_text():
    assert s.parse("Habit", {"schedule": "Monday, Wednesday and Friday"})[0] == {
        "schedule": ["monday", "wednesday", "friday"]
    }
    assert s.parse("Habit", {"schedule": "daily"})[0] == {"schedule": "daily"}
    assert s.parse("Habit", {"schedule": "someday"})[1][0]["field"] == "schedule"
