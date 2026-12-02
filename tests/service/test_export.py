"""Slice 3b: `export_all`, `GET /api/export` and `intendora export`: the weekly copy that does not depend on the database's own
format (FR-39). Written by the tester; the builder never edits tests/.

Pinned about the shape of what an export holds (the brief fixes the eight keys and the lengths, not the inside of an element):
a node or an event is an object with its `id`, and an event with its `seq`, either flat or under `props`. Nothing else is read.
Items marked "derived" are the tester's own reading; "tester's choice" marks a name the brief left open.
"""

import json
import re
from datetime import UTC, date, datetime, timedelta

import pytest
from support_backup_restore_export import (
    FOUR,
    ORIGIN,
    add_raw_events,
    clean_env,  # noqa: F401  (autouse)
    closed_day_store,
    day_store,
    demo_store,
    live_counts,
    names,
    run,
    serving_with,
)
from support_record_and_patch import CLOCK_MON

from conftest import mod

KEYS = {"format", "exported_at", "seq", "nodes", "links", "events", "settings", "drafts", "proposals"}
NAME = re.compile(r"intendora-export-(\d{8})\.json")


def export_of(store):
    return mod("ops.backup").export_all(store)


def field(element, key):
    return element[key] if key in element else element["props"][key]


def today_names():
    """The file names that today's date can give: its UTC and its local form, a day either side of a midnight."""
    now = datetime.now(UTC)
    days = {
        now.date(),
        now.astimezone().date(),
        (now - timedelta(minutes=5)).date(),
        (now + timedelta(minutes=5)).date(),
    }
    return {f"intendora-export-{d:%Y%m%d}.json" for d in days}


# ================================================================ export_all
def test_an_export_has_the_eight_keys_and_the_lengths_the_store_has(tmp_path):
    store = demo_store(tmp_path)  # holds all four kinds of link
    try:
        want = live_counts(store)
        out = export_of(store)
        assert set(out) == KEYS
        assert out["format"] == "intendora-export/1"
        assert (len(out["nodes"]), len(out["links"]), len(out["events"])) == (
            want["nodes"],
            want["links"],
            want["events"],
        )
        assert want["nodes"] > 0 and want["links"] > 0 and want["events"] > 0
        assert out["seq"] == want["seq"] == max(field(e, "seq") for e in out["events"])
        assert out["drafts"] == [] and out["proposals"] == []
        assert isinstance(out["settings"], dict) and out["settings"]["time_zone"] == "Europe/Lisbon"
        stamp = datetime.fromisoformat(out["exported_at"])
        assert abs((datetime.now(UTC) - stamp.astimezone(UTC)).total_seconds()) < 600
        for kind in FOUR:  # every kind of link is in the file: a list of SUPPORTS alone would be shorter
            assert store.query(f"MATCH ()-[r:{kind}]->() RETURN count(r) AS n")[0]["n"] > 0
        assert live_counts(store) == want  # reading everything writes nothing
    finally:
        store.close()


def test_an_export_names_every_node_and_every_event_by_id(tmp_path):
    store = demo_store(tmp_path)
    try:
        out = export_of(store)
        node_ids = {r["id"] for r in store.query("MATCH (n:Node) RETURN n.id AS id")}
        event_ids = {r["id"] for r in store.query("MATCH (e:Event) RETURN e.id AS id")}
        assert {field(n, "id") for n in out["nodes"]} == node_ids
        assert {field(e, "id") for e in out["events"]} == event_ids
        text = json.dumps(out["links"], default=str)
        for from_to in store.query("MATCH (a:Node)-[:SUPPORTS]->(b:Node) RETURN a.id AS a, b.id AS b LIMIT 3"):
            assert from_to["a"] in text and from_to["b"] in text
    finally:
        store.close()


def test_a_draft_in_the_store_is_in_the_export_and_a_store_with_none_has_an_empty_list(tmp_path):
    store = demo_store(tmp_path)
    try:
        assert export_of(store)["drafts"] == []
        store.query("CREATE (d:Draft {key: 'a-draft'}) RETURN d.key AS key")
        out = export_of(store)
        assert len(out["drafts"]) == 1 and "a-draft" in json.dumps(out["drafts"], default=str)
    finally:
        store.close()


def test_an_export_of_a_store_with_nothing_in_it_has_empty_lists_and_an_object_for_settings(tmp_path):
    store = mod("store").open_store(str(tmp_path / "empty"))
    try:
        mod("schema").ensure(store)
        out = export_of(store)
        assert set(out) == KEYS
        for key in ("nodes", "links", "events", "drafts", "proposals"):
            assert out[key] == [], key
        assert isinstance(out["settings"], dict)
    finally:
        store.close()


@pytest.mark.parametrize("total", [4999, 5000, 5001, 10001])
def test_events_are_all_there_once_each_and_in_order_across_the_pages_of_5000(tmp_path, total):
    store = day_store(tmp_path)
    try:
        add_raw_events(store, total - live_counts(store)["events"])
        assert live_counts(store)["events"] == total
        out = export_of(store)
        seqs = [field(e, "seq") for e in out["events"]]
        assert len(seqs) == total and seqs == sorted(set(seqs)), "events are missing, doubled or out of order"
        assert seqs == [r["seq"] for r in store.query("MATCH (e:Event) RETURN e.seq AS seq ORDER BY e.seq")]
        assert out["seq"] == seqs[-1] == total
    finally:
        store.close()


# ================================================================ GET /api/export
def get(c, **headers):
    return c.get("/api/export", headers=headers)


def test_the_person_gets_the_export_and_an_agent_is_refused_until_the_privacy_filter_covers_it(tmp_path, client):
    store = day_store(tmp_path)
    try:
        want = live_counts(store)
        c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
        r = get(c, Origin=ORIGIN)  # the person on the web
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(body) >= KEYS and set(body) - KEYS <= {"ok"}
        assert (len(body["nodes"]), len(body["links"]), len(body["events"])) == (
            want["nodes"],
            want["links"],
            want["events"],
        )
        assert body["events"] and body["settings"]["time_zone"] == "Europe/Paris"
        r = get(c, **{"Intendora-Client": "cli"})  # the person on the command line: allowed, too
        assert r.status_code == 200 and len(r.json()["events"]) == want["events"]
        for headers in ({"Intendora-Agent": "helper"}, {"Intendora-Client": "cli", "Intendora-Agent": "helper"}):
            r = get(c, **headers)
            assert r.status_code == 403, headers
            err = r.json()
            assert err["ok"] is False and err["error"]["rule"] == "exporting_is_for_the_person"
            assert "nodes" not in err and "events" not in err  # nothing of the store rides on a refusal
        assert live_counts(store) == want  # an export, refused or not, writes nothing
    finally:
        store.close()


# ================================================================ intendora export
def export_files(folder):
    return sorted(n for n in names(folder) if NAME.fullmatch(n))


def test_export_writes_one_dated_file_that_parses_and_leaves_no_part_file(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    r = run(capsys, "export", "--store", path, "--out-dir", tmp_path / "out")
    assert r.code == 0, r.text
    (file,) = export_files(tmp_path / "out")
    assert file in today_names()
    assert names(tmp_path / "out") == [file]  # no `.part` is left
    body = json.loads((tmp_path / "out" / file).read_text())
    seen = mod("store").open_store(str(path))
    want = live_counts(seen)
    seen.close()
    assert set(body) == KEYS and body["format"] == "intendora-export/1"
    assert (len(body["nodes"]), len(body["links"]), len(body["events"])) == (
        want["nodes"],
        want["links"],
        want["events"],
    )
    assert body["settings"]["time_zone"] == "Europe/Paris" and body["events"]


def test_export_prints_json_with_json(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    r = run(capsys, "export", "--store", path, "--out-dir", tmp_path / "out", "--json")
    assert r.code == 0 and isinstance(r.json(), dict)  # tester's choice: what it holds is not pinned


def test_keep_leaves_the_newest_matching_files_and_never_touches_other_files(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    old = ["intendora-export-20200101.json", "intendora-export-20200108.json"]
    for n in old:
        (out / n).write_text("{}")
    foreign = [
        "notes.json",
        "intendora-export-20200102.json.part",
        "intendora-export-2020010.json",
        "intendora-export-x.json",
    ]
    for n in foreign:
        (out / n).write_text("x")
    r = run(capsys, "export", "--store", path, "--out-dir", out, "--keep", "2")
    assert r.code == 0, r.text
    kept = export_files(out)
    assert len(kept) == 2 and kept[0] == "intendora-export-20200108.json" and kept[1] in today_names()
    for n in foreign:
        assert (out / n).read_text() == "x", n  # only files the pattern names are ever thinned


def test_by_default_eight_files_are_kept_so_a_few_old_ones_all_stay(tmp_path, capsys):  # the twin of the keep test
    path = closed_day_store(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    for n in range(1, 8):
        (out / f"intendora-export-2020010{n}.json").write_text("{}")
    assert run(capsys, "export", "--store", path, "--out-dir", out).code == 0
    assert len(export_files(out)) == 8  # seven old ones and today's
    (out / "intendora-export-20200108.json").write_text("{}")
    assert run(capsys, "export", "--store", path, "--out-dir", out).code == 0
    kept = export_files(out)
    assert len(kept) == 8 and "intendora-export-20200101.json" not in kept  # the ninth thins the oldest


def test_export_through_the_service_writes_the_same_file_and_an_agent_is_refused(tmp_path, capsys):
    path = closed_day_store(tmp_path)
    with serving_with(path, tmp_path) as url:
        r = run(capsys, "export", "--store", path, "--url", url, "--out-dir", tmp_path / "out")
        assert r.code == 0, r.text
        (file,) = export_files(tmp_path / "out")
        assert len(json.loads((tmp_path / "out" / file).read_text())["events"]) > 0
        refused = run(
            capsys, "export", "--store", path, "--url", url, "--agent", "helper", "--out-dir", tmp_path / "other"
        )
        assert refused.code == 2 and "exporting_is_for_the_person" in refused.text, refused.text  # derived
        assert not (tmp_path / "other").exists() or export_files(tmp_path / "other") == []


def test_the_names_helper_can_say_no_and_can_say_yes():  # the instrument behind the file-name checks
    assert "intendora-export-20200101.json" not in today_names()
    assert f"intendora-export-{date.today():%Y%m%d}.json" in today_names()
