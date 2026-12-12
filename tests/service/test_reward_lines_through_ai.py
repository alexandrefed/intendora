"""A Done the person reports through their AI earns the app's dry line like a Done made on the page, and the line comes back to the AI as `say`.

The AI's door writes with actor `person` and via `ai:<connection id>`; a Done the AI did itself is actor `agent:...` and earns nothing.
The lines are known: the pool file here holds one first-Done line and a few plain lines, and the chance is fixed.
"""

import json

import pytest
from support_record_and_patch import LOADED_AT, new_key
from test_rewards import at, reward_grid

from conftest import mod

FIRST = "A first one, placed quietly."
PLAIN = [f"Plain line {n}." for n in ("one", "two", "three", "four", "five", "six")]
DAY_LINE = "That was what mattered today. The rest is extra."


def lines_file():
    pool = [
        {"id": f"p{i}", "category": "core_dry", "text": t, "safe_on_low_day": True, "min_seen": 0}
        for i, t in enumerate(PLAIN)
    ]
    first = {"id": "first-1", "category": "first_done", "text": FIRST, "safe_on_low_day": True, "min_seen": 0}
    return json.dumps({"config": {}, "special": {"first_done": [first]}, "arcs": [], "pool": pool})


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    mod("loader").load_grid(s, reward_grid(), now=LOADED_AT)
    yield s
    s.close()


@pytest.fixture
def rewards(monkeypatch, tmp_path):
    module = mod("ops.rewards")
    pool = tmp_path / "reward_lines.json"
    pool.write_text(lines_file())
    monkeypatch.setattr(module, "POOL_FILE", pool)
    monkeypatch.setattr(module, "pick", lambda lines: lines[0])
    monkeypatch.setattr(module, "draw", lambda: 0.0)
    return module


def record(store, kind, node_id, *, actor="person", via="ai:conn-1", now=None):
    body = {"kind": kind, "node_id": node_id, "idempotency_key": new_key()}
    return mod("ops.record").record_event(store, body, actor=actor, via=via, now=now or at(7))["result"]


def stored_line_id(store, result):
    row = store.query("MATCH (e:Event {id: $id}) RETURN e.after_json AS a", {"id": result["event_id"]})[0]
    return json.loads(row["a"])["reward"]["line_id"]


def test_an_ai_done_that_matters_returns_the_apps_lines_as_say_and_keeps_the_line_in_the_event(store, rewards):
    result = record(store, "done", "h-a")
    assert result["reward"]["line"] == FIRST, result
    assert result["reward"]["day_line"] == DAY_LINE, result
    assert result["say"] == [FIRST, DAY_LINE], result
    assert stored_line_id(store, result) == "first-1"


def test_a_done_the_ai_did_itself_earns_nothing(store, rewards):
    result = record(store, "done", "h-a", actor="agent:claude-code")
    assert "reward" not in result and "say" not in result, result


def test_a_page_done_after_an_ai_done_never_shows_the_same_line(store, rewards):
    first = record(store, "done", "h-a")
    page = record(store, "done", "h-m", actor="person", via="web")
    assert page["reward"]["line_id"] != stored_line_id(store, first), page


def test_a_fourth_ai_done_the_same_day_has_no_line_and_no_say(store, rewards):
    for _ in range(3):
        assert record(store, "done", "h-a")["reward"]["line"]
    fourth = record(store, "done", "h-a")
    assert not (fourth.get("reward") or {}).get("line"), fourth
    assert not fourth.get("say"), fourth


def test_a_page_done_has_no_say_key(store, rewards):
    result = record(store, "done", "h-a", via="web")
    assert result["reward"]["line"] == FIRST, result
    assert "say" not in result, result
