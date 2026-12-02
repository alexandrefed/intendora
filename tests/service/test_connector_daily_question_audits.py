"""Slice 5b2: my AI asks one question a day if I chose it, can set a low-capacity day, and every agent write is audited and listed (Story 4.2; architecture 8.2 rows
`read_daily_question`, `note_daily_question_asked`, `set_low_capacity`, `read_audits`; section 11; section 7.7 "Drift detection"). Written by the tester; the builder never edits tests/.

Spec wording tested:
    8.2 `read_daily_question`: returns "`agent_company`, `daily_question_last_asked`" (M).   8.2 `note_daily_question_asked`: "settings"; refused "already noted today" (M).
    Story 4.2: "Given `agent_company: daily_question`, when `read_daily_question` is called and then `note_daily_question_asked` twice on one day, then the first sets
        `daily_question_last_asked` to today and the second is refused as already noted today".
    8.2 `set_low_capacity`: "on or off" -> "event, patch; with an empty worst-day list the day is still marked and the banner says so (A-27)"; refused "read-only connection" (W, M).
    Section 11: `note_daily_question_asked` and `set_low_capacity` carry `idempotentHint: true`; `read_daily_question` and `read_audits` are read tools (`readOnlyHint: true`).
    8.2 `read_audits`: "each audit with what it found, or 'found nothing'; never quotes private text to an AI".  7.7: drift detection (empty reasons, a lying `parent_id`, cycles, rogue
        labels, `day` that disagrees with `at`, orphan events, near-duplicate titles) is "run after every agent write and on demand"; "Audits run after a commit and only report what
        they find; they never undo a write".   AD-23: "`read_audits` names nodes and rules, never quotes these texts".

Names the builder implements (derived where the spec is silent; the tests use only these):
    tool `read_daily_question`          no arguments; returns `{"agent_company": <stored value or null>, "daily_question_last_asked": <ISO day or null>}`; writes nothing.
    tool `note_daily_question_asked`    no arguments except `idempotency_key`; sets Settings `daily_question_last_asked` to the person's today with one `changed` event on Settings;
                                        refused when it is already today (the message says `already`), and (derived) refused when `agent_company` is not `daily_question`: the person did not choose it.
    tool `set_low_capacity`             arguments `on` (bool) and `idempotency_key`; the person's own words relayed (derived, as `skip_session`): actor `person`, via `ai:<connection id>`.
    tool `read_audits`                  no arguments; returns `{"audits": [{"name": <text>, "findings": [{"node_id": <id>, ...}]}]}`, one entry per kind of drift of 7.7 (seven);
                                        an empty `findings` is "found nothing". The names of the audits are the builder's.
Today is Monday 2026-12-07 (the live app's clock); `tomorrow` is the Tuesday. Every secret-looking value is invented.
"""

import json

import pytest
from support_connector_serve import call_json, connect, live_app, make_store, refusal_in, run_client
from support_record_and_patch import CLOCK_TUE, new_key

MARKER = "WHY-MARKER-77c2e1"


class World:
    def __init__(self, store, live, token, connection_id):
        self.store, self.live, self.token, self.connection_id = store, live, token, connection_id


@pytest.fixture
def world(tmp_path):
    made = []

    def make(read_only=False, company="daily_question"):
        store = make_store(tmp_path / f"store-{len(made)}")
        if company is not None:
            set_setting(store, "agent_company", company)
        token, connection_id = connect(store, name="Walker", read_only=read_only)
        live = live_app(store)
        made.append((live, store))
        return World(store, live, token, connection_id)

    yield make
    for live, store in reversed(made):
        live.stop()
        store.close()


def set_setting(store, name, value):
    assert (
        store.query(f"MATCH (s:Settings {{key:'settings'}}) SET s.{name} = $v RETURN count(s) AS n", {"v": value})[0][
            "n"
        ]
        == 1
    )


def settings(store):
    return store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")[0]["p"]


def day_text(value):
    return None if value is None else str(value)[:10]


def counts(w):
    return (
        w.store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"],
        w.store.query("MATCH (m:Meta) RETURN m.seq AS seq")[0]["seq"],
    )


def tools_of(w):
    return {t.name: t for t in run_client(w.live, w.token, lambda c: c.list_tools())}


def call(w, name, arguments=None, live=None):
    live = live or w.live
    try:
        return call_json(live, w.token, name, arguments or {})
    except Exception as exc:  # noqa: BLE001
        if "not found or not authorized" in str(exc).lower() or "unknown tool" in str(exc).lower():
            pytest.fail(f"the connector has no tool '{name}' yet: {exc}")
        raise


def refusal(w, name, arguments=None, live=None):
    async def go(client):
        try:
            await client.call_tool(name, arguments or {})
        except Exception as exc:  # noqa: BLE001
            return exc
        return None

    exc = run_client(live or w.live, w.token, go)
    if exc is not None and ("not found or not authorized" in str(exc).lower() or "unknown tool" in str(exc).lower()):
        pytest.fail(f"the connector has no tool '{name}' yet: {exc}")
    assert exc is not None, f"{name} was accepted; it had to be refused"
    return refusal_in(exc)


def note(w, **more):
    return call(w, "note_daily_question_asked", {"idempotency_key": new_key(), **more})


def low(w, on, live=None):
    return call(w, "set_low_capacity", {"on": on, "idempotency_key": new_key()}, live)


def settings_events(w, op):
    return w.store.query(
        "MATCH (e:Event)-[:ON]->(:Settings) WHERE e.op = $op RETURN e.kind AS kind, e.actor AS actor, e.via AS via ORDER BY e.seq",
        {"op": op},
    )


# ---------------------------------------------------------------- the tools are listed with their hints
def test_the_new_tools_are_listed_with_their_hints_for_a_writer_and_the_reads_for_a_reader(world):
    w = world()
    tools = tools_of(w)
    for name in ("read_daily_question", "read_audits"):
        assert name in tools, sorted(tools)
        hints = tools[name].annotations.model_dump(by_alias=True, exclude_none=True)
        assert (hints.get("readOnlyHint"), hints.get("openWorldHint")) == (True, False) and (
            tools[name].title or ""
        ).strip()
    for name in ("note_daily_question_asked", "set_low_capacity"):
        assert name in tools, sorted(tools)
        hints = tools[name].annotations.model_dump(by_alias=True, exclude_none=True)
        assert hints.get("idempotentHint") is True and hints.get("readOnlyHint") is not True, (name, hints)
    reader = sorted(tools_of(world(read_only=True)))
    assert "read_daily_question" in reader and "read_audits" in reader, reader
    assert "note_daily_question_asked" not in reader and "set_low_capacity" not in reader, reader


# ---------------------------------------------------------------- the daily question: refusals first, each beside its twin
def test_a_second_note_on_the_same_day_is_refused_and_writes_nothing_beside_the_first_that_sets_the_day(world):
    w = world()
    assert call(w, "read_daily_question")["agent_company"] == "daily_question"
    before = counts(w)
    call(w, "note_daily_question_asked", {"idempotency_key": new_key()})
    assert day_text(settings(w.store)["daily_question_last_asked"]) == "2026-12-07"
    assert counts(w) == (before[0] + 1, before[1] + 1)
    after_first = counts(w)
    err = refusal(w, "note_daily_question_asked", {"idempotency_key": new_key()})
    assert "already" in err["message"].lower(), err
    assert counts(w) == after_first and day_text(settings(w.store)["daily_question_last_asked"]) == "2026-12-07"
    (event,) = settings_events(w, "note_daily_question_asked")
    assert (event["kind"], event["via"]) == ("changed", f"ai:{w.connection_id}")


def test_the_next_day_the_note_is_accepted_again(world):
    w = world()
    note(w)
    tomorrow = live_app(w.store, clock=CLOCK_TUE)
    try:
        refusal(w, "note_daily_question_asked", {"idempotency_key": new_key()})  # still Monday on the first app
        call(w, "note_daily_question_asked", {"idempotency_key": new_key()}, live=tomorrow)
    finally:
        tomorrow.stop()
    assert day_text(settings(w.store)["daily_question_last_asked"]) == "2026-12-08"
    assert len(settings_events(w, "note_daily_question_asked")) == 2


@pytest.mark.parametrize("company", ["weekly_review", "nothing", None])
def test_without_the_daily_question_chosen_the_read_answers_nothing_and_the_note_is_refused(world, company):
    w = world(company=company)
    before = counts(w)
    out = call(w, "read_daily_question")
    assert out.get("agent_company") == company and out.get("daily_question_last_asked") is None, out
    assert counts(w) == before, "a read wrote something"
    refusal(w, "note_daily_question_asked", {"idempotency_key": new_key()})
    assert counts(w) == before and settings(w.store).get("daily_question_last_asked") is None


def test_a_read_only_connection_cannot_note_the_question_and_the_writer_can(world):
    w = world(read_only=True)
    before = counts(w)
    assert (
        refusal(w, "note_daily_question_asked", {"idempotency_key": new_key()})["rule"]
        == "this_connection_is_read_only"
    )
    assert counts(w) == before
    assert call(w, "read_daily_question")["agent_company"] == "daily_question"  # the twin: it may read
    note(world())


def test_the_read_after_the_note_shows_the_day_it_was_asked(world):
    w = world()
    assert call(w, "read_daily_question").get("daily_question_last_asked") is None
    note(w)
    assert day_text(call(w, "read_daily_question")["daily_question_last_asked"]) == "2026-12-07"


# ---------------------------------------------------------------- set_low_capacity through the connector
def test_a_read_only_connection_cannot_set_the_low_capacity_day_and_a_writer_can(world):
    w = world(read_only=True)
    before = counts(w)
    assert (
        refusal(w, "set_low_capacity", {"on": True, "idempotency_key": new_key()})["rule"]
        == "this_connection_is_read_only"
    )
    assert counts(w) == before
    writer = world()
    low(writer, True)


@pytest.mark.parametrize("value", ["true", 1, None, "yes"])
def test_a_low_capacity_value_that_is_not_true_or_false_is_refused_beside_the_booleans(world, value):
    w = world()
    before = counts(w)
    refusal(w, "set_low_capacity", {"on": value, "idempotency_key": new_key()})
    assert counts(w) == before
    low(w, True)
    low(w, False)


def test_the_day_is_marked_through_the_ai_even_with_an_empty_worst_day_list_and_switching_it_off_reverses_it(world):
    w = world()
    assert settings(w.store).get("worst_day") in (None, [])
    assert call(w, "read_day")["header"]["low_capacity"]["active"] is False
    low(w, True)
    header = call(w, "read_day")["header"]["low_capacity"]
    assert (header["active"], header["list_empty"]) == (True, True), (
        header
    )  # A-27: the day is still marked, and the banner says the list is empty
    (mark,) = settings_events(w, "set_low_capacity")
    assert (mark["kind"], mark["actor"], mark["via"]) == ("low_capacity", "person", f"ai:{w.connection_id}")
    before = counts(w)
    low(w, True)
    assert counts(w) == before, "switching to what already holds writes nothing"
    low(w, False)
    assert call(w, "read_day")["header"]["low_capacity"]["active"] is False
    assert [e["kind"] for e in settings_events(w, "set_low_capacity")] == ["low_capacity", "undone"]


# ---------------------------------------------------------------- audits run after an agent write and are listed
def plant_drift(store):
    """Two live Habits with the same title: the near-duplicate-titles drift of 7.7. Raw Cypher, since no operation makes it."""
    rows = store.query(
        "MATCH (n:Node) WHERE n.id IN ['h-both', 'h-b-only'] SET n.title = 'Evening stretch' RETURN count(n) AS n"
    )
    assert rows[0]["n"] == 2


def all_findings(audits):
    return [f for a in audits["audits"] for f in a["findings"]]


def test_on_a_clean_store_every_audit_found_nothing_beside_the_store_with_drift(world):
    w = world()
    clean = call(w, "read_audits")
    assert len(clean["audits"]) >= 7 and all(a["name"] and a["findings"] == [] for a in clean["audits"]), clean
    plant_drift(w.store)
    drifted = call(w, "read_audits")
    assert {f["node_id"] for f in all_findings(drifted)} >= {"h-both", "h-b-only"}, drifted


def test_after_an_agent_write_read_audits_reports_what_they_found_and_the_write_stands(world):
    w = world()
    plant_drift(w.store)
    call(
        w, "record_event", {"kind": "done", "node_id": "h-daily", "who_did_it": "this_ai", "idempotency_key": new_key()}
    )
    events = w.store.query("MATCH (e:Event {op:'record_event'}) RETURN e.id AS id")
    assert len(events) == 1
    found = call(w, "read_audits")
    assert {f["node_id"] for f in all_findings(found)} >= {"h-both", "h-b-only"}, found
    assert w.store.query("MATCH (e:Event {kind:'undone'}) RETURN count(e) AS n")[0]["n"] == 0, (
        "an audit never undoes a write"
    )
    assert len(w.store.query("MATCH (e:Event {op:'record_event'}) RETURN e.id AS id")) == 1
    assert call(w, "read_day")["nodes"], "the day still reads"


def test_reading_the_audits_changes_nothing(world):
    w = world()
    plant_drift(w.store)
    before = counts(w)
    call(w, "read_audits")
    assert counts(w) == before


@pytest.mark.parametrize("reads_why", [False, True])
def test_the_audits_never_quote_private_text(world, reads_why):
    """AD-23: `read_audits` names nodes and rules, never quotes the private fields."""
    w = world()
    set_setting(w.store, "ai_reads_why", reads_why)
    assert (
        w.store.query(
            "MATCH (n:Node {id:'g-centre'}) SET n.why_more = $m, n.named_person = $m RETURN count(n) AS n",
            {"m": MARKER},
        )[0]["n"]
        == 1
    )
    plant_drift(w.store)
    out = json.dumps(call(w, "read_audits"))
    assert "h-both" in out and MARKER not in out, "findings must name the nodes, and must not quote the private text"
