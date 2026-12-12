# ruff: noqa: F811  (a pytest fixture is used by naming it as a test argument)
"""The day's closing sentence is said only after a Done of what the person marked as what matters; a small first step never earns it."""

import pytest
from support_record_and_patch import ORIGIN, good, record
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


def done(c, node_id):
    return good(record(c, "done", node_id))["result"]


def opened(tmp_path, client, made, *, important):
    first, first_link = step("s-first", rank=1, position=4, important=important, due="2026-12-14")
    other, other_link = step("s-other", rank=2, position=5, due="2026-12-14")
    store = open_store(tmp_path / "s", world_grid((first, first_link), (other, other_link)))
    made.append(store)
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=Clock(NOW))


def test_a_small_first_step_that_is_not_marked_gets_no_day_line(tmp_path, client, made, rewards):
    c = opened(tmp_path, client, made, important=False)
    result = done(c, "s-first")
    reward = result.get("reward") or {}
    assert reward.get("day_line") is None, (
        "the first small step was answered with the sentence about the rest being extra"
    )


def test_the_step_the_person_marked_gets_the_day_line(tmp_path, client, made, rewards):
    c = opened(tmp_path, client, made, important=True)
    reward = done(c, "s-first").get("reward") or {}
    assert reward.get("day_line") == rewards.DAY_LINE
