"""GR12, the save side: a goal for later without a real date keeps every word as a note, a note with a wrong `answers` id is still saved, a refusal names a
choice in the person's words, and a rule says "a whole number". (The Not yet known reason is in test_k_nokeep.py, check 2.)"""

from conftest import mod


def notes(world):
    return [r["t"] for r in world.store.query("MATCH (n:Note) RETURN n.title AS t")]


def test_a_goal_for_later_with_not_yet_known_as_its_date_becomes_a_note_holding_every_word(world):
    out = world.ai(
        {
            "type": "Goal",
            "fields": {
                "title": "Learn Spanish",
                "role": "later",
                "target_date": "Not yet known",
                "test_of_done": "hold a chat",
            },
        }
    )
    assert out["ok"] is True
    (title,) = notes(world)
    assert "Learn Spanish" in title and "hold a chat" in title and "Not yet known" in title, title
    assert world.store.query("MATCH (g:Goal) RETURN g.id AS id") == []


def test_a_goal_for_later_with_a_real_date_stays_a_goal(world):
    world.ai({"type": "Goal", "fields": {"title": "Learn Spanish", "role": "later", "target_date": "2027-09"}})
    assert notes(world) == []
    assert world.store.query("MATCH (g:Goal {role: 'later'}) RETURN g.id AS id")


def test_a_note_with_a_wrong_answers_id_is_saved_without_the_link_and_a_right_one_is_linked(world):
    out = world.ai({"type": "Note", "fields": {"title": "Maybe the cello"}, "answers": "no-such-question"})
    assert out["ok"] is True
    assert world.store.query("MATCH (:Note)-[r:ANSWERS]->() RETURN r") == []
    key = world.store.query("MATCH (g:GuideQuestion) RETURN g.key AS k LIMIT 1")[0]["k"]
    world.ai({"type": "Note", "fields": {"title": "Maybe the piano"}, "answers": key})
    assert world.store.query(
        "MATCH (:Note {title: 'Maybe the piano'})-[:ANSWERS]->(g:GuideQuestion) RETURN g.key AS k"
    ) == [{"k": key}]


def test_a_refused_choice_names_each_choice_in_plain_words_and_the_path_by_its_guide_names(world):
    schema = mod("ops.setup_schema")
    named = next(
        (name, f)
        for name, row in mod("model").SCHEMA.items()
        for f in row.fields
        if f.kind == "choice" and f.name != "path" and any("_" in c for c in f.choices)
    )
    _, problems = schema.parse(named[0], {named[1].name: "nonsense"})
    reason = problems[0]["reason"]
    assert all("_" not in word for word in reason.split("One of:")[1]), reason
    paths = mod("content").load_script()["paths"]  # the caller passes the guide's Path nodes, read from the graph
    _, problems = schema.parse("Settings", {"path": "nonsense"}, paths)
    reason = problems[0]["reason"]
    names = [p["name"] for p in paths]
    assert all(n in reason for n in names) and "direction_and_dated_line" not in reason, reason


def test_a_whole_number_rule_is_said_as_a_whole_number():
    sentence = mod("ops.rules")._sentence(
        {
            "type": "RELATIONSHIP_PROPERTY_TYPE",
            "entityType": "RELATIONSHIP",
            "labelsOrTypes": ["SUPPORTS"],
            "properties": ["position"],
            "propertyType": "INTEGER",
        }
    )
    assert "a whole number" in sentence and "a integer" not in sentence, sentence
