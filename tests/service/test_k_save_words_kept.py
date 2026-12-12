"""GR20 and K1 through the AI door: a ninth ring goal is refused in plain words and can be saved for later; an unknown field is refused by name and nothing is written, no note from the refused words either.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_k_save_words_kept.py
"""

from support_g_world import refusal_of

CENTRE = {"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}}


def notes(world):
    return [r["title"] for r in world.store.query("MATCH (n:Note) RETURN n.title AS title ORDER BY n.title")]


def ring_of_eight(world):
    world.ai(CENTRE)
    for n in range(1, 9):
        world.ai({"type": "Goal", "fields": {"title": f"Ring goal {n}", "role": "pillar"}, "reason": f"It helps {n}"})


def test_a_ninth_ring_goal_is_refused_in_plain_words_and_saves_for_later(world):
    ring_of_eight(world)
    ninth = {"type": "Goal", "fields": {"title": "The ninth goal", "role": "pillar"}, "reason": "Because"}
    refusal = refusal_of(world.ai, ninth)
    assert refusal.rule == "the_ring_has_eight_squares"
    words = f"{refusal.message} {refusal.fix}"
    assert "eight squares" in words and "for later" in words and "swap" in words
    assert world.store.query("MATCH (g:Goal {title: 'The ninth goal'}) RETURN g.id AS id") == [], "nothing was stored"
    world.ai({"type": "Goal", "fields": {"title": "The ninth goal", "role": "later", "target_date": "2028-01"}})
    assert world.store.query("MATCH (g:Goal {title: 'The ninth goal'}) RETURN g.role AS role") == [{"role": "later"}]


def test_the_eighth_ring_goal_is_saved(world):
    ring_of_eight(world)
    count = world.store.query("MATCH (g:Goal {role: 'pillar'}) RETURN count(g) AS n")[0]["n"]
    assert count == 8


def test_an_unknown_field_is_refused_by_name_and_writes_nothing(world):
    world.ai(CENTRE)
    ring = world.ai({"type": "Goal", "fields": {"title": "Fix the van", "role": "pillar"}, "reason": "It carries me"})
    ring_id = ring["result"]["node"]["id"]
    refusal = refusal_of(world.ai, {"id": ring_id, "fields": {"favourite_colour": "Blue, like the sea"}})
    assert refusal.rule == "an_unknown_field_is_refused"
    assert "favourite_colour" in refusal.message
    assert "Nothing was saved" in refusal.fix
    assert notes(world) == [], "a refused save writes nothing, not even a note from its words"
