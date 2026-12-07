"""The setup read carries each node's stored words as `fields`, and a save's say-back carries the link's reason. Written by kp for the page that says the person's own words back.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_k_fields_read.py
"""


def test_the_read_holds_each_nodes_stored_words_and_the_links_reason(world):
    centre = world.ai({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}})["result"]["node"][
        "id"
    ]
    world.ai({"id": centre, "fields": {"test_of_done": "The pass letter is on my desk"}})
    ring = world.ai(
        {
            "type": "Goal",
            "fields": {"title": "Learn to steam-bend wood", "role": "pillar"},
            "reason": "It rests my mind",
        }
    )["result"]["node"]["id"]
    nodes = {n["id"]: n for n in world.needs("page")["nodes"]}
    assert nodes[centre]["fields"]["test_of_done"] == "The pass letter is on my desk"
    assert "title" not in nodes[centre]["fields"] and "reason" not in nodes[centre]["fields"]
    assert nodes[ring]["fields"]["reason"] == "It rests my mind"


def test_the_say_back_of_a_save_carries_the_reason(world):
    world.ai({"type": "Goal", "fields": {"title": "Pass the bar exam", "role": "centre"}})
    saved = world.ai(
        {
            "type": "Goal",
            "fields": {"title": "Learn to steam-bend wood", "role": "pillar"},
            "reason": "It rests my mind",
        }
    )["result"]["saved"]
    assert "how it helps Pass the bar exam: It rests my mind" in saved
