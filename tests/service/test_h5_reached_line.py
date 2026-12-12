"""Reaching a Milestone answers with one line of the `reached` set; "Not yet" writes nothing and carries none."""

import json

import pytest
from support_confirm_achieved import confirm, open_confirm
from support_record_and_patch import CLOCK_MON, ORIGIN, good

from intendora.ops import rewards


@pytest.fixture
def store(tmp_path):
    s = open_confirm(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def mon(client, store):
    return client(store, label="Test chart", allowed_origins=[ORIGIN], clock=CLOCK_MON)


def reached_texts():
    return {e["text"] for e in json.loads(rewards.POOL_FILE.read_text(encoding="utf-8"))["special"]["reached"]}


def test_the_reached_set_holds_six_lines_with_their_ids():
    entries = json.loads(rewards.POOL_FILE.read_text(encoding="utf-8"))["special"]["reached"]
    assert [e["id"] for e in entries] == [f"reached_0{n}" for n in range(1, 7)]


@pytest.mark.parametrize("outcome", ["yes", "another_way"])
def test_reaching_answers_with_a_line_from_the_reached_set(mon, outcome):
    more = {"open_children": "keep"} if outcome == "another_way" else {}
    body = good(confirm(mon, "m-e", outcome=outcome, **more))
    assert body["result"]["line"] in reached_texts()


def test_the_line_is_drawn_with_the_rewards_pick(mon, monkeypatch):
    monkeypatch.setattr(rewards, "pick", lambda lines: lines[-1])
    body = good(confirm(mon, "m-d"))
    assert (
        body["result"]["line"]
        == "Leonardo da Vinci left most of his commissions unfinished. You just outperformed a Renaissance genius."
    )


def test_not_yet_has_no_line(mon):
    body = good(confirm(mon, "m-d", outcome="not_yet"))
    assert "line" not in body["result"]
