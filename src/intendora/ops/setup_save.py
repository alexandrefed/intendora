"""The two writes of the setup: `save` and `remove` (the page and the AI, one body).

Every save is final at once: a node is stored with its type label and `Node` from the first answer, so every read of the grid sees it. While
the setup is going on a save writes no History event; the save that finishes it writes `setup_complete_on`, and events start from then on. A link
between two goals is made only when the save carries the person's reason. What each type needs comes from `model.SCHEMA`; `setup_schema`
parses the words once and refuses what is missing.
"""

import dataclasses
import json
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from intendora import addresses
from intendora import model as m
from intendora import queries as q
from intendora.content import shapes
from intendora.ops import Invalid, NotFound, OpError, Refused, follows, ids, met, run, setup_effects, setup_needs
from intendora.ops import links as links_mod
from intendora.ops import setup_schema as schema
from intendora.ops.events import append_event
from intendora.ops.setup_dates import date_words, last_day
from intendora.queries import guide as gq

OP = "save"
NOT_YET_KNOWN = m.NOT_YET_KNOWN
NODE_TYPES = tuple(t for t in m.SCHEMA if t != "Settings")  # the settings record has no id and is no node of the graph
_LABELS = " OR ".join(f"n:{t}" for t in NODE_TYPES)
FIND = f"MATCH (n) WHERE n.id = $id AND ({_LABELS}) RETURN labels(n) AS labels, properties(n) AS props"
OF_TYPE = {t: f"MATCH (n:{t}) RETURN properties(n) AS props, labels(n) AS labels" for t in NODE_TYPES}
PARENT_OF = q.LIVE_PARENT_OF
CHILDREN_OF = "MATCH (c)-[r:SUPPORTS]->(n {id: $id}) WHERE r.ended_at IS NULL RETURN c.id AS id"
CENTRE_HOLDER = "MATCH (g:Goal {role: 'centre'}) WHERE g.id <> $id RETURN g.id AS id"


RING_GOALS = "MATCH (g:Goal) WHERE g.role = 'pillar' AND g.id <> $id RETURN count(g) AS n"
HANGING_ON_CENTRE = (  # a pillar still waiting for its reason (`not_asked`) does not hang on it yet
    "MATCH (g:Goal)-[r:SUPPORTS]->(:Goal {id: $id}) WHERE r.ended_at IS NULL AND g.role = 'pillar' AND coalesce(r.reason_source, '') <> 'not_asked' RETURN count(g) AS n"
)
THE_RING = "MATCH (g:Goal {role: 'pillar'}) RETURN g.id AS id, g.title AS title ORDER BY g.created_at, g.id"
AI_LABEL = re.compile(
    r"^\s*(not now,? later|later|someday|parked|idea|note|dream|maybe|not yet known)\s*[:\-\u2013\u2014(]",
    re.IGNORECASE,
)


def _type_of(labels):
    return next(t for t in NODE_TYPES if t in labels)


def _find(tx, node_id):
    found = tx.query(FIND, {"id": node_id}) if isinstance(node_id, str) and node_id else []
    return {**found[0]["props"], "type": _type_of(found[0]["labels"])} if found else None


def _candidates(tx, types):
    """The person's nodes of these types, in words: what a refusal offers in place of an id that matched nothing."""
    out = []
    for t in types:
        for row in tx.query(OF_TYPE[t]):
            parent = tx.query(PARENT_OF, {"id": row["props"]["id"]})
            where = f"under {parent[0]['title']}" if parent else "at the top"
            out.append({"id": row["props"]["id"], "title": row["props"].get("title"), "where": f"{t} {where}"})
    return out


def _is_done(tx):
    rows = tx.query(q.GET_SETTINGS)
    return bool(rows and rows[0]["props"].get("setup_complete_on"))


def _first_settings(tx, ctx):
    """The first save makes the Settings, with the app's own time zone; the context it returns knows them."""
    if tx.query(q.GET_SETTINGS):
        return ctx
    settings = {"time_zone": ctx.settings["time_zone"], "day_start": m.DEFAULT_DAY_START}
    tx.query(q.CREATE_SETTINGS, {"props": {"key": "settings", **settings}})
    return dataclasses.replace(ctx, settings={**ctx.settings, **settings})


def _finish(tx, ctx):
    """The save that leaves nothing required missing finishes the setup; events start from then on. Returns the setup's read as the
    write left it (the question to ask next), or None when there is none to hand on: the setup was already done, or this save finished it."""
    if _is_done(tx):
        return None
    stored = (tx.query(q.GET_SETTINGS) or [{"props": {}}])[0][
        "props"
    ]  # the settings as this save left them, not as they were before it
    ctx = dataclasses.replace(ctx, settings={**ctx.settings, **stored})
    state = setup_needs.read_state(tx.query, ctx)
    if state["finished"]:
        tx.query(
            "MATCH (s:Settings {key: 'settings'}) SET s.setup_complete_on = $day RETURN s.key AS key",
            {"day": ctx.today().isoformat()},
        )
        return None
    return state


def _the_person_decides(ai, node, fields, tx, parent_id, existing_parent):
    """The four things an AI never does: take the centre from the goal that holds it, change the centre's role, remove the centre (see `remove`), move a node."""
    if not ai:
        return
    wants_centre = fields.get("role") == "centre"
    if wants_centre and tx.query(CENTRE_HOLDER, {"id": node["id"] if node else ""}):
        raise Refused(
            "the_main_goal_changes_in_the_app",
            f"Ask them to tap {m.MAIN_GOAL_KEY} on {(node or {}).get('title') or fields.get('title') or 'that goal'} in Intendora.",
            "fields.role",
        )
    if node and node.get("role") == "centre" and "role" in fields and fields["role"] != "centre":
        raise Refused(
            "the_main_goal_changes_in_the_app",
            f"The main goal changes in Intendora, by the person: they tap {m.MAIN_GOAL_KEY} on another goal.",
            "fields.role",
        )
    new_title = fields.get("title")
    if (
        node
        and node.get("role") == "centre"
        and new_title not in (None, node.get("title"))
        and tx.query(HANGING_ON_CENTRE, {"id": node["id"]})[0]["n"]
    ):  # GR22: a goal around the centre means the centre is not edited into another goal; its date and test of done still are
        raise Refused(
            "the_main_goal_changes_in_the_app",
            f"A different main goal is made in Intendora by the person: they tap {m.MAIN_GOAL_KEY} on that goal, and Intendora then asks how each goal helps it.",
            "fields.title",
            f"Keep the main goal as it is. Save the new goal as a new Goal with role later, its words as the title and its date (ask for the date if they gave none: a goal for later without one is kept only as a Note, and a Note has no button). Then tell them to tap {m.MAIN_GOAL_KEY} on it in Intendora. A date or a test of done may still be corrected on the main goal.",
        )
    if existing_parent and parent_id and parent_id != existing_parent:
        raise Refused(
            "a_things_goal_changes_in_the_app",
            _where_it_sits_words(node),
            "under",
            _where_it_sits_fix(node, _is_done(tx)),
        )


def _where_it_sits_words(node):
    """What an AI is told when it asks for a thing to sit under another: only what the page really has (a Habit's key `Move under another pillar`)."""
    if (node or {}).get("type") == "Habit":
        return f"What a Habit sits under changes in Intendora, by the person: they tap {m.MOVE_KEY} on its card."
    if (node or {}).get("type") == "Goal":
        return "A pillar sits under the main goal, with the person's reason: save its reason and leave `under` out."
    return "Intendora has no key that changes what a Milestone or Step sits under: it stays where it is."


def _where_it_sits_fix(node, setup_done):
    """What an AI can really do today when it asks for a thing to sit under another: nothing moves it, so it says the nearest honest way."""
    kind = (node or {}).get("type")
    if kind == "Habit":
        return f"Leave `under` out of this save, and tell the person to tap {m.MOVE_KEY} on the Habit's card."
    if kind == "Goal":
        return "Leave `under` out of this save: a pillar already sits under the main goal."
    if setup_done:
        return (
            f"Leave `under` out of this save. After the setup an AI can move nothing and remove nothing: call `save` for a new {kind} "
            "with the same fields and `under` set to the new parent's id, and tell the person to archive the old one in Intendora. "
            "The old one's history does not carry over."
        )
    return (
        f"While the setup goes on: call `save` for a new {kind} with the same fields and `under` set to the new parent's id, "
        "then call `remove` with the old id, which works only when nothing sits under it (remove what sits under it first). "
        "The old one's history does not carry over."
    )


def _plain(words):
    return " ".join(re.sub(r"[^\w\s]", " ", str(words or "").lower()).split())


def _same_words(said, kept):
    """The words said are the words kept: the same once punctuation and case go, or one inside the other when both run to twenty letters."""
    said, was = _plain(said), _plain(kept)
    return bool(was) and (said == was or min(len(said), len(was)) >= 20 and (said in was or was in said))


def _refuse_a_kept_reason_as_a_note(tx, typ, raw):
    """w55: a Note whose words are a reason already kept on a link (live or ended) or in a goal's `reason_was` repeats what the graph holds: refused, nothing is lost by it."""
    title = raw.get("title")
    if typ != "Note" or not isinstance(title, str) or not _plain(title):
        return
    kept = tx.query(
        "MATCH ()-[r:SUPPORTS]->() WHERE r.reason IS NOT NULL RETURN r.reason AS reason UNION MATCH (n:Goal) WHERE n.reason_was IS NOT NULL RETURN n.reason_was AS reason"
    )
    if any(_same_words(title, row["reason"]) for row in kept):
        raise Refused(
            "a_note_repeats_a_kept_reason",
            "Those words are already kept as the reason of a goal, so they are not saved again as a note.",
            "title",
            "Go on with the next question.",
        )


def _refuse_an_old_reason(tx, applies, node, reason):
    """A new link's reason is the person's answer to that link's question, never an earlier reason moved onto it: an AI that saves the words an ended link of the goal (to or from it) or its `reason_was` already holds is refused."""
    if not applies or not isinstance(reason, str) or not _plain(reason):
        return
    ended = tx.query(
        "MATCH (a {id: $id})-[r:SUPPORTS]-(b) WHERE r.ended_at IS NOT NULL AND r.reason IS NOT NULL RETURN r.reason AS reason",  # either end: the old centre's old reason is on its ring goal's ended link
        {"id": node["id"]},
    )
    for old in (node.get("reason_was"), *(row["reason"] for row in ended)):
        if _same_words(reason, old):
            raise Refused(
                "an_old_reason_is_not_a_new_answer",
                f"Those are the words they gave for another main goal. Ask them how {node['title']} helps the one it sits under now, and save what they answer. {m.REASON_IS_SAID}",
                "reason",
            )


def _reason_was(tx, node_id):
    """The reason on a node's link goes to its `reason_was`, after any earlier one: the person's words are never lost."""
    tx.query(
        "MATCH (a {id: $id})-[r:SUPPORTS]->(b) WHERE r.reason IS NOT NULL AND r.reason <> '' SET a.reason_was = CASE WHEN a.reason_was IS NULL THEN r.reason WHEN a.reason_was CONTAINS r.reason THEN a.reason_was ELSE a.reason_was + ' ' + r.reason END RETURN count(r) AS n",
        {"id": node_id},
    )


def _leave(tx, ctx, node):
    """A node leaves its parent: its link ends (nothing is deleted)."""
    tx.query(
        "MATCH (a {id: $id})-[r:SUPPORTS]->(b) WHERE r.ended_at IS NULL SET r.ended_at = $at REMOVE r.position RETURN count(r) AS n",  # an ended link holds no square
        {"id": node["id"], "at": ctx.clock()},
    )


def _centre_to_move(tx, node, fields):
    """The goal that holds the centre when the person asks to move it, else None. The person's tap is their confirmation; an AI never gets here."""
    held = tx.query(CENTRE_HOLDER, {"id": node["id"] if node else ""}) if fields.get("role") == "centre" else []
    return held[0]["id"] if held else None


def _move_centre(tx, ctx, new_id, old_id):
    """The old centre becomes a goal around the new one, and the new one stands alone in the centre. The links of the goals around the old centre end, each reason going to its goal's `reason_was`; the person says how each helps the new centre, and the link is made then."""
    tx.query(
        "MATCH (n:Goal {id: $id}) SET n.role = 'pillar', n.was_centre = true, n.was_centre_at = $at RETURN n.id AS id",
        {"id": old_id, "at": ctx.clock()},
    )
    pillar_words_to_note(tx, ctx, _find(tx, old_id))
    _reason_was(tx, new_id)
    tx.query(  # the words the goal was saved with are its first words: the question for them is not asked again
        "MATCH (g:Goal {id: $id}) WHERE g.told_as IS NULL OR g.told_as = '' SET g.told_as = g.title RETURN count(g) AS n",
        {"id": new_id},
    )
    tx.query(  # a goal that was never the main goal asks where the person is again; one that was already said it
        "MATCH (s:Settings {key: 'settings'}), (g:Goal {id: $id}) WHERE g.was_centre IS NULL SET s.path = null, s.path_kept_on = null RETURN count(s) AS n",
        {"id": new_id},
    )
    _leave(tx, ctx, _find(tx, new_id))
    tx.query(  # GR44: a pillar that waits for its reason waits for the new main goal; the new main goal, and a goal set aside, wait for nothing
        "MATCH (g:Goal) WHERE g.waits_for_id IS NOT NULL AND (g.id = $new OR g.role <> 'pillar') REMOVE g.waits_for_id RETURN count(g) AS n",
        {"new": new_id},
    )
    tx.query(
        "MATCH (g:Goal) WHERE g.waits_for_id IS NOT NULL SET g.waits_for_id = $new RETURN count(g) AS n",
        {"new": new_id},
    )
    tx.query(
        "MATCH (g:Goal)-[r:SUPPORTS]->(o:Goal {id: $old}) WHERE r.ended_at IS NULL AND g.id <> $new AND g.role = 'pillar' "
        "SET g.reason_was = CASE WHEN g.reason_was IS NULL OR g.reason_was CONTAINS r.reason THEN coalesce(g.reason_was, r.reason) ELSE g.reason_was + ' ' + r.reason END, r.ended_at = $at REMOVE r.position RETURN count(r) AS n",
        {"old": old_id, "new": new_id, "at": ctx.clock()},
    )


def _ids_as_words(tx, typ, fields):
    """An id the AI was given is never stored as the person's words; a field that holds an id must name one of its types."""
    out = []
    for f in m.SCHEMA[typ].fields:
        value = fields.get(f.name)
        if not isinstance(value, str):
            continue
        if f.kind == "ref" and (_find(tx, value) or {}).get("type") not in f.choices:
            out.append(
                {
                    "field": f.name,
                    "reason": "Nothing in the setup has that id.",
                    "question": f"Which one is {f.words}?",
                    "person": "Pick one from the list.",
                }
            )
        elif f.kind == "text" and _find(tx, value):
            out.append(
                {
                    "field": f.name,
                    "reason": "That is the id of something in the setup, not the person's words.",
                    "question": f"What did the person say for {f.words}?",
                    "person": "Write it in your own words.",
                }
            )
    return out


# What the setup screen says to a person for the refusals that are worded for an AI; a refusal not listed keeps its words.
PERSON_SENTENCES = {
    "the_main_goal_changes_in_the_app": f"The main goal changes in Intendora: tap {m.MAIN_GOAL_KEY} on the goal you want in the centre.",
    "a_note_repeats_a_kept_reason": "Those words are already kept as a reason.",
    "an_old_reason_is_not_a_new_answer": "Those words answered another goal. Say how this one helps the goal it sits under now.",
    "an_unknown_field_is_refused": "That answer does not belong to this question. Nothing was saved.",
    "a_note_holds_the_persons_words_unchanged": "Write your words as you would say them, without a label in front.",
    "a_title_is_a_few_whole_words": "Use a few whole words that fit a square: 28 characters at most.",
    "a_list_at_the_breakdown_is_saved_item_by_item": "These look like several things. Write one at a time and press Next.",
    "the_ring_has_eight_squares": "All eight squares around your main goal already hold a pillar. Set one aside for later, or swap it.",
    "a_goal_around_the_main_goal_needs_its_reason": "Say how it helps your main goal; if it does not, set it aside for later.",
    "a_reason_cannot_be_empty": "Say why it is part of the goal above it.",
}


def _for_the_person(refused):
    """The message the page shows a person: the person's sentence of each problem when the refusal names problems, else the listed sentence, else the refusal's own."""
    problems = (refused.detail or {}).get("problems")
    if problems:
        return " ".join(dict.fromkeys(p.get("person") or p["reason"] for p in problems))
    return PERSON_SENTENCES.get(refused.rule, refused.message)


def _refuse(problems, candidates=None, rule="this_needs_more_before_it_is_saved"):
    raise Refused(
        rule,
        "; ".join(dict.fromkeys(p["question"] for p in problems)),
        problems[0]["field"],
        detail={"problems": problems, "candidates": candidates or []},
    )


def _words(node, parent):
    """What the node holds now, in words, from the node as stored: only the fields its type has, with no code name."""
    own = {f.name for f in schema.fields_of(node["type"])} - {"title"}

    def said(k, v):
        if k in m.DATE_KEYS:
            return date_words(str(v), node.get("date_precision"))
        return (
            ", ".join(str(x) for x in v).replace("_", " ")
            if isinstance(v, list)
            else str(v).replace("_", " ")
            if k in CHOICES
            else v
        )

    flags = {f.name for f in schema.fields_of(node["type"]) if f.kind == "bool"} - {
        "lasting"
    }  # a flag reads as its name when true and says nothing when false
    shown = [
        schema.LASTING_WORDS[not v]
        if k == "lasting"
        else k.replace("_", " ")
        if k in flags
        else f"{k.replace('_', ' ')} {said(k, v)}"
        for k, v in node.items()
        if k in own and k != "title_original" and v not in (None, "", []) and not (k in flags and not v)
    ]
    if node["type"] == "Step" and not node.get("minutes"):
        shown.append("counted as 15 minutes until a size is given")
    where = f" under {parent['title']}" if parent else ""
    reason = (parent or {}).get("link", {}).get("reason")
    if reason:
        shown.append(f"how it helps {parent['title']}: {reason}")
    if node["type"] == "Note":
        return f"Kept as a note, not on the grid: {node['title']!r}."
    said = f" (in their words: {node['title_original']!r})" if node.get("title_original") else ""
    return f"Saved {node['type']} {node['title']!r}{said}{where}" + (": " + ", ".join(shown) if shown else "") + "."


CHOICES = {f.name for t in m.SCHEMA.values() for f in t.fields if f.kind == "choice"}


def _not_found(tx, node_id, path, types):
    return NotFound(
        "no_such_thing_in_the_setup",
        f"There is no thing '{node_id}'.",
        path,
        "Call `read_setup` for the ids of what is saved, or use an id from `candidates`, then send the call again.",
        detail={"candidates": _candidates(tx, types)},
    )


def _settings_work(tx, ctx, body, _ai, _key):
    """The one settings record is updated, never created. The review day is not stored here: `setup_effects` moves the weekly review Habit."""
    raw = dict(body.get("fields") or {})
    if body.get("field") and "value" in body:
        raw[body["field"]] = body["value"]
    if isinstance(raw.get("worst_day"), list):  # the page names the Habits by their words; the list holds their ids
        from intendora.ops.settings import live_habits

        by_title = {h["title"].strip().lower(): h["id"] for h in live_habits(tx.query)}
        raw["worst_day"] = [by_title.get(str(x).strip().lower(), x) for x in raw["worst_day"]]
    day = raw.pop("review_weekday", None)
    day_unknown = isinstance(day, str) and day.strip() == NOT_YET_KNOWN  # the review day is a reminder, never a lock
    if day_unknown:
        day = None
    review_titles = {
        k: str(raw.pop(k)).strip() for k in ("weekly_review_title", "monthly_revision_title") if raw.get(k)
    }
    raw.pop("weekly_review_title", None), raw.pop("monthly_revision_title", None)
    zone = raw.pop("time_zone", None)
    fields, problems = schema.parse("Settings", raw, tx.query(gq.GUIDE_PATHS))
    if zone is not None:
        zone = str(zone).strip()
        try:
            ZoneInfo(zone)
        except (ZoneInfoNotFoundError, ValueError, TypeError, OSError):
            zone = None
            problems.append(
                {
                    "field": "time_zone",
                    "reason": "That is not a time zone the app knows.",
                    "question": "Ask which city the person lives in, then save its time zone written as its region and its city.",
                }
            )
    unknown = fields.pop("not_yet_known", [])
    if day_unknown:
        unknown = [*unknown, "review_weekday"]
    if day is not None and str(day).strip().lower() not in m.WEEKDAYS:
        problems.append(
            {
                "field": "review_weekday",
                "reason": f"'{day}' is not a day of the week.",
                "question": "Which day of the week?",
            }
        )
    problems += _ids_as_words(tx, "Settings", fields)
    start = fields.get("start_goal")
    if isinstance(start, str) and not problems and (_find(tx, start) or {}).get("role") != "pillar":
        problems.append(  # GR22: the goal to start with is a goal around the main goal, never one set aside for later
            {
                "field": "start_goal",
                "reason": "The goal to start with is one of the pillars, not one set aside for later.",
                "question": "A goal set aside for later, or the main goal itself, is not one to start with. Which of the pillars does the person start with?",
            }
        )
    if problems:
        _refuse(problems)
    if (
        fields or unknown or day is not None
    ):  # `Not yet known` is an answer: the setting is named in the list, and leaves it when a value comes
        before = (tx.query(q.GET_SETTINGS) or [{"props": {}}])[0]["props"].get("not_yet_known") or []
        still = sorted({*before, *unknown} - set(fields) - ({"review_weekday"} if day is not None else set()))
        stamped = {**fields, **({"sitting_length_on": ctx.today().isoformat()} if "sitting_length" in fields else {})}
        tx.query(
            "MATCH (s:Settings {key: 'settings'}) SET s += $fields, s.not_yet_known = $still RETURN s.key AS key",
            {"fields": stamped, "still": still},
        )
    if zone:  # the zone the page's own setting reads: the person's day starts by it from now on, and no change is left waiting
        tx.query(
            "MATCH (s:Settings {key: 'settings'}) SET s.time_zone = $zone REMOVE s.pending_time_zone RETURN s.key AS key",
            {"zone": zone},
        )
        fields = {**fields, "time_zone": zone}
    after = {
        "type": "Settings",
        **fields,
        **({"review_weekday": str(day).strip().lower(), **review_titles} if day is not None else {}),
    }
    setup_effects.after_save(tx, ctx, after, None)
    names = [k.replace("_", " ") for k in (*fields, *(["review weekday"] if day is not None else []))]
    node = {"id": "settings", "type": "Settings", "title": "Settings"}
    return {"saved": "Saved your " + (", ".join(names) or "settings") + ".", "node": node}, []


def _work(tx, ctx, body, ai, key, address_map=None):
    ctx = _first_settings(tx, ctx)
    batch = "items" in body
    work = _settings_work if body.get("id") == "settings" or body.get("type") == "Settings" else _node_work
    if batch:
        work = _batch_work
    elif work is _node_work:
        _check_body(body)
    joined = (
        _part_of_the_old_main_goal(tx, ctx, _reason_sent_as_a_field(body)) if work is _node_work else None
    )  # the answer to `next` keeps its own body for what follows
    first = body["items"][0] if batch and isinstance(body["items"], list) and body["items"] else body
    heard = setup_needs.heard_by_answer(
        tx.query, ctx, first if isinstance(first, dict) else body, ai, address_map
    )  # GR34: the lines in front of the question this save answers
    result, written = (joined, []) if joined else work(tx, ctx, body, ai, key)
    if heard:
        held = ((tx.query(q.GET_SETTINGS) or [{"props": {}}])[0]["props"]).get("kept_for_later_note")
        if held != ctx.settings.get(
            "kept_for_later_note"
        ):  # this save kept a note for later itself: its own line is still to be said
            heard = {k: v for k, v in heard.items() if k != "kept_for_later_note"}
        tx.query("MATCH (s:Settings {key: 'settings'}) SET s += $said RETURN s.key AS key", {"said": heard})
        ctx = dataclasses.replace(ctx, settings={**ctx.settings, **heard})
    kept = ((tx.query(q.GET_SETTINGS) or [{"props": {}}])[0]["props"]).get("kept_for_later_note")
    if kept and kept != ctx.settings.get(
        "kept_for_later_note"
    ):  # GR45: set by this save: the next question carries its line
        ctx = dataclasses.replace(ctx, settings={**ctx.settings, "kept_for_later_note": kept})
    state = _finish(tx, ctx)
    if (
        state is not None and work is not _settings_work
    ):  # the read after this write is the one just made: it is not made twice
        result = {**result, "next": state["next"], **({"guide": state["guide"]} if "guide" in state else {})}
    return result, written


_BODY_KEYS = {
    "id", "type", "fields", "under", "reason", "reason_words", "square", "answers", "idempotency_key", "field", "value",
}  # fmt: skip
MOST_ITEMS = 12


def _check_body(body):
    """The keys `save` reads, and nothing else: a key it would drop is refused by name, so nothing said is lost without a word."""
    stray = sorted(set(body) - _BODY_KEYS)
    if stray:
        raise Invalid(
            "a_save_holds_only_what_it_reads",
            f"A save holds {', '.join(sorted(_BODY_KEYS - {'idempotency_key'}))}; '{stray[0]}' is not one of them. The person's words go inside `fields`.",
            stray[0],
        )
    if not isinstance(body.get("fields", {}), dict):
        raise Invalid("fields_are_a_set_of_answers", "`fields` is a set of answers, named by field.", "fields")


ITEM_FIX = (
    "Send each thing as its own item in `items`, one goal, Milestone, step, Habit or note per item, for example "
    '{"type": "Step", "fields": {"title": "Book the exam centre"}, "under": "<the id of what it sits under>"}. '
    "The settings are not an item: leave them out of `items`."
)


def _check_items(body):
    """A batch holds `items` and its key, nothing else; each item is a save body of its own, one to twelve of them, none a batch."""
    other = sorted(set(body) - {"items", "idempotency_key"})
    if other:
        raise Invalid(
            "a_batch_holds_only_its_items", f"A save with `items` holds nothing else but `items`; '{other[0]}' goes inside each item.", other[0]
        )  # fmt: skip
    items = body["items"]
    if not isinstance(items, list) or not 1 <= len(items) <= MOST_ITEMS:
        raise Invalid(
            "a_batch_holds_one_to_twelve_items", f"`items` is a list of 1 to {MOST_ITEMS} things to save.", "items"
        )
    for n, item in enumerate(items, 1):
        if (
            not isinstance(item, dict)
            or "items" in item
            or item.get("id") == "settings"
            or item.get("type") == "Settings"
        ):
            raise Invalid("an_item_is_one_thing_to_save", f"Item {n}: an item is one goal, Milestone, step, Habit or note to save, not a batch and not the settings.", f"items[{n - 1}]", ITEM_FIX)  # fmt: skip


def _batch_work(tx, ctx, body, ai, key):
    """The things of a batch, written in this one transaction in order: a refusal of any item rolls the lot back and starts with its place in the list."""
    _check_items(body)
    saved, nodes, written = [], [], []
    for n, item in enumerate(body["items"], 1):
        try:
            result, events = _node_work(tx, ctx, item, ai, key if n == 1 else f"{key}:{n}")
        except OpError as refused:
            refused.message = f"Item {n}: {refused.message}"
            refused.args = (f"{refused.rule}: {refused.message}",)
            raise
        saved.append(result["saved"])
        nodes.append(result["node"])
        written += events
    return {"saved": saved, "nodes": nodes}, written


def _one_successor(tx, raw):
    """A goal follows another at most once (`one_successor_per_node`): a second one follows nothing, and keeps its date or becomes a note."""
    after = raw.get("predecessor_id")
    if isinstance(after, str) and tx.query(q.SUCCESSORS_OF, {"id": after}):
        raw.pop("predecessor_id")


def _said_already(tx, typ, title, parent, role=None):
    """The same thing said again (a retried create: same type, title, parent and role) is the one already there, not a second one."""
    if not title:
        return None
    same = tx.query(
        f"MATCH (n:{typ} {{title: $title}}) OPTIONAL MATCH (n)-[r:SUPPORTS]->(p) WHERE r.ended_at IS NULL RETURN n.id AS id, p.id AS parent",
        {"title": title},
    )
    same = [
        x for x in same if role is None or _find(tx, x["id"]).get("role") == role
    ]  # another role is another goal, whatever its title
    found = next((x for x in same if parent is None or x["parent"] == parent["id"]), None)
    return _find(tx, found["id"]) if found else None


def _refuse_strays(typ, raw, ai):
    """A field the type does not have, sent by an AI, is refused by name and nothing is written: the words stay in the conversation, and the AI says them again in the field the question names. (The page sends no such field, and a refusal it shows names none.)"""
    strays = {k: v for k, v in raw.items() if k not in {f.name for f in schema.fields_of(typ)}}
    if not strays or not ai:
        return
    name = next(iter(strays))
    raise Refused(
        "an_unknown_field_is_refused",
        f"A {typ} has nothing to keep '{name}' in.",
        name,
        "Nothing was saved. Say the answer again as the answer to the question it belongs to, in the field that question names.",
    )


def _refuse_a_label(typ, raw, ai):
    """GR22: a Note holds the person's words unchanged; a label of the AI's in front of them ("Not now, later: ...") is refused."""
    if typ == "Note" and ai and AI_LABEL.match(str(raw.get("title") or "")):
        raise Refused(
            "a_note_holds_the_persons_words_unchanged",
            "A Note holds the person's words exactly as said, with no label in front of them.",
            "fields.title",
            "Save the same words again without the label.",
        )


TITLE_MOST = 28  # a square's title is a few words that fit it; the shortest demo titles run to 20 characters and the longest to 28


def _refuse_a_long_title(typ, raw, node, ai):
    """A title written by an AI is a few whole words (28 characters at most) for the square; the person's own words are kept beside it in `title_original`. The page and the person are never refused for length, nor the main goal and a Note, which show their words whole."""
    title = raw.get("title")
    if not ai or typ == "Note" or not isinstance(title, str):
        return
    if typ == "Goal" and (raw.get("role") or (node or {}).get("role")) == "centre":
        return
    cut = title.rstrip().endswith(("…", ".."))
    if len(title.strip()) <= TITLE_MOST and not cut:
        return
    raise Refused(
        "a_title_is_a_few_whole_words",
        "A title is a few whole words that fit a square, 28 characters at most, with no words cut off.",
        "fields.title",
        "Write a short title in words of your own from what they said, read it back to them once, and keep their whole words in fields.title_original.",
    )


def _keep_their_words(fields):
    """`title_original` is kept only when its words differ from the short title's, so a title that is their words says so once."""
    said = fields.get("title_original")
    if said is not None and (
        not isinstance(said, str) or not _plain(said) or _plain(said) == _plain(fields.get("title"))
    ):
        fields.pop("title_original")


def _without_old_words(props, changed):
    """A new title that comes without whole words leaves no whole words of the old title beside it."""
    return {k: v for k, v in props.items() if not (k == "title_original" and "title" in changed and k not in changed)}


def _items_of(words):
    """The lines of a text with something on them, each without its bullet or number."""
    return [
        re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", line).strip() for line in str(words or "").splitlines() if line.strip()
    ]


def _refuse_a_list_at_the_breakdown(typ, node, raw, ai, asked_part):
    """GR33: at a breakdown question a Note never holds several items; each is saved on its own, so none is lost in one block of words."""
    if typ == "Note" and not node and ai and asked_part == "block" and len(_items_of(raw.get("title"))) > 1:
        raise Refused(
            "a_list_at_the_breakdown_is_saved_item_by_item",
            "These are several things in one Note. Save each on its own, with the reason the person gave: something they repeat as a Habit under its pillar, everything else as a Milestone.",
            "fields.title",
            "Save the first item now, then the next, one save each.",
        )


def _refuse_a_ninth(tx, around, role, node):
    """The ring has eight squares: a ninth goal around the centre is refused, and the AI may save it for later or swap it with one on the ring."""
    if not (around and role == "pillar") or (node or {}).get("role") == "pillar":
        return
    if tx.query(RING_GOALS, {"id": (node or {}).get("id", "")})[0]["n"] >= 8:
        raise Refused(
            "the_ring_has_eight_squares", "The ring has eight squares and all eight hold a pillar.", "role",
            "Save it for later (with its date), or swap it with one of the pillars.",
        )  # fmt: skip


def _part_of_the_old_main_goal(tx, ctx, body):
    """GR25: a goal that sat around the old main goal says "It's part of <the old main goal>": it joins that goal's block, one live parent, the person's reason kept.
    Returns the save's result, or None when `under` is not that answer."""
    node = _find(tx, body["id"]) if body.get("id") else None
    target = _find(tx, body.get("under") or "") if body.get("under") else None
    if not (node and target and node["type"] == "Goal" and target["type"] == "Goal" and target.get("was_centre")):
        return None
    if node.get("role") != "pillar" or target.get("role") != "pillar" or target["id"] == node["id"]:
        return None
    reason = body.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        raise Refused(
            "a_reason_cannot_be_empty",
            f"Say why it is part of {setup_needs.title_in_a_sentence(target['title'])}.",
            "reason",
        )
    _link(tx, ctx, "Goal", node["id"], target, {"reason": reason, "position": None})
    return {
        "saved": f"{node['title']} now sits in the block of {setup_needs.title_in_a_sentence(target['title'])}.",
        "node": {"id": node["id"], "type": "Goal", "title": node["title"]},
    }


def _reason_sent_as_a_field(body):
    """A reason sent as `field: "reason", value: ...` is the body's reason; a reason the body already holds wins."""
    if body.get("field") != "reason" or "value" not in body:
        return body
    rest = {k: v for k, v in body.items() if k not in ("field", "value")}
    if isinstance(rest.get("reason"), str) and rest["reason"].strip():
        return rest
    return {**rest, "reason": body["value"]}


def _node_work(tx, ctx, body, ai, key):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    _check_body(body)
    body = _reason_sent_as_a_field(body)
    node = _find(tx, body["id"]) if body.get("id") else None
    if body.get("id") and node is None:
        raise _not_found(tx, body["id"], "id", NODE_TYPES)
    typ = node["type"] if node else body.get("type")
    if typ not in m.SCHEMA:
        raise Invalid("a_type_is_one_the_setup_has", f"A thing is one of {', '.join(m.SCHEMA)}.", "type")
    raw = dict(body.get("fields") or {})
    if body.get("field") and "value" in body:
        raw[body["field"]] = body["value"]
    _refuse_strays(typ, raw, ai)
    if not node:
        _one_successor(tx, raw)
    if (
        typ == "Goal"
        and not node
        and raw.get("role") == "later"
        and not (raw.get("target_date") not in (None, "", NOT_YET_KNOWN) or raw.get("predecessor_id"))
    ):
        typ, raw = (
            "Note",
            {"title": _all_words(raw)},
        )  # a goal set aside needs a real date or the goal it follows; without either, every word given is kept as a note
    asked_note, asked_part, asked_unknown = (
        setup_needs.asked_note_question(tx.query, ctx) if typ == "Note" and not node else (None, None, None)
    )
    _refuse_a_label(typ, raw, ai)
    _refuse_a_long_title(typ, raw, node, ai)
    _refuse_a_list_at_the_breakdown(typ, node, raw, ai, asked_part)
    _refuse_a_kept_reason_as_a_note(tx, typ, raw)
    if typ == "Note" and body.get("under"):
        raise Refused(
            "a_note_sits_under_nothing",
            "A note is kept as said and sits under nothing.",
            "under",
            "Save the note again with `under` left out.",
        )
    fields, problems = schema.parse(typ, raw, tx.query(gq.GUIDE_PATHS))
    unknown = fields.pop("not_yet_known", [])
    _keep_their_words(fields)
    if (
        "target_date" in fields
    ):  # a month is its last day with the precision beside it, one way; a day clears the precision
        month = len(fields["target_date"]) == 7
        fields["target_date"] = last_day(fields["target_date"]) if month else fields["target_date"]
        fields["date_precision"] = "month" if month else None
    if (
        body.get("square") and body["square"] != NOT_YET_KNOWN
    ):  # a square is the link's place, whatever the type; none given, the link takes the lowest free one
        place = shapes.position_number(body["square"])
        if place is None:
            problems.append(
                {
                    "field": "square",
                    "reason": "That is not one of the eight squares.",
                    "question": "Which of the eight squares?",
                }
            )
        else:
            fields["position"] = place
    parent = _find(tx, body["under"]) if body.get("under") else None
    if body.get("under") and parent is None:
        raise _not_found(tx, body["under"], "under", m.SCHEMA[typ].under)
    node = node or _said_already(tx, typ, fields.get("title"), parent, fields.get("role"))
    role = fields.get("role") or (node or {}).get("role")
    around = (
        typ == "Goal" and role == "pillar" and (parent is None or parent["type"] == "Goal")
    )  # a goal around the centre supports it, once it has its reason
    centre = tx.query(CENTRE_HOLDER, {"id": ""}) if around else []
    old = tx.query(PARENT_OF, {"id": node["id"]}) if node else []
    if (
        node and not old and not parent and node.get("waits_for_id")
    ):  # GR39: an item saved without its reason waits for it under the parent it was saved under
        parent = _find(tx, node["waits_for_id"])
    _the_person_decides(
        ai, node, fields, tx, body.get("under"), old[0]["id"] if old else (node or {}).get("waits_for_id")
    )  # GR39: a waiting item sits under the goal it names
    holder = _centre_to_move(tx, node, fields)
    under = {"id": parent["id"], "type": parent["type"], "title": parent["title"]} if parent and not around else None
    parent = _find(tx, centre[0]["id"]) if centre else (None if around else parent)
    path = (tx.query(q.GET_SETTINGS) or [{"props": {}}])[0]["props"].get("path")
    lacking, named = _required(tx, typ, fields) if not node else ([], [])
    problems = [
        *problems,
        *lacking,
        *schema.problems(typ, fields, under, node, unknown, path),
        *_ids_as_words(tx, typ, fields),
    ]
    if problems:
        _refuse(
            problems,
            _candidates(tx, m.SCHEMA[typ].under) if "under" in {p["field"] for p in problems} else None,
            named[0] if named and problems[0] in lacking else "this_needs_more_before_it_is_saved",
        )  # a lack is refused under the graph's own constraint name, as Relate's would
    _refuse_a_ninth(tx, around, role, node)
    link = {
        "reason": body.get("reason"),
        "position": fields.pop("position", None),
        "reason_words": body.get("reason_words"),
    }
    if (
        around and link["reason"] == NOT_YET_KNOWN and not (node or {}).get("waits_for_id")
    ):  # GR44: a pillar waiting for its reason takes "not yet known" as the answer
        raise Refused(
            "a_goal_around_the_main_goal_needs_its_reason", "Not yet known is not a reason for a pillar.", "reason",
            "Ask how it helps the main goal; if it does not, set it aside for later.",
        )  # fmt: skip
    _refuse_an_old_reason(tx, bool(ai and around and node and not old), node, link["reason"])
    plans = fields.pop("obstacles", None)  # the plans are nodes, written by `setup_effects`
    fields = _days_as_schedule(fields)
    answered = (
        body.get("answers") or asked_note or (asked_unknown or {}).get("question")
    )  # the AI is never handed a question's number: a new Note answers the question `next` posed
    make = _change if node else _create
    follows_id = fields.pop("predecessor_id", None)  # the chain is a FOLLOWS link, written below
    node_id, event = make(tx, ctx, typ, node, fields, unknown, parent, link, old[0]["id"] if old else None, key)
    current = follows.predecessor_of(tx.query, node_id) if node else None
    if follows_id or current:
        follows.put(
            tx, ctx, node_id, follows_id or current,
            reason=fields.get("placement_reason"), source=fields.get("placement_reason_source"),
        )  # fmt: skip
    if typ == "Note" and answered:  # the note says which guide question it answers, as a link
        _answers(tx, node_id, answered)
    if (
        typ == "Note" and asked_unknown and not body.get("answers")
    ):  # GR34: the question takes `not yet known`: the Note, kept in the person's words, answers it so
        if asked_unknown.get("unknown"):  # GR37: a later Step's date: the node names the field as not yet known
            tx.query(
                "MATCH (n {id: $id}) SET n.not_yet_known = [x IN coalesce(n.not_yet_known, []) WHERE x <> $field] + [$field] RETURN n.id AS id",
                {"id": asked_unknown["id"], "field": asked_unknown["field"]},
            )
        else:
            tx.query(
                f"MATCH (g:Goal {{id: $id}}) SET g.{asked_unknown['field']} = $day RETURN g.id AS id",
                {"id": asked_unknown["id"], "day": ctx.today().isoformat()},
            )
    if typ == "Note" and ai and make is _create and not answered and not _is_done(tx):
        tx.query(  # GR45: a Note the person asked to keep for later answers no question: the line that says so leads the next question's words
            "MATCH (s:Settings {key: 'settings'}) SET s.kept_for_later_note = $id RETURN s.key AS key", {"id": node_id}
        )
    if holder:
        _move_centre(tx, ctx, node_id, holder)
    stored = _find(tx, node_id)
    if typ == "Goal" and stored.get("role") == "pillar" and (node or {}).get("role") != "pillar":
        pillar_words_to_note(tx, ctx, stored)
        stored = _find(tx, node_id)
    setup_effects.after_save(tx, ctx, {**stored, "obstacles": plans}, node)
    if typ != "Note":
        _squares_took_the_note(tx)
    shown_parent = tx.query(PARENT_OF, {"id": node_id})
    if make is _create and typ != "Note":
        _accept_waiting_proposal(
            tx, ctx, stored, shown_parent[0]["id"] if shown_parent else stored.get("waits_for_id")
        )  # GR39: an item still waiting for its reason sits under the goal it names
    result = {
        "saved": _words(stored, shown_parent[0] if shown_parent else None),
        "node": {k: stored.get(k) for k in ("id", "type", "title")},
    }
    return result, [event] if event else []


def _squares_took_the_note(tx):
    """An answer saved as squares is not also a note: a Note an AI kept that answers no question and whose words are the titles of squares, with three words or fewer left over, goes; so does one whose words are a square's own words (`title_original`)."""
    squares = tx.query("MATCH (n:Node) WHERE NOT n:Note RETURN n.title AS title, n.title_original AS original")
    titles = [_plain(r["title"]) for r in squares]
    said = {
        _plain(r["original"]) for r in squares if r.get("original")
    }  # the person's own words, kept beside a short title
    for note in tx.query(
        "MATCH (n:Note) WHERE NOT (n)-[:ANSWERS]->() AND n.created_by STARTS WITH 'agent:' RETURN n.id AS id, n.title AS title"
    ):
        left, taken = f" {_plain(note['title'])} ", False
        if (
            _plain(note["title"]) in said
        ):  # a thing kept, then made a square under a short title: its words are the square's own
            left, taken = " ", True
        for title in titles:
            if title and f" {title} " in left:
                left, taken = left.replace(f" {title} ", " ", 1), True
        if taken and len(left.split()) <= 3:
            tx.query("MATCH (n:Note {id: $id}) DETACH DELETE n RETURN count(n) AS n", {"id": note["id"]})
            tx.query(
                "MATCH (s:Settings {key: 'settings'}) WHERE s.kept_for_later_note = $id REMOVE s.kept_for_later_note RETURN s.key AS key",
                {"id": note["id"]},
            )


def _all_words(raw):
    """The title and every other value the person gave, in one text: nothing is dropped when a goal becomes a note."""
    said = [
        raw.get("title"),
        *(", ".join(map(str, v)) if isinstance(v, list) else v for k, v in raw.items() if k not in ("title", "role")),
    ]
    return " · ".join(str(w) for w in said if w not in (None, ""))


def keep_words_as_note(tx, ctx, node):
    """One note holding a pillar's title, its line and its date, in the person's words."""
    _create(
        tx,
        ctx,
        "Note",
        None,
        {"title": _all_words({k: node.get(k) for k in ("title", "test_of_done", "target_date")})},
        [],
        None,
        {},
        None,
        None,
    )


def pillar_words_to_note(tx, ctx, node):
    """A lasting pillar has no test of done or date: the words it had are kept in one note (title, line, date), then leave it. A finishing pillar keeps its own."""
    if m.finishing_pillar(node) or not (node.get("test_of_done") or node.get("target_date")):
        return
    keep_words_as_note(tx, ctx, node)
    tx.query(
        "MATCH (n:Goal {id: $id}) REMOVE n.test_of_done, n.target_date, n.date_precision "
        "SET n.not_yet_known = [x IN coalesce(n.not_yet_known, []) WHERE NOT x IN ['test_of_done', 'target_date']] RETURN n.id AS id",
        {"id": node["id"]},
    )


def _answers(tx, note_id, question):
    """The note answers one question of the guide: a link to it; a question the guide does not have leaves the note saved, with no link."""
    if not tx.query("MATCH (g:GuideQuestion {key: $q}) RETURN g.key AS key", {"q": question}):
        return
    tx.query(
        "MATCH (n:Note {id: $id}), (g:GuideQuestion {key: $q}) CREATE (n)-[:ANSWERS]->(g) RETURN n.id AS id",
        {"id": note_id, "q": question},
    )


def _days_as_schedule(fields):
    """The person's days (`daily`, a list of weekdays or a number of times a week) as the schedule the grid reads, beside the answer itself. A skipped answer sets nothing."""
    days = fields.get("schedule")
    if days is None:
        return fields
    if isinstance(days, dict):  # a number of times a week on any day
        return {**fields, "schedule": "weekly", "schedule_kind": "weekly", "schedule_per_week": days["per_week"]}
    return {
        **fields,
        **({"schedule_kind": "daily"} if days == "daily" else {"schedule_kind": "weekdays", "schedule_weekdays": days}),
    }


def _required(tx, typ, fields):
    """`(problems, constraint names)` for what a new node lacks. Relate's own refusal names the constraint and no property, so the
    properties come from the constraints the store lists (`SHOW CONSTRAINTS`): one problem per required property, before anything is written."""
    missing, named = [], []
    for row in tx.query(q.SHOW_CONSTRAINTS):
        if row.get("type") != "NODE_PROPERTY_EXISTENCE" or not {typ, "Node"} & set(row.get("labelsOrTypes") or []):
            continue
        for name in row.get("properties") or []:
            if fields.get(name) in (None, "", []) and name not in missing:
                missing.append(name)
                named.append(row["name"])
    by_name = {f.name: f for f in m.SCHEMA[typ].fields}
    problems = [
        schema._problem(
            name,
            f"A {typ} needs {by_name[name].words if name in by_name else name.replace('_', ' ')}.",
            schema._ask(by_name[name]) if name in by_name else f"Ask for the {name.replace('_', ' ')}.",
        )
        for name in missing
    ]
    return problems, named


def _accept_waiting_proposal(tx, ctx, stored, parent_id):
    """GR32: a node saved with the title and the parent of a waiting proposal is that proposal said yes to: it closes as confirmed, so the setup does not offer it back again."""
    for row in tx.query(q.LIST_PROPOSALS):
        found = row["props"]
        payload = json.loads(found.get("payload_json") or "{}")
        if (
            found.get("status") == "waiting"
            and payload.get("title") == stored.get("title")
            and payload.get("parent_id") == parent_id
        ):
            patch = {"status": "confirmed", "decided_at": ctx.clock().isoformat(), "result_id": stored["id"]}
            tx.query(q.UPDATE_PROPOSAL, {"id": found["id"], "props": patch})
            return


def _create(tx, ctx, typ, _node, fields, unknown, parent, link, _old, key):
    """A new node, final at once (a note has no `Node` label); after the setup is finished it comes with one event that History can undo."""
    kept = _is_done(tx) and typ != "Note"  # events start when the setup is finished
    title = fields.get("title")  # none given: the store refuses the node (`a_node_needs_a_title`)
    node_id = schema.new_id(tx.query, title or "", typ)
    props = {
        "id": node_id, "title": title, "important": False, "urgent": False, **({} if typ == "Step" else {"owner": "person"}), **fields,
        "said": fields.get("title_original") or title, "rev": 1, "created_at": ctx.clock(), "created_by": ctx.actor,
    }  # fmt: skip
    if props.get("date_precision") is None:
        props.pop("date_precision", None)
    if ctx.via.startswith("ai:"):
        props["ai_suggested"] = True  # decision 0016: the reward arc reads what an AI made and the person kept
    if typ == "Note":
        props = {
            k: props[k]
            for k in ("id", "title", "said", "rev", "created_at", "created_by", "ai_suggested")
            if k in props
        }
    if typ == "Habit":
        props = {
            "mode": "count",
            "time_slots": [],
            "daily_target": 1,
            **props,
        }  # a number of times, as the loader sets it; the days are never defaulted
    if unknown:
        props["not_yet_known"] = unknown
    tx.query(f"CREATE (n:{typ}{'' if typ == 'Note' else ':Node'}) SET n = $props RETURN n.id AS id", {"props": props})
    met.add(tx, met.kinds_of(typ, props))
    if _waits(tx, typ, parent, props.get("role")) and not _said(link):
        link_id = _wait_on(tx, ctx, typ, node_id, parent, link)
    elif _linked(typ, parent, link):
        link_id = _link(tx, ctx, typ, node_id, parent, link)
    else:
        link_id = None
    if not kept:
        return node_id, None
    return node_id, append_event(
        tx, ctx, "apply_with_yes", node_id=node_id, link_id=link_id, idempotency_key=key,
        after={"command": {"id": node_id}, "node": props},
    )  # fmt: skip


def _change(tx, ctx, typ, node, fields, unknown, parent, link, old, key):
    """Change a node's fields (and its reason); a kept node's change is one event, which History restores."""
    for f in m.SCHEMA[typ].fields:  # the person's first words stay: new words follow them
        old_words = node.get(f.name)
        new_words = fields.get(f.name)
        if f.appends and old_words and new_words and new_words not in old_words and old_words not in new_words:
            fields[f.name] = (
                f"{old_words} · {new_words}"  # two sayings, set apart; words that already hold the old ones replace nothing
            )
        elif f.appends and old_words and new_words and new_words in old_words:
            fields[f.name] = old_words
    if typ == "Goal" and "finish_line_now" in fields:  # the answer's day is kept with it, as `sitting_length_on` is
        fields = {**fields, "finish_line_now_on": ctx.today().isoformat()}
    changed = {k: v for k, v in fields.items() if node.get(k) != v}
    props = {**{k: v for k, v in node.items() if k != "type"}, **changed, "rev": node.get("rev", 1) + 1}
    props = {k: v for k, v in props.items() if k != "date_precision" or v is not None}  # a day carries no precision
    props = _without_old_words(props, changed)
    still = {*node.get("not_yet_known", []), *unknown} - set(changed)
    if still:
        props["not_yet_known"] = sorted(still)
    else:
        props.pop("not_yet_known", None)
    tx.query(f"MATCH (n:{typ} {{id: $id}}) SET n = $props RETURN n.id AS id", {"id": node["id"], "props": props})
    kept = _is_done(tx) and typ != "Note"
    if (
        typ == "Goal" and node.get("waits_for_id") and props.get("role") != "pillar"
    ):  # GR44: set aside or made the main goal, it waits for nothing and holds no link
        _leave(tx, ctx, node)
        tx.query("MATCH (n {id: $id}) REMOVE n.waits_for_id RETURN n.id AS id", {"id": node["id"]})
    if parent and parent["id"] != old:  # a new link, or the move the page makes: the old link ends
        if _waits(tx, typ, parent, props.get("role"), node["id"]) and not _said(link):
            if old:
                _leave(tx, ctx, node)
            _wait_on(tx, ctx, typ, node["id"], parent, link)
        elif _linked(typ, parent, link):
            _leave(tx, ctx, node)
            _link(tx, ctx, typ, node["id"], parent, link)
            tx.query("MATCH (n {id: $id}) REMOVE n.waits_for_id RETURN n.id AS id", {"id": node["id"]})
    elif old:
        if link["reason"]:
            unknown_reason = link["reason"] == NOT_YET_KNOWN and node.get("waits_for_id")
            tx.query(
                "MATCH (a {id: $id})-[r:SUPPORTS]->(b) WHERE r.ended_at IS NULL SET r.reason = $reason, r.reason_source = $source, r.reason_words = $words RETURN count(r) AS n",
                {
                    "id": node["id"], "reason": link["reason"], "words": link["reason_words"] if _own_words(link) else None,
                    "source": "not_yet_known" if unknown_reason else "person",
                },
            )  # fmt: skip
            tx.query("MATCH (n {id: $id}) REMOVE n.waits_for_id RETURN n.id AS id", {"id": node["id"]})
        if link["position"] is not None:
            _place(tx, node["id"], old, link["position"])
    if not (kept and changed):
        return node["id"], None
    return node["id"], append_event(
        tx, ctx, "edit_node", node_id=node["id"], idempotency_key=key,
        before={"id": node["id"], **{k: node.get(k) for k in changed}}, after={"id": node["id"], **changed},
        why=fields.get("finish_line_now"),
    )  # fmt: skip


def _place(tx, node_id, parent_id, position):
    """The square a node takes on the link to its parent: one node to a square."""
    links_mod.check_position(tx, node_id, parent_id, {"position": position}, "square")
    tx.query(
        "MATCH (a {id: $id})-[r:SUPPORTS]->(b) WHERE r.ended_at IS NULL SET r.position = $position RETURN count(r) AS n",
        {"id": node_id, "position": position},
    )


ITEMS = ("Milestone", "Step", "Quest", "Habit")


def _waits(tx, typ, parent, role=None, own=None):
    """GR39: an item saved during the setup under a pillar or a milestone, GR44: a pillar saved under the main goal, GR45: an item saved directly under the main goal, waits for its reason: it holds `waits_for_id` (linked or not) until the person says it. It sits on its square meanwhile."""
    return (
        bool(parent)
        and parent["id"] != own  # the main goal made a pillar (it was the centre a moment ago) waits for nothing
        and (
            (
                typ in ITEMS
                and (
                    parent["type"] == "Milestone"
                    or (parent["type"] == "Goal" and parent.get("role") == "pillar")
                    or (  # GR45: under the main goal too, but a Habit there is the goal's own routine, saved without a reason by design
                        typ != "Habit" and parent["type"] == "Goal" and parent.get("role") == "centre"
                    )
                )
            )
            or (typ == "Goal" and role == "pillar" and parent["type"] == "Goal" and parent.get("role") == "centre")
        )
        and not _is_done(tx)
    )


def _own_words(link):
    """The person's own words beside a reason worded for them: kept only when they are words and not the reason again."""
    words, reason = link.get("reason_words"), link.get("reason")
    return isinstance(words, str) and words.strip() not in ("", reason)


def _said(link):
    """Whether the save carries a reason: the person's words, or "Not yet known"; a blank, or the `not_asked` mark, is none."""
    given = link.get("reason")
    return isinstance(given, str) and given.strip() not in ("", m.NOT_ASKED)


def _linked(typ, parent, link):
    """Whether a node is linked to its parent now: a goal is linked to another goal only with the person's reason (a waiting pillar is linked by `_wait_on`), the rest as soon as they are placed."""
    return bool(parent) and (typ != "Goal" or parent["type"] != "Goal" or bool(link.get("reason")))


def _wait_on(tx, ctx, typ, node_id, parent, link):
    """A node that waits for its reason is linked at once with none (`not_asked`) and keeps the id of what it waits under; the question for its reason is still asked."""
    link_id = _link(tx, ctx, typ, node_id, parent, {"reason": None, "position": link["position"]})
    tx.query(
        "MATCH (n {id: $id}) SET n.waits_for_id = $parent RETURN n.id AS id", {"id": node_id, "parent": parent["id"]}
    )
    return link_id


def _link(tx, ctx, typ, node_id, parent, link):
    """The one link of a node to what it sits under: `SUPPORTS` with its reason, square and rank; no square given, the lowest free one."""
    link_id = ids.link_id()
    used = {r["position"] for r in tx.query(links_mod.LIVE_POSITIONS, {"parent": parent["id"], "child": node_id})}
    given, position = link["reason"], link["position"]
    reason = given if isinstance(given, str) else ""
    free = [p for p in range(1, 9) if p not in used]
    props = {
        "id": link_id, "reason": NOT_YET_KNOWN if reason == NOT_YET_KNOWN else reason,
        "reason_source": "not_yet_known" if reason == NOT_YET_KNOWN else "person" if given is not None else m.NOT_ASKED,
        "position": position or free[0] if free else position, "parent_id": parent["id"], "rank": len(used) + 1, "waiting": False,
    }  # fmt: skip
    links_mod.check_rules(
        tx, "SUPPORTS", node_id, parent["id"], {**props, "position": None if position is None else position}
    )
    if _own_words(link):
        props["reason_words"] = link["reason_words"]
    props = {k: v for k, v in props.items() if v is not None}
    props = {**props, "created_at": ctx.clock(), "created_by": ctx.actor}
    tx.query(
        f"MATCH (a:{typ} {{id: $from_id}}), (b:{parent['type']} {{id: $to_id}}) CREATE (a)-[r:SUPPORTS]->(b) SET r = $props RETURN count(r) AS n",
        {"from_id": node_id, "to_id": parent["id"], "props": props},
    )
    return link_id


def _stamped(tx, worked):
    """A setup write that left no event (a thing not kept yet writes none) still moves the store's stamp `seq`, so a page open on the setup sees that the graph moved."""
    if not worked[1]:
        tx.query(q.NEXT_SEQ)
    return worked


def save(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Create a node (`type`) or change one (`id`) with the person's words in `fields`, under `under`, with `reason` for the link and `square` for its place. Returns what was stored, in words, and the next step."""
    key = body.get("idempotency_key") or ids.idempotency_key("save")
    try:
        out = run.write(
            store, actor=actor, via=via, op=OP, idempotency_key=key, command={k: v for k, v in body.items() if k != "idempotency_key"},
            work=lambda tx, ctx, _before: _stamped(tx, _work(tx, ctx, body, via.startswith("ai:"), key, addresses.of(store))), now=now, connection=connection, centre=centre,
        )  # fmt: skip
    except Refused as refused:
        if not via.startswith("ai:"):
            refused.message = _for_the_person(
                refused
            )  # the page shows a person a person's sentence; an AI keeps its own
        raise
    return _with_next(store, out, actor, via, connection, now)


def _with_next(store, out, actor, via, connection, now=None):
    """What a door gets back: the result and the next step, not the grid patch (the grid reads what was saved at once)."""
    caller = {"actor": actor, "via": via, "connection": connection}
    if "next" in out["result"]:
        if "guide" not in out["result"]:
            return {"ok": True, "result": out["result"]}
        # the packet the write read does not know the app's addresses: the links and the meeting point come from a read that does
        fresh = setup_needs.read(store, caller, now=now, record=False).get("guide")
        return {"ok": True, "result": {**out["result"], "guide": fresh or out["result"]["guide"]}}
    needs = setup_needs.read(
        store, caller, now=now, record=False
    )  # the save's own clock, so the answer is read on the day the save was made
    closing = setup_needs.closing_after_save(store, caller, now=now) if needs["next"] is None else None
    return {
        "ok": True,
        "result": {
            **out["result"],
            "next": needs["next"],
            **({"guide": needs["guide"]} if "guide" in needs else {}),
            **({"start": closing} if closing else {}),
        },
    }


def _remove_work(tx, ctx, body, ai):
    node = _find(tx, body.get("id"))
    if node is None:
        raise _not_found(tx, body.get("id"), "id", NODE_TYPES)
    if ai and node.get("role") == "centre":
        raise Refused(
            "the_main_goal_changes_in_the_app",
            "The main goal changes in Intendora, by the person.",
            "id",
            "Leave the main goal as it is: only the person changes it, in Intendora.",
        )
    if node["type"] == "Note" and ai:
        raise Refused(
            "a_note_is_never_erased_by_an_ai",
            "A note is kept. Only the person lets it go.",
            "id",
            "Leave the note where it is: only the person lets it go, in Intendora.",
        )
    if _is_done(tx):
        raise Refused(
            "a_thing_is_archived_in_the_app",
            "After the setup a thing is archived in Intendora, by the person.",
            "id",
            "Leave it: the person archives it in Intendora. Tell them which thing, in their words.",
        )
    if tx.query(CHILDREN_OF, {"id": node["id"]}) or tx.query(
        "MATCH (n {waits_for_id: $id}) RETURN n.id AS id", {"id": node["id"]}
    ):  # GR39: an item waiting for its reason sits under it too
        raise Refused(
            "something_sits_under_it",
            "Remove what sits under it first.",
            "id",
            "Call `remove` on each thing that sits under it (read_setup lists them), then on this one.",
        )
    tx.query(f"MATCH (n:{node['type']} {{id: $id}}) DETACH DELETE n RETURN count(n) AS n", {"id": node["id"]})
    tx.query(
        "MATCH (s:Settings {key: 'settings'}) WHERE s.start_goal = $id REMOVE s.start_goal RETURN s.key AS key",
        {"id": node["id"]},
    )  # the goal the person starts with is gone: nothing points at it
    _finish(tx, ctx)  # the remove that leaves nothing required missing finishes the setup
    return {"removed": node["title"], "node": {"id": node["id"], "type": node["type"], "title": node["title"]}}, []


def remove(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Remove one thing by its `id` while the setup is going on. After it, a thing is archived in the app."""
    key = body.get("idempotency_key") or ids.idempotency_key("remove")
    out = run.write(
        store, actor=actor, via=via, op="remove", idempotency_key=key, command={"id": body.get("id")},
        work=lambda tx, ctx, _before: _stamped(tx, _remove_work(tx, ctx, body, via.startswith("ai:"))), now=now, connection=connection, centre=centre,
    )  # fmt: skip
    return _with_next(store, out, actor, via, connection, now)
