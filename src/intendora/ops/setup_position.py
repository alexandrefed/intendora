"""Where the person is in the setup: which parts are done and which one comes next (slice 5c, read from script 2.0 in slice 5a-position).

Everything is read from the script's own data and from the Settings lists, with a part's id kept as text: a part is done when it
was kept (a key `<id>` or `<id>:<scope>` is in `setup_kept`), when it is optional and was passed (`setup_skipped`), or when its
script says `keep: none` (it has no Keep screen) and it was opened (`setup_opened`). No part number is special.

The first sitting is the parts whose `moment` is `first_sitting`, in the file's order. A run of parts for one goal (`repeat:
per_live_goal`) in it is repeated for each goal the person picks: after each run the part that keeps nothing and follows the last of
the run (`suggested_from.after`) offers another goal, and an answer that is a bare `choice` ends the offers.
"""

import re

from intendora import content
from intendora import queries as q
from intendora.ops import Refused

FIRST_SITTING = "first_sitting"
NEEDS_ANOTHER_FIRST = "this_part_needs_another_first"


def sessions(script=None):
    """Every part of the script in order, as the file has them."""
    script = script or content.load_script()
    return list(script["sessions"])


def part_of(script, part_id):
    """The part with this id (text), or None. An AI may name it as the person reads it: its title or its label, in any case, is taken too."""
    parts = sessions(script)
    found = next((p for p in parts if p["id"] == part_id), None)
    if found is None and isinstance(part_id, str) and part_id.strip():
        said = " ".join(part_id.split()).casefold()
        found = next(
            (p for p in parts if said in {str(p.get(k) or "").casefold() for k in ("id", "title", "label")}), None
        )
    return found


def keeps_none(session):
    """True when the part has no `Keep these answers` screen: its own `keep` says `none`."""
    return session.get("keep") == "none"


def may_be_passed(session):
    """True when the script says the part is optional."""
    return bool(session.get("optional"))


def is_for_a_goal(session):
    """True when the part is done for one related goal at a time."""
    return session.get("scope") == "live_goal"


_ITEMS_ONE_TO_N = re.compile(r'item `"1"` to ')


def is_repeated(question):
    """True when the question takes its answers one at a time, items "1" to "n" (its own `repeat`, `repeat_max` or its answer shape says so)."""
    shape = question.get("answer_shape")
    return bool(
        question.get("repeat")
        or question.get("repeat_max")
        or (isinstance(shape, str) and _ITEMS_ONE_TO_N.search(shape))
    )


def check_goal_scope(query, scope):
    """A part for one goal is done for a related goal: `scope` names a Goal that is not the centre."""
    found = query(q.NODE_BY_ID, {"id": scope}) if scope and scope != "centre" else []
    if not found or "Goal" not in found[0]["labels"] or found[0]["props"].get("centre"):
        raise Refused(
            "a_part_for_a_goal_names_its_goal",
            "This part is about one goal around your centre: say which one.",
            "scope",
            "Use the id of a related goal of the centre.",
        )


def _holds(values, sid):
    return any(v == sid or v.startswith(sid + ":") for v in values)


def kept_keys(settings):
    return {str(v) for v in (settings or {}).get("setup_kept") or []}


def kept_runs(session, settings):
    """How many runs of the part are kept (a part kept once without a scope counts one)."""
    sid = str(session["id"])
    return sum(1 for v in kept_keys(settings) if v == sid or v.startswith(sid + ":"))


def is_done(session, settings):
    sid = str(session["id"])
    kept = kept_keys(settings)
    skipped = {str(v) for v in settings.get("setup_skipped") or []}
    opened = {str(v) for v in settings.get("setup_opened") or []}
    if keeps_none(session):
        return _holds(opened, sid)
    if _holds(kept, sid):
        return True
    return may_be_passed(session) and sid in skipped


# ---------------------------------------------------------------- the first sitting and its loop
def _first_sitting(script):
    return [p for p in sessions(script) if p.get("moment") == FIRST_SITTING]


def loop_of(script):
    """`(runs, offer)`: the first sitting's parts for one goal, in order, and the part that offers another goal after them (or None)."""
    runs = [p for p in _first_sitting(script) if is_for_a_goal(p)]
    if not runs:
        return [], None
    offer = next(
        (
            p
            for p in _first_sitting(script)
            if keeps_none(p) and (p.get("suggested_from") or {}).get("after") == runs[-1]["id"]
        ),
        None,
    )
    return runs, offer


def offer_question(offer):
    return offer["questions"][0]["id"] if offer and offer["questions"] else None


def is_end_of_offers(value):
    """An answer that is a bare `choice` (`Go to my grid`) ends the offers; one naming a goal does not."""
    return isinstance(value, dict) and set(value) == {"choice"}


def picks(offers):
    """`{n: answer}` for the offer's items "1" to "n", from `{item: value}`."""
    return {int(i): v for i, v in offers.items() if str(i).isdigit()}


def next_step(settings, script=None, offers=None):
    """What the first sitting comes to next: `{"part", "run", "offer_item"}`, or None when every part of it is done.

    `run` is the index (from 0) of the goal's run for a part for a goal; `offer_item` is the item (text) of the offer being asked.
    `offers` is `{item: answer}` for the offer part's question; without it nothing is known of the picks.
    """
    script = script or content.load_script()
    offers = picks(offers or {})
    runs, offer = loop_of(script)
    looped = False
    for part in _first_sitting(script):
        if part in runs or part is offer:
            if looped:
                continue
            looped = True
            run = 0
            while True:
                for p in runs:
                    if kept_runs(p, settings) <= run:
                        return {"part": p, "run": run, "offer_item": None}
                if offer is None:
                    break
                answer = offers.get(run + 1)
                if answer is None:
                    return {"part": offer, "run": run, "offer_item": str(run + 1)}
                if is_end_of_offers(answer):
                    break
                run += 1
            continue
        if not is_done(part, settings):
            return {"part": part, "run": None, "offer_item": None}
    return None


def next_session(settings, script=None, offers=None):
    """The id of the next part of the setup, or None once the first sitting is done."""
    step = next_step(settings, script, offers)
    return step["part"]["id"] if step else None


def as_session(text):
    """A stored part key as a door shows it: the text itself."""
    return text


# ---------------------------------------------------------------- what a part needs (N20)
def _related(query):
    return {r["id"]: r["props"] for r in query(q.RELATED_GOALS_OF_THE_CENTRE)}


def _live(props):
    return props.get("live") is not False


def _scope_holds(kind, scope, related):
    props = related.get(scope)
    if props is None:
        return False
    if kind == "any_related_goal":
        return True
    if kind == "live_related_goal":
        return _live(props)
    if kind == "live_goal_not_ongoing":
        return _live(props) and not props.get("ongoing")
    if kind == "live_ongoing_goal":
        return _live(props) and bool(props.get("ongoing"))
    return True


def missing(part, scope, settings, query):
    """The words of the part's `needs.why` when what it needs is not there yet, else None."""
    needs = part.get("needs") or {}
    kept = kept_keys(settings)
    undone = False
    for name in needs.get("kept") or []:
        undone = undone or not _holds(kept, name)
    for name in needs.get("kept_same_scope") or []:
        undone = undone or f"{name}:{scope}" not in kept
    if part.get("repeat") == "per_moment" and str(scope).isdigit() and int(scope) > 1:
        undone = undone or f"{part['id']}:{int(scope) - 1}" not in kept
    for form in needs.get("exists") or []:
        if form == "habit":
            undone = undone or not query(q.ALL_HABITS)
        elif form == "parked_related_goal":
            undone = undone or not any(not _live(p) for p in _related(query).values())
    if needs.get("scope_is"):
        undone = undone or not _scope_holds(needs["scope_is"], scope, _related(query))
    return needs.get("why") or "something comes first" if undone else None


def check_needs(part, scope, settings, query):
    """Raise `this_part_needs_another_first` with the file's own words when the part's `needs` do not hold."""
    why = missing(part, scope, settings, query)
    if why is not None:
        raise Refused(
            NEEDS_ANOTHER_FIRST,
            f"{part.get('title') or part['id']} needs something first: {why}.",
            "session",
            "Keep what it needs first, then open it.",
        )
