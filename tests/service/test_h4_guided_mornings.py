"""The header's `guided`: on the two mornings after the day the first thing of the person's was saved (the main goal or anything under it), whatever the
setup's state, the day says what the person did yesterday and the one thing for today; on the third morning and later it is absent.

Contract (the first thing was saved on Saturday 2026-12-05, four open Steps):
* Sunday and Monday carry `guided: {"yesterday_done": [up to three titles of the person's own Dones of yesterday], "first": the title of the suggested square}`;
* Tuesday carries none; nor does a day before or the day of the first save;
* with no Done yesterday the list is empty (never a "nothing"); with no Done and nothing suggested there is no line.
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from support_record_and_patch import ORIGIN, FixedClock, good, record
from test_day_first_square import LOADED_AT, mod, opened  # noqa: F401  (the `opened` fixture)
from test_day_fits_and_ready import body_of, four_steps

TZ = ZoneInfo("Europe/Lisbon")
SATURDAY = FixedClock(2026, 12, 5, 10, 0, tzinfo=TZ)
SUNDAY = FixedClock(2026, 12, 6, 10, 0, tzinfo=TZ)
MONDAY = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
TUESDAY = datetime(2026, 12, 8, 10, 0, tzinfo=TZ)


SATURDAY_MORNING = datetime(2026, 12, 5, 10, 0, tzinfo=TZ)


@pytest.fixture
def saved_on_saturday(tmp_path):
    """A store whose first things were saved on Saturday 2026-12-05, no setup mark of any kind in its Settings."""
    made = []

    def open_it(data, name="sat", at=SATURDAY_MORNING):
        store = mod("store").open_store(str(tmp_path / name))
        mod("loader").load_grid(store, data, now=at)
        made.append(store)
        return store

    yield open_it
    for store in made:
        store.close()


def began_on(saved_on_saturday):
    return saved_on_saturday(four_steps())


def guided(store, now):
    return body_of(store, now=now)["header"].get("guided")


def test_the_two_mornings_after_the_first_save_carry_the_line_and_the_third_does_not(saved_on_saturday):
    store = began_on(saved_on_saturday)
    assert guided(store, SUNDAY) == {"yesterday_done": [], "first": "s-1"}
    assert guided(store, MONDAY) == {"yesterday_done": [], "first": "s-1"}
    assert guided(store, TUESDAY) is None


def test_the_day_of_the_first_save_and_a_day_before_it_carry_none(saved_on_saturday):
    store = began_on(saved_on_saturday)
    assert guided(store, SATURDAY) is None
    assert (
        guided(saved_on_saturday(four_steps(), name="before", at=datetime(2026, 12, 9, 10, 0, tzinfo=TZ)), MONDAY)
        is None
    )  # saved after the morning read


def test_the_titles_are_the_persons_own_dones_of_yesterday(saved_on_saturday, client):
    store = began_on(saved_on_saturday)
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=SUNDAY)
    good(record(c, "done", "s-1"))
    good(record(c, "done", "s-2"))
    line = guided(store, MONDAY)
    assert sorted(line["yesterday_done"]) == ["s-1", "s-2"]
    assert line["first"] == "s-3"
    assert guided(store, SUNDAY)["yesterday_done"] == []  # the Dones of the day itself are not yesterday's


def test_no_more_than_three_titles(saved_on_saturday, client):
    store = began_on(saved_on_saturday)
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=SUNDAY)
    for node_id in ("s-1", "s-2", "s-3", "s-4"):
        good(record(c, "done", node_id))
    assert len(guided(store, MONDAY)["yesterday_done"]) == 3


def test_with_no_done_and_nothing_suggested_there_is_no_line(saved_on_saturday):
    data = four_steps()
    data["nodes"] = [n for n in data["nodes"] if not n["id"].startswith("s-")]
    data["links"] = [lk for lk in data["links"] if not str(lk.get("from", "")).startswith("s-")]
    assert guided(saved_on_saturday(data, name="bare"), MONDAY) is None


def one_step_start():
    """A short start: the goal, one pillar and one Step, and nothing else (no path kept, no setup finished)."""
    data = four_steps()
    data["nodes"] = [n for n in data["nodes"] if not n["id"].startswith("s-") or n["id"] == "s-1"]
    data["links"] = [lk for lk in data["links"] if not str(lk.get("from", "")).startswith("s-") or lk["from"] == "s-1"]
    return data


def test_a_short_start_with_one_step_and_no_kept_path_gets_the_line_on_mornings_one_and_two(saved_on_saturday):
    store = saved_on_saturday(one_step_start(), name="short")
    settings = store.query("MATCH (s:Settings {key: 'settings'}) RETURN s.path_kept_on AS k, s.setup_complete_on AS c")
    assert not settings[0]["k"] and not settings[0]["c"]
    assert guided(store, SUNDAY) == {"yesterday_done": [], "first": "s-1"}
    assert guided(store, MONDAY) == {"yesterday_done": [], "first": "s-1"}
    assert guided(store, TUESDAY) is None


def test_a_short_start_with_a_done_yesterday_names_it(saved_on_saturday, client):
    store = saved_on_saturday(one_step_start(), name="short")
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=SUNDAY)
    good(record(c, "done", "s-1"))
    line = guided(store, MONDAY)
    assert line is not None and line["yesterday_done"] == ["s-1"]


@pytest.mark.parametrize("now", [SUNDAY, MONDAY])
def test_the_guided_line_is_part_of_the_day_the_page_reads(saved_on_saturday, now):
    assert "guided" in body_of(began_on(saved_on_saturday), now=now)["header"]
