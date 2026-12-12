"""The person's minutes and which squares of the day fit them (pure parts of ops/rhythm.py)."""

from conftest import mod


def no_query(*_args, **_kwargs):
    return []


def step_state(node_id, order, minutes=None):
    state = {"node_id": node_id, "type": "step", "day_order": order}
    if minutes is not None:
        state["minutes"] = minutes
    return state


def made_states(minutes_known=True):
    states = {
        "a": {"node_id": "a", "type": "step", "day_order": 1},
        "b": {"node_id": "b", "type": "step", "day_order": 2},
        "c": {"node_id": "c", "type": "step", "day_order": 3},
        "h": {"node_id": "h", "type": "habit", "day_order": 4},
    }
    props = {"a": {"minutes": 30}, "b": {"minutes": 30}, "c": {"minutes": 5}, "h": {}}
    return states, props


def test_day_minutes_reads_a_clock_form():
    day_minutes = mod("ops.rhythm").day_minutes
    assert day_minutes({"daily_time": "00:20"}) == 20
    assert day_minutes({"daily_time": "01:30"}) == 90


def test_day_minutes_is_none_for_words_a_missing_key_and_zero():
    day_minutes = mod("ops.rhythm").day_minutes
    assert day_minutes({"daily_time": "thirty minutes"}) is None
    assert day_minutes({}) is None
    assert day_minutes({"daily_time": None}) is None
    assert day_minutes({"daily_time": "00:00"}) is None


def test_the_first_fits_then_the_rest_by_what_is_left():
    states, props = made_states()
    mod("ops.rhythm").mark_minutes_and_fits(no_query, states, props, 40)
    assert [states[i]["fits"] for i in "abch"] == [True, False, True, True]
    assert [states[i].get("minutes") for i in "abch"] == [30, 30, 5, None]


def test_the_first_always_fits_even_when_it_is_longer_than_the_day():
    states, props = made_states()
    mod("ops.rhythm").mark_minutes_and_fits(no_query, states, props, 10)
    assert states["a"]["fits"] is True and states["b"]["fits"] is False and states["c"]["fits"] is False


def test_an_unsized_step_costs_fifteen():
    states = {"a": step_state("a", 1), "b": step_state("b", 2), "c": step_state("c", 3)}
    mod("ops.rhythm").mark_minutes_and_fits(no_query, states, {"a": {}, "b": {}, "c": {}}, 30)
    assert [states[i]["fits"] for i in "abc"] == [True, True, False]
    assert all("minutes" not in s for s in states.values())


def test_a_step_dated_after_today_spends_none_of_todays_minutes():
    states = {"a": step_state("a", 1), "b": step_state("b", 2), "c": step_state("c", 3)}
    states["a"]["later"] = True
    mod("ops.rhythm").mark_minutes_and_fits(no_query, states, {"a": {}, "b": {}, "c": {}}, 30)
    assert [states[i]["fits"] for i in "abc"] == [
        True,
        True,
        True,
    ]  # a is dated later and costs nothing, so b and c still fit (15 each)


def test_with_no_minutes_the_sizes_show_and_nothing_fits_or_not():
    states, props = made_states()
    mod("ops.rhythm").mark_minutes_and_fits(no_query, states, props, None)
    assert all("fits" not in s for s in states.values())
    assert [states[i].get("minutes") for i in "abch"] == [30, 30, 5, None]
