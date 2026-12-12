"""A title written by an AI is a few whole words for the square, and the person's whole words are kept beside it.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_setup_short_titles.py

The rules (invented words only):
  1. an AI save carries a short title (28 characters at most, no words cut off) and the person's whole words in `fields.title_original`, which the node keeps (and `said`);
  2. a longer title from an AI, or one that ends in a cut ("..." or "…"), is refused with the fix in plain words, before anything is written;
  3. the page and the person are never refused for length, nor the main goal's title and a Note;
  4. whole words that are the short title's own words (case and punctuation aside) are not stored twice;
  5. a change save replaces both; a new short title without whole words leaves no old whole words beside it;
  6. the save's answer reads the whole words back;
  7. the save tool's field list names `title_original`.
"""

from support_g_world import refusal_of

CENTRE = {"type": "Goal", "fields": {"title": "Run a half marathon in the spring", "role": "centre"}}
PILLAR = {"type": "Goal", "fields": {"title": "Fitness", "role": "pillar"}, "reason": "It carries the run"}
SAID = "I want to call the pastry school on Monday morning and ask about the evening classes"
WHOLE = "Call the pastry school"


def a_milestone(world, fields, who="ai"):
    world.ai(CENTRE)
    world.ai(PILLAR)
    body = {
        "type": "Milestone",
        "fields": {"test_of_done": "It is booked", "target_date": "2027-03", **fields},
        "under": _pillar(world),
        "reason": "It starts the habit",
    }
    return getattr(world, who)(body)


def _pillar(world):
    return world.store.query("MATCH (g:Goal {title: 'Fitness'}) RETURN g.id AS id")[0]["id"]


def node_of(world, title):
    return world.store.query("MATCH (n:Milestone {title: $t}) RETURN properties(n) AS p", {"t": title})[0]["p"]


def milestones(world):
    return world.store.query("MATCH (n:Milestone) RETURN count(n) AS n")[0]["n"]


def test_an_ai_save_keeps_the_short_title_and_the_whole_words_beside_it(world):
    made = a_milestone(world, {"title": WHOLE, "title_original": SAID})
    node = node_of(world, WHOLE)
    assert node["title_original"] == SAID and node["said"] == SAID
    assert f"(in their words: {SAID!r})" in made["result"]["saved"]


def test_a_title_over_twenty_eight_characters_from_an_ai_is_refused_in_plain_words(world):
    world.ai(CENTRE)
    world.ai(PILLAR)
    refusal = refusal_of(
        world.ai,
        {
            "type": "Milestone",
            "fields": {"title": "Call the pastry school today ok", "test_of_done": "x", "target_date": "2027-03"},
            "under": _pillar(world),
            "reason": "It starts",
        },
    )
    assert refusal.rule == "a_title_is_a_few_whole_words"
    words = f"{refusal.message} {refusal.fix}"
    assert "28" in words and "title_original" in words
    assert milestones(world) == 0, "nothing was written"


def test_twenty_eight_characters_are_accepted(world):
    title = "Call the pastry school today"  # 28
    assert len(title) == 28
    a_milestone(world, {"title": title})
    assert node_of(world, title)["title"] == title


def test_a_title_that_ends_in_a_cut_is_refused(world):
    world.ai(CENTRE)
    world.ai(PILLAR)
    for cut in ("Call the pastry sch...", "Call the pastry…"):
        refusal = refusal_of(
            world.ai,
            {
                "type": "Milestone",
                "fields": {"title": cut, "test_of_done": "x", "target_date": "2027-03"},
                "under": _pillar(world),
                "reason": "It starts",
            },
        )
        assert refusal.rule == "a_title_is_a_few_whole_words"


def test_the_page_is_never_refused_for_length(world):
    long = "Call the pastry school on Monday morning about the evening classes"
    a_milestone(world, {"title": long}, who="page")
    assert node_of(world, long)["title"] == long


def test_the_main_goal_and_a_note_are_never_refused_for_length(world):
    title = "Run a half marathon in the spring and enjoy every single step of it"
    world.ai({"type": "Goal", "fields": {"title": title, "role": "centre"}})
    assert world.store.query("MATCH (g:Goal {role: 'centre'}) RETURN g.title AS t") == [{"t": title}]
    world.ai({"type": "Note", "fields": {"title": SAID + " " + SAID}})
    assert world.store.query("MATCH (n:Note) RETURN count(n) AS n")[0]["n"] == 1


def test_an_ai_pillar_with_a_long_title_is_refused(world):
    world.ai(CENTRE)
    refusal = refusal_of(
        world.ai,
        {
            "type": "Goal",
            "fields": {"title": "Get really fit and strong for good", "role": "pillar"},
            "reason": "It helps",
        },
    )
    assert refusal.rule == "a_title_is_a_few_whole_words"


def test_whole_words_that_are_the_titles_own_words_are_not_stored_twice(world):
    a_milestone(world, {"title": WHOLE, "title_original": "call the pastry school!"})
    assert "title_original" not in node_of(world, WHOLE)


def test_a_change_replaces_both_and_a_new_title_alone_leaves_no_old_words(world):
    a_milestone(world, {"title": WHOLE, "title_original": SAID})
    node_id = node_of(world, WHOLE)["id"]
    world.ai({"id": node_id, "fields": {"title": "Book the pastry school", "title_original": SAID + " today"}})
    assert node_of(world, "Book the pastry school")["title_original"] == SAID + " today"
    world.ai({"id": node_id, "fields": {"title": "Visit the pastry school"}})
    assert "title_original" not in node_of(world, "Visit the pastry school")


def test_the_save_tool_names_the_whole_words_field():
    from conftest import mod

    assert "title_original" in str(mod("mcp.setup_tools")._FIELDS)
