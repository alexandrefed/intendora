"""Lane 2: `save` and `remove` on a real store, as the page (person, web) and as an AI."""

import re
from pathlib import Path

import pytest

from conftest import mod

PAGE = {"actor": "person", "via": "web"}
AI = {"actor": "agent:chatgpt", "via": "ai:c1"}


@pytest.fixture
def store(tmp_path):
    s = mod("store").open_store(str(tmp_path))
    mod("schema").ensure(s)
    yield s
    s.close()


def save(store, body, who=PAGE):
    return mod("ops.setup_save").save(store, body, **who)


def count(store, cypher):
    return store.query(cypher)[0]["n"]


def a_centre(store, who=PAGE):
    return save(
        store,
        {
            "type": "Goal",
            "fields": {
                "title": "Pass the bar exam",
                "role": "centre",
                "told_as": "In my own words",
            },
        },
        who,
    )


def test_a_habit_without_a_goal_is_refused_and_says_what_to_ask(store):
    with pytest.raises(mod("ops").Refused) as refused:
        save(store, {"type": "Habit", "fields": {"title": "Read ten pages"}})
    assert [p["field"] for p in refused.value.detail["problems"]] == ["under"]
    assert count(store, "MATCH (n:Habit) RETURN count(n) AS n") == 0


def test_a_habit_goes_under_its_goal_and_not_yet_known_is_stored(store):
    a_centre(store)
    out = save(
        store,
        {
            "type": "Habit",
            "under": "pass-the-bar-exam",
            "reason": "Reading is the work.",
            "fields": {"title": "Read ten pages", "month_result": "Not yet known", "schedule": "daily"},
        },
    )["result"]
    assert out["node"]["id"] == "read-ten-pages"
    node = store.query("MATCH (h:Habit {id: 'read-ten-pages'}) RETURN properties(h) AS p")[0]["p"]
    assert node["not_yet_known"] == ["month_result"] and "month_result" not in node
    link = store.query("MATCH (:Habit {id: 'read-ten-pages'})-[r:SUPPORTS]->(g:Goal) RETURN r.reason AS why")
    assert link == [{"why": "Reading is the work."}]


def test_an_unknown_id_is_refused_with_the_candidates_in_words(store):
    a_centre(store)
    with pytest.raises(mod("ops").NotFound) as refused:
        save(store, {"id": "no-such-thing", "fields": {"title": "x"}})
    assert refused.value.detail["candidates"][0]["id"] == "pass-the-bar-exam"


def test_an_ai_cannot_take_the_centre_from_the_goal_that_holds_it(store):
    a_centre(store)
    body = {
        "type": "Goal",
        "fields": {"title": "Learn Spanish", "role": "centre", "told_as": "In my own words"},
    }
    with pytest.raises(mod("ops").Refused) as refused:
        save(store, body, AI)
    assert refused.value.rule == "the_main_goal_changes_in_the_app"
    assert save(store, body, PAGE)["ok"]


def test_a_goal_around_the_centre_supports_it_with_its_reason(store):
    a_centre(store)
    save(store, {"type": "Goal", "fields": {"title": "Learn Spanish", "role": "pillar"}, "reason": "A skill I want."})
    link = store.query("MATCH (:Goal {id: 'learn-spanish'})-[r:SUPPORTS]->(g:Goal) RETURN g.id AS to, r.reason AS why")
    assert link == [{"to": "pass-the-bar-exam", "why": "A skill I want."}]


def test_an_ai_cannot_move_a_node_to_another_parent(store):
    a_centre(store)
    save(
        store,
        {"type": "Milestone", "under": "pass-the-bar-exam", "fields": {"title": "Mock exam", "test_of_done": "x"}},
    )
    save(store, {"type": "Step", "under": "pass-the-bar-exam", "fields": {"title": "Book the room"}})
    with pytest.raises(mod("ops").Refused) as refused:
        save(store, {"id": "book-the-room", "under": "mock-exam"}, AI)
    assert refused.value.rule == "a_things_goal_changes_in_the_app"
    assert save(store, {"id": "book-the-room", "under": "mock-exam"}, PAGE)["ok"] is True


def last_event(store):
    return store.query("MATCH (e:Event) RETURN e.id AS id ORDER BY e.seq DESC LIMIT 1")[0]["id"]


def a_whole_centre(store):
    save(
        store,
        {
            "type": "Goal",
            "fields": {
                "title": "Pass the bar exam",
                "role": "centre",
                "told_as": "In my own words",
                "target_date": "2027-03-01",
                "test_of_done": "A pass letter",
            },
        },
    )


def test_after_the_setup_an_ai_save_is_kept_at_once_and_history_can_undo_it(store):
    a_whole_centre(store)
    store.query("MATCH (s:Settings) SET s.setup_complete_on = '2026-12-05' RETURN s.key AS k")
    save(
        store,
        {
            "type": "Milestone",
            "under": "pass-the-bar-exam",
            "reason": "It is the proof.",
            "fields": {"title": "Mock exam", "test_of_done": "A score above 70", "target_date": "2027-01-10"},
        },
        AI,
    )
    assert store.query("MATCH (n:Node:Milestone {id: 'mock-exam'}) RETURN count(n) AS n") == [{"n": 1}]
    undone = mod("ops.record").reverse_event(
        store, {"event_id": last_event(store), "idempotency_key": "undo-1"}, actor="person", via="web"
    )
    assert undone["ok"]
    assert store.query("MATCH (n:Milestone {id: 'mock-exam'}) RETURN n.archived_at IS NOT NULL AS gone") == [
        {"gone": True}
    ]


def test_a_correction_of_a_kept_node_is_one_event_that_history_restores(store):
    a_whole_centre(store)
    store.query("MATCH (s:Settings) SET s.setup_complete_on = '2026-12-05' RETURN s.key AS k")
    save(store, {"id": "pass-the-bar-exam", "fields": {"test_of_done": "A pass letter and a licence"}}, AI)
    mod("ops.record").reverse_event(
        store, {"event_id": last_event(store), "idempotency_key": "undo-1"}, actor="person", via="web"
    )
    assert store.query("MATCH (n:Goal {id: 'pass-the-bar-exam'}) RETURN n.test_of_done AS t") == [
        {"t": "A pass letter"}
    ]


def test_a_square_in_the_body_goes_to_the_link_of_a_goal(store):
    a_centre(store)
    save(
        store,
        {
            "type": "Goal",
            "fields": {"title": "Learn Spanish", "role": "pillar"},
            "reason": "A skill",
            "square": "top right",
        },
    )
    assert store.query("MATCH (:Goal {id: 'learn-spanish'})-[r:SUPPORTS]->() RETURN r.position AS p") == [{"p": 3}]


def test_an_id_is_never_stored_as_the_title(store):
    a_centre(store)
    save(store, {"type": "Goal", "fields": {"title": "Learn Spanish", "role": "pillar"}})
    with pytest.raises(mod("ops").Refused):
        save(store, {"id": "learn-spanish", "fields": {"title": "pass-the-bar-exam"}}, AI)


def test_what_an_ai_saved_carries_ai_suggested(store):
    save(
        store,
        {
            "type": "Goal",
            "fields": {
                "title": "Pass the bar exam",
                "role": "centre",
                "told_as": "In my own words",
                "target_date": "2027-03-01",
                "test_of_done": "A pass letter",
            },
        },
        AI,
    )
    assert store.query("MATCH (n:Node:Goal) RETURN n.ai_suggested AS a") == [{"a": True}]


def test_the_settings_door_updates_the_one_record(store):
    save(
        store,
        {
            "type": "Goal",
            "fields": {"title": "x goal", "role": "centre", "told_as": "In my own words"},
        },
    )  # the first save makes the Settings
    out = save(store, {"id": "settings", "fields": {"daily_time": "thirty minutes"}}, AI)["result"]
    assert out["node"]["id"] == "settings"
    assert store.query("MATCH (s:Settings) RETURN s.daily_time AS t") == [{"t": "thirty minutes"}]


def test_a_pasted_block_runs_as_ordinary_saves(store):
    text = 'Here you go:\n```json\n{"saves": [{"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre", "told_as": "In my own words"}}, {"type": "Habit", "under": "$1", "fields": {"title": "Read ten pages"},}]}\n```'
    out = mod("ops.paste").paste_answer(store, {"text": text}, **PAGE)["result"]
    assert len(out["saved"]) == 2 and out["refused"] is None and out["repairs"]
    assert store.query("MATCH (:Habit {id: 'read-ten-pages'})-[:SUPPORTS]->(g:Goal) RETURN g.id AS g") == [
        {"g": "pass-the-bar-exam"}
    ]
    assert mod("ops.paste").read_paste_prompt(store, {}, **PAGE)["result"]["prompt"]


def test_the_review_day_goes_to_the_weekly_review_habit_and_is_not_stored_on_settings(store):
    a_whole_centre(store)
    store.query("MATCH (s:Settings) SET s.setup_complete_on = '2026-12-05' RETURN s.key AS k")
    save(store, {"id": "settings", "field": "review_weekday", "value": "friday"}, AI)
    assert store.query("MATCH (s:Settings) RETURN s.review_weekday AS d") == [{"d": None}]
    habit = store.query("MATCH (h:Habit {role: 'weekly_review'}) RETURN h.schedule_weekdays AS d")
    assert habit == [{"d": ["friday"]}]
    with pytest.raises(mod("ops").NotFound):
        save(store, {"id": "no-such-thing", "fields": {"title": "x"}})


def test_the_settings_door_takes_the_first_day_settings(store):
    store.query(
        "CREATE (s:Settings {key: 'settings', time_zone: 'Europe/London', day_start: '04:00'}) RETURN s.key AS k"
    )
    save(
        store,
        {
            "id": "settings",
            "fields": {"grid_time_and_place": "after breakfast, at the desk", "worst_day_note": "keep it small"},
        },
    )
    row = store.query("MATCH (s:Settings) RETURN s.grid_time_and_place AS g, s.worst_day_note AS n")
    assert row == [{"g": "after breakfast, at the desk", "n": "keep it small"}]


def test_saved_never_says_a_code_name(store):
    a_centre(store)
    out = save(
        store,
        {"type": "Habit", "under": "pass-the-bar-exam", "fields": {"title": "Read ten pages", "schedule": "daily"}},
    )
    store.query("MATCH (h:Habit) SET h.role = 'monthly_revision' RETURN h.id AS i")
    out = save(store, {"id": "read-ten-pages", "fields": {"minimum": "One page"}})["result"]["saved"]
    assert "_" not in out


def test_the_first_words_of_a_goal_are_never_replaced(store):
    a_centre(store)
    save(
        store,
        {
            "type": "Goal",
            "fields": {"title": "Run", "role": "pillar", "told_as": "Run a half marathon"},
            "reason": "Health",
        },
    )
    save(store, {"id": "run", "fields": {"told_as": "Run it in under two hours"}})
    saved = store.query("MATCH (n:Goal {id: 'run'}) RETURN n.told_as AS t")[0]["t"]
    assert saved.startswith("Run a half marathon") and "under two hours" in saved


def test_a_square_saved_on_an_existing_step_sets_its_link_and_a_taken_square_is_refused(store):
    a_centre(store)
    save(store, {"type": "Goal", "fields": {"title": "Learn Spanish", "role": "pillar"}, "reason": "A skill"})
    for name in ("Read daily", "Talk weekly"):
        save(store, {"type": "Step", "fields": {"title": name}, "under": "learn-spanish", "reason": "Practice"})
    save(store, {"id": "read-daily", "square": "top right"})
    assert store.query("MATCH (:Step {id: 'read-daily'})-[r:SUPPORTS]->() RETURN r.position AS p") == [{"p": 3}]
    with pytest.raises(Exception) as err:
        save(store, {"id": "talk-weekly", "square": "top right"})
    assert getattr(err.value, "rule", "") == "one_node_per_position_under_a_parent"


def test_a_predecessor_id_names_an_existing_goal_and_is_not_taken_for_words(store):
    a_centre(store)
    save(
        store,
        {
            "type": "Goal",
            "fields": {
                "title": "Learn Spanish",
                "role": "later",
                "target_date": "2028-01",
                "predecessor_id": "pass-the-bar-exam",
            },
        },
    )
    with pytest.raises(Exception) as err:
        save(
            store,
            {
                "type": "Goal",
                "fields": {
                    "title": "Learn French",
                    "role": "later",
                    "target_date": "2028-01",
                    "predecessor_id": "nothing-here",
                },
            },
        )
    assert getattr(err.value, "rule", "") == "this_needs_more_before_it_is_saved"


def test_a_refusal_the_page_shows_is_one_plain_sentence_with_no_field_name(store):
    a_centre(store)
    with pytest.raises(Exception) as err:
        save(
            store,
            {"type": "Goal", "fields": {"title": "Run", "role": "pillar", "habits_choice": "x", "nonsense_field": "y"}},
        )
    assert not re.search(r"[a-z]+_[a-z_]+", err.value.message), err.value.message
    assert err.value.message.count("Say it again") == 1


def test_the_refusal_names_the_button_the_page_shows(store):
    a_centre(store)
    save(store, {"type": "Goal", "fields": {"title": "Run", "role": "pillar"}, "reason": "Health"})
    with pytest.raises(Exception) as err:
        save(store, {"id": "run", "fields": {"role": "centre"}}, AI)
    button = re.search(
        r'mainGoal: "([^"]+)"', (Path(mod("ops").__file__).parents[1] / "web/static/js/setup.js").read_text()
    )
    assert button and button.group(1) in err.value.message


def test_on_the_dated_line_path_the_centre_cannot_leave_its_date_or_test_unknown(store):
    a_centre(store)  # the first save makes the Settings
    save(store, {"id": "settings", "fields": {"path": "direction_and_dated_line"}})
    for field in ("target_date", "test_of_done"):
        with pytest.raises(Exception) as err:
            save(
                store,
                {
                    "type": "Goal",
                    "fields": {"title": "Move to Lyon", "role": "centre", field: "Not yet known"},
                },
            )
        assert getattr(err.value, "rule", "") == "this_needs_more_before_it_is_saved"


def test_read_setup_opens_with_what_is_left_and_the_words_to_ask(store):
    from intendora.mcp import setup_tools

    a_centre(store)
    from intendora.ops import connections

    # GR31: a connection that is not on record cannot save, so the AI that reads is a real, approved one
    made = connections.connect_ai(store, {"name": "ChatGPT", "read_only": False}, actor="person", via="web")["result"]
    who = {"actor": "agent:chatgpt", "via": f"ai:{made['connection']['id']}", "connection": made["connection"]["id"]}
    out = setup_tools.read_setup(store, who)
    assert next(iter(out)) == "start"
    language = (
        "Speak the person's language from the first question: when they write in another language, say every question and every line "
        "handed to you in their language, translated faithfully with nothing added or left out, and save their words exactly as they typed them."
    )
    assert out["start"].startswith(language)
    assert out["start"].removeprefix(language).lstrip().startswith("Not finished yet. Still to do: ")
    assert (
        mod("ops.setup_needs").FREE_LINE in out["start"]
    )  # an AI is handed the stance and the picture, not a script to recite
    assert out["next"]["say"] not in out["start"]


def test_two_centre_moves_in_a_row_keep_every_earlier_reason(store):
    a_centre(store)
    save(store, {"type": "Goal", "fields": {"title": "Learn Spanish", "role": "pillar"}, "reason": "A skill I want."})
    save(store, {"type": "Goal", "fields": {"title": "Run a half marathon", "role": "pillar"}, "reason": "My health."})
    save(store, {"id": "run-a-half-marathon", "fields": {"role": "centre"}})
    save(store, {"id": "learn-spanish", "fields": {"role": "centre"}})
    was = store.query("MATCH (n:Goal {id: 'learn-spanish'}) RETURN n.reason_was AS w")[0]["w"]
    assert "A skill I want." in was
    assert "My health." in store.query("MATCH (n:Goal {id: 'run-a-half-marathon'}) RETURN n.reason_was AS w")[0]["w"]


def test_a_skipped_schedule_and_target_stay_unknown_and_a_given_one_is_the_one_the_grid_reads(store):
    a_centre(store)
    save(store, {"type": "Goal", "fields": {"title": "Run", "role": "pillar"}, "reason": "Health"})
    save(
        store,
        {
            "type": "Habit",
            "fields": {"title": "Read", "minimum": "One page"},
            "under": "run",
            "reason": "Calm",
        },
    )
    row = store.query("MATCH (h:Habit {id: 'read'}) RETURN h.schedule_kind AS k, h.daily_target AS t")[0]
    assert row == {"k": None, "t": 1}  # a number of times is the loader's one; the days are never defaulted
    save(store, {"id": "read", "fields": {"schedule": "monday and friday"}})
    row = store.query("MATCH (h:Habit {id: 'read'}) RETURN h.schedule_kind AS k, h.schedule_weekdays AS d")[0]
    assert row == {"k": "weekdays", "d": ["monday", "friday"]}


def test_the_person_can_move_a_kept_centre_and_an_ai_is_told_to_ask_them(store):
    save(
        store,
        {
            "type": "Goal",
            "fields": {
                "title": "Pass the bar exam",
                "role": "centre",
                "told_as": "In my own words",
                "target_date": "2027-06",
                "test_of_done": "The result letter",
            },
        },
    )
    save(store, {"type": "Goal", "fields": {"title": "Fix the van", "role": "pillar"}, "reason": "It carries me"})
    with pytest.raises(Exception) as err:
        save(store, {"id": "fix-the-van", "fields": {"role": "centre"}}, AI)
    assert err.value.message == "Ask them to tap Make this the main goal on Fix the van in Intendora."
    save(store, {"id": "fix-the-van", "fields": {"role": "centre"}})
    assert store.query("MATCH (g:Goal) WHERE g.role = 'centre' RETURN g.id AS id") == [{"id": "fix-the-van"}]
    assert store.query("MATCH (g:Goal {id: 'pass-the-bar-exam'}) RETURN g.role AS r") == [{"r": "pillar"}]


def test_a_ring_goal_may_be_saved_under_a_draft_centre_and_the_refusal_never_says_none(store):
    a_centre(store)
    save(
        store,
        {
            "type": "Goal",
            "fields": {"title": "Fix the van", "role": "pillar"},
            "under": "pass-the-bar-exam",
            "reason": "It carries me",
        },
        AI,
    )
    assert store.query("MATCH (:Goal {id: 'fix-the-van'})-[r:SUPPORTS]->(c:Goal) RETURN c.id AS c") == [
        {"c": "pass-the-bar-exam"}
    ]
    with pytest.raises(Exception) as err:
        save(store, {"type": "Habit", "fields": {"title": "Read", "minimum": "One page"}})
    assert "none" not in err.value.message


def test_appended_words_are_set_apart_and_words_that_hold_the_old_ones_do_not_repeat_them(store):
    a_centre(store)
    save(
        store,
        {
            "type": "Goal",
            "fields": {"title": "Run", "role": "pillar", "told_as": "The engineer I was."},
            "reason": "Health",
        },
    )
    save(store, {"id": "run", "fields": {"told_as": "The engineer I was. And on Friday I can name one thing."}})
    assert store.query("MATCH (n:Goal {id: 'run'}) RETURN n.told_as AS t") == [
        {"t": "The engineer I was. And on Friday I can name one thing."}
    ]
    save(store, {"id": "run", "fields": {"told_as": "Honestly? Stop drowning."}})
    assert store.query("MATCH (n:Goal {id: 'run'}) RETURN n.told_as AS t")[0]["t"].endswith(
        " · Honestly? Stop drowning."
    )


def test_an_id_is_four_words_of_the_title_at_most(store):
    a_centre(store)
    out = save(
        store,
        {
            "type": "Goal",
            "fields": {"title": "Tell Joan yes I will join the committee in April", "role": "pillar"},
            "reason": "x",
        },
    )
    assert out["result"]["node"]["id"] == "tell-joan-yes-i"


def test_a_note_is_its_words_alone_with_no_node_label_no_status_and_no_parent(store):
    a_centre(store)
    out = save(store, {"type": "Note", "fields": {"title": "Honestly? I want to stop drowning."}}, AI)
    note = out["result"]["node"]["id"]
    assert store.query(
        "MATCH (n:Note {id: $id}) RETURN n.title AS t, n.status AS s, 'Node' IN labels(n) AS node", {"id": note}
    ) == [{"t": "Honestly? I want to stop drowning.", "s": None, "node": False}]
    with pytest.raises(Exception) as err:
        save(store, {"type": "Note", "fields": {"title": "x"}, "under": "pass-the-bar-exam"})
    assert getattr(err.value, "rule", "") == "a_note_sits_under_nothing"
    with pytest.raises(Exception) as err:
        mod("ops.setup_save").remove(store, {"id": note}, **AI)
    assert getattr(err.value, "rule", "") == "a_note_is_never_erased_by_an_ai"
    with pytest.raises(mod("ops").OpError):
        save(store, {"type": "Note", "fields": {"title": ""}})


def test_a_goal_set_aside_without_a_date_is_kept_as_a_note(store):
    a_centre(store)
    out = save(store, {"type": "Goal", "fields": {"title": "Learn the cello", "role": "later"}})
    assert out["result"]["node"]["type"] == "Note"
    assert store.query("MATCH (g:Goal {role: 'later'}) RETURN count(g) AS n") == [{"n": 0}]
    save(store, {"type": "Goal", "fields": {"title": "Learn French", "role": "later", "target_date": "2028-01"}})
    assert store.query("MATCH (g:Goal {role: 'later'}) RETURN count(g) AS n") == [{"n": 1}]
