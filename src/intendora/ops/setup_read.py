"""Reading the setup script: the part, its questions, the answers drafted so far, and which question comes next (slices 5a and 5a-position).

`read_session_script` is one read job on the store and writes nothing but the day roll every read may make. The position is
worked out from the script's own data (a part's `needs`, a branch's `when` and `replaces_questions`, a question's `when`, `repeat`,
`answer_shape` and `for_each`) and the drafts: a question with a draft, a skip included, is not asked again; a question the person
answers only in the app is named for an AI, not asked. A part is named by its id, as text; with none named the read is of the next
part of the setup (the first sitting's loop is in `setup_position`).

A question asked once for each thing (`for_each`) is asked per handle, in the order its things were named; a repeated question
is asked for item 1, 2, and so on, until its end mark, its maximum or a bare `choice` that ends it.
"""

import datetime
import json
import re

from intendora import queries as q
from intendora import schedule
from intendora.content import connector_text, load_script, method_for, private_questions, questions
from intendora.model import NOT_YET_KNOWN
from intendora.ops import NotFound, run
from intendora.ops import setup_position as position

MARKER_TEXT = "Not yet known"
_EXPRESSION = re.compile(
    r"the centre Goal has a date and question (?P<q>\d+\.\w+) has an answer other than Not yet known"
)
NO_SUCH = "no_such_session"


def _part(script, part_id):
    found = position.part_of(script, part_id) if isinstance(part_id, str) else None
    if found is None:
        raise NotFound(NO_SUCH, f"There is no part '{part_id}'.", "session")
    return found


def label(session, script=None, run=None, goal_title=None):
    """The part's own `label` from the file; a run of a part has its own when the file gives one."""
    part = _part(script or load_script(), session)
    by_run = part.get("labels_by_run") or {}
    if run is not None and str(run) in by_run:
        return by_run[str(run)]
    later = part.get("label_later_runs")
    if later and isinstance(run, int) and run > 0:
        return later.replace("[related goal]", goal_title) if goal_title else later
    return part["label"]


def _is_ai(actor, via):
    return str(via).startswith("ai:") or str(actor).startswith("agent:")


def _is_marker(value):
    return isinstance(value, dict) and value.get("not_yet_known") is True


def _iso(value):
    return value.isoformat()[:10] if hasattr(value, "isoformat") else str(value)[:10]


def _load(text, default=None):
    return json.loads(text) if isinstance(text, str) else default


def _draft(props):
    return {
        "key": props["key"],
        "session": props["session"],
        "question": props["question"],
        "item": props["item"],
        "scope": props["scope"],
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


def _holds_an_answer(d):
    """A draft is an answer only with a value, the not-yet-known marker, a skip, or `That is all`: a suggestion alone is not."""
    return d["value"] is not None or _is_marker(d["value"]) or d["status"] == "skipped" or d["item"] == "end"


def _item_order(draft):
    return (0, int(draft["item"])) if draft["item"].isdigit() else (1, 0)


def _unfinished(props):
    return props is not None and not props.get("test_of_done") and not props.get("ongoing")


class _Facts:
    """What a `when`, the handles and the placeholders look at: the drafts of one scope, the kept centre Goal and the store's goals."""

    def __init__(
        self, drafts, scope, centre, scope_node, *, related, habits, first_run, index, part, drafts_scope=None
    ):
        self.all_drafts = drafts
        # a part at each moment keeps its answers under its run ("1", "2"...) while its facts are the centre's (write and Keep use the run)
        self.drafts = [d for d in drafts if d["scope"] == (drafts_scope or scope)]
        self.centre = centre
        self.scope = scope
        self.scope_node = scope_node
        self.related = related  # {goal id: props} of the centre's related goals
        self.habits = habits  # the ids of the Habits under the scope's goal (all of them for the centre)
        self.first_run = first_run
        self.index = index  # {question id: question} of the whole script
        self.part = part
        self._kept_as = {p["setup_handle"]: g for g, p in related.items() if p.get("setup_handle")}

    def resolve(self, item):
        """The id of the goal a handle was kept as; any other item (an id, a handle not yet kept) as it is."""
        return self._kept_as.get(item, item) if isinstance(item, str) else item

    def resolved(self, value):
        """A saved answer with the handle of a kept goal in its `item` shown as the goal's id."""
        if isinstance(value, dict) and isinstance(value.get("item"), str) and value["item"] in self._kept_as:
            return {**value, "item": self._kept_as[value["item"]]}
        return self.resolve(value) if isinstance(value, str) else value

    # ---- drafts
    def of(self, qid):
        return [d for d in self.drafts if d["question"] == qid]

    def one(self, qid):
        found = [d for d in self.of(qid) if d["item"] == "0"]
        return found[0] if found else None

    def answer(self, qid):
        """The value of a question's single draft that is a real answer (not skipped, not the marker), or None."""
        d = self.one(qid)
        if d is None or d["status"] == "skipped" or d["value"] is None or _is_marker(d["value"]):
            return None
        return d["value"]

    def numbered(self, qid):
        """The drafts of a repeated question that hold a real answer, by item number."""
        found = [
            d
            for d in self.of(qid)
            if d["item"].isdigit()
            and d["status"] != "skipped"
            and d["value"] is not None
            and not _is_marker(d["value"])
        ]
        return sorted(found, key=lambda d: int(d["item"]))

    def date(self):
        kept = self.centre.get("target_date")
        if kept is not None:
            return _iso(kept)
        value = self.answer("1.2")
        return value if isinstance(value, str) else None

    # ---- the handles of the things a `for_each` question is about
    def _titles_of_4_2(self):
        listed = self.answer("4.2")
        if not isinstance(listed, list):
            return []
        return [f"new:4.2.{place}" for place, e in enumerate(listed, 1) if isinstance(e, dict) and "title" in e]

    def _goal_handles(self):
        inside = {e.get("item") for e in (self.answer("4.b1") or []) if isinstance(e, dict)}
        named = [f"new:4.1.{d['item']}" for d in self.numbered("4.1")]
        return [h for h in named if h not in inside] + self._titles_of_4_2()

    def _candidates(self):
        crossed = self.answer("5.1b")
        crossed = set(crossed) if isinstance(crossed, list) else set()
        return [h for h in (f"new:5.1.{d['item']}" for d in self.numbered("5.1")) if h not in crossed]

    def _habit_handles(self):
        listed = self.answer("6.1")
        if isinstance(listed, list):
            handles = []
            for place, e in enumerate(listed, 1):
                if isinstance(e, dict) and "item" in e:
                    handles.append(e["item"])
                elif isinstance(e, dict) and "title" in e:
                    handles.append(f"new:6.1.{place}")
            return handles
        return list(self.habits)

    def repeated_items(self):
        """`[(number, title)]` of this scope's 5.1 items typed `repeated` at 5.2: the things 6.1 offers as Habits."""
        out = []
        for d in self.numbered("5.1"):
            typed = next((t for t in self.of("5.2") if t["item"] == f"new:5.1.{d['item']}"), None)
            if typed is not None and typed["value"] == "repeated" and isinstance(d["value"], str):
                out.append((int(d["item"]), d["value"]))
        return out

    def named(self, value):
        """A 6.1 list with each `draft:<key>` reference shown as the item's number and its words (what the person and the AI read)."""
        if not isinstance(value, list):
            return value
        held = {d["key"]: d["value"] for d in self.all_drafts}
        out = []
        for entry in value:
            ref = entry.get("item") if isinstance(entry, dict) else None
            if isinstance(ref, str) and ref.startswith("draft:") and isinstance(held.get(ref[6:]), str):
                number = ref.rpartition("|")[2]
                out.append({"item": int(number) if number.isdigit() else number, "title": held[ref[6:]]})
            else:
                out.append(entry)
        return out

    def titles(self):
        """What a handle or a draft reference stands for, in the person's words: the screen shows these instead of the handle.

        A kept goal by the handle it was named with (`new:4.1.1`), a 5.1 item by the reference 6.n names it with (`draft:<key>`) and by its handle,
        a Milestone of 5.3 by its handle and a Habit named at 6.1 by its handle."""
        out = {}
        for goal, props in self.related.items():
            if props.get("title"):
                out[goal] = props["title"]
                if props.get("setup_handle"):
                    out[props["setup_handle"]] = props["title"]
        for d in self.all_drafts:
            value = d["value"]
            if d["question"] == "5.1" and isinstance(value, str) and d["item"].isdigit():
                out[f"draft:{d['key']}"] = value
        for d in self.drafts:
            value = d["value"]
            if not d["item"].isdigit() or value is None:
                continue
            if d["question"] == "5.1" and isinstance(value, str):
                out[f"new:5.1.{d['item']}"] = value
            elif d["question"] == "5.3" and isinstance(value, dict) and isinstance(value.get("title"), str):
                out[f"new:5.3.{d['item']}"] = value["title"]
        for place, entry in enumerate(self.answer("6.1") or [], 1):
            if isinstance(entry, dict) and isinstance(entry.get("title"), str):
                out[f"new:6.1.{place}"] = entry["title"]
        return out

    def _new_habits(self):
        listed = self.answer("6.1")
        if not isinstance(listed, list):
            return []
        return [f"new:6.1.{place}" for place, e in enumerate(listed, 1) if isinstance(e, dict) and "title" in e]

    def _new_nodes(self):
        handles = [f"new:5.3.{d['item']}" for d in self.numbered("5.3")]
        if self.answer("5.6") is not None:
            handles.append("new:5.6.0")
        again = [d["item"] for d in self.of("5.2") if d["value"] == "repeated"]
        made = {
            q_["id"] for q_ in self.part["questions"]
        }  # what this part itself creates: the Quest of 5.7 and the research Step of 5.8a
        successor = (
            self.answer("5.5") if "5.5" in made else None
        )  # what comes after this goal (after-this-goal): its reason is asked too
        if isinstance(successor, str) and successor.strip() and successor != NOT_YET_KNOWN:
            handles.append("new:5.5.0")
        if "5.7" in made and isinstance(self.answer("5.7"), dict) and self.answer("5.7").get("title"):
            handles.append("new:5.7.0")
        research = self.answer("5.8a") if "5.8a" in made else None
        if isinstance(research, str) and research.strip():
            handles.append("new:5.8a.0")
        return handles + [h for h in again if h.startswith("new:5.1.")]

    def _named_here(self):
        """The things this part names that its `asks_also` is asked of: the act for others of 6.6 (not `Skip`), each goal 4.10 adds."""
        if self.part["id"] == "routine-after-a-week":
            act = self.answer("6.6")
            return [ACT_FOR_OTHERS] if isinstance(act, str) and act.strip() and act.strip() != "Skip" else []
        if self.part["id"] == "ring-check":
            return [
                f"new:4.10.{d['item']}"
                for d in sorted(self.of("4.10"), key=_item_order)
                if isinstance(d["value"], dict) and d["value"].get("choice") == "Add one"
            ]
        return []

    def _made_live(self):
        """The goals this part makes live that have no test of done yet: the one of its own start pick, or those its lists name."""
        named = []
        for question in self.part["questions"]:
            value = self.answer(question["id"])
            if isinstance(value, dict) and isinstance(value.get("item"), str) and "because" in value:
                named.append(value["item"])
            elif isinstance(value, dict) and isinstance(value.get("make_live"), str):
                named.append(value["make_live"])
            elif question["id"] == "4.5" and isinstance(value, list):
                named.extend(h for h in value if isinstance(h, str))
        named = [self.resolve(g) for g in named]
        return [g for g in dict.fromkeys(named) if g not in self.related or _unfinished(self.related[g])]

    def _parked(self):
        return [g for g, p in self.related.items() if p.get("live") is False and not p.get("parked_reason")]

    def _parked_foundations(self):
        """4.8b: the waiting goals that are a foundation (a 4.2 title pick) or ongoing (4.4) and have no `parked_floor` yet."""
        return [
            g
            for g, p in self.related.items()
            if p.get("live") is False and (p.get("foundation") or p.get("ongoing")) and not p.get("parked_floor")
        ]

    def _ideas(self):
        return [
            d["item"]
            for d in sorted(self.all_drafts, key=_item_order)
            if d["question"] == "L.0" and d["item"].isdigit() and d["value"] is not None
        ]

    def handles(self, question):
        """The handles a `for_each` question is asked of, in order; None when the kind is one this reader has no list for."""
        kind = question.get("for_each")
        if kind == "related_goal":
            return self._goal_handles()
        if kind == "candidate":
            return self._candidates()
        if kind == "related_goal_made_live":
            return self._made_live()
        if kind == "parked_related_goal":
            return self._parked()
        if kind == "parked_foundation_or_ongoing_goal":
            return self._parked_foundations()
        if kind == "later_idea":
            return self._ideas()
        if kind == "habit":
            return self._new_habits() if question["id"].startswith("6.n") else self._habit_handles()
        if kind == "any new node":
            return self._new_nodes()
        if kind == "named_here":
            return self._named_here()
        if kind == "success":  # 3.2: one area per success 3.1 holds, with the same item (what Keep reads)
            return [
                d["item"]
                for d in sorted(self.of("3.1"), key=_item_order)
                if d["item"].isdigit() and _holds_an_answer(d)
            ]
        return None

    # ---- conditions
    def count(self, kind):
        if kind == "related_goal":
            return len(self.numbered("4.1")) + len(self._titles_of_4_2())
        if kind == "later_idea":
            return len(self._ideas())
        if kind == "habit":
            return len(self._habit_handles())
        return 0

    def detour_done(self, branch):
        """A branch whose `when` is `{question, equals}` and which replaces that same question is a detour: it is done once it holds and
        each of its own questions holds an answer. The question it left is then asked again, and the branch no longer applies."""
        when = branch.get("when") or {}
        if set(when) != {"question", "equals"} or when["question"] not in (branch.get("replaces_questions") or []):
            return False
        extra = branch.get("questions") or []
        if not extra or not self.holds(when):
            return False
        return all((d := self.one(x["id"])) is not None and _holds_an_answer(d) for x in extra)

    def reopened(self, qid):
        """Whether a finished detour sends the person back to this question (its answer there is the detour's own, so it counts as not given)."""
        return any(b["when"]["question"] == qid for b in (self.part or {}).get("branches", []) if self.detour_done(b))

    def holds(self, cond, item=None):
        if not cond:
            return True
        keys = set(cond)
        if keys == {"expression"}:
            match = _EXPRESSION.fullmatch(cond["expression"])
            return bool(match) and self.date() is not None and self.answer(match["q"]) is not None
        if keys == {"question", "equals"}:
            d = self.one(cond["question"])
            if d is None or d["status"] == "skipped":
                return False
            if cond["equals"] == MARKER_TEXT:
                return _is_marker(d["value"]) or d["value"] == MARKER_TEXT
            return d["value"] == cond["equals"]
        if keys == {"question", "answered"}:
            asked = self.index.get(cond["question"])
            done = bool(asked) and where(asked, self)[0]
            return done == bool(cond["answered"])
        if keys == {"scope.ongoing"}:
            return bool((self.scope_node or {}).get("ongoing")) == bool(cond["scope.ongoing"])
        if keys == {"entity_count", "greater_than"}:
            return self.count(cond["entity_count"]) > cond["greater_than"]
        if keys == {"first_run"}:
            return self.first_run == bool(cond["first_run"])
        if keys == {"entity", "origin_not"}:
            return bool(self._new_habits())
        if keys == {"question", "picked.live"} and item is not None:
            # judged per handle: the named question's draft for this item names a kept related Goal; its liveness decides
            draft = next((d for d in self.of(cond["question"]) if d["item"] == item), None)
            if draft is None or draft["status"] == "skipped" or draft["value"] is None or _is_marker(draft["value"]):
                return False
            goal = self.resolve(draft["value"])
            if not isinstance(goal, str) or goal not in self.related:
                return False
            return bool(self.related[goal].get("live")) == bool(cond["picked.live"])
        return True  # a picked answer with no handle yet: the position takes it to hold

    def placeholders(self):
        out = {}
        short = self.answer("1.1b")
        title = short if isinstance(short, str) and short else self.centre.get("title")
        if title is None:
            value = self.answer("1.1")
            title = value if isinstance(value, str) else None
        if title is not None:
            out["centre goal"] = title
        date = self.date()
        if date is not None:
            out["date"] = out["target date"] = date
        test = self.centre.get("test_of_done")
        if (
            self.scope != "centre"
        ):  # a goal's own block and routine quote the goal's own test of done and name it as the related goal
            own = (self.scope_node or {}).get("test_of_done")
            if own is None:
                held = next((d["value"] for d in self.of("4.4") if self.resolve(d["item"]) == self.scope), None)
                own = held if isinstance(held, str) and held != "ongoing" else None
            if (self.scope_node or {}).get("title"):
                out["related goal"] = self.scope_node["title"]
            test = own  # a goal's block names the goal's own test of done, never the centre's: with none yet the sentence cannot be said
        if test is None and self.scope == "centre":
            value = self.answer("1.4a")
            test = value if isinstance(value, str) else None
        if test is not None:
            out["test of done"] = test
        return out


def where(question, facts):
    """`(answered, item)` for one question: whether it is done and, when not, the item its next answer takes."""
    qid = question["id"]
    if facts.reopened(qid):
        return False, "0"
    items = [d for d in facts.of(qid) if d["item"] != "end" and _holds_an_answer(d)]
    ended = any(d["item"] == "end" for d in facts.of(qid))
    if question.get("for_each"):
        handles = facts.handles(question)
        if handles is not None:
            when = question.get("when")
            if when:
                handles = [h for h in handles if facts.holds(when, item=h)]
            held = {facts.resolve(d["item"]) for d in items}
            for handle in handles:
                if handle not in held:
                    return False, handle
            return True, None
        return bool(items), None
    shape = question.get("answer_shape")
    if question.get("repeat") or (isinstance(shape, str) and position._ITEMS_ONE_TO_N.search(shape)):
        cap = question.get("repeat_max")
        last = items[-1] if items else None
        by_choice = last is not None and position.is_end_of_offers(last["value"])
        if not by_choice:
            by_choice = any(position.is_end_of_offers(d["value"]) for d in items)
        return (ended or by_choice or (cap is not None and len(items) >= cap)), str(len(items) + 1)
    if question.get("repeat_max"):
        return bool(items), "1"
    d = facts.one(qid)
    return d is not None and _holds_an_answer(d), "0"


def _reminder(order, upto, facts, hidden):
    """The last real answer given before the question at `upto`, the question's own earlier items first."""
    for q_ in reversed(order[: upto + 1]):
        if q_["id"] in hidden:
            continue
        for d in sorted(facts.of(q_["id"]), key=_item_order, reverse=True):
            if d["item"] == "end" or d["status"] == "skipped" or d["value"] is None or _is_marker(d["value"]):
                continue
            return facts.resolved(d["value"])
    return None


# the parts whose `asks_also` is asked of a thing they name, and the question that names it (the script's `asks_also.for`)
NAMED_HERE = {"routine-after-a-week": "6.6", "ring-check": "4.10"}
ACT_FOR_OTHERS = "new:6.6.0"  # the item of the act for others 6.6 names (keep_sessions/routine_parts.ACT_HANDLE)


def _ordered(part, facts, index, scope):  # noqa: ARG001
    """The part's questions in the order they are asked: its branches in, what they replace out, the questions it asks also."""
    main = list(part["questions"])
    for branch in part.get("branches", []):
        extra = branch.get("questions") or []
        if not extra or not facts.holds(branch.get("when")) or facts.detour_done(branch):
            continue
        replaced = set(branch.get("replaces_questions") or [])
        if replaced:
            at = next((i for i, x in enumerate(main) if x["id"] in replaced), len(main))
            at -= sum(1 for x in main[:at] if x["id"] in replaced)
            main = [x for x in main if x["id"] not in replaced]
        else:
            at = next((i for i, x in enumerate(main) if x.get("for_each")), len(main))
        main[at:at] = extra
    also = (part.get("asks_also") or {}).get("questions") or []
    for qid in also:
        asked = index.get(qid)
        if asked is not None and asked.get("for_each") in ("any new node", None):
            main.append(
                asked
            )  # the reason for each new thing this part makes (5.7, 5.8a); a question asked once (6.8, re-offered by quiet-day)
            continue
        if (
            asked is not None and part["id"] in NAMED_HERE
        ):  # asked of the thing this part names, right after the question that names it
            after = next((i for i, x in enumerate(main) if x["id"] == NAMED_HERE[part["id"]]), len(main) - 1)
            done_also = sum(1 for x in main[after + 1 :] if x.get("for_each") == "named_here")
            main.insert(after + 1 + done_also, {**asked, "for_each": "named_here"})
            continue
        if asked is None or asked.get("for_each") != "related_goal_made_live":
            continue
        if position.is_for_a_goal(part):
            if _unfinished(facts.scope_node):  # the goal of this run has no test of done: that is asked first
                main.insert(0, {**asked, "for_each": "this_goal"})
        else:
            main.append(asked)
    return main


def _in_asked_order(drafts, part, facts, index, scope):
    """The drafts in the order the part asks them: by question (its branches and what it asks also in their places), then, for a question asked
    of each thing, in the order of its things, else by item; a draft of no question asked here (the ideas set aside) comes last."""
    asked = _ordered(part, facts, index, scope)
    rank, by_id = {}, {}
    for i, q_ in enumerate(asked):
        rank.setdefault(q_["id"], i)
        by_id.setdefault(q_["id"], q_)
    handles = {}

    def key(d):
        question = by_id.get(d["question"])
        at = 0
        if question is not None and question.get("for_each"):
            if d["question"] not in handles:
                handles[d["question"]] = facts.handles(question) or []
            things = handles[d["question"]]
            item = facts.resolve(d["item"])
            at = things.index(item) if item in things else len(things)
        return (rank.get(d["question"], len(asked)), at, _item_order(d))

    return sorted(drafts, key=key)


def _position(part, scope, facts, ai, hidden, script, index, run=None, goal_title=None):
    waiting, order, found = [], [], None
    for q_ in _ordered(part, facts, index, scope):
        if not facts.holds(q_.get("when")):
            continue
        if q_.get("for_each") == "this_goal":
            held = [d for d in facts.of(q_["id"]) if facts.resolve(d["item"]) == scope and _holds_an_answer(d)]
            answered, item = bool(held), scope
        else:
            answered, item = where(q_, facts)
        order.append(q_)
        if answered:
            continue
        if ai and q_.get("ai") == "none":
            waiting.append(q_["id"])
            continue
        if found is None:
            found = (len(order) - 1, q_["id"], item)
    at, qid, item = found if found else (len(order), None, None)
    return {
        "session": part["id"],
        "scope": scope,
        "question_id": qid,
        "item": item,
        "label": label(part["id"], script, run, goal_title),
        "reminder": _reminder(order, at, facts, hidden),
        "to_answer_in_app": waiting,
    }


GOAL_PICKERS = ("4.7", "4.11")  # the questions whose tiles the page draws from a list the service gives


def _with_goal_offers(questions, related, query, settings):
    """4.7 and 4.11 carry `offered`, a list of `{id, title}` of related goals, in the order the ring kept them (their link rank).

    4.7 offers every related goal the ring kept (the centre is never one of them). 4.11 offers those not broken down yet, live or not: the day's own rule
    (`GOALS_BROKEN_DOWN`, one query) says which have a Milestone or a Step under them. 4.11 also carries `say_once` while the advice line of rule 10 has not been
    said and three or more related goals are live (the next pick would make more than three). No other question carries either.
    """
    if not any(x["id"] in GOAL_PICKERS for x in questions):
        return questions
    from intendora.ops.keep_sessions._v2 import (  # the one advice line and its number, as a Keep applies them
        ADVICE,
        THRESHOLD,
    )

    kept = [{"id": g, "title": p.get("title")} for g, p in related.items()]
    broken = {r["id"] for r in query(q.GOALS_BROKEN_DOWN)}
    waiting = [o for o in kept if o["id"] not in broken]
    live = sum(1 for p in related.values() if p.get("live") is True)
    out = []
    for x in questions:
        if x["id"] == "4.7":
            x = {**x, "offered": kept}
        elif x["id"] == "4.11":
            x = {**x, "offered": waiting}
            if settings.get("few_at_a_time_said_on") is None and live >= THRESHOLD:
                x["say_once"] = ADVICE
        out.append(x)
    return out


def _line(text):
    """A stored line shown as written; the marker `Not yet known` and an empty line are no line."""
    from intendora.model import NOT_YET_KNOWN

    return text if isinstance(text, str) and text.strip() and text != NOT_YET_KNOWN else None


def _foundations(centre):
    """The distinct areas the person named as past successes (3.2), in the order first named; None when none was named."""
    raw = (centre or {}).get("look_back_json")
    try:
        look_back = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except ValueError:
        return None
    areas = [s.get("area") for s in (look_back.get("successes") or []) if isinstance(s, dict)]
    return list(dict.fromkeys(a for a in areas if isinstance(a, str) and a.strip())) or None


def _with_month_choice(questions, related, centre):
    """4.9 carries `offered`, the goals Keep accepts for the month's choice (`choosable_goals`, the keep's own rule) in rank order, and `foundations` once.

    A live goal shows its 4.7 leverage line, a waiting goal its 4.8 `parked_reason`; a goal with no line says None. No other question carries either.
    """
    if not any(x["id"] == "4.9" for x in questions):
        return questions
    from intendora.ops.keep_sessions.ring_parts import choosable_goals

    offered = []
    for gid in choosable_goals(related):
        props = related[gid]
        live = props.get("live") is True
        offered.append(
            {
                "id": gid,
                "title": props.get("title"),
                "live": live,
                "leverage": _line(props.get("_leverage")) if live else None,
                "say_no": None if live else _line(props.get("parked_reason")),
            }
        )
    return [
        {**x, "offered": offered, "foundations": _foundations(centre)} if x["id"] == "4.9" else x for x in questions
    ]


def _start_goal(script, facts, related):
    """The goal the first block opens on: the one the start question named, else the one whose link carries the mark, else the first by rank."""
    for part in script["sessions"]:
        for question in part["questions"]:
            if "links[].leverage" in str(question.get("stores")):
                value = next(
                    (d["value"] for d in facts.all_drafts if d["question"] == question["id"] and d["item"] == "0"), None
                )
                if isinstance(value, dict) and isinstance(value.get("item"), str):
                    return facts.resolve(value["item"])
    marked = [g for g, p in related.items() if p.get("_leverage")]
    if marked:
        return marked[0]
    return next(iter(related), None)


SETUP_LISTS = ("setup_kept", "setup_opened", "setup_skipped")


def _finished_on(script, query):
    """The day the first sitting's last part was kept, passed or opened (the person's day), or None when no event says."""
    first = [str(p["id"]) for p in script["sessions"] if p.get("moment") == position.FIRST_SITTING]
    found = None
    for e in query(q.SETTINGS_SETUP_EVENTS):
        before, after = _load(e.get("before_json"), {}) or {}, _load(e.get("after_json"), {}) or {}
        for name in SETUP_LISTS:
            added = set(map(str, after.get(name) or [])) - set(map(str, before.get(name) or []))
            if any(k == sid or k.startswith(sid + ":") for k in added for sid in first):
                found = e["day"]
    return _iso(found) if found is not None else None


QUIET_DAY_PART = "quiet-day"  # the part the script's trigger `first_quiet_day` offers (its moment is on_trigger)
QUIET_DAY_LOOK_BACK = 62  # days after the first sitting the trigger looks at, at most


# the setup's review moments (the script's `moments`): (moment, the review Habit's role, days after the first sitting at least, the moment it follows)
REVIEW_MOMENTS = (
    ("first_weekly_review", "weekly_review", 5, None),
    ("second_weekly_review", "weekly_review", 12, "first_weekly_review"),
    ("first_monthly_revision", "monthly_revision", 14, None),
)


def _review_due(query, role, today):
    """Is a live review Habit of this role scheduled today (schedule.habit_target, the rule the header's review_due_today reads)?"""
    day = datetime.date.fromisoformat(_iso(today))
    return any(
        r["props"].get("role") == role
        and r["props"].get("archived_at") is None
        and schedule.habit_target(r["props"], day) > 0
        for r in query(q.ROLE_HABITS)
    )


def _had_a_quiet_day(query, done_on, today):
    """The trigger `first_quiet_day`: a local day after the first sitting and before today on which a Habit was there to do and the person
    recorded no Done."""
    if not query(q.ALL_HABITS):
        return False
    day = datetime.date.fromisoformat(done_on) + datetime.timedelta(days=1)
    last = datetime.date.fromisoformat(_iso(today))
    for _ in range(QUIET_DAY_LOOK_BACK):
        if day >= last:
            return False
        if not query(q.PERSON_DONES_OF_DAY, {"day": day}):
            return True
        day += datetime.timedelta(days=1)
    return False


def _worst_day_wanted(settings, query):
    """quiet-day re-offers 6.8 (brief 1) only when the worst-day list is still empty, or a goal's routine left 6.8 `Not yet known`."""
    if not settings.get("worst_day"):
        return True
    for row in query(q.GET_DRAFTS_OF_QUESTION_ITEM, {"question": "6.8", "item": "0"}):
        props = row["props"]
        if props.get("session") == "routine" and json.loads(props.get("value_json") or "null") == NOT_YET_KNOWN:
            return True
    return False


def waiting_part(script, settings, query, today):
    """After the first sitting: the first part waiting at its moment (a morning theme from the day after), then the worst-day list once a quiet
    day has passed (the trigger first_quiet_day), else None."""
    done_on = _finished_on(script, query)
    if done_on is None or _iso(today) <= done_on:
        return None
    for part in script["sessions"]:
        if part.get("moment") == "morning_day_1_to_3" and not position.is_done(part, settings):
            return part if position.missing(part, "centre", settings, query) is None else None
    quiet = next((p for p in script["sessions"] if p["id"] == QUIET_DAY_PART), None)
    if (
        quiet is not None
        and not position.is_done(quiet, settings)
        and position.missing(quiet, "centre", settings, query) is None
        and _worst_day_wanted(settings, query)
        and _had_a_quiet_day(query, done_on, today)
    ):
        return quiet
    days_on = (datetime.date.fromisoformat(_iso(today)) - datetime.date.fromisoformat(done_on)).days
    for moment, role, at_least, after in REVIEW_MOMENTS:
        if days_on < at_least or not _review_due(query, role, today):
            continue
        if after and not all(position.is_done(p, settings) for p in script["sessions"] if p.get("moment") == after):
            continue
        for part in script["sessions"]:
            if part.get("moment") != moment:
                continue
            if position.is_for_a_goal(
                part
            ):  # one run per goal: waiting while a goal's run is not kept and its needs hold
                if waiting_goal(part, settings, query) is not None:
                    return part
            elif not position.is_done(part, settings) and position.missing(part, "centre", settings, query) is None:
                return part
    return None


def waiting_goal(part, settings, query):
    """The first goal a part for one goal waits for: its run not kept and its needs holding (the rule `Setup questions` lists by); else None."""
    kept = set(position.kept_keys(settings))
    for gid in position._related(query):  # noqa: SLF001  (the ring's goals, in the ring's order, as the header lists them)
        if f"{part['id']}:{gid}" not in kept and position.missing(part, gid, settings, query) is None:
            return gid
    return None


def _first_sitting_done(script):
    return {
        "ok": True,
        "script_version": script["version"],
        "rules": script["rules"],
        "session": None,
        "questions": [],
        "position": {
            "session": None,
            "scope": None,
            "question_id": None,
            "item": None,
            "label": "First sitting done",
            "done": True,
            "reminder": None,
            "to_answer_in_app": [],
        },
        "drafts": [],
        "placeholders": {},
        "ai_reads_why": True,
        "how_to_run": connector_text(),
    }


def question_index(script):
    """Every question of the file by id: the parts' own, their branches' and the captures'."""
    index = {
        x["id"]: x
        for part in script["sessions"]
        for x in part["questions"] + [y for b in part.get("branches", []) for y in b.get("questions", [])]
    }
    index.update({x["id"]: x for x in script.get("captures", [])})
    return index


def fill_placeholders(text, placeholders):
    """The question's words with each `[placeholder]` replaced by what the store holds for it, or None when one has no value yet (the
    sentence cannot be said). A text with no placeholder is returned as it is."""
    missing = False

    def put(found):
        nonlocal missing
        value = placeholders.get(found.group(1))
        if value is None:
            missing = True
            return found.group(0)
        return str(value)

    out = re.sub(r"\[([a-z][a-z ]+)\]", put, text or "")
    return None if missing else out


def placeholders_in(query, part_id, scope):
    """`(placeholders, titles)` of a part for a scope: what `[centre goal]`, `[related goal]`, `[target date]` and `[test of done]` stand for and what each
    handle stands for, exactly as the page's read serves them, but for any part (no position or needs check). `query` reads inside a job."""
    script = load_script()
    part = _part(script, part_id)
    drafts = [_draft(r["props"]) for r in query(q.ALL_DRAFTS)]
    rows = query(q.PAGE_CENTRE)
    centre = (query(q.NODE_BY_ID, {"id": rows[0]["id"]}) or [{"props": {}}])[0]["props"] if rows else {}
    related = {r["id"]: {**r["props"], "_leverage": r["leverage"]} for r in query(q.RELATED_GOALS_OF_THE_CENTRE)}
    node = None
    if scope != "centre":
        found = query(q.NODE_BY_ID, {"id": scope})
        node = found[0]["props"] if found else None
    facts = _Facts(
        drafts, scope, centre, node, related=related, habits=[], first_run=True, index=question_index(script), part=part
    )  # fmt: skip
    return facts.placeholders(), facts.titles()


def words_for(store, part_id, scope, *, now=None):
    """`placeholders_in` as a read job of its own, for a caller that has only the store."""
    return run.read(
        store,
        actor="person",
        via="web",
        work=lambda query, ctx: placeholders_in(query, part_id, scope),  # noqa: ARG005
        now=now,  # noqa: ARG005
    )


def read_session_script(store, *, actor, via, session=None, scope=None, now=None, connection=None):
    """The part (the setup's next one when none is named) with its questions, drafts, position and placeholders."""
    script = load_script()
    index = question_index(script)
    named = _part(script, session) if session is not None else None
    ai = _is_ai(actor, via)
    private = private_questions(script)

    def work(query, ctx):
        stored = ctx.settings.get("ai_reads_why")
        reads_why = True if stored is None else bool(stored)
        drafts = [_draft(r["props"]) for r in query(q.ALL_DRAFTS)]
        rows = query(q.PAGE_CENTRE)
        centre = (query(q.NODE_BY_ID, {"id": rows[0]["id"]}) or [{"props": {}}])[0]["props"] if rows else {}
        related = {}
        for r in query(q.RELATED_GOALS_OF_THE_CENTRE):
            related[r["id"]] = {**r["props"], "_leverage": r["leverage"]}
        offer_part = position.loop_of(script)[1]
        offer_q = position.offer_question(offer_part)
        offers = {
            d["item"]: d["value"]
            for d in drafts
            if offer_q and d["question"] == offer_q and d["scope"] == "centre" and d["value"] is not None
        }
        everything = _Facts(
            drafts,
            "centre",
            centre,
            None,
            related=related,
            habits=[],
            first_run=True,
            index=index,
            part=script["sessions"][0],
        )
        step = None
        if named is None:
            step = position.next_step(ctx.settings, script, offers)
            chosen = step["part"] if step else waiting_part(script, ctx.settings, query, ctx.today())
            from_moment = (
                step is None
            )  # a part waiting at its moment: a part for one goal is asked of the goal it waits for
            if chosen is None:
                return {**_first_sitting_done(script), "ai_reads_why": reads_why}
        else:
            chosen = named
        run_no = step["run"] if step and step["part"] is chosen else None
        chosen_scope = scope
        facts_scope = scope
        if position.is_for_a_goal(chosen):
            if chosen_scope is None and named is None and from_moment:
                chosen_scope = waiting_goal(chosen, ctx.settings, query)
            if chosen_scope is None:
                run_no = position.kept_runs(chosen, ctx.settings) if run_no is None else run_no
                chosen_scope = (
                    _start_goal(script, everything, related)
                    if run_no == 0
                    else everything.resolve((offers.get(str(run_no)) or {}).get("item"))
                )
            if chosen_scope is None:
                position.check_goal_scope(query, "centre")
            position.check_goal_scope(query, chosen_scope)
            facts_scope = chosen_scope
        elif chosen.get("repeat") == "per_moment":
            chosen_scope = chosen_scope or "1"
            facts_scope = "centre"
        else:
            chosen_scope = chosen_scope or "centre"
            facts_scope = chosen_scope
        if named is not None:
            position.check_needs(chosen, chosen_scope, ctx.settings, query)
        node = None
        if facts_scope != "centre":
            found = query(q.NODE_BY_ID, {"id": facts_scope})
            node = found[0]["props"] if found else None
        habit_rows = (
            query(q.HABITS_UNDER_A_GOAL, {"id": facts_scope}) if facts_scope != "centre" else query(q.PERSON_HABITS)
        )
        mine_kept = [
            k for k in position.kept_keys(ctx.settings) if k == chosen["id"] or k.startswith(chosen["id"] + ":")
        ]
        first_run = not [k for k in mine_kept if k != f"{chosen['id']}:{chosen_scope}"]
        facts = _Facts(
            drafts, facts_scope, centre, node, related=related, habits=[r["id"] for r in habit_rows],
            first_run=first_run, index=index, part=chosen,
            drafts_scope=chosen_scope if chosen.get("repeat") == "per_moment" else None,
        )  # fmt: skip
        hidden = private if (ai and not reads_why) else frozenset()
        asks_later = any(x["id"] == "L.1" for x in questions(script, chosen["id"]))
        for_a_goal = position.is_for_a_goal(chosen)  # the part that asks what to do with the ideas set aside
        mine = [
            {**d, "value": facts.named(d["value"])} if d["question"] == "6.1" else d
            for d in drafts
            if (
                (d["session"] == chosen["id"] and (not for_a_goal or d["scope"] == chosen_scope))
                or (asks_later and d["question"] == "L.0")
            )
            and d["question"] not in hidden
        ]  # a part about one goal serves that goal's drafts only, the set Keep keeps (LIST_DRAFTS_OF_SESSION_SCOPE); the ideas ride along, so the screen that asks about each has its words at once
        mine = _in_asked_order(mine, chosen, facts, index, chosen_scope)
        title = (node or {}).get("title")
        where_now = _position(chosen, chosen_scope, facts, ai, hidden, script, index, run_no, title)
        where_now["reminder"] = facts.named(where_now["reminder"])
        shown_questions = questions(script, chosen["id"])
        for asked in (chosen.get("asks_also") or {}).get(
            "questions"
        ) or []:  # what the part asks also is served too, once, after its own
            question = index.get(asked)
            if question is not None and all(x["id"] != asked for x in shown_questions):
                shown_questions = [*shown_questions, question]
        offered = [{"number": n, "title": t} for n, t in facts.repeated_items()]
        shown_questions = [{**x, "offered_items": offered} if x["id"] == "6.1" else x for x in shown_questions]
        shown_questions = _with_goal_offers(shown_questions, related, query, ctx.settings)
        shown_questions = _with_month_choice(shown_questions, related, centre)
        placeholders = facts.placeholders()
        item_node = related.get(where_now["item"]) if where_now["item"] else None
        shown = item_node or node
        if shown is not None:
            placeholders["goal"] = shown.get("title") or where_now["item"] or chosen_scope
        return {
            "ok": True,
            "script_version": script["version"],
            "rules": script["rules"],
            "session": {
                k: v for k, v in chosen.items() if k != "questions"
            },  # the part as the file has it, its `method` slugs too
            "method": method_for(chosen),
            "questions": shown_questions,
            "position": where_now,
            "drafts": mine,
            "placeholders": placeholders,
            "titles": facts.titles(),
            "ai_reads_why": reads_why,
            "how_to_run": connector_text(),
        }

    return run.read(store, actor=actor, via=via, work=work, now=now, connection=connection)
