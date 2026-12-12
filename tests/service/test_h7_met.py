"""What the person has met is one list in the store (Settings `met`), read by every AI and every device.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_h7_met.py -q -p no:cacheprovider
"""

import pytest
from support_g_world import World, refusal_of
from support_setup_end import WEDNESDAY

from conftest import mod

CENTRE = {"title": "Row across the lake", "role": "centre", "test_of_done": "The boat touches the far jetty"}
PAGE = {"actor": "person", "via": "web"}


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    yield made
    made.close()


def centre(world):
    return world.ai({"type": "Goal", "fields": CENTRE})["result"]["node"]["id"]


def met_of_setup(world):
    return world.needs("ai")["guide"]["for_you"]["met"]


def met_of_day(world):
    return mod("ops.day").read_day(world.store, now=WEDNESDAY)["header"]["met"]


def note_met(world, targets):
    world.set_setting("palette", "ember")  # the Settings record a loaded store always holds
    body = {"what": "met", "targets": targets, "idempotency_key": f"k-{'-'.join(targets)}"}
    return mod("ops.shown").note_shown(world.store, body, now=WEDNESDAY, **PAGE)


def test_a_fresh_store_has_met_nothing(world):
    assert met_of_setup(world) == []
    assert world.state()["settings"].get("met") in (None, [])


def test_the_first_step_saved_by_an_ai_is_met(world):
    root = centre(world)
    world.ai({"type": "Step", "under": root, "fields": {"title": "Sand the oars"}, "reason": "A smooth oar lasts"})
    assert "step" in met_of_setup(world)


def test_a_second_connection_reads_the_same_list(world):
    root = centre(world)
    world.ai({"type": "Step", "under": root, "fields": {"title": "Sand the oars"}, "reason": "A smooth oar lasts"})
    first = met_of_setup(world)
    world.new_connection("Another chat")
    assert met_of_setup(world) == first != []


def test_a_node_made_by_create_node_is_met_and_a_pillar_is_met_as_a_pillar(world):
    root = centre(world)
    create = mod("ops.nodes").create_node
    create(
        world.store,
        {
            "type": "Goal",
            "title": "The boat",
            "parent_id": root,
            "position": 2,
            "reason": "It floats",
            "idempotency_key": "k-pillar",
        },
        now=WEDNESDAY,
        **PAGE,
    )
    assert "pillar" in met_of_setup(world)
    create(
        world.store,
        {
            "type": "Habit",
            "title": "Row ten minutes",
            "parent_id": root,
            "position": 3,
            "reason": "Arms",
            "idempotency_key": "k-habit",
        },
        now=WEDNESDAY,
        **PAGE,
    )
    assert {"pillar", "habit"} <= set(met_of_setup(world))


def test_a_press_noted_by_the_page_is_kept_once(world):
    note_met(world, ["done", "kind:step"])
    assert met_of_setup(world) == ["done", "kind:step"]
    events = world.events()
    note_met(world, ["done", "kind:step"])
    assert world.events() == events
    assert met_of_setup(world) == ["done", "kind:step"]


def test_the_days_header_carries_the_same_list(world):
    note_met(world, ["whole_board"])
    assert met_of_day(world) == ["whole_board"]


def test_an_unknown_key_is_refused(world):
    refusal_of(note_met, world, ["the_whole_page"])
    refusal_of(note_met, world, ["kind:nonsense"])
    assert met_of_setup(world) == []
