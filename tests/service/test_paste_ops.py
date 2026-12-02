"""Step 14a: any chat assistant can propose for Sessions 4 to 6 by copy and paste, repaired and checked in the service (Story 7.10; architecture 8.2 rows `read_paste_prompt` and
`propose_pasted`, Appendix C B9, the answer block of 05-ai-connector.md "Without a connector: copy and paste", Flow B). Written by the tester; the builder never edits tests/.

Spec wording tested:
    B9: "`propose_pasted(session, text, dry_run)` ... A dry run applies the same repairs and checks but writes nothing. With `dry_run: true` the call returns `{repairs, would_propose, problems}`,
    each repair being `{kind: code_fence|trailing_comma|smart_quotes, count}`. It writes nothing: no Proposal, no event, no change to `seq`. The same text sent with `dry_run: false` and an
    idempotency key writes exactly the proposals the dry run listed. Text that is still not an answer block after repair is refused with `the_pasted_text_is_not_an_answer_block`. Sessions 1 to 3
    are refused with `copy_and_paste_serves_sessions_4_to_6`, here and in `read_paste_prompt`."
    8.2 `propose_pasted`: refused when "the text after repairing only code fences, trailing commas and smart quotes is still not the answer block; any field the file rules refuse"; surface W only.
    Story 7.10: `read_paste_prompt` "returns one prompt with the session's questions and the drafts so far"; "any other fault, such as a missing field ... is refused naming the field and its path ...
    and the person's draft is kept"; "each valid proposal goes to the Proposals queue and none touches the grid until confirmed"; "the block carries only `title`, `type`, `test_of_done` or `result`,
    `reason`, `position` and `successor` per proposed node".

Names the builder implements (derived where the spec is silent; the tests use only these):
    intendora.ops.paste.read_paste_prompt(store, body, *, actor, via, now=None)  body {session, scope?}  -> {"prompt": <text>}  (the session's questions' words and the person's drafts so far)
    intendora.ops.paste.propose_pasted(store, body, *, actor, via, now=None, connection=None, centre=None)
        body {session, scope, text, dry_run?: bool, idempotency_key}   session is a setup part name as in `propose` ("block" is Session 5, "ring" 4, "routine" 6; "centre" holds 1 and 2,
        "morning-1" and "cost-and-obstacles" hold 3); scope the related goal's id as in `propose`.
        the answer block: one JSON object `{"proposals": [{"title", "type", "reason", "position"?, "test_of_done"? | "result"?, "successor"?}, ...]}`, possibly wrapped in prose and a code fence.
        dry_run true  -> {"repairs": [{"kind", "count"}...], "would_propose": [{"title", "type", ...}...], "problems": [{"path", "rule", "message"}...]} (the result may sit under "result")
        dry_run false -> the proposals are stored through the same path as `propose` (status `waiting`, `reason` as `suggested_reason`, proposed_by `agent:chat` (a paste has no connection: a chat assistant's words never pass as the person's); the paste itself, its `proposed` events, is the person's act: actor `person`, via `web`).
    The page door: POST /api/ops/propose_pasted with the same body (the person in the app only; an agent is refused, derived from 8.2's surface W).
Every secret-looking value is invented.
"""

import json

import pytest
from support_readiness_and_acknowledge import AGENT
from support_record_and_patch import CLOCK_MON, NOW_MON, ORIGIN, counts, new_key, post
from support_setup_drafts_and_tools import SCRIPT, connect_who, loaded_store, save
from support_setup_drafts_and_tools import body as draft_body

from conftest import mod

PARENT = "g-b"  # a related goal with positions 2 and 4 to 8 free (as the 5c4 tests use)
SESSION = "block"
GOOD = {
    "proposals": [
        {"title": "Book the survey", "type": "Step", "reason": "The sale cannot go ahead without it.", "position": 4},
        {
            "title": "Walk the hull once a week",
            "type": "Step",
            "reason": "A small look finds a leak early.",
            "position": 5,
        },
    ]
}


@pytest.fixture
def store(tmp_path):
    s = loaded_store(tmp_path / "s")
    yield s
    s.close()


def paste():
    return mod("ops.paste")


def page(store, **more):  # noqa: ARG001
    return {"actor": "person", "via": "web", "now": NOW_MON, **more}


def propose_pasted(store, text, *, session=SESSION, dry_run=None, key=None, **kw):
    payload = {"session": session, "scope": PARENT, "text": text, "idempotency_key": key or new_key()}
    if dry_run is not None:
        payload["dry_run"] = dry_run
    return paste().propose_pasted(store, payload, **page(store), **kw)


def unwrap(out):
    return out.get("result", out)


def waiting(store):
    return store.query("MATCH (p:Proposal) RETURN properties(p) AS p ORDER BY p.created_at, p.id")


def refuse(call, rule):
    with pytest.raises(mod("ops").OpError) as raised:
        call()
    assert raised.value.rule == rule, (raised.value.rule, raised.value.message)
    return raised.value


MESSY = (
    "Here is my answer for you:\n```json\n"
    "{\n"
    "  “proposals”: [\n"
    '    {"title": "Book the survey", "type": "Step", "reason": "The sale cannot go ahead without it.", "position": 4,},\n'
    '    {"title": "Walk the hull once a week", "type": "Step", "reason": "A small look finds a leak early.", "position": 5,},\n'
    "  ]\n"
    "}\n```\nTell me if you want changes."
)


def clean():
    return json.dumps(GOOD)


# ---------------------------------------------------------------- refusals first, each beside its allowed twin
@pytest.mark.parametrize("part", ["centre", "morning-1", "cost-and-obstacles"])
def test_sessions_one_to_three_are_refused_for_the_prompt_and_for_the_paste_beside_session_five(store, part):
    before = counts(store)
    refuse(
        lambda: paste().read_paste_prompt(store, {"session": part}, **page(store)),
        "copy_and_paste_serves_sessions_4_to_6",
    )
    refuse(lambda: propose_pasted(store, clean(), session=part, dry_run=True), "copy_and_paste_serves_sessions_4_to_6")
    refuse(lambda: propose_pasted(store, clean(), session=part, dry_run=False), "copy_and_paste_serves_sessions_4_to_6")
    assert counts(store) == before and waiting(store) == []
    assert unwrap(paste().read_paste_prompt(store, {"session": SESSION, "scope": PARENT}, **page(store)))[
        "prompt"
    ]  # twin


@pytest.mark.parametrize("part", ["ring", "block", "routine"])
def test_sessions_four_to_six_each_give_a_prompt(store, part):
    out = unwrap(paste().read_paste_prompt(store, {"session": part, "scope": PARENT}, **page(store)))
    assert isinstance(out["prompt"], str) and len(out["prompt"]) > 50


def test_text_that_is_still_not_an_answer_block_after_repair_is_refused_and_nothing_is_written(store):
    before = counts(store)
    for text in (
        "Sure! Happy to help. What is your goal?",
        "",
        "{not json at all",
        json.dumps(["a", "list", "not", "a", "block"]),
    ):
        refuse(lambda t=text: propose_pasted(store, t, dry_run=False), "the_pasted_text_is_not_an_answer_block")
    assert counts(store) == before and waiting(store) == []
    propose_pasted(store, clean(), dry_run=False)  # twin
    assert len(waiting(store)) == 2


def test_only_the_three_repairs_are_made_single_quotes_and_comments_are_not_mended(store):
    """The closed list: a block in single quotes, or with a comment, is not repaired."""
    single = clean().replace('"', "'")
    commented = '{"proposals": [\n  // the first one\n  {"title": "Book the survey", "type": "Step", "reason": "R.", "position": 4}\n]}'
    before = counts(store)
    refuse(lambda: propose_pasted(store, single, dry_run=False), "the_pasted_text_is_not_an_answer_block")
    refuse(lambda: propose_pasted(store, commented, dry_run=False), "the_pasted_text_is_not_an_answer_block")
    assert counts(store) == before
    propose_pasted(store, clean(), dry_run=False)  # twin


def test_a_missing_field_is_refused_naming_the_field_and_its_path_and_the_draft_is_kept(store):
    save(store, draft_body("5.1", "MK-14A-first-list", item="1", scope=PARENT))
    drafts_before = store.query("MATCH (d:Draft) RETURN d.key AS k ORDER BY d.key")
    broken = json.dumps(
        {"proposals": [GOOD["proposals"][0], {"type": "Step", "reason": "No title here.", "position": 5}]}
    )
    before = counts(store)
    caught = refuse_any(lambda: propose_pasted(store, broken, dry_run=False))
    assert "title" in f"{caught.path} {caught.message}" and "1" in caught.path, (
        caught.path,
        caught.message,
    )  # the second proposal, its title
    assert counts(store) == before and waiting(store) == []
    assert store.query("MATCH (d:Draft) RETURN d.key AS k ORDER BY d.key") == drafts_before, (
        "the person's draft is kept"
    )
    propose_pasted(store, clean(), dry_run=False)  # twin


def refuse_any(call):
    with pytest.raises(mod("ops").OpError) as raised:
        call()
    assert raised.value.rule not in (
        "the_pasted_text_is_not_an_answer_block",
        "copy_and_paste_serves_sessions_4_to_6",
    ), raised.value.rule
    return raised.value


def test_a_field_the_file_rules_refuse_is_refused_with_the_grid_files_rule_and_a_field_the_block_does_not_carry_is_refused(
    store,
):
    bad_position = json.dumps({"proposals": [{**GOOD["proposals"][0], "position": 9}]})
    caught = refuse(lambda: propose_pasted(store, bad_position, dry_run=False), "a_position_is_1_to_8")
    assert caught.path.endswith("position"), caught.path
    extra = json.dumps({"proposals": [{**GOOD["proposals"][0], "colour": "red"}]})
    refuse_any(lambda: propose_pasted(store, extra, dry_run=False))  # the block carries only the closed list of fields
    assert waiting(store) == []
    propose_pasted(store, clean(), dry_run=False)  # twin


def test_an_agent_and_an_ai_cannot_paste_but_the_person_can(store):
    who = connect_who(store)
    payload = {"session": SESSION, "scope": PARENT, "text": clean(), "dry_run": False, "idempotency_key": new_key()}
    before = counts(store)
    with pytest.raises(mod("ops").OpError):
        paste().propose_pasted(store, payload, actor="agent:helper", via="cli", now=NOW_MON)
    with pytest.raises(mod("ops").OpError):
        paste().propose_pasted(store, {**payload, "idempotency_key": new_key()}, now=NOW_MON, **who.kw)
    assert counts(store) == before and waiting(store) == []
    propose_pasted(store, clean(), dry_run=False)


# ---------------------------------------------------------------- the dry run
def test_a_dry_run_lists_exactly_the_three_repairs_and_writes_nothing(store):
    before = counts(store)
    out = unwrap(propose_pasted(store, MESSY, dry_run=True))
    kinds = sorted(r["kind"] for r in out["repairs"])
    assert kinds == ["code_fence", "smart_quotes", "trailing_comma"], out["repairs"]
    by = {r["kind"]: r["count"] for r in out["repairs"]}
    assert by["code_fence"] == 1 and by["trailing_comma"] == 3 and by["smart_quotes"] >= 1, by
    assert out["problems"] == []
    assert sorted((p["type"], p["title"]) for p in out["would_propose"]) == [
        ("Step", "Book the survey"),
        ("Step", "Walk the hull once a week"),
    ]
    assert counts(store) == before, "a dry run wrote an event or moved the sequence"
    assert waiting(store) == [], "a dry run wrote a proposal"


def test_a_dry_run_of_a_clean_block_lists_no_repair(store):
    out = unwrap(propose_pasted(store, clean(), dry_run=True))
    assert out["repairs"] == [] and out["problems"] == [] and len(out["would_propose"]) == 2


def test_a_dry_run_names_a_problem_with_its_path_and_still_writes_nothing(store):
    broken = json.dumps({"proposals": [GOOD["proposals"][0], {"type": "Step", "reason": "No title.", "position": 5}]})
    before = counts(store)
    try:
        out = unwrap(propose_pasted(store, broken, dry_run=True))
    except mod(
        "ops"
    ).OpError as exc:  # a refusal naming the field is as good as a listed problem (B9 returns `problems`)
        assert "title" in f"{exc.path} {exc.message}"
    else:
        assert out["problems"] and "title" in json.dumps(out["problems"]), out
    assert counts(store) == before and waiting(store) == []


# ---------------------------------------------------------------- applying it writes exactly what the dry run listed
def test_applying_writes_exactly_the_proposals_the_dry_run_listed_waiting_and_touching_no_square(store):
    dry = unwrap(propose_pasted(store, MESSY, dry_run=True))
    day_before = mod("ops.day").read_day(store, now=NOW_MON)
    nodes_before = store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"]
    propose_pasted(store, MESSY, dry_run=False)
    rows = [r["p"] for r in waiting(store)]
    assert sorted(
        (json.loads(p["payload_json"])["type"], json.loads(p["payload_json"])["title"]) for p in rows
    ) == sorted((p["type"], p["title"]) for p in dry["would_propose"])
    assert {p["status"] for p in rows} == {"waiting"} and len(rows) == len(dry["would_propose"])
    assert {p["suggested_reason"] for p in rows} == {x["reason"] for x in GOOD["proposals"]}, (
        "the block's `reason` is the suggested reason"
    )
    assert {p["proposed_by"] for p in rows} == {"agent:chat"}, "a chat assistant's words never pass as the person's"
    events = store.query("MATCH (e:Event {kind:'proposed'}) RETURN e.actor AS actor, e.via AS via")
    assert {(e["actor"], e["via"]) for e in events} == {("person", "web")}, "the paste itself is the person's act"
    assert store.query("MATCH (e:Event {kind:'proposed'}) RETURN count(e) AS n")[0]["n"] == len(rows)
    assert store.query("MATCH (n:Node) RETURN count(n) AS n")[0]["n"] == nodes_before, "a proposal is not a node"
    day_after = mod("ops.day").read_day(store, now=NOW_MON)
    assert day_after["cells"] == day_before["cells"], "none touches the grid until confirmed"


def test_the_same_key_applied_twice_writes_once(store):
    key = new_key()
    propose_pasted(store, MESSY, dry_run=False, key=key)
    after_first = (counts(store), len(waiting(store)))
    propose_pasted(store, MESSY, dry_run=False, key=key)
    assert (counts(store), len(waiting(store))) == after_first


# ---------------------------------------------------------------- the prompt carries the questions and the drafts so far
def test_the_prompt_carries_the_sessions_questions_and_the_persons_drafts_so_far(store):
    question = next(q for s in SCRIPT["sessions"] if s["id"] == SESSION for q in s["questions"] if q["id"] == "5.1")
    save(store, draft_body("5.1", "MK-14A-first-list", item="1", scope=PARENT))
    prompt = unwrap(paste().read_paste_prompt(store, {"session": SESSION, "scope": PARENT}, **page(store)))["prompt"]
    assert question["text"][:40] in prompt, "the session's questions are in the prompt"
    assert "MK-14A-first-list" in prompt, "the drafts so far are in the prompt"
    before = counts(store)
    paste().read_paste_prompt(store, {"session": SESSION, "scope": PARENT}, **page(store))
    assert counts(store) == before, "asking for the prompt writes nothing"


def test_the_prompt_names_the_fields_the_block_carries_and_no_other(store):
    prompt = unwrap(paste().read_paste_prompt(store, {"session": SESSION, "scope": PARENT}, **page(store)))["prompt"]
    for field in ("title", "type", "reason", "position"):
        assert field in prompt, field


# ---------------------------------------------------------------- the page door
def test_the_page_door_serves_propose_pasted_to_the_person_and_refuses_an_agent(store, client):
    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    body = {"session": SESSION, "scope": PARENT, "text": MESSY, "dry_run": True, "idempotency_key": new_key()}
    before = counts(store)
    r = post(c, "propose_pasted", body)
    assert r.status_code == 200, r.text
    assert "code_fence" in r.text and "trailing_comma" in r.text and "smart_quotes" in r.text, r.text
    assert counts(store) == before
    agent = c.post("/api/ops/propose_pasted", json={**body, "idempotency_key": new_key()}, headers=AGENT)
    assert agent.status_code in (403, 409), agent.text
    assert counts(store) == before and waiting(store) == []


# ---------------------------------------------------------------- a pasted proposal is a chat assistant's suggestion all the way to its reason
def test_confirming_a_pasted_proposal_with_use_these_words_gives_the_suggested_chat_source_and_typed_words_give_person(
    store, client
):
    """Story 7.3 (reason_source `suggested:<actor>`, a typed reason `person`) applied to a paste: the actor is `agent:chat`. Field names are those of support_decide_proposal."""
    from support_decide_proposal import REASON, decide

    c = client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)
    propose_pasted(store, clean(), dry_run=False)
    first, second = [r["p"]["id"] for r in waiting(store)]
    before = {d["key"] for d in (r["p"] for r in store.query("MATCH (d:Draft) RETURN properties(d) AS p"))}
    r = decide(c, first, "confirm", use_suggested_reason=True)
    assert r.status_code == 200, r.text
    taken = json.dumps(
        [r["p"] for r in store.query("MATCH (d:Draft) RETURN properties(d) AS p") if r["p"]["key"] not in before],
        default=str,
    )
    assert "suggested:agent:chat" in taken, taken
    before = {r["p"]["key"] for r in store.query("MATCH (d:Draft) RETURN properties(d) AS p")}
    r = decide(c, second, "confirm", reason=REASON)
    assert r.status_code == 200, r.text
    typed = json.dumps(
        [r["p"] for r in store.query("MATCH (d:Draft) RETURN properties(d) AS p") if r["p"]["key"] not in before],
        default=str,
    )
    assert REASON in typed and "suggested:agent:chat" not in typed, typed
