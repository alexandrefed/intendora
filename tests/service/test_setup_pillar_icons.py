"""A pillar carries an icon of its own, chosen by the AI from the app's own list; the target stays the main goal's.

Run: lockf -k /tmp/intendora-mac-tests.lock env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_setup_pillar_icons.py

  1. an AI save of a pillar may carry `fields.icon`, one name of the page's icon list (never the kinds' and states' own, nor the target), and the node keeps it;
  2. a name that is not on the list is refused, with the names listed in the refusal;
  3. while a pillar has no icon the AI is told once to give it one; once every pillar has one the line is gone.
"""

from support_g_world import refusal_of

CENTRE = {"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}}


def pillar(world, icon=None):
    fields = {"title": "Fitness", "role": "pillar", **({"icon": icon} if icon else {})}
    return world.ai({"type": "Goal", "fields": fields, "reason": "It carries the run"})


def reminders(world):
    return " ".join(world.needs()["guide"]["for_you"].get("reminders") or [])


def test_a_pillar_keeps_the_icon_the_ai_chose(world):
    world.ai(CENTRE)
    pillar(world, "barbell")
    assert world.store.query("MATCH (g:Goal {title: 'Fitness'}) RETURN g.icon AS icon") == [{"icon": "barbell"}]


def test_a_name_off_the_list_is_refused_and_the_list_is_in_the_refusal(world):
    world.ai(CENTRE)
    for bad in ("target", "repeat", "not-an-icon"):
        refusal = refusal_of(
            world.ai,
            {"type": "Goal", "fields": {"title": "Fitness", "role": "pillar", "icon": bad}, "reason": "It helps"},
        )
        assert "barbell" in f"{refusal.message} {refusal.fix} {refusal.detail}", bad


def test_the_ai_is_told_once_to_give_each_pillar_an_icon_until_each_has_one(world):
    world.ai(CENTRE)
    pillar(world)
    assert "icon" in reminders(world)
    node_id = world.store.query("MATCH (g:Goal {title: 'Fitness'}) RETURN g.id AS id")[0]["id"]
    world.ai({"id": node_id, "fields": {"icon": "barbell"}})
    assert "Give each pillar an icon" not in reminders(world)
