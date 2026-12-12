"""The day line comes on the Done of the day's first square (`suggested_next`), also when the person's picked order differs from the links' rank.

Written by the tester; the builder never edits tests/.

Contract (lane C, decisions D3 and D5, found by walk W13): the square marked `suggested_next` is the Step the person picked first, whatever its
rank. A Done on that square answers a reward whose `day_line` is `rewards.DAY_LINE`; a Done on another square answers `day_line` None.
Today `rewards.matters` judges by rank, so a picked-first Step of rank 3 earns no reward at all and the rank-1 Step takes the line.
"""

# ruff: noqa: F811
import pytest
from support_record_and_patch import ORIGIN, day_body, good, nodes_of, record
from test_day_first_square import NOW, step, world_grid
from test_rest_days_and_day_line import POOL, Clock, made, open_store, pool_file_of  # noqa: F401

from conftest import mod


@pytest.fixture
def rewards(monkeypatch, tmp_path):
    module = mod("ops.rewards")
    pool = tmp_path / "reward_lines.json"
    pool.write_text(pool_file_of(POOL))
    monkeypatch.setattr(module, "POOL_FILE", pool)
    monkeypatch.setattr(module, "pick", lambda lines: lines[0])
    monkeypatch.setattr(module, "draw", lambda: 0.0)
    return module


def grid(*, picked_rank, other_rank):
    """Two open Steps under the live pillar: `s-picked` (picked first, set in `setup`) and `s-other` (no `picked`)."""
    picked, picked_link = step("s-picked", rank=picked_rank, position=4, important=True)
    other, other_link = step("s-other", rank=other_rank, position=5)
    return world_grid((picked, picked_link), (other, other_link))


def setup(tmp_path, client, made, data):
    store = open_store(tmp_path / "s", data)
    made.append(store)
    # the grid file has no `picked` key: the setup writes it, so write it the same way, after the load
    store.query("MATCH (s:Step {id: 's-picked'}) SET s.picked = 1")
    clock = Clock(NOW)
    c = client(store, label="Test chart", allowed_origins=[ORIGIN], clock=clock)
    return store, clock, c


def done(c, node_id):
    return good(record(c, "done", node_id))["result"]


def test_the_picked_step_is_the_days_first_square_whatever_its_rank(tmp_path, client, made, rewards):
    store, clock, _c = setup(tmp_path, client, made, grid(picked_rank=3, other_rank=1))
    marked = [i for i, s in nodes_of(day_body(store, now=clock.now)).items() if s.get("suggested_next")]
    assert marked == ["s-picked"]


def test_done_on_the_picked_first_square_of_a_higher_rank_number_brings_the_day_line(tmp_path, client, made, rewards):
    _store, _clock, c = setup(tmp_path, client, made, grid(picked_rank=3, other_rank=1))
    answer = done(c, "s-picked").get("reward")
    assert answer, "the Done on the day's first square earned no reward at all"
    assert answer["day_line"] == rewards.DAY_LINE


def test_done_on_the_rank_one_step_that_was_not_picked_first_brings_no_day_line(tmp_path, client, made, rewards):
    _store, _clock, c = setup(tmp_path, client, made, grid(picked_rank=3, other_rank=1))
    answer = done(c, "s-other").get("reward") or {}
    assert answer.get("day_line") is None, "the day line came on a Done that was not the day's first square"


def test_twin_done_on_the_first_square_where_picked_and_rank_agree_brings_the_day_line(tmp_path, client, made, rewards):
    # passes today: the must-allow twin
    _store, _clock, c = setup(tmp_path, client, made, grid(picked_rank=1, other_rank=3))
    answer = done(c, "s-picked").get("reward")
    assert answer, "no reward"
    assert answer["day_line"] == rewards.DAY_LINE
