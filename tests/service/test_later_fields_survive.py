"""The later answers (flat fields on a node) are not lost by a grid-file reload, a backup and its restore, or the export."""

from datetime import UTC, datetime

from conftest import mini_grid, mod

AT = datetime(2026, 12, 9, 3, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 9, 4, 0, tzinfo=UTC)
ON = {
    "g-a": {
        "look_back_closest_done": "ran a 10k", "look_back_still_possible": "quite_possible", "purpose_for_others_counted": "my sister",
        "sentence_for_others": "she sleeps", "floor": "walk", "stretch": "run", "habits_choice": "start_with_fewer", "parked_reason": "later",
    },
    "h-a": {"month_result": "calmer evenings"},
    "s-one": {"decision": "go or no go"},
}  # fmt: skip


def _props(store):
    return {r["id"]: r["props"] for r in store.flushed(lambda tx: tx.query(mod("queries").ALL_NODES))}


def _put(store):
    def work(tx):
        for node_id, extra in ON.items():
            tx.query(mod("queries").UPDATE_NODE, {"id": node_id, "props": {**_props_in(tx)[node_id], **extra}})

    store.flushed(work)


def _props_in(tx):
    return {r["id"]: r["props"] for r in tx.query(mod("queries").ALL_NODES)}


FILE_OWNED = set()  # a reload leaves every setup answer as it is when the file does not list it


def _lost(props, skip=()):
    return sorted(
        f"{i}.{k}" for i, extra in ON.items() for k, v in extra.items() if k not in skip and props[i].get(k) != v
    )


def test_a_grid_file_reload_keeps_the_later_fields(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    try:
        mod("loader").load_grid(s, mini_grid(), now=AT)
        _put(s)
        mod("loader").load_grid(s, mini_grid(), now=LATER)
        assert _lost(_props(s), FILE_OWNED) == []
        exported = {n["id"]: n["props"] for n in mod("ops.backup").export_all(s)["nodes"]}
        assert _lost(exported, FILE_OWNED) == []
    finally:
        s.close()


def test_a_restored_backup_keeps_the_later_fields(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    try:
        mod("loader").load_grid(s, mini_grid(), now=AT)
        _put(s)
        out = mod("ops.backup").backup(s, tmp_path / "b", now=AT)
    finally:
        s.close()
    mod("ops.backup").restore(out["path"], tmp_path / "r", now=LATER)
    fresh = mod("store").open_store(str(tmp_path / "r"))
    try:
        assert _lost(_props(fresh)) == []
    finally:
        fresh.close()


def test_the_review_day_makes_two_review_habits_once_and_a_new_day_moves_the_weekly_one(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    try:
        mod("loader").load_grid(s, mini_grid(), now=AT)
        for day in ("tuesday", "friday"):

            def work(tx, ctx, _before, day=day):
                tx.query("MATCH (g:Node:Goal {id: 'g-centre'}) SET g.role = 'centre' RETURN g.id AS id")
                mod("ops.setup_effects").after_save(
                    tx, ctx, {"type": "Settings", "review_weekday": day, "reviews_offered": "yes"}, {}
                )
                return {"ok": True}, []

            mod("ops.run").write(
                s, actor="person", via="web", op="test", idempotency_key=f"k-{day}", command={}, work=work, now=AT
            )
        habits = {r["props"]["role"]: r["props"] for r in s.flushed(lambda tx: tx.query(mod("queries").ROLE_HABITS))}
        assert sorted(habits) == ["monthly_revision", "weekly_review"]
        assert habits["weekly_review"]["schedule_weekdays"] == ["friday"]
    finally:
        s.close()


def test_saving_obstacle_plans_on_the_centre_writes_them_as_plans_and_not_as_a_property(tmp_path):
    s = mod("store").open_store(str(tmp_path / "s"))
    plans = [{"when": "I am tired", "i_will": "walk ten minutes"}, {"when": "it rains", "i_will": "stretch indoors"}]
    try:
        mod("loader").load_grid(s, mini_grid(), now=AT)
        out = mod("ops.setup_save").save(
            s, {"id": "g-centre", "fields": {"obstacles": plans}}, actor="person", via="web", now=AT
        )
        assert out["result"]["node"]["id"] == "g-centre"
        assert s.flushed(lambda tx: mod("ops.obstacles").plans_of(tx.query, "g-centre")) == plans
        assert "obstacles" not in _props(s)["g-centre"]
    finally:
        s.close()
