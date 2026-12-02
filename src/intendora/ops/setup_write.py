"""Writing the setup: answers as drafts, sessions opened and passed, and the completion of the setup (slice 5c; architecture 8.3).

A draft is not the person's kept words, so saving one writes no event (A-22). The exceptions are the Settings the setup touches:
`2.7b` answered `No` sets the return point, a session whose script says `keep: none` saves its Settings answers straight in
(8.5 in the part `first-day`), opening a session and passing an optional one are recorded on the Settings, and the first time the four
tests of 8.3 hold the day is written once. Each of those is one `changed` event on the Settings record.

An AI saves the person's words relayed: a draft written through a connection is `written_by: person` and `written_via: ai:<id>`.
What an AI may do on each question is the question's own `ai` field, judged on the caller, never on `written_by`.
"""

import dataclasses
import datetime
import json
import re

from intendora import content
from intendora import queries as q
from intendora.content import shapes
from intendora.ops import Invalid, NotFound, Refused, run
from intendora.ops import setup_position as position
from intendora.ops.context import context_for
from intendora.ops.events import append_event

MARKER = {"not_yet_known": True}
RETURN_QUESTION, RETURN_POINT = "2.7b", "2.7a"  # `No` to 2.7b sends the person back to 2.7a (ruling 9)
NEAREST_QUESTION = "5.3"  # the last Milestone named before `That is all` is the nearest one (ruling 5)
DATE_FIELDS = ("due_date", "target_date")
_HANDLE_NUMBER = re.compile(r"\d+")

NEEDS_NEAREST = "the_nearest_milestone_needs_a_test_of_done_and_a_date"


# ---------------------------------------------------------------- the script, read by id
def _index(script):
    """`{question id: (part or None, question, False)}` for every question of the script; a capture has no part."""
    found = {}
    for part in script["sessions"]:
        for question in part["questions"]:
            found[question["id"]] = (part, question, False)
        for branch in part.get("branches", []):
            for question in branch.get("questions", []):
                found[question["id"]] = (part, question, False)
    for question in script.get("captures", []):
        found[question["id"]] = (None, question, False)
    return found


def _session_of(script, session):
    found = position.part_of(script, session) if isinstance(session, str) else None
    if found is None:
        raise NotFound("no_such_session", f"There is no part '{session}'.", "session")
    return found


def _is_ai(actor, via):
    return str(via).startswith("ai:") or str(actor).startswith("agent:")


def _is_marker(value):
    return isinstance(value, dict) and value.get("not_yet_known") is True


def _json(value):
    return json.dumps(value, ensure_ascii=False)


def _load(text, default=None):
    return json.loads(text) if isinstance(text, str) else default


def _public(props):
    """One draft as a door shows it: its JSON decoded."""
    return {
        "key": props["key"],
        "session": props["session"],
        "scope": props["scope"],
        "question": props["question"],
        "item": props["item"],
        "value": _load(props.get("value_json")),
        "value_source": props.get("value_source"),
        "status": props.get("status"),
        "rev": props.get("rev"),
        "written_by": props.get("written_by"),
        "written_via": props.get("written_via"),
        "alts": _load(props.get("alts_json"), []),
        "suggestion": _load(props.get("suggestion_json")),
        "suggested_by": props.get("suggested_by"),
    }


def _get_draft(tx, key):
    rows = tx.query(q.GET_DRAFT, {"key": key})
    return rows[0]["props"] if rows else None


def _settings(tx):
    rows = tx.query(q.GET_SETTINGS)
    return rows[0]["props"] if rows else None


def _stamp(ctx):
    return ctx.clock().isoformat()


def _person(ctx):
    """The context of a Settings change the person made, even when an AI relayed it (B4): actor `person`, the door's via."""
    return dataclasses.replace(ctx, actor="person")


# ---------------------------------------------------------------- the refusals before the write
def _check_one_thing(body):
    given = [
        name
        for name in ("value", "suggestion", "use_suggestion", "skip", "that_is_all", "withdraw")
        if name in body and body[name] is not None and (name == "value" or body[name] is not False)
    ]
    if len(given) != 1:
        raise Invalid(
            "a_save_carries_exactly_one_thing",
            "Send one thing: an answer, a suggestion, the suggestion as it stands, a skip, or That is all.",
            "value",
            "Say what this call saves: the answer, a suggestion, the adopted suggestion, a skip or `That is all`.",
        )
    return given[0]


def _check_second_link(tx, item):
    """A 5.r item `<node handle>><Milestone handle>` is a node's second link, to the nearest Milestone only (Story 7.6): the highest-numbered 5.3 item of its goal."""
    node, _, target = item.partition(">")
    if not node or not target or ">" in target or not _handle_exists(tx, node):
        raise Invalid(
            "an_item_names_a_thing_of_this_question", f"'{item}' is not a thing 5.r is about.", "item",
            "Name the node, then `>`, then the nearest Milestone.",
        )  # fmt: skip
    return node, target


def _nearest_milestone(tx, scope):
    nearest = _nearest_of(tx.query(q.MILESTONE_ITEMS_OF_SCOPE, {"scope": scope}))
    return f"new:5.3.{nearest['item']}" if nearest else None


def _check_scope(tx, session, scope):
    if position.is_for_a_goal(session):
        position.check_goal_scope(tx.query, scope)


def _check_not_kept(settings, session, scope):
    key = _session_key(session, scope)
    if key in {str(k) for k in (settings or {}).get("setup_kept") or []}:
        raise Refused(
            "this_session_is_already_kept",
            f"{session.get('title') or session['id']} is already kept, so it takes no more answers here.",
            "session",
            "Reopen it in Intendora first.",
        )


def _is_repeated(question):
    return position.is_repeated(question)


def _handle_exists(tx, handle, question_kind=None):
    """True when `handle` names a thing a `for_each` question can be about: a kept node, a draft, or a `new:` thing of a question."""
    if question_kind == "later_idea":
        return bool(tx.query(q.GET_DRAFTS_OF_QUESTION_ITEM, {"question": "L.0", "item": handle}))
    if question_kind == "success":  # 3.2: the item of a success 3.1 holds
        return bool(tx.query(q.GET_DRAFTS_OF_QUESTION_ITEM, {"question": "3.1", "item": handle}))
    if handle.startswith("draft:"):
        return _get_draft(tx, handle[len("draft:") :]) is not None
    if handle.startswith("new:"):
        source, _, number = handle[len("new:") :].rpartition(".")
        if not source or not _HANDLE_NUMBER.fullmatch(number):
            return False
        if tx.query(q.GET_DRAFTS_OF_QUESTION_ITEM, {"question": source, "item": number}):
            return True
        for row in tx.query(q.GET_DRAFTS_OF_QUESTION_ITEM, {"question": source, "item": "0"}):  # a ranked list: place n
            listed = _load(row["props"].get("value_json"))
            place = int(number)
            if isinstance(listed, list) and 1 <= place <= len(listed):
                entry = listed[place - 1]
                if isinstance(entry, dict) and "title" in entry:
                    return True
        return False
    return bool(tx.query(q.NODE_BY_ID, {"id": handle}))


def _repeated_items(tx, scope):
    """`[(number, title)]` of the goal's 5.1 items typed `repeated` at 5.2, in number order: what 6.1 offers as Habits."""
    held = {r["props"]["key"]: _load(r["props"].get("value_json")) for r in tx.query(q.ALL_DRAFTS)}
    out = []
    for key, value in held.items():
        head, _, number = key.rpartition("|5.1|")
        if head == scope and number.isdigit() and held.get(f"{scope}|5.2|new:5.1.{number}") == "repeated":  # noqa: SIM102
            if isinstance(value, str):
                out.append((int(number), value))
    return sorted(out)


def _name_6_1_items(tx, scope, value):
    """6.1's list with each `{item}` named by its 5.1 number or its exact 5.1 title turned into the `draft:<key>` reference the Keep reads; a number or a title that is not a repeated 5.1 item is refused."""
    if not isinstance(value, list):
        return value
    offered = None
    out = []
    for entry in value:
        named = entry.get("item") if isinstance(entry, dict) and "item" in entry else None
        whole = isinstance(named, int) and not isinstance(named, bool)
        by_number = whole or (isinstance(named, str) and named.strip().isdigit())
        if named is None or (isinstance(named, str) and named.startswith(("draft:", "new:"))):
            out.append(entry)
            continue
        if not (by_number or isinstance(named, str)):
            out.append(entry)  # the shape check refuses it in its own words
            continue
        if offered is None:
            offered = _repeated_items(tx, scope)
        if by_number:
            hit = [n for n, _ in offered if n == int(str(named).strip())]
        else:
            hit = [n for n, t in offered if t == named]
        if not hit:
            listed = "; ".join(f"{n}. {t}" for n, t in offered) or "none"
            raise Invalid(
                "an_item_of_6_1_is_a_repeated_5_1_item",
                f"'{named}' is not one of the things you said you repeat. These are: {listed}.",
                "value",
                "Name an item by its number or its exact title, or give a new Habit as {title}.",
            )
        out.append({"item": f"draft:{scope}|5.1|{hit[0]}"})
    return out


def _kept_handle(tx, question, item):
    """The id of the goal a handle was kept as (`new:4.1.1` after the ring is kept); any other item is returned as it is."""
    if question.get("for_each") and item.startswith("new:"):
        rows = tx.query(q.GOAL_BY_SETUP_HANDLE, {"handle": item})
        if rows:
            return rows[0]["id"]
    return item


def _check_item(tx, question, item, that_is_all, reopened=lambda: False):
    """The item rules: `"0"` for one answer, `"1"` to `"n"` for a repeated one, `"end"` for the mark, a handle for a `for_each`."""
    qid = question["id"]
    if that_is_all:
        if not _is_repeated(question):
            raise Invalid(
                "an_item_is_0_for_one_answer",
                f"Question {qid} takes one answer, so it has no That is all.",
                "that_is_all",
                'Save the answer at item "0".',
            )
        return
    if question.get("for_each"):
        if not _handle_exists(tx, item, question.get("for_each")):
            raise Invalid(
                "an_item_names_a_thing_of_this_question",
                f"'{item}' is not a thing {qid} is about.",
                "item",
                "Name it by its id, or by its handle (for example `new:4.1.1`) once it has been saved.",
            )
        return
    if _is_repeated(question):
        if not item.isdigit() or int(item) < 1:
            raise Invalid(
                "an_item_names_a_thing_of_this_question",
                f'{qid} takes its answers one at a time: item "1", "2", and so on.',
                "item",
                'Use item "1" for the first answer.',
            )
        cap = question.get("repeat_max")
        if (
            cap is not None and int(item) > cap and not reopened()
        ):  # a reopened part may hold more than the first sitting asked for
            raise Invalid(
                "a_repeated_question_takes_at_most_its_maximum",
                f"{qid} takes at most {cap} answers.",
                "item",
                "Send `that_is_all` instead, or edit one of the answers already saved.",
            )
        return
    if item != "0":
        raise Invalid(
            "an_item_is_0_for_one_answer",
            f'{qid} takes one answer, so its item is "0".',
            "item",
            'Use item "0".',
        )


def _check_caller_may(question, kind, ai, reads_why, private):
    """What the question's `ai` field lets an AI do, and the privacy switch; a suggestion is an AI's only."""
    permission = question.get("ai")
    if ai and permission == "none":
        raise Refused(
            "an_ai_cannot_answer_this_question",
            f"Question {question['id']} is answered in the app, by the person.",
            "question",
            "Ask the person to answer it in the app.",
        )
    if kind in ("suggestion", "use_suggestion") and not (ai and permission in ("save_and_suggest", "save_and_propose")):
        raise Refused(
            "an_ai_cannot_suggest_here",
            f"Question {question['id']} takes the person's own words, not a suggestion.",
            "suggestion",
            "Save what the person said.",
        )
    if ai and not reads_why and question["id"] in private:
        raise Refused(
            "this_answer_is_kept_from_ais",
            "The person keeps the answers to this question from AIs.",
            "question",
            "The person writes it in the app.",
        )


def _dates_in(question, value):
    """Every date in an answer: the answer of a date question, and the `due_date` and `target_date` fields at any depth."""
    if question.get("kind") == "date" and isinstance(value, str):
        yield value
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            for key, inner in item.items():
                if key in DATE_FIELDS and isinstance(inner, str):
                    yield inner
                else:
                    stack.append(inner)
        elif isinstance(item, list):
            stack.extend(item)


def _in_the_past(question, value, today):
    for text in _dates_in(question, value):
        try:
            if datetime.date.fromisoformat(text) < today:
                return True
        except ValueError:
            continue
    return False


def _base_rev(body):
    base = body.get("base_rev", 0)
    if base is None:
        return 0
    if isinstance(base, str) and base.isdigit():
        base = int(base)
    if isinstance(base, bool) or not isinstance(base, int) or base < 0:
        raise Invalid(
            "a_base_revision_is_a_whole_number",
            "The answer's revision is a whole number, 0 or more.",
            "base_rev",
            "Send 0 or the `rev` you read.",
        )
    return base


def _nearest_of(rows):
    """The 5.3 draft with the highest number: the last Milestone named is the nearest one (ruling 5). The one rule, for `That is all` and for a second link."""
    return max((r for r in rows if str(r["item"]).isdigit()), key=lambda r: int(r["item"]), default=None)


def _check_nearest(tx, scope, session_id):
    """`That is all` on 5.3: the nearest Milestone, the last one named, has a test of done and a date (ruling 5)."""
    items = [
        r["props"]
        for r in tx.query(q.LIST_DRAFTS_OF_SESSION_SCOPE, {"session": session_id, "scope": scope})
        if r["props"]["question"] == NEAREST_QUESTION and r["props"]["item"].isdigit()
    ]
    nearest = _nearest_of(items)
    value = _load(nearest.get("value_json")) if nearest else None
    if (
        not isinstance(value, dict)
        or _is_marker(value.get("test_of_done", MARKER))
        or _is_marker(value.get("target_date", MARKER))
    ):
        raise Refused(
            NEEDS_NEAREST,
            "The nearest Milestone needs a test of done and a date before the list ends.",
            "that_is_all",
            "Give the last Milestone you named a test of done and a date.",
        )


# ---------------------------------------------------------------- the settings a save may touch
def _settings_name(question):
    stored = question.get("stores")
    if isinstance(stored, str) and stored.startswith("settings.") and stored.count(".") == 1:
        return stored.split(".", 1)[1]
    return None


def _set_settings_value(tx, ctx, name, value):
    """Change one Settings field as the person's act: one `changed` event, none when the value is already there."""
    stored = _settings(tx)
    if stored is None or stored.get(name) == value:
        return False
    tx.query(q.UPDATE_SETTINGS, {"props": {**stored, name: value}})
    append_event(
        tx, _person(ctx), "save_draft", on_settings=True, kind="changed",
        before={name: stored[name]} if name in stored else None, after={name: value},
    )  # fmt: skip
    return True


def _return_point(tx, ctx, draft_value):
    """2.7b answered `No` sends the person back to 2.7a (ruling 9); a later answer other than `No` takes the point away."""
    stored = _settings(tx)
    if stored is None:
        return
    if draft_value == "No":
        _set_settings_value(tx, ctx, "setup_return_to", RETURN_POINT)
    elif stored.get("setup_return_to") == RETURN_POINT:
        rest = {k: v for k, v in stored.items() if k != "setup_return_to"}
        tx.query(q.UPDATE_SETTINGS, {"props": rest})
        append_event(
            tx, _person(ctx), "save_draft", on_settings=True, kind="changed",
            before={"setup_return_to": RETURN_POINT}, after={"setup_return_to": None},
        )  # fmt: skip


# ---------------------------------------------------------------- the write rule
def _write_draft(tx, ctx, session, question, key, parts, kind, value, base_rev, actor, via):
    """Create or change the draft at `key`; returns `(props, conflict)`. A first save is `rev: 1`; see the write rule of 8.3."""
    now = _stamp(ctx)
    existing = _get_draft(tx, key)
    scope, item = parts
    base = {
        "key": key,
        "session": str(session["id"]),
        "scope": scope,
        "question": question["id"],
        "item": item,
    }
    if kind == "suggestion":
        props = {"suggestion_json": _json(value), "suggested_by": actor, "suggested_at": now}
        if existing is None:
            created = {
                **base,
                "status": "open",
                "rev": 0,
                "alts_json": "[]",
                "written_by": "person",
                "written_via": via,
                "updated_at": now,
                **props,
            }
            tx.query(q.CREATE_DRAFT, {"props": created})
        else:
            tx.query(q.UPDATE_DRAFT, {"key": key, "props": props})
        return _get_draft(tx, key), False
    written = {"written_by": "person", "written_via": via, "updated_at": now}
    if kind == "skip":
        props = {"status": "skipped", "value_source": "person", "value_json": "null", **written}
        if existing is None:
            tx.query(q.CREATE_DRAFT, {"props": {**base, "rev": 1, "alts_json": "[]", **props}})
        else:
            tx.query(q.UPDATE_DRAFT, {"key": key, "props": {**props, "rev": int(existing["rev"]) + 1}})
        return _get_draft(tx, key), False
    source = "suggested_adopted" if kind == "use_suggestion" else "person"
    if existing is None:
        tx.query(
            q.CREATE_DRAFT,
            {
                "props": {
                    **base,
                    "status": "open",
                    "rev": 1,
                    "alts_json": "[]",
                    "value_source": source,
                    "value_json": _json(value),
                    **written,
                }
            },
        )
        return _get_draft(tx, key), False
    current = _load(existing.get("value_json"))
    rev = int(existing["rev"])
    if kind == "use_suggestion" or base_rev == rev:
        tx.query(
            q.UPDATE_DRAFT,
            {
                "key": key,
                "props": {
                    "value_json": _json(value),
                    "value_source": source,
                    "status": "open",
                    "rev": rev + 1,
                    **written,
                },
            },
        )
        return _get_draft(tx, key), False
    alts = _load(existing.get("alts_json"), [])
    mine = next(
        (a for a in alts if (a.get("written_by"), a.get("written_via")) == ("person", via)), None
    )  # this door's own version
    if (
        current == value
    ):  # the value held already: a retry, or this door typing back to it, which leaves it no version of its own
        if mine is None:
            return existing, False
        alts.remove(mine)
        tx.query(q.UPDATE_DRAFT, {"key": key, "props": {"alts_json": _json(alts)}})
        return _get_draft(tx, key), False
    if any(a.get("value") == value for a in alts):
        return existing, False  # a retry: nothing changes
    if (
        mine is not None
    ):  # one version per door: a later burst of the same typing replaces it (check 69 keeps another door's)
        mine.update(value=value, at=now)
    else:
        alts.append({"value": value, "written_by": "person", "written_via": via, "at": now, "conflict": True})
    tx.query(q.UPDATE_DRAFT, {"key": key, "props": {"alts_json": _json(alts)}})
    return _get_draft(tx, key), True


LATER_QUESTION = "L.0"  # `Not now, later`: the ideas set aside


def _next_idea_number(tx, scope):
    """One past the highest number of the ideas already set aside under `scope` (1 when there are none)."""
    taken = [
        int(r["item"]) for r in tx.query(q.LATER_IDEA_ITEMS_OF_SCOPE, {"scope": scope}) if str(r["item"]).isdigit()
    ]
    return max(taken, default=0) + 1


def restore_set_aside(tx, before):
    """Bring back the idea `Let it go` removed, parked, with the same words (called by `reverse_event` with the event's `before_json`)."""
    kept = (_load(before, {}) or {}).get("let_it_go")
    if not isinstance(kept, dict) or "key" not in kept:
        raise NotFound("no_idea_to_bring_back", "That event holds no idea to bring back.", "event_id")
    if _get_draft(tx, kept["key"]) is not None:
        raise Refused(
            "this_idea_was_set_aside_again", "An idea with this number was saved again since.", "event_id",
            "Keep the new one, or let it go first.",
        )  # fmt: skip
    tx.query(q.CREATE_DRAFT, {"props": {**kept, "status": "parked"}})


def save_draft(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: ARG001, C901
    """Save one answer, a suggestion, a skip or `That is all` as a draft (or, for a session with no Keep, straight into Settings)."""
    ai = _is_ai(actor, via)

    def work(tx, ctx):  # noqa: C901
        script = content.load_script()
        index = _index(script)
        qid = body.get("question")
        named = _session_of(script, body.get("session")) if body.get("session") is not None else None
        if qid not in index:
            raise NotFound("no_such_question", f"There is no question '{qid}'.", "question")
        owner, question, _ = index[qid]
        capture = owner is None  # an idea set aside is saved from any door, in any part
        session = named or owner or script["sessions"][0]
        asked_also = qid in ((session.get("asks_also") or {}).get("questions") or [])
        if not capture and not asked_also and owner["id"] != session["id"]:
            raise Invalid(
                "a_question_belongs_to_its_session",
                f"Question {qid} belongs to the part '{owner['id']}', not '{session['id']}'.",
                "session",
                f"Send session {owner['id']}.",
            )
        kind = _check_one_thing(body)
        scope = body.get("scope") or "centre"
        if not isinstance(scope, str):
            raise Invalid("a_scope_is_text", "Say which goal: the centre goal, or one of the goals around it.", "scope")
        if not capture and not position.is_for_a_goal(session) and session.get("repeat") != "per_moment":
            scope = "centre"  # a part for no goal keeps its drafts under the centre, whatever scope the caller sent
        if not capture:
            _check_scope(tx, session, scope)
        keepless = position.keeps_none(session) and not capture
        stored = _settings(tx)
        if not keepless and not capture:
            _check_not_kept(stored, session, scope)
        raw = body.get("item")
        if raw is None and qid == LATER_QUESTION and kind in ("value", "use_suggestion"):
            raw = _next_idea_number(
                tx, scope
            )  # an idea sent with no number gets the next free one of its scope, here in the transaction
        item = "end" if kind == "that_is_all" else ("0" if raw is None else str(raw))
        second = None
        if qid == "5.r" and kind == "value" and ">" in item:
            second = _check_second_link(tx, item)
            if second[1] != _nearest_milestone(tx, scope):
                raise Refused(
                    "a_second_link_goes_to_the_nearest_milestone",
                    "A second link goes to the nearest Milestone only.",
                    "item",
                    "Name the Milestone with the highest number at 5.3.",
                )  # fmt: skip
        else:
            item = _kept_handle(tx, question, item)
            if kind != "withdraw":
                from intendora.ops import reopen

                _check_item(
                    tx,
                    question,
                    item,
                    kind == "that_is_all",
                    lambda: reopen.was_kept(tx, _session_key(session, scope)) is not None,
                )
        reads_why = True if ctx.settings.get("ai_reads_why") is None else bool(ctx.settings.get("ai_reads_why"))
        _check_caller_may(question, kind, ai, reads_why, content.private_questions(script))
        if kind == "withdraw":  # a line the person deleted from a list: the draft goes, nothing reaches the grid
            held = f"{scope}|{qid}|{item}"
            if _get_draft(tx, held) is None:
                raise Refused(
                    "no_such_draft_item_to_withdraw", f"There is no draft '{held}' to withdraw.", "item",
                    "Name an item that was saved.",
                )  # fmt: skip
            tx.query(q.DELETE_DRAFTS, {"keys": [held]})
            return {
                "ok": True,
                "result": {"draft": None, "rev": None, "conflict": False, "date_in_past": False, "withdrawn": held},
            }
        if kind == "skip" and not question.get("optional"):
            raise Refused(
                "only_an_optional_question_is_skipped",
                f"{qid} is not optional, so it cannot be skipped.",
                "skip",
                "Answer it, or write `Not yet known` where the question allows it.",
            )
        value = (
            {"that_is_all": True}
            if kind == "that_is_all"
            else body.get(kind)
            if kind in ("value", "suggestion")
            else None
        )
        if kind in ("value", "suggestion"):
            if qid == "6.1":
                value = _name_6_1_items(tx, scope, value)
            shapes.check_value(question, value)
        base_rev = _base_rev(body)
        if kind == "that_is_all" and qid == NEAREST_QUESTION:
            _check_nearest(tx, scope, str(session["id"]))

        name = _settings_name(question) if keepless else None
        straight = kind == "skip" or (kind == "value" and (isinstance(value, str) or _is_marker(value)))
        if (
            name is not None and straight
        ):  # a session with no Keep: its text goes into Settings as typed, a skip writes nothing
            if kind == "value" and isinstance(value, str):
                _set_settings_value(tx, ctx, name, value)
                check_complete(tx, context_for(tx.query, actor, via, now=ctx.clock(), connection=connection))
            return {"ok": True, "result": {"draft": None, "rev": None, "conflict": False, "date_in_past": False}}

        key = f"{scope}|{qid}|{item}"
        if kind == "use_suggestion":
            existing = _get_draft(tx, key)
            held = _load(existing.get("suggestion_json")) if existing else None
            if held is None:
                raise Refused(
                    "an_ai_cannot_suggest_here",
                    "There is no suggestion here to use.",
                    "use_suggestion",
                    "Save a suggestion first.",
                )
            value = held
        past = kind in ("value", "use_suggestion") and _in_the_past(question, value, ctx.today())
        props, conflict = _write_draft(
            tx, ctx, session, question, key, (scope, item), kind, value, base_rev, actor, via
        )
        if (
            qid == LATER_QUESTION and props.get("status") != "parked"
        ):  # an idea set aside is parked from the moment it is saved
            tx.query(q.SET_DRAFT_STATUS, {"key": key, "status": "parked"})
            props = _get_draft(tx, key)
        if qid == RETURN_QUESTION and kind in ("value", "use_suggestion"):
            _return_point(tx, ctx, _load(props.get("value_json")))
        return {
            "ok": True,
            "result": {"draft": _public(props), "rev": props["rev"], "conflict": conflict, "date_in_past": past},
        }

    return run.service_write(store, actor=actor, via=via, connection=connection, work=work, now=now)


# ---------------------------------------------------------------- sessions opened and passed
def _session_key(session, scope):
    """`<part id>` for a part done once, `<part id>:<scope>` for one done for each goal or at each of its moments."""
    sid = str(session["id"])
    return f"{sid}:{scope}" if position.is_for_a_goal(session) or session.get("repeat") == "per_moment" else sid


def _open_scope(tx, session, scope):
    """The scope an opened part is recorded under: a goal for a part for a goal, the run for a part at each moment, else `centre`."""
    if position.is_for_a_goal(session):
        position.check_goal_scope(tx.query, scope)
        return scope
    if session.get("repeat") == "per_moment":
        return scope or "1"
    return scope or "centre"


def _add_to_list(tx, ctx, name, key, op):
    """Add `key` to one of the Settings lists once, as the person's act with one `changed` event; False when it was there."""
    stored = _settings(tx)
    if stored is None:
        return False
    held = [str(k) for k in stored.get(name) or []]
    if key in held:
        return False
    tx.query(q.UPDATE_SETTINGS, {"props": {**stored, name: [*held, key]}})
    append_event(
        tx, _person(ctx), op, on_settings=True, kind="changed",
        before={name: held} if held else None, after={name: [*held, key]},
    )  # fmt: skip
    return True


def open_session(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: ARG001
    """Open a session: record it once and say where it stands. A store with no Settings records nothing."""
    script = content.load_script()
    session = _session_of(script, body.get("session"))
    asked = body.get("scope")
    shown = {}

    def work(tx, ctx):
        scope = _open_scope(tx, session, asked)
        shown["scope"] = scope
        position.check_needs(session, scope, _settings(tx) or {}, tx.query)
        opened = _add_to_list(tx, ctx, "setup_opened", _session_key(session, scope), "open_session")
        check_complete(tx, context_for(tx.query, actor, via, now=ctx.clock(), connection=connection))
        return opened

    opened = run.service_write(store, actor=actor, via=via, connection=connection, work=work, now=now)
    from intendora.ops import setup_read

    read = setup_read.read_session_script(
        store, actor=actor, via=via, session=session["id"], scope=shown["scope"], now=now, connection=connection
    )
    return {"ok": True, "result": {"opened": opened, "position": read["position"]}}


def skip_session(store, body, *, actor, via, now=None, connection=None, centre=None):  # noqa: ARG001
    """Pass a part the script says is optional: recorded once as the person's act."""
    script = content.load_script()
    session = _session_of(script, body.get("session"))
    if not position.may_be_passed(session):
        raise Refused(
            "only_an_optional_part_is_passed",
            "Only a part the script marks optional can be passed.",
            "session",
            "Answer this part, or pass the one the script marks optional.",
        )

    def work(tx, ctx):
        passed = _add_to_list(tx, ctx, "setup_skipped", str(session["id"]), "skip_session")
        check_complete(tx, context_for(tx.query, actor, via, now=ctx.clock(), connection=connection))
        return passed

    passed = run.service_write(store, actor=actor, via=via, connection=connection, work=work, now=now)
    return {"ok": True, "result": {"skipped": passed, "session": session["id"]}}


# ---------------------------------------------------------------- when setup is complete (8.3, A-25)
HORIZON_DAYS = 35  # far enough for the last weekday of a month to come round


def _has_a_target_on_its_own_day(tx, projected, today):
    """A-16: when nothing has a target today, a live Habit of a related Goal that is scheduled on a later day counts (a Thursday-only or a monthly one).
    The day's own schedule decides, through the one function that gives a square its target on a given day."""
    from datetime import timedelta

    from intendora import schedule

    for state in projected["nodes"]:
        if state["type"] != "habit" or state["state"] != "resting":  # live and not due today
            continue
        found = tx.query(q.NODE_BY_ID, {"id": state["node_id"]})
        if found and any(
            schedule.habit_target(found[0]["props"], today + timedelta(days=n)) > 0 for n in range(1, HORIZON_DAYS + 1)
        ):
            return True
    return False


def check_complete(tx, ctx):
    """Write `setup_complete_on` the first time the four tests of 8.3 hold; True when it wrote. Never writes it again.

    The tests: the part the script says ends the setup is opened; the centre Goal has a test of done; some square has a target today;
    every link has a reason. The fourth test of 8.3, the successor chain, always holds in this stretch.
    """
    settings = ctx.settings
    opened = {str(k) for k in settings.get("setup_opened") or []}
    if (
        settings.get("setup_complete_on") is not None or not opened
    ):  # the cheap answers first: this runs after every write
        return False
    ends = [str(p["id"]) for p in position.sessions() if p.get("ends_setup")]
    if not any(v == end or v.startswith(end + ":") for end in ends for v in opened):
        return False
    stored = _settings(tx)
    if stored is None:
        return False
    from intendora.ops import day as day_mod

    today = ctx.today()
    projected = day_mod.project(tx.query, ctx, today)
    inputs = projected.get("inputs")
    if not inputs or not inputs["centre"].get("test_of_done"):
        return False
    if not any(n["target"] > 0 for n in projected["nodes"]) and not _has_a_target_on_its_own_day(tx, projected, today):
        return False
    if tx.query(q.LINKS_WITHOUT_REASON_ASKED)[0]["n"]:
        return False
    tx.query(q.UPDATE_SETTINGS, {"props": {**stored, "setup_complete_on": today}})
    append_event(
        tx, dataclasses.replace(ctx, actor="system"), "check_setup_complete", on_settings=True, kind="changed",
        after={"setup_complete_on": today},
    )  # fmt: skip
    return True
