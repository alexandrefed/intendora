"""Copy and paste for any chat assistant, for Sessions 4 to 6: `read_paste_prompt` and `propose_pasted` (step 14a; architecture 8.2, Appendix C B9).

The person copies a prompt into a chat assistant and pastes its answer back. The service repairs only three faults of such an answer (a code
fence around it, trailing commas, smart quotes), then checks every proposal with the checks of `ops/proposals.py`, the ones an AI's `propose`
meets. Each valid one is stored as a waiting Proposal made by `agent:chat`; the paste itself is the person's act. A dry run does everything but
write. Nothing here touches a square.
"""

import json
import re
from types import SimpleNamespace

from intendora import content, gridfile, view
from intendora import model as m
from intendora import queries as q
from intendora.ops import Invalid, NotFound, Refused, proposals, run
from intendora.ops.context import context_for
from intendora.ops.events import to_json
from intendora.ops.record import _fields
from intendora.ops.setup_write import _session_of

SESSIONS = ("ring", "block", "routine")  # Sessions 4, 5 and 6
SERVES = "copy_and_paste_serves_sessions_4_to_6"
NOT_A_BLOCK = "the_pasted_text_is_not_an_answer_block"
BLOCK_FIELDS = ("title", "type", "reason", "position", "test_of_done", "result", "successor")
PROPOSE_STANCE = (
    "Please propose items for me to review; I decide what to keep."  # the words both prompts open their ask with
)
PROPOSED_BY = "agent:chat"  # a chat assistant's words never pass as the person's
_FENCE = re.compile(r"```[A-Za-z0-9_-]*[ \t]*\n?(.*?)```", re.S)
_TRAILING = re.compile(r",(\s*[}\]])")
_DOUBLE = {"“": '"', "”": '"', "„": '"', "‟": '"'}
_SINGLE = {"‘": "'", "’": "'", "‚": "'", "‛": "'"}


# ---------------------------------------------------------------- the three repairs
def _parse(text):
    try:
        return True, json.loads(text)
    except ValueError:
        return False, None


def repair(text):
    """`(block or None, repairs)`: the answer block found in `text` after the three repairs, and what was repaired as `[{kind, count}]`."""
    repairs = []
    if not isinstance(text, str):
        return None, repairs
    found = _FENCE.search(text)
    if found:
        text = found.group(1)
        repairs.append({"kind": "code_fence", "count": 1})
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        return None, repairs
    candidate = text[start : end + 1]
    ok, value = _parse(candidate)
    if not ok:
        candidate, commas = _TRAILING.subn(r"\1", candidate)
        quotes = sum(candidate.count(c) for c in (*_DOUBLE, *_SINGLE))
        for old, new in {**_DOUBLE, **_SINGLE}.items():
            candidate = candidate.replace(old, new)
        ok, value = _parse(candidate)
        if ok:
            if commas:
                repairs.append({"kind": "trailing_comma", "count": commas})
            if quotes:
                repairs.append({"kind": "smart_quotes", "count": quotes})
    if not ok or not isinstance(value, dict) or not isinstance(value.get("proposals"), list):
        return None, repairs
    return value, repairs


# ---------------------------------------------------------------- the door and the part
def _the_person_in_the_app(actor, via, connection):
    if actor != "person" or via != "web" or connection is not None:
        raise Refused(
            "pasting_is_the_persons_act_in_the_app",
            "Copying an answer back is done by the person, in the app.",
            "session",
        )


def _session(name):
    if not isinstance(name, str) or name not in SESSIONS:
        raise Refused(
            SERVES,
            "Copy and paste serves Sessions 4 to 6: the goals around the centre, one goal's breakdown and its daily actions.",
            "session",
        )
    return _session_of(content.load_script(), name)


def _questions_to_try(session):
    """The questions of the part a pasted proposal may land on, in the script's order: the ones that take proposals, else the ones that take suggestions."""
    questions = session.get("questions") or []
    for kind in ("save_and_propose", "save_and_suggest"):
        found = [qn for qn in questions if qn.get("ai") == kind]
        if found:
            return found
    return []


# ---------------------------------------------------------------- the prompt
def _words(value, titles):
    """What the person wrote, as words: a text as it is (a handle of a goal or a draft shown by its title), a Milestone by its title, test of done
    and date, a list by its parts. Nothing of the bookkeeping (an item key, JSON, a `That is all`)."""
    if value is None or value == [] or value == {}:
        return None
    if isinstance(value, str):
        return titles.get(value, value) if value.strip() else None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, list):
        parts = [w for w in (_words(v, titles) for v in value) if w]
        return "; ".join(parts) or None
    if isinstance(value, dict):
        if value.get("not_yet_known") is True or value.get("that_is_all") is True:
            return None
        order = ("title", "item", "test_of_done", "target_date", "because", "reason")
        parts = [w for w in (_words(value.get(k), titles) for k in order) if w]
        parts += [w for k, v in value.items() if k not in order and (w := _words(v, titles))]
        return "; ".join(parts) or None
    return None


def read_paste_prompt(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: ARG001
    """One prompt to copy into a chat assistant: the part's questions, the person's drafts so far, and the shape of the answer to paste back.

    The questions are said with their placeholders filled from the store, the same ones the setup read serves the page; a question that needs a
    value the store does not have yet is left out. What the person has written is listed in their own words under each question's own text."""
    _the_person_in_the_app(actor, via, connection)
    for name in body:
        if name not in ("session", "scope", "idempotency_key"):
            raise Invalid("an_unknown_field_is_refused", f"'{name}' is not a field of this command.", name)
    session = _session(body.get("session"))
    scope = body.get("scope") or "centre"
    from intendora.ops import setup_read

    holds, titles = setup_read.words_for(store, str(session["id"]), str(scope), now=now)
    index = setup_read.question_index(content.load_script())
    drafts = store.query(q.PERSON_DRAFTS_OF_SESSION_SCOPE_14A, {"session": str(session["id"]), "scope": str(scope)})
    lines = [
        f"I am setting up my Intendora grid, part: {session.get('title')}. {PROPOSE_STANCE}",
        "",
        "The questions of this part:",
    ]
    for qn in session.get("questions") or []:
        said = setup_read.fill_placeholders(qn.get("text"), holds)
        if said is not None:
            lines.append(f"- {said}")
    lines += ["", "What I have written so far:"]
    written = {}
    for row in drafts:
        if row["item"] == "end":  # `That is all` says nothing the person wrote
            continue
        try:
            value = json.loads(row["value_json"]) if row.get("value_json") else None
        except ValueError:
            value = row.get("value_json")
        words = _words(value, titles)
        if words:
            written.setdefault(row["question"], []).append(words)
    ordered = [qid for qid in index if qid in written] + [qid for qid in written if qid not in index]
    for qid in ordered:
        own = setup_read.fill_placeholders((index.get(qid) or {}).get("text"), holds)
        lines.append(f"- {own or 'An earlier answer'}")
        lines += [f"  - {words}" for words in written[qid]]
    if not written:
        lines.append("- nothing yet")
    lines += [
        "",
        "Answer with ONE JSON object and nothing else, in this shape:",
        '{"proposals": [{"title": "a few words", "type": "Goal, Milestone, Quest, Step or Habit", '
        '"reason": "why it helps, in a sentence", "position": 1, "test_of_done": "for a Goal or Milestone", '
        '"result": "for a Quest", "successor": "optional: what takes its place when it is done"}]}',
        "Use only the fields title, type, reason, position, test_of_done, result and successor. `position` is a whole number from 1 to 8, "
        "the square the item takes under its parent.",
    ]
    return {"ok": True, "result": {"prompt": "\n".join(lines)}, "prompt": "\n".join(lines)}


# ---------------------------------------------------------------- the prompt for one empty square (Ask my AI)
SQUARE_TITLE_MAX = 60  # a link carries the goal's title at most, so a long one is cut and the link stays short
_GOAL_KEYS = ("title", "test_of_done", "target_date", "result", "ongoing")
_WHY_KEYS = tuple(sorted(view.PRIVATE_KEYS - {"look_back_json"}))


def _square_asked(body):
    """`(parent id, position)` of a square asked for, or a refusal: a position is 1 to 8, the parent exists, the square is empty. Reads only."""
    for name in body:
        if name not in ("parent_id", "position", "idempotency_key"):
            raise Invalid("an_unknown_field_is_refused", f"'{name}' is not a field of this command.", name)
    parent, place = body.get("parent_id"), body.get("position")
    if not isinstance(parent, str) or not parent.strip():
        raise Invalid("parent_id_is_an_id", "Choose the goal this belongs under.", "parent_id")
    problem = gridfile.position_problem(place, "position")
    if problem:
        raise Invalid(problem[1], problem[2], problem[0])
    return parent, place


def _square_instructions(parent, place):
    """The ask itself, said once for both forms: read the square with the connector, one question at a time, end with `propose`, write nothing."""
    return [
        f"I want to fill the empty square at position {place} (of 1 to 8) under {parent}. {PROPOSE_STANCE}",
        "Read the goal and the squares around it with the Intendora connector, so you know what is already there.",
        "Ask me one question at a time to find what belongs in that square: a Goal, Milestone, Quest, Step or Habit.",
        f"When we agree, finish by calling `propose` for that square with parent_id {parent}, position {place}, type, title, reason and fields.",
        "Never write anything yourself: I confirm it in Intendora.",
    ]


def square_prompt(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: ARG001
    """The words to ask an AI about one empty square, in two forms: `linked` (what a link to the AI's app may carry: the square and the
    instructions, the goal's title at most, nothing private whatever the switch says) and `full` (what `Copy the prompt` copies: the goal, its
    test of done and, when the person lets AIs read it, its why, and what is already around the square; built by `view.ai_filter`, the rule the
    connector's reads meet, never a check of its own). Writes nothing."""
    _the_person_in_the_app(actor, via, connection)
    parent, place = _square_asked(body)
    found = store.query(q.NODE_BY_ID, {"id": parent})
    if not found:
        raise NotFound("no_such_node", f"There is no node '{parent}'.", "parent_id")
    if store.query(q.LIVE_CHILDREN_AT_POSITION, {"parent": parent, "position": place, "child": ""})[0]["n"]:
        raise Refused(
            "one_node_per_position_under_a_parent",
            "This position is already used under this Goal. Choose another position.",
            "position",
        )
    props = found[0]["props"]
    title = str(props.get("title") or "").strip()
    short = title if len(title) <= SQUARE_TITLE_MAX else title[: SQUARE_TITLE_MAX - 1].rstrip() + "…"
    steps = _square_instructions(parent, place)
    linked = "\n".join([f"Goal {parent}" + (f": {short}" if short else ""), *steps])

    around = sorted(store.query(q.PAGE_CHILDREN, {"id": parent}), key=lambda r: r["position"])
    goal = {
        k: props[k] for k in (*_GOAL_KEYS, *_WHY_KEYS, *(k for k in props if k.startswith("purpose_"))) if props.get(k)
    }
    settings = store.query(q.GET_SETTINGS)
    stored = settings[0]["props"].get("ai_reads_why") if settings else None
    seen = view.ai_filter(
        {
            "goal": {"id": parent, **goal},
            "around": [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "position": r["position"],
                    "type": next(iter(r["labels"] or []), None),
                }
                for r in around
            ],
        },
        True if stored is None else bool(stored),
        content.private_questions(content.load_script()),
    )
    lines = [f"My goal {parent}, as Intendora holds it:"]
    lines += [f"- {k.replace('_', ' ')}: {v}" for k, v in seen["goal"].items() if k != "id" and v not in (None, "", [])]
    lines += ["", "What is already in its 3x3:"]
    lines += [f"- position {r['position']}: {r['title']} ({r['id']})" for r in seen["around"]] or ["- nothing yet"]
    full = "\n".join([*lines, "", *steps])
    return {"ok": True, "result": {"linked": linked, "full": full}}


def _already_waiting(tx, session, scope, question, items):
    """The batch of waiting proposals that are exactly these items for this part, scope and question, or None. Compared through the one proposals query."""
    mine = sorted(to_json(payload) for payload, _ in items)
    batches = {}
    for row in tx.query(q.ALL_PROPOSALS):
        props = row["props"]
        if (
            props.get("status") == "waiting"
            and props.get("via") == "paste"
            and props.get("session") == session
            and props.get("scope") == scope
            and props.get("question") == question
        ):
            batches.setdefault(props.get("batch_id"), []).append(to_json(json.loads(props.get("payload_json") or "{}")))
    for batch, payloads in batches.items():
        if sorted(payloads) == mine:
            return batch
    return None


# ---------------------------------------------------------------- the checks, shared by the dry run and the write
def _check_item(tx, item, i, taken, parent):
    """`(payload, reason)` of one proposal of the block, or a refusal naming the field and its path."""
    path = f"proposals[{i}]"
    if not isinstance(item, dict):
        raise Invalid("a_node_is_an_object", "Each proposal must be an object.", path)
    for field in item:
        if field not in BLOCK_FIELDS:
            raise Invalid(
                "a_field_is_one_the_block_carries",
                f"'{field}' is not a field of an answer. Use {', '.join(BLOCK_FIELDS)}.",
                f"{path}.{field}",
            )
    reason = item.get("reason")
    node = proposals._node_payload(
        {k: item[k] for k in ("title", "type", "test_of_done", "result") if k in item}, i, "proposals"
    )
    kind = node["type"]
    for field in ("test_of_done", "result", "successor"):
        if field in item:
            proposals._text(item[field], f"{path}.{field}", "a_value_has_the_wrong_type", f"'{field}'")
    for field in ("test_of_done", "result"):
        if field in item and field not in m.TYPE_KEYS[kind]:
            raise Invalid("a_field_is_one_the_file_knows", f"A {kind} has no '{field}'.", f"{path}.{field}")
    proposals._text(reason, f"{path}.reason", "a_reason_cannot_be_empty", "A reason")
    payload = dict(node)
    if "successor" in item:
        payload["successor"] = item["successor"]
    if "position" in item and item["position"] is not None:
        place = item["position"]
        problem = gridfile.position_problem(place, f"{path}.position")
        if problem:
            raise Invalid(problem[1], problem[2], problem[0])
        if place in taken or (
            parent is not None
            and tx.query(q.LIVE_CHILDREN_AT_POSITION, {"parent": parent, "position": place, "child": ""})[0]["n"]
        ):
            raise Invalid(
                "one_node_per_position_under_a_parent",
                f"Position {place} is already used under this parent.",
                f"{path}.position",
            )
        taken.add(place)
        payload["position"] = place
    return payload, reason


def _plan(tx, ctx, session, scope_name, block, question_id=None):
    """`(question, scope, items, problems)`: the question the paste lands on, and for each proposal its payload and reason, or the problem that refuses it.

    With `question_id` (the question on the person's screen) the paste is filed under that question or refused in the question's own words, never
    under another; without it, under the first question of the part that takes proposals and does not refuse."""
    kinds = ("save_and_propose", "save_and_suggest")
    if question_id is not None:
        _, question, scope = proposals.check_question(
            tx, ctx, {"session": session["id"], "question": question_id, "scope": scope_name}, True, kinds=kinds
        )  # fmt: skip
    else:
        candidates = _questions_to_try(session)
        refused = None
        for question in candidates:
            try:
                _, question, scope = proposals.check_question(
                    tx, ctx, {"session": session["id"], "question": question["id"], "scope": scope_name}, True,
                    kinds=kinds,
                )  # fmt: skip
                break
            except Refused as exc:
                if exc.rule != "the_person_answers_first":
                    raise
                refused = refused or exc
        else:
            raise refused or Refused("an_ai_cannot_propose_here", "Nothing in this part takes proposals.", "session")
    parent = scope if scope != "centre" else None  # the goal the items sit under: the related goal, or the centre
    if parent is None:
        rows = tx.query(q.PAGE_CENTRE)
        parent = rows[0]["id"] if rows else None
    listed, problems, taken = block["proposals"], [], set()
    if not listed:
        raise Invalid("a_proposal_names_something", "Propose at least one item.", "proposals")
    items = []
    for i, item in enumerate(listed):
        try:
            items.append(_check_item(tx, item, i, taken, parent))
        except Invalid as exc:
            problems.append({"path": exc.path, "rule": exc.rule, "message": exc.message})
    return question, scope, items, problems


def _body(body, dry_run):
    probe = dict(body)
    if dry_run:
        probe.setdefault("idempotency_key", "a-dry-run-writes-nothing")
    key = _fields(probe, ("session", "scope", "text", "dry_run", "question"))
    return key  # noqa: RET504


def propose_pasted(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: ARG001
    """Repair and check a pasted answer; with `dry_run` say what would be proposed and write nothing, otherwise store each proposal as waiting."""
    _the_person_in_the_app(actor, via, connection)
    dry_run = body.get("dry_run", False)
    if not isinstance(dry_run, bool):
        raise Invalid("dry_run_is_true_or_false", "'dry_run' is true or false.", "dry_run")
    key = _body(body, dry_run)
    session = _session(body.get("session"))
    scope_name = body.get("scope") or "centre"
    question_id = body.get("question")
    if question_id is not None and not isinstance(question_id, str):
        raise Invalid("a_question_is_text", "Say which question this answers.", "question")
    block, repairs = repair(body.get("text"))
    if block is None:
        raise Invalid(
            NOT_A_BLOCK,
            "This is not an answer block. Ask the assistant for the JSON object only, and paste that.",
            "text",
        )

    if dry_run:
        tx = SimpleNamespace(query=store.query)  # a read: nothing is opened, nothing is written
        ctx = context_for(store.query, actor, via, now=now)
        _question, _scope, items, problems = _plan(tx, ctx, session, scope_name, block, question_id)
        would = [{**payload, "reason": reason} for payload, reason in items]
        return {"ok": True, "result": {"repairs": repairs, "would_propose": would, "problems": problems}}

    def work(tx, ctx):
        replay = tx.query(q.EVENT_BY_KEY, {"key": key})
        if replay:  # a retry with the same key writes nothing more
            first = json.loads(replay[0]["after_json"] or "{}")
            return {
                "ok": True,
                "result": {
                    "replayed": True,
                    "batch_id": first.get("batch_id"),
                    "repairs": repairs,
                    "event_id": replay[0]["id"],
                },
            }
        question, scope, items, problems = _plan(tx, ctx, session, scope_name, block, question_id)
        if problems:
            first = problems[0]
            raise Invalid(first["rule"], first["message"], first["path"])
        same = _already_waiting(tx, str(session["id"]), scope, question["id"], items)
        if same:  # pasted twice: nothing is stacked, and the person is told where they stand
            return {
                "ok": True,
                "result": {
                    "replayed": False, "already_waiting": True, "batch_id": same, "repairs": repairs,
                    "message": "These proposals are already waiting.",
                },
            }  # fmt: skip
        batch = proposals._new_id("b")
        stamp = ctx.clock().isoformat()
        common = {
            "batch_id": batch,
            "proposed_by": PROPOSED_BY,
            "via": "paste",
            "created_at": stamp,
            "status": "waiting",
        }
        common |= {"session": str(session["id"]), "scope": scope, "question": question["id"]}
        listed, first_event = [], None
        for n, (payload, reason) in enumerate(items):
            props = {
                "id": proposals._new_id("p"),
                "kind": "node",
                "payload_json": to_json(payload),
                "suggested_reason": reason,
                **common,
            }
            tx.query(q.CREATE_PROPOSAL, {"props": props})
            written = proposals._proposed_event(tx, ctx, props, key if n == 0 else None)
            first_event = first_event or written
            listed.append({k: v for k, v in props.items() if k in ("id", "kind", "status")})
        return {
            "ok": True,
            "result": {
                "replayed": False, "batch_id": batch, "proposals": listed, "repairs": repairs, "event_id": first_event,
            },
        }  # fmt: skip

    return run.service_write(store, actor=actor, via=via, work=work, now=now)


# ---------------------------------------------------------------- the paste's one undo (step 14b)
def check_undo(tx, event_id):
    """Refuse (raise) what taking back this paste would refuse: not a paste, or nothing of it waits any more. Reads only; returns
    `(batch id, the ids still waiting)`. `tx` may be the store."""
    rows = tx.query(q.EVENT_FOR_REVERSAL_10E1, {"id": event_id})
    try:
        batch = json.loads((rows[0]["after_json"] if rows else None) or "{}").get("batch_id")
    except ValueError:
        batch = None
    found = tx.query(q.PASTE_BATCH_14B, {"batch": batch}) if batch else []
    if not found or any(r["via"] != "paste" for r in found):
        raise Refused("that_kind_of_event_is_not_undone_here", "This kind of event cannot be undone here.", "event_id")
    waiting = [r["id"] for r in found if r["status"] == "waiting"]
    if not waiting:
        raise Refused("nothing_of_this_paste_is_waiting", "Nothing of this paste is waiting any more.", "event_id")
    return batch, waiting


def undo(tx, ctx, event_id, key, command):
    """Take back the whole paste whose first `proposed` event is `event_id`: each proposal of its batch that still waits is withdrawn, and
    one `undone` event says so. No square and no node changes; a proposal already decided stays as it was. Returns the events written."""
    from intendora.ops.events import append_event

    batch, waiting = check_undo(tx, event_id)
    at = ctx.clock().isoformat()
    for proposal_id in waiting:
        tx.query(q.UPDATE_PROPOSAL, {"id": proposal_id, "props": {"status": "withdrawn", "decided_at": at}})
    return [
        append_event(
            tx,
            ctx,
            "reverse_event",
            kind="undone",
            on_settings=True,
            reverses=event_id,
            idempotency_key=key,
            after={"command": command, "batch_id": batch},
        )
    ]
