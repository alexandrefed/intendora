"""Slice 5a: where a setup stands and which question comes next, read through `read_session_script`. Written by the tester; the builder never edits tests/.

Ported to script 2.0 by slice 5a-position: sessions are the file's parts (text ids), the answers are the version 2 fixture, and a part is read
only once its `needs` are kept (N20), so each test that reads a later part sets `setup_kept` first. The position itself is pinned in
`test_position_v2.py`; this file keeps the session-independent half.

Pins acceptance checks 16 (a blank store gives the file's first session, unchanged), 17 (read in the script file's test), 25 (what was saved reads
back byte for byte), 37 and 69 (the read half: a suggestion beside a value, the alternatives of a conflict), 52 (a marker counts
as answered), 56 (the position half: no date, no 3.8b), 59 (an optional question is not passed over, a skipped one is), 60 (1.8b),
62 (the position half: the three page-only questions), 64 (the reminder), and the read half of 71 (private drafts stay from an AI).

Names the builder must implement:

    intendora.ops.setup_read.label(session) -> str     the part's own `label` from the file
    intendora.ops.setup_read.read_session_script(store, *, actor, via, session=None, scope=None, now=None, connection=None) -> dict
        {ok, script_version, rules, session, questions, position, drafts, placeholders, ai_reads_why, how_to_run}
        position = {session, scope, question_id, item, label, reminder, to_answer_in_app}
        rule ids  no_such_session, a_part_for_a_goal_names_its_goal (raised as an `intendora.ops.OpError`)

Choices of the tester (the brief left them open):
  * `ops.setup_read.position(...)` is not called here: its `drafts` and `kept` arguments have no stated shape, so the position
    is pinned through the read, on stores whose drafts, Settings and Goals are written with raw Cypher (a draft is a `:Draft`
    with `key`, `scope`, `session`, `question`, `item`, `value_json` as JSON text, `status`, `rev`, `value_source`,
    `written_by`, `written_via`, `alts_json`, and `suggestion_json` and `suggested_by` when there is one).
  * A caller is an AI when its via starts with `ai:` or its actor with `agent:`; the page is actor `person`, via `web`.
  * The item of a single answer is `"0"`; of a repeated one `"1"`, `"2"` and so on; of a `for_each` question the handle.
  * A kept centre wins over a draft for `centre goal`, `date` and `test of done`; a date is the ISO text `YYYY-MM-DD`.
  * `Settings.ai_reads_why` unset means on (the plan keeps it on in this stretch). `scope.ongoing` is the kept Goal's `ongoing`.
  * An AI's `reminder` never carries a private draft while `ai_reads_why` is off (derived, pinned in its own test).
  * Not pinned: 3.6's text variant (nothing in a 5a result shows it) and which drafts a read of one session lists beyond the
    session's own.
"""

import json
from datetime import date

import pytest
from support_record_and_patch import NOW_MON, counts, open_loaded

from conftest import ROOT, mod
from intendora.ops import OpError
from script_v2_walk import answers_v2, approved_v2, owner_of, question_index, walk

CONTENT = ROOT / "src" / "intendora" / "content"
SCRIPT = approved_v2()
ANSWERS = answers_v2()
MARK = {"not_yet_known": True}
DOT = "·"
AI = {"actor": "agent:chatgpt", "via": "ai:c-test0001"}
PAGE = {"actor": "person", "via": "web"}
POSITION_KEYS = {"session", "scope", "question_id", "item", "label", "reminder", "to_answer_in_app"}


SESSION_OF = owner_of(SCRIPT)
QUESTION = question_index(SCRIPT)
SESSION_OBJECT = {s["id"]: {k: v for k, v in s.items() if k != "questions"} for s in SCRIPT["sessions"]}


def _walk():
    return [(pid, q) for pid, q in walk(SCRIPT) if pid is not None]


# ---------------------------------------------------------------- stores and drafts
@pytest.fixture
def blank(tmp_path):
    s = mod("store").open_store(str(tmp_path / "blank"))
    mod("schema").ensure(s)  # no Settings, no Goal, no Draft
    yield s
    s.close()


@pytest.fixture
def loaded(tmp_path):
    s = open_loaded(tmp_path / "loaded")  # a centre g-centre and the related Goals g-a to g-park; Settings Europe/Paris
    yield s
    s.close()


def set_settings(store, **props):
    if store.query("MATCH (s:Settings) RETURN count(s) AS n")[0]["n"] == 0:
        store.query(
            "CREATE (s:Settings) SET s = $p RETURN s.key AS k",
            {"p": {"key": "settings", "time_zone": "Europe/Paris", "day_start": "04:00"}},
        )
    for key, value in props.items():
        store.query(f"MATCH (s:Settings {{key: 'settings'}}) SET s.{key} = $v RETURN s.key AS k", {"v": value})


def put(store, qid, item, value, *, scope="centre", status="open", rev=1, by="person", via="ai:c-test0001",
        source="person", alts=None, suggestion=None, suggested_by=None):  # fmt: skip
    key = f"{scope}|{qid}|{item}"
    store.query("MATCH (d:Draft {key: $key}) DELETE d RETURN count(d) AS n", {"key": key})
    props = {
        "key": key, "scope": scope, "session": SESSION_OF[qid], "question": qid, "item": item,
        "value_json": json.dumps(value, ensure_ascii=False), "value_source": source, "status": status, "rev": rev,
        "written_by": by, "written_via": via, "alts_json": json.dumps(alts or []),
    }  # fmt: skip
    if suggestion is not None:
        props["suggestion_json"] = json.dumps(suggestion, ensure_ascii=False)
        props["suggested_by"] = suggested_by
    store.query("CREATE (d:Draft) SET d = $p RETURN d.key AS k", {"p": props})


def rm(store, qid, item, scope="centre"):
    store.query("MATCH (d:Draft {key: $key}) DELETE d RETURN count(d) AS n", {"key": f"{scope}|{qid}|{item}"})


def mapped():
    """The fixture's main-run drafts with no scope: {(question, draft item): state}, the last entry for a key winning."""
    state = {}
    for a in ANSWERS:
        if a.get("run") or a.get("expect") == "refused" or a.get("scope"):
            continue
        key = (a["id"], a["draft_item"])
        before = state.get(key, {})
        state[key] = {
            "value": a["value"], "skip": bool(a.get("skip")), "page": a.get("saved_by") == "page",
            "suggestion": a.get("suggestion", before.get("suggestion")),
        }  # fmt: skip
        for follow in a.get("then", []):
            state[(a["id"], follow["draft_item"])] = {
                "value": follow["value"],
                "skip": False,
                "page": False,
                "suggestion": None,
            }
    return state


MAPPED = mapped()


def seed(store, qids, *, override=None, leave=()):
    """Write the fixture's drafts of these questions (the page's answers as the page, the others as ChatGPT's relay)."""
    override = override or {}
    wrote = 0
    for (qid, item), st in MAPPED.items():
        if qid not in qids or (qid, item) in leave:
            continue
        value = override.get((qid, item), st["value"])
        if st["skip"]:
            put(store, qid, item, None, status="skipped")
        elif st["page"]:
            put(store, qid, item, value, via="web")
        elif st["suggestion"] is not None:
            put(store, qid, item, value, suggestion=st["suggestion"], suggested_by="agent:chatgpt")
        else:
            put(store, qid, item, value)
        wrote += 1
    assert wrote >= len(qids) - 2, (qids, wrote)  # a seed that wrote next to nothing proves nothing
    return wrote


def read(store, caller=PAGE, **kw):
    return mod("ops.setup_read").read_session_script(store, now=NOW_MON, **caller, **kw)


def pos(store, caller=PAGE, **kw):
    return read(store, caller, **kw)["position"]


def at(position):
    return position["question_id"], position["item"]


def sess(qid):
    return SESSION_OF[qid]


FIRST = SCRIPT["sessions"][0]
FIRST_ID = FIRST["id"]
SESSION_IDS = [s["id"] for s in SCRIPT["sessions"]]


def simple_first_question():
    q = FIRST["questions"][0]
    assert not q["repeat"] and not q["for_each"] and not q["when"] and q["ai"] != "none", q["id"]
    return q["id"]


# ---------------------------------------------------------------- check 16: the blank store (only what holds for any session list)
def test_a_blank_store_gives_the_files_first_session_unchanged_with_its_first_question_and_no_drafts(blank):
    r = read(blank)
    assert r["ok"] is True
    assert r["script_version"] == SCRIPT["version"]
    assert r["rules"] == SCRIPT["rules"]
    assert r["session"] == SESSION_OBJECT[FIRST_ID] and "questions" not in r["session"]
    want = {q["id"]: q for n, q in _walk() if n == FIRST_ID}
    assert {q["id"]: q for q in r["questions"]} == want and len(r["questions"]) == len(want)
    assert r["drafts"] == []
    assert r["ai_reads_why"] is True  # unset means on
    assert r["how_to_run"] == mod("content").connector_text()
    p = r["position"]
    assert set(p) == POSITION_KEYS
    assert (p["session"], p["scope"], p["question_id"]) == (FIRST_ID, "centre", FIRST["questions"][0]["id"])
    assert isinstance(p["label"], str) and p["label"]
    assert p["reminder"] is None and p["to_answer_in_app"] == []
    assert not {"centre goal", "date", "target date"} & set(r["placeholders"])


def test_a_question_already_saved_as_a_draft_is_not_asked_again(blank):
    first = simple_first_question()
    assert pos(blank)["question_id"] == first
    put(blank, first, "0", "My own words about it")
    for caller in (PAGE, AI):
        p = pos(blank, caller, session=FIRST_ID)
        assert p["question_id"] != first, caller
        assert p["question_id"] in {q["id"] for q in FIRST["questions"]} | {None}
    assert "My own words about it" in json.dumps(pos(blank, session=FIRST_ID)["reminder"])  # the draft just before it


def test_an_unknown_session_is_refused_and_the_files_first_is_not(blank):
    for bad in (0, 1, "no-such-part"):  # a number names no part in version 2
        with pytest.raises(OpError) as seen:
            read(blank, session=bad)
        assert seen.value.rule == "no_such_session"
    assert read(blank, session=FIRST_ID)["session"]["id"] == FIRST_ID


def test_the_questions_only_the_person_answers_are_named_for_an_ai_and_asked_of_the_page(blank):
    person_only = "1.4b"
    n = sess(person_only)
    assert QUESTION[person_only]["ai"] == "none" and not QUESTION[person_only]["when"]
    ai = pos(blank, AI, session=n)
    assert person_only in ai["to_answer_in_app"] and ai["question_id"] != person_only
    assert person_only not in pos(blank, PAGE, session=n)["to_answer_in_app"]
    put(blank, person_only, "0", "Yes", via="web")  # the page answered it
    assert person_only not in pos(blank, AI, session=n)["to_answer_in_app"]


def test_the_date_check_3b_waits_in_the_app_only_when_the_centre_has_a_date_and_3_8_has_an_answer(blank, loaded):
    n = sess("3.8b")
    set_settings(blank, setup_kept=["centre"])  # the part needs the centre kept before it is read (N20)
    set_settings(loaded, setup_kept=["centre"])
    assert QUESTION["3.8b"]["ai"] == "none" and QUESTION["3.8b"]["when"]["expression"]  # the file's own condition
    for caller in (AI,):  # no date and no 3.8: not offered
        assert "3.8b" not in pos(blank, caller, session=n)["to_answer_in_app"]
    put(blank, "1.2", "0", "2027-08-31")
    assert "3.8b" not in pos(blank, AI, session=n)["to_answer_in_app"]  # a date, but 3.8 is not answered
    put(blank, "3.8", "0", "A cousin took about two years of weekends.")
    assert "3.8b" in pos(blank, AI, session=n)["to_answer_in_app"]
    assert "3.8b" not in pos(blank, PAGE, session=n)["to_answer_in_app"]
    put(blank, "3.8", "0", MARK)  # ruling 12: 3.8 not yet known, nothing to compare
    assert "3.8b" not in pos(blank, AI, session=n)["to_answer_in_app"]
    put(blank, "3.8", "0", "A cousin took about two years of weekends.")
    put(blank, "1.2", "0", MARK)  # no date
    assert "3.8b" not in pos(blank, AI, session=n)["to_answer_in_app"]
    put(blank, "3.8b", "0", {"choice": "Keep my date"}, via="web")
    put(blank, "1.2", "0", "2027-08-31")
    assert "3.8b" not in pos(blank, AI, session=n)["to_answer_in_app"]  # the page has answered it
    # a kept centre with a date counts as a date
    put(loaded, "3.8", "0", "A cousin took about two years of weekends.")
    assert "3.8b" not in pos(loaded, AI, session=n)["to_answer_in_app"]
    loaded.query("MATCH (n:Goal {centre: true}) SET n.target_date = $d RETURN n.id AS id", {"d": date(2027, 8, 31)})
    assert "3.8b" in pos(loaded, AI, session=n)["to_answer_in_app"]


# ---------------------------------------------------------------- the placeholders
def test_placeholders_come_from_the_drafts_and_a_missing_one_is_absent(blank):
    seed(blank, ["1.1", "1.2"])
    holders = read(blank, session=sess("1.1"))["placeholders"]
    assert holders["centre goal"] == MAPPED[("1.1", "0")]["value"]
    assert (
        holders["date"] == "2027-08-31" == MAPPED[("1.2", "0")]["value"] and holders["target date"] == holders["date"]
    )
    put(blank, "1.2", "0", MARK)
    holders = read(blank, session=sess("1.1"))["placeholders"]
    assert "date" not in holders and "target date" not in holders  # the AI asks instead of guessing
    assert holders["centre goal"] == MAPPED[("1.1", "0")]["value"]


def test_a_kept_centre_is_what_the_placeholders_name(loaded):
    seed(loaded, ["1.1", "1.2"])
    loaded.query("MATCH (n:Goal {centre: true}) SET n.target_date = $d RETURN n.id AS id", {"d": date(2028, 1, 15)})
    holders = read(loaded, session=sess("1.1"))["placeholders"]
    assert holders["centre goal"] == "g-centre"  # the kept title, not the draft of 1.1
    assert holders["date"] == "2028-01-15"


# ---------------------------------------------------------------- the drafts, as saved (checks 25, 37, 69)
def test_what_was_saved_reads_back_byte_for_byte_with_who_saved_it(blank):
    set_settings(
        blank, ai_reads_why=True, setup_kept=["centre", "cost-and-obstacles"]
    )  # the parts read below need these kept (N20)
    ids = [
        "1.1",
        "1.2",
        "1.3a",
        "1.3b",
        "1.4a",
        "1.5",
        "1.7",
        "2.1",
        "2.2",
        "2.3",
        "2.5",
        "3.1",
        "3.2",
        "3.3",
        "3.5",
        "3.7",
    ]
    seed(blank, ids)
    assert (
        len(MAPPED[("3.3", "0")]["value"]) == 643 and "\n" in MAPPED[("2.2", "0")]["value"]
    )  # the awkward ones are there
    assert '"' in MAPPED[("2.2", "0")]["value"] and not MAPPED[("2.2", "0")]["value"].isascii()
    want = {(q, i): st for (q, i), st in MAPPED.items() if q in ids and not st["skip"]}
    checked = 0
    for n in sorted({SESSION_OF[q] for q in ids}):
        have = {d["key"]: d for d in read(blank, AI, session=n)["drafts"] if d["session"] == n}
        for (q, i), st in want.items():
            if SESSION_OF[q] != n:
                continue
            d = have[f"centre|{q}|{i}"]  # a draft that is missing fails here
            assert d["value"] == st["value"], (q, i)
            assert (d["question"], d["item"], d["scope"], d["session"]) == (q, i, "centre", n)
            assert (d["written_by"], d["written_via"], d["value_source"], d["status"], d["rev"]) == (
                "person", "ai:c-test0001", "person", "open", 1,
            )  # fmt: skip
            checked += 1
    assert checked >= 20


def test_a_suggestion_sits_beside_the_value_and_a_conflict_keeps_its_versions(blank):
    suggestion = MAPPED[("1.4a", "0")]["suggestion"]
    assert suggestion
    seed(blank, ["1.4a"])
    alt = {
        "value": "Another way to say it",
        "written_by": "person",
        "written_via": "web",
        "at": "2026-12-07T10:00:00+01:00",
        "conflict": True,
    }
    put(blank, "1.3a", "0", "My own words", rev=1, alts=[alt, {**alt, "value": "A third way"}])
    drafts = {d["key"]: d for d in read(blank, AI, session=sess("1.4a"))["drafts"]}
    d = drafts["centre|1.4a|0"]
    assert d["suggestion"] == suggestion and d["suggested_by"] == "agent:chatgpt"
    assert d["value"] == MAPPED[("1.4a", "0")]["value"] != suggestion  # the suggestion is never the value
    e = drafts["centre|1.3a|0"]
    assert e["alts"] == [alt, {**alt, "value": "A third way"}] and e["value"] == "My own words" and e["rev"] == 1
    assert drafts["centre|1.4a|0"]["alts"] == []


def test_a_skipped_draft_reads_as_skipped_with_no_value(blank):
    set_settings(blank, setup_kept=["centre"])
    put(blank, "6.10", "0", None, status="skipped")
    d = {x["key"]: x for x in read(blank, session=sess("6.10"))["drafts"]}["centre|6.10|0"]
    assert d["status"] == "skipped" and d["value"] is None


# ---------------------------------------------------------------- privacy (check 71, the read half)
MARKER = "PLANTED-DO-NOT-LEAK-7431"
SHOWN = "A public goal sentence"


def private_store(store, reads_why):
    set_settings(store, ai_reads_why=reads_why)
    put(store, "1.1", "0", SHOWN)
    put(store, "1.3a", "0", "By a day, I will have done it")
    put(store, "2.1", "0", f"What it gives me, {MARKER}")


def visible(store, caller, qid):
    """Does a draft of this question come back when the caller reads the question's own session?"""
    return any(d["question"] == qid for d in read(store, caller, session=sess(qid))["drafts"])


def test_private_drafts_are_left_out_of_an_ais_read_while_the_switch_is_off(blank):
    private_store(blank, False)
    for caller in (AI, {"actor": "agent:helper", "via": "cli"}):  # an `ai:` via, or an `agent:` actor on another door
        two = read(blank, caller, session=sess("2.1"))
        assert two["ai_reads_why"] is False
        assert MARKER not in json.dumps(two["drafts"], ensure_ascii=False), caller
        assert not visible(blank, caller, "2.1") and not visible(blank, caller, "1.3a"), caller  # private
        assert visible(blank, caller, "1.1"), caller  # 1.1 is not private


def test_the_same_drafts_are_shown_to_the_page_and_to_an_ai_once_the_switch_is_on(blank):
    private_store(blank, False)
    assert all(visible(blank, PAGE, q) for q in ("1.1", "1.3a", "2.1"))
    assert any(MARKER in json.dumps(d, ensure_ascii=False) for d in read(blank, PAGE, session=sess("2.1"))["drafts"])
    set_settings(blank, ai_reads_why=True)
    on = read(blank, AI, session=sess("2.1"))
    assert on["ai_reads_why"] is True and any(MARKER in json.dumps(d, ensure_ascii=False) for d in on["drafts"])
    assert all(visible(blank, AI, q) for q in ("1.1", "1.3a", "2.1"))


def test_an_unset_switch_means_on(blank):
    put(blank, "2.1", "0", f"What it gives me, {MARKER}")
    assert any(MARKER in json.dumps(d, ensure_ascii=False) for d in read(blank, AI, session=sess("2.1"))["drafts"])


def test_leaving_private_drafts_out_does_not_move_the_ais_position(blank):
    private_store(blank, False)
    put(blank, "2.2", "0", "A second private answer")
    n = sess("2.1")
    assert at(pos(blank, AI, session=n)) == at(pos(blank, PAGE, session=n))


def test_the_reminder_does_not_carry_a_private_draft_to_an_ai_while_the_switch_is_off(blank):
    private_store(blank, False)
    n = sess("2.1")
    ai = read(blank, AI, session=n)
    assert MARKER not in json.dumps(ai, ensure_ascii=False)  # nowhere in the result, the reminder included
    page = read(blank, PAGE, session=n)  # twin: the page's result shows it, where the position leaves it as a reminder
    assert MARKER in json.dumps(page, ensure_ascii=False)


# ---------------------------------------------------------------- reading writes nothing
def test_reading_the_script_writes_nothing(loaded):
    seed(loaded, ["1.1", "1.2"])
    sessions = (sess("1.1"), sess("2.1"))
    read(loaded, session=sessions[0])  # the first read may roll the day, which is the one write a read may make
    before = (counts(loaded), loaded.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"])
    for caller in (PAGE, AI):
        for n in sessions:
            read(loaded, caller, session=n)
    after = (counts(loaded), loaded.query("MATCH (d:Draft) RETURN count(d) AS n")[0]["n"])
    assert before == after and before[1] == 2
