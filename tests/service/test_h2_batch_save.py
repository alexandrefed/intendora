"""H2: one save for several things (`items`), the person's own words kept beside a reason (`reason_words`), and a Step with no size says how it is counted.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest -q -p no:cacheprovider tests/service/test_h2_batch_save.py
"""

from support_g_world import refusal_of

from conftest import mod

CENTRE = {"type": "Goal", "fields": {"title": "Run a half marathon", "role": "centre"}}
PILLAR = {"type": "Goal", "fields": {"title": "Strong legs", "role": "pillar"}, "reason": "Legs carry the distance"}


def pillar(world):
    world.ai(CENTRE)
    return world.ai(PILLAR)["result"]["node"]["id"]


def three_steps(pillar_id):
    return [
        {"type": "Step", "under": pillar_id, "fields": {"title": f"Step {n}", "minutes": 15}, "reason": f"Reason {n}"}
        for n in (1, 2, 3)
    ]


def links(world):
    rows = world.store.query("MATCH (a)-[r:SUPPORTS]->(b) RETURN a.title AS title, properties(r) AS p ORDER BY a.title")
    return {r["title"]: r["p"] for r in rows}


def test_a_batch_of_three_new_steps_lands_whole_with_one_read_back_each(world):
    pid = pillar(world)
    out = world.ai({"items": three_steps(pid)})["result"]
    assert len(out["saved"]) == 3 and len(out["nodes"]) == 3
    assert [n["title"] for n in out["nodes"]] == ["Step 1", "Step 2", "Step 3"]
    assert "next" in out
    held = links(world)
    assert [held[f"Step {n}"]["reason"] for n in (1, 2, 3)] == ["Reason 1", "Reason 2", "Reason 3"]


def test_a_batch_whose_third_item_lacks_its_place_writes_nothing_and_names_the_item(world):
    pid = pillar(world)
    items = three_steps(pid)
    del items[2]["under"]
    before = world.count_nodes()
    refusal = refusal_of(world.ai, {"items": items})
    assert refusal.message.startswith("Item 3: ")
    assert world.count_nodes() == before, "the first two were not kept"


def test_a_batch_of_reasons_for_three_waiting_items_clears_their_wait(world):
    pid = pillar(world)
    ids = [
        world.ai({"type": "Step", "under": pid, "fields": {"title": f"Wait {n}", "minutes": 5}})["result"]["node"]["id"]
        for n in (1, 2, 3)
    ]
    assert all(world.node(i).get("waits_for_id") for i in ids)
    world.ai({"items": [{"id": i, "reason": f"It matters {n}"} for n, i in enumerate(ids, 1)]})
    assert not any(world.node(i).get("waits_for_id") for i in ids)
    assert [links(world)[f"Wait {n}"]["reason"] for n in (1, 2, 3)] == ["It matters 1", "It matters 2", "It matters 3"]


def test_reason_words_are_kept_on_the_link_when_they_differ_and_not_when_equal(world):
    pid = pillar(world)
    world.ai(
        {
            "items": [
                {
                    "type": "Step",
                    "under": pid,
                    "fields": {"title": "Differs", "minutes": 5},
                    "reason": "It builds strength",
                    "reason_words": "I want to not get hurt",
                },
                {
                    "type": "Step",
                    "under": pid,
                    "fields": {"title": "Same", "minutes": 5},
                    "reason": "Same words",
                    "reason_words": "Same words",
                },
            ]
        }
    )
    held = links(world)
    assert held["Differs"]["reason_words"] == "I want to not get hurt"
    assert "reason_words" not in held["Same"]


def test_reason_words_are_kept_when_a_waiting_item_gets_its_reason(world):
    pid = pillar(world)
    sid = world.ai({"type": "Step", "under": pid, "fields": {"title": "Late", "minutes": 5}})["result"]["node"]["id"]
    world.ai({"id": sid, "reason": "It builds strength", "reason_words": "so I stop limping"})
    assert links(world)["Late"]["reason_words"] == "so I stop limping"


def test_a_grid_file_with_reason_words_is_valid_and_loads_them_back(demo, tmp_path):
    link = next(x for x in demo["links"] if x["type"] == "SUPPORTS")
    link["reason_words"] = "in my own words"
    assert mod("gridfile").validate(demo) == []
    store = mod("store").open_store(str(tmp_path / "store"))
    mod("schema").ensure(store)
    mod("loader").load_grid(store, demo)
    row = store.query(
        "MATCH (a {id: $f})-[r:SUPPORTS]->(b {id: $t}) RETURN r.reason_words AS w", {"f": link["from"], "t": link["to"]}
    )
    assert row == [{"w": "in my own words"}]
    exported = mod("ops.backup").export_all(store)
    assert any(x["props"].get("reason_words") == "in my own words" for x in exported["links"])
    store.close()


def test_a_step_saved_without_minutes_reads_back_how_it_is_counted(world):
    pid = pillar(world)
    said = world.ai({"type": "Step", "under": pid, "fields": {"title": "Stretch"}, "reason": "Loose legs"})["result"][
        "saved"
    ]
    assert "counted as 15 minutes until a size is given" in said
    sized = world.ai({"type": "Step", "under": pid, "fields": {"title": "Jog", "minutes": 30}, "reason": "Pace"})[
        "result"
    ]["saved"]
    assert "counted as" not in sized


def test_the_save_tool_names_items_and_reason_words():
    tool = next(t for t in mod("mcp.setup_tools").TOOLS if t.name == "save")
    props = tool.parameters["properties"]
    assert "items" in props and "reason_words" in props
    assert props["items"]["type"] == "array" and "reason_words" in props["items"]["items"]["properties"]
    assert "items" in mod("mcp.setup_tools").save.__doc__


def test_a_body_with_items_and_another_key_is_refused_by_name(world):
    pid = pillar(world)
    refusal = refusal_of(world.ai, {"items": three_steps(pid), "reason": "Why"})
    assert "'reason'" in refusal.message


def test_more_than_twelve_items_or_a_batch_in_a_batch_is_refused(world):
    pid = pillar(world)
    assert refusal_of(world.ai, {"items": three_steps(pid) * 5})
    assert refusal_of(world.ai, {"items": [{"items": three_steps(pid)}]})
