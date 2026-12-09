"""What the setup asks next, read from the guide graph and the person's nodes.

The guide's questions carry what they fill (`fills_type`, `fills_field`), whether it is required and the one condition that holds them
back; `queries.guide.OPEN_QUESTIONS` lists, in the guide's order, every question whose field is empty on a node it is about. A part is
complete when no required question of it is open; `next` is the first open question of the first part whose moment has come and whose
needs are complete. Nothing is stored about where the person is. `read` is the one place that reads the database.
"""

import datetime
import re
import urllib.parse

from intendora import addresses, schedule
from intendora import model as m
from intendora import queries as q
from intendora.content import shapes
from intendora.ops import Refused, connections, guide_graph, run, setup_schema
from intendora.ops.setup_dates import date_words
from intendora.queries import guide as gq

FIRST_SITTING = "first_sitting"
BLOCK_NOTE = (
    "Save every Habit, Step, Quest or Milestone the person names as its own node under its goal, at once, as the kind it is, including later ones whose date is not yet known. "
    "Say the kind in one line, and ask how each helps the goal: the person's words are its reason. A Habit repeats and stays under the pillar; a Step is one action the person does himself in a few minutes; "
    "a Quest is a short series with a result; a Milestone is a finish line someone could check, with a date. If one action alone reaches a finish line, it is a Step. "
    "Work that is a project, a backlog, an agent's job, longer than a few minutes or done by others is not a Step: say it belongs in the person's own to-do list, with a note of which Milestone it serves, and do not call any tool for it now."
)
START_NOTE = (
    "First ask whether there are other pillars around the main goal, and create each as said with its reason, one more round only if they have more. "
    "Then ask which pillar to start with, even when there is only one, and save it with one of the choices shown. "
    "No Milestone, Step or Habit is saved before that."
)
SAY_NEXT = "Say this next, in these words:"
CLARITY_LINE = (
    "This setup is for clarity: the main goal, its pillars and a few blocks properly built. Solving the work comes right after it; "
    "during the setup, never start a task or write a prompt for another agent. Proposing the order of the person's own few-minute Steps is planning and is allowed; doing the work waits. Asked for advice on the work, keep it as a note for after the setup "
    "and go on with the next setup question. A task the person raises is saved where it belongs, as a step in its block or as a note in their words. "
    "What the person agrees to is saved with save at once, never proposed."
)
WAITING_PROPOSALS = (
    "{n} things were proposed earlier and wait in Proposals, where neither the setup nor the grid shows them. "
    "Read the waiting proposals, offer each back once in its words, and save with save what the person says yes to, with the reason they give. This is said once."
)
LANGUAGE_LINE = (
    "Speak the person's language from the first question: when they write in another language, say every question and every line "
    "handed to you in their language, translated faithfully with nothing added or left out, and save their words exactly as they typed them."
)
CLOSING_LINE = 'The setup is finished. Say this, in these words: "Your setup is saved. {handover}Open {address} on your phone and add it to your home screen. If your phone ever cannot reach it, run intendora again on your computer."'
NO_ADDRESS_LINE = (
    "The setup is finished. Say that your setup is saved, and plainly that Intendora does not know its own address yet, "
    "so you cannot give a link to open on the phone; never make one up."
)
WAITING_WORDS = (
    "Waiting: {titles}, until {when}; to break one down sooner, open it in Intendora and press Break this goal down."
)
LOCAL_CLOSING_LINE = (
    'The setup is finished. Say this, in these words: "Your setup is saved. {handover}Open {address} in a browser on this computer; '
    "that address opens only on this computer, not on a phone. For your phone, Intendora needs a public address, which intendora connect gives "
    'when you choose Claude on the web. If your phone or this page ever cannot reach Intendora, run intendora again on this computer."'
)
AGENTS_LINE = ' Say once, in these words: "You can connect other agents to Intendora, so they know where you are with your goals, if you want to."'
NOTES_LINE = "Words that answer no question are saved as a note, in the person's words, one thing said per note."
ADVICE = "Few at a time works better; it is your choice."
DATE_NOTE = "A date said as a week or a month is saved as that month (YYYY-MM), never as a day the person did not say."
REVIEW_HABITS = {
    "first_weekly_review": "weekly_review",
    "second_weekly_review": "weekly_review",
    "first_monthly_revision": "monthly_revision",
}
DAYS_ON = {
    "first_weekly_review": 5,
    "second_weekly_review": 12,
    "first_monthly_revision": 14,
}  # days after the first sitting, at least
ROLE_OF = {
    "centre": "centre",
    "related_goal": "pillar",
}  # the role a goal a question makes takes
STORED_AS = {"schedule_kind": "schedule"}  # a field the guide names as stored, to the name the save takes
UNASKED = {"Milestone": ("target_date",), "Step": ("square",)}  # required, and asked by no question
SET_ASIDE = "It doesn't: set it aside for later"


# ---------------------------------------------------------------- the graph as one read sees it
class _Graph:
    """Each node with its parent link's `reason` and `position` merged in (the form `setup_schema` reads), and who sits under whom."""

    def __init__(self, nodes, links, settings=None):
        self.settings = {**(settings or {}), "id": "settings", "type": "Settings"}
        self.asked = None  # the id of the question the read poses next; never leaves the server
        self.asked_part = None  # the id of the part that question belongs to; never leaves the server
        self.asked_unknown = None  # `{id, field, question}` when the question asked takes `not yet known` and a Note answers it so; never leaves the server
        self.link_of = {link["from_id"]: link for link in links}
        self.views = {}
        for n in nodes:
            link = self.link_of.get(n["id"], {})
            self.views[n["id"]] = {
                **n,
                **{k: link[k] for k in ("reason", "position") if k in link},
                "under": link.get("to_id"),
            }
        self.rank = {i: (99 if link.get("rank") is None else link["rank"], i) for i, link in self.link_of.items()}

    def of(self, node_type, under=None, **match):
        found = [
            v
            for v in self.views.values()
            if v["type"] == node_type
            and (under is None or v["under"] == under)
            and all(v.get(k) == w for k, w in match.items())
        ]
        return sorted(found, key=lambda v: self.rank.get(v["id"], (99, v["id"])))

    @property
    def centre(self):
        return next(iter(self.of("Goal", role="centre")), None)

    @property
    def ring(self):
        return [g for g in self.of("Goal") if g.get("role") == "pillar"]

    def first_goal(self):
        """The goal the first block and routine are for: the one the person chose to start with (`Settings.start_goal`), else the lowest-ranked
        pillar."""
        chosen = next((g for g in self.ring if g["id"] == self.settings.get("start_goal")), None)
        return chosen or next(iter(self.ring), None)


# ---------------------------------------------------------------- what a question asks
def _words(text, g, goal):
    """The question's words with each `[blank]` filled from the nodes; a blank nothing fills yet is said as plain words, never in brackets."""
    centre, said = g.centre or {}, {}
    date = centre.get("target_date")
    said["date"] = said["target date"] = date_words(str(date), centre.get("date_precision")) if date else None
    said["centre goal"] = centre.get("title")
    said["related goal"] = said["goal"] = said["pillar"] = (goal or centre).get("title")
    said["test of done"] = (goal or centre).get("test_of_done") or centre.get("test_of_done")
    for name in (
        "date",
        "target date",
    ):  # a month is not a day to be on: `true on September 2028` reads `true by September 2028`
        if re.fullmatch(r"[A-Z][a-z]+ \d{4}", str(said[name])):
            text = re.sub(rf"\bon \[{name}\]", f"by [{name}]", text or "")
    return re.sub(r"\[([a-z][a-z ]+)\]", lambda f: str(said.get(f.group(1)) or f"the {f.group(1)}"), text or "").strip()


def _how_asked(row):
    """What the page needs to draw the input: the field's kind, its options as plain words, and whether `Not yet known` is allowed."""
    if row is None:
        return {"kind": "text", "choices": None, "not_yet_known": False}
    choices = {"square": list(shapes.POSITION_NAMES), "weekdays": [*m.WEEKDAYS, "daily"]}.get(
        row.kind, list(row.choices)
    )
    if row.kind == "bool":
        choices = list(setup_schema.LASTING_WORDS)
    choices = [
        c.replace("_", " ") for c in choices
    ]  # plain words; the save takes them back (`setup_schema` reads a space as an underscore)
    note = {"ai_note": DATE_NOTE} if row.kind == "date" else {}
    return {"kind": row.kind, "choices": choices or None, "not_yet_known": row.not_yet_known, **note}


def _row(node_type, field):
    return {f.name: f for f in setup_schema.fields_of(node_type)}.get(field)


# ---------------------------------------------------------------- moments
def _days(a, b):
    return (datetime.date.fromisoformat(str(a)[:10]) - datetime.date.fromisoformat(str(b)[:10])).days


def _review_due(g, role, today):
    day = datetime.date.fromisoformat(str(today)[:10])
    return any(
        h.get("role") == role and schedule.habit_target(h, day) > 0 for h in g.of("Habit") if not h.get("archived_at")
    )


def _due_order(part):
    """Reviews run before mornings (a missed morning never stands in front of today's review), the later review first; the first sitting before all."""
    moment = part["moment"]
    if moment == FIRST_SITTING:
        return -10_000
    if moment == "morning_day_1_to_3":
        return 0  # the mornings keep the guide's order among themselves, after any review that is due
    if moment == "on_trigger":
        return 1  # a trigger is offered after the mornings and after any review that is due
    return -DAYS_ON[moment]


def _moment_has_come(part, g, settings, today):
    """After the first sitting a part is offered at its moment: a morning, a review day, or a trigger the database records."""
    moment, done_on = part["moment"], settings.get("setup_complete_on")
    if moment == FIRST_SITTING:
        return done_on is None
    if done_on is None:
        return False
    days_on = _days(today, done_on)
    if moment == "on_trigger":
        given = part["suggested_from"]
        review = given.get("or", {}).get(
            "weekly_review"
        )  # or the first weekly review, while the worst-day list is still empty
        return bool((settings.get("triggers") or {}).get(given.get("trigger"))) or bool(
            review
            and not settings.get("worst_day")
            and days_on >= DAYS_ON["first_weekly_review"]
            and _review_due(g, "weekly_review", today)
        )
    if moment == "morning_day_1_to_3":
        return days_on >= part["suggested_from"]["morning_of_day"]
    return days_on >= DAYS_ON[moment] and _review_due(g, REVIEW_HABITS[moment], today)


def _needs_hold(facts, g, answered):
    """What the part needs, read from the graph: the parts its NEEDS links reach have nothing required left, and what it is about exists."""
    exists = (facts["exists"] or "").split(",")
    return (
        all(answered(name) for name in facts["needs"])
        and ("habit" not in exists or bool(g.of("Habit", role=None)))
        and ("ring_goal" not in exists or bool(g.ring))
        and ("parked_related_goal" not in exists or any(r.get("role") == "later" for r in g.of("Goal")))
    )


def _scopes(part, facts, g, settings):
    """The goals a part is run for: one for a part about a goal (the first sitting's goal, or each goal a trigger names), else none."""
    if facts["scope"] != "live_goal":
        return [None]
    if part["moment"] == FIRST_SITTING:
        return [g.first_goal()] if g.first_goal() else []
    named = (settings.get("triggers") or {}).get(facts["trigger"]) or [r["id"] for r in g.ring]
    return [g.views[i] for i in named if i in g.views and g.views[i].get("role") == "pillar"]


# ---------------------------------------------------------------- the questions the guide does not hold
def _unasked(view):
    """The required fields of this node that no question of the guide fills (`UNASKED`), still empty."""
    if view["type"] == "Step" and view.get("owner"):  # a step with an owner sits off the grid and needs no square
        return []
    return [n for n in UNASKED.get(view["type"], ()) if not setup_schema.has(view, n)]


def _reason(row, g):
    """A goal around the centre that has no reason yet (new, or the main goal changed): the person says how it helps the main goal, or sets
    it aside for later. No link joins them until they say."""
    goal = g.views[row["target"]]
    choices, alternatives = [SET_ASIDE], [{"say": SET_ASIDE, "save": {"id": goal["id"], "fields": {"role": "later"}}}]
    old = _old_main_goal(g, goal)
    if old:  # GR25: a goal that was around the old main goal may join the old main goal's own block
        part = f"It's part of {old['title']}"
        choices.append(part)
        alternatives.append(
            {"say": part, "save": {"id": goal["id"], "under": old["id"], "reason": goal["reason_was"]}}
        )  # w55: the link keeps the person's own earlier reason (K1, GR25); `old` exists only for a goal that holds one
    waits = bool(
        goal.get("waits_for_id")
    )  # GR44: a pillar named without its reason waits for it: the main goal did not change, so no "is now"
    return {
        "say": ("" if waits else f"The main goal is now {g.centre['title']}. ")
        + f"How does {goal['title']} help {g.centre['title']}? If it does not, it can be set aside for later, kept in your words off your grid"  # W10b: the phrase carries its meaning where it is used
        + (f", or it can be part of {old['title']}." if old else "."),
        "good_enough": "A reason in the person's own words, or one of the choices shown with the question.",
        "save": {"id": goal["id"], "field": "reason"},
        "kind": "text",
        "choices": choices,
        "alternatives": alternatives,
        "not_yet_known": waits,  # GR44: "not yet known" is an answer for a waiting pillar, as for an item
    }


def _item_reason(item, parent, g):
    """GR39: an item saved during the setup without the person's reason stands unlinked; the person says how it helps what it was saved under (5.r's words), and the link is made then."""
    if (
        item["type"] == "Goal"
    ):  # GR44: a pillar waiting under the main goal is asked as the goal reason is, and may be set aside
        return _reason({"target": item["id"]}, g)
    return {
        "say": f"How does {item['title']} help {parent['title']}?",
        "good_enough": "A reason in the person's own words.",
        "save": {"id": item["id"], "field": "reason"},
        "kind": "text",
        "choices": [],
        "alternatives": [],
        "not_yet_known": True,
    }


def _waiting_item(g):
    """The first item that waits for its reason: it holds the id of its parent (`waits_for_id`) and has no live link; None when none waits."""
    for item in sorted(g.views.values(), key=lambda v: v["id"]):
        parent = g.views.get(item.get("waits_for_id") or "")
        if (
            parent
            and not item.get("under")
            and item["type"] != "Note"
            and (item["type"] != "Goal" or (item.get("role") == "pillar" and parent.get("role") == "centre"))
        ):  # GR44: a pillar waits for the main goal only
            return item, parent
    return None


def _nearest(g, goal_id):
    """The nearest milestone (earliest date) under a goal, or None."""
    milestones = g.of("Milestone", goal_id)
    return min(
        milestones,
        key=lambda v: (str(v.get("target_date") or "9999"), g.rank.get(v["id"], (99, v["id"]))),
        default=None,
    )


def _steps_not_known(g, goal_id):
    """GR39: the person said `not yet known` for the steps of the nearest milestone under this goal (the Note that answered 5.6 wrote it)."""
    near = _nearest(g, goal_id) if goal_id else None
    return bool(near) and "steps" in near.get("not_yet_known", ())


def _nearest_milestone_short(g):
    """GR39: the starting pillar's nearest milestone (earliest date) when it has fewer open Steps under it (its own, or its quests') than its daily number (1 when absent) and its steps were not said to be not yet known; else None."""
    start = g.first_goal()
    if not start:
        return None
    near = _nearest(g, start["id"])
    if not near:
        return None
    quests = {v["id"] for v in g.of("Quest", near["id"])}
    steps = [v for v in g.views.values() if v["type"] == "Step" and v.get("under") in {near["id"], *quests}]
    if "steps" in near.get("not_yet_known", ()) or len(steps) >= (near.get("daily_target") or 1):
        return None
    return near


def _old_main_goal(g, goal):
    """The goal that was the main goal before the last change, when `goal` was around it (its link ended: it holds `reason_was`) and is not the old main goal itself."""
    if not goal.get("reason_was"):
        return None
    was = [v for v in g.ring if v.get("was_centre") and v["id"] != goal["id"]]
    return max(was, key=lambda v: (str(v.get("was_centre_at") or ""), v["id"]), default=None)


def _reopened(g, index, parts):
    """The person chose `start with fewer` (the answer sits on the goal the question was asked of, the centre): the Habits of the goal they
    work on are asked of again, the first one's smallest version, until a Habit is saved and the goal's `habits_asked_on` is written."""
    for goal in g.of("Goal"):
        if goal.get("habits_choice") != "start_with_fewer" or goal.get("habits_asked_on"):
            continue
        for owner in (goal, g.first_goal()):
            habit = next(iter(g.of("Habit", owner["id"], role=None)), None) if owner else None
            if habit:
                return index["6.3"], habit, "minimum", False, parts["routine"], owner
    return None


def _lacking(view, name, words):
    """A required field with no question to ask it now (one the guide does not hold, or a part not yet offered): asked in the table's own
    words, so the setup can finish."""
    return {
        "say": f"{view['title'] or view['id']}: {words}?",
        "good_enough": None,
        "save": {"id": view["id"], "field": name},
        **_how_asked(_row(view["type"], name)),
    }


# ---------------------------------------------------------------- the question to ask
def _new_save(question, goal, g):
    """What the AI saves when nothing yet holds the answer: a new node of the type the question fills, under what it belongs to."""
    node_type, base = question["fills_type"], goal or g.centre
    role, parent = ROLE_OF.get(question["entity"]), (m.SCHEMA[node_type].under or (None,))[0]
    milestone = next(iter(g.of("Milestone", base["id"])), None) if base else None
    under = {"Goal": base and base["id"], "Milestone": (milestone or base or {}).get("id")}.get(parent)
    fields = {**({"role": role} if role else {})}
    return {  # the exact body `save` takes; a Note that answers a question is linked to it by the server (`asked_question`), never by a number the AI is handed
        "type": node_type,
        **({"fields": fields} if fields else {}),
        **({"under": under} if under else {}),
    }


def _reviews_said(g):
    """The review Habits were made when the day was saved: said once, in front of the question where the next part starts."""
    weekly = next(iter(g.of("Habit", role="weekly_review")), None)
    monthly = next(iter(g.of("Habit", role="monthly_revision")), None)
    if not (weekly and monthly):
        return ""
    day = (weekly.get("schedule_weekdays") or [""])[0]
    first = monthly.get("schedule_weekday") or day
    return f"Your weekly review is on {day}, and a monthly revision on the first {first} of each month. "


def _with_why(text, g, paths):
    """GR37: `[why]` in the path question is the reason the setup took the path it did, in the path's own words."""
    path = next((p for p in paths if p["key"] == g.settings.get("path")), None)
    return text.replace("[why]", (path or {}).get("because") or "of what you have said")


def _keep_or_change(paths, g):
    """GR37: the path question is asked once: keep it (the day is recorded) or change it (the other paths, each with its line)."""
    change = (
        {"say": f"Change it: {p['name']}", "line": p["says"], "save": {"id": "settings", "fields": {"path": p["key"]}}}
        for p in paths
        if p["key"] != g.settings.get("path")
    )
    return [{"say": "Keep it", "save": {"id": "settings", "fields": {"path_kept_on": g.today}}}, *change]


def _next(found, g, paths):
    question, target, field, _required, part, goal = found
    node_type = question["fills_type"]
    if target is None:
        save = _new_save(question, goal, g)
    else:
        save = {"id": target["id"], "field": field}
        if question["entity"] == "habit":
            node_type = "Goal"  # a Habit's questions are drawn from the Goal's table: plain text, as the page has always had them
    text = _words(_with_why(question["text"], g, paths), g, goal)
    who = (
        f"For {target['title']}: "
        if target and target.get("title") and target["id"] != (g.centre or {}).get("id")
        else ""
    )
    row = None if target is None else _row(node_type, field)
    if (
        field == "goals_chosen_on"
    ):  # a choice among goals: the answer is each goal's role (live is `pillar`, waiting is `later`), then the day is recorded
        text += " " + "; ".join(
            f"{x['title']}: {'waiting' if x['role'] == 'later' else 'live'}"
            for x in [*g.ring, *g.of("Goal", role="later")]
        )
        if not target.get("goals_chosen_on") and len(g.ring) > 3:
            text += f" {ADVICE}"  # rule 10: said once, the first time more than three goals would be live
    out = {
        "say": f"{part['title']}. {' '.join(sentence for _key, sentence in _terms_due(g, g.settings))} {question.get('why', '')} {who}{text}".replace(
            "  ", " "
        ).replace(".  ", ". "),  # GR48: after the part's title, in front of the question's own why
        "good_enough": part.get("good_enough"),
        "save": save,
        **_how_asked(row),
    }
    if field == "grid_time_and_place":
        out["say"] = _reviews_said(g) + out["say"]
    if field == "path_kept_on":
        out.pop("ai_note", None)  # the date note belongs to a date; this question's own note follows
        out["alternatives"] = _keep_or_change(paths, g)
    if field == "path":  # the AI picks one of the guide's four paths and says its line; no list is shown
        names = " ".join(f'If {p["name"]}: say "{p["says"]}"' for p in paths)
        out["ai_note"] = f"{_words(question['ai_note'], g, goal)} {names}"
        out[
            "alternatives"
        ] = [  # GR32: the page shows the line of each path and a key to switch to it (never an empty box)
            {"say": p["name"], "line": p["says"], "save": {"id": "settings", "fields": {"path": p["key"]}}}
            for p in paths
        ]
    elif question["ai_note"] and not out.get("ai_note"):
        out["ai_note"] = _words(question["ai_note"], g, goal)
    notes = [out.get("ai_note")] if out.get("ai_note") else []
    if part["id"] == "block" and question.get("entity") in ("candidate", "milestone", "step"):
        notes.append(BLOCK_NOTE)
    if field == "start_goal":
        notes.append(START_NOTE)
    if notes:
        out["ai_note"] = " ".join(notes)
    if question["id"] == "6.1" and goal:  # a goal may have nothing repeated yet: that answers the part
        out["alternatives"] = [
            {
                "say": "Nothing repeated for this goal yet",
                "save": {"id": goal["id"], "fields": {"habits_asked_on": g.today}},
            }
        ]
    # a choice the guide gives ends a Note question: the Note that answers it, in the choice's words
    if question["fills_type"] == "Note" and question.get("choices"):
        out["alternatives"] = [{"say": c, "save": {**save, "fields": {"title": c}}} for c in question["choices"]]
    if field == "start_goal":  # a title typed is no id, so each pillar has a key whose save holds its id
        out["kind"], out["choices"] = "text", [x["title"] for x in g.ring]
        out["alternatives"] = [
            {"say": f"Start with {x['title']}", "save": {"id": "settings", "fields": {"start_goal": x["id"]}}}
            for x in g.ring
        ]
    return out


def _plain(value, month=False):
    """A stored value as the read hands it out: a date or a time as its ISO text (the loader writes DATE), a date given as a month (`month`) as `YYYY-MM`, anything else as stored."""
    text = value.isoformat() if hasattr(value, "isoformat") else value
    return text[:7] if month and isinstance(text, str) else text


def _node_out(view, g, needs):
    parent = g.views.get(
        view["under"] or view.get("waits_for_id") or view.get("predecessor_id")
    )  # GR39: an item waiting for its reason is still listed under its goal; a successor under the pillar it waits behind
    return {
        "id": view["id"],
        "type": view["type"],
        "title": view.get("title"),
        "under": {"id": parent["id"], "title": parent.get("title")} if parent else None,
        "square": view.get("position"),
        **({"role": view.get("role")} if view["type"] == "Goal" else {}),
        "fields": {  # the node as Relate holds it: every field of its type that has a value, and the link's reason
            **{
                f.name: _plain(view[f.name], month=f.name == "target_date" and view.get("date_precision") == "month")
                for f in setup_schema.fields_of(view["type"])
                if f.name != "title" and view.get(f.name) not in (None, "", [])
            },
            **({"reason": view["reason"]} if view.get("reason") else {}),
        },
        "needs": needs,
    }


def _empty(rows, nodes, g):
    """Each node's required fields still empty, in the table's order: field to the table's words."""
    empty = {}
    for r in rows:
        if r["required"] and r["target"]:
            field = STORED_AS.get(r["field"], r["field"])
            row = _row((g.views.get(r["target"]) or g.settings)["type"], field)
            empty.setdefault(r["target"], {})[field] = row.words if row else "why it helps the main goal"
    for v in nodes:
        empty.setdefault(v["id"], {}).update({n: _row(v["type"], n).words for n in _unasked(v)})
        order = [f.name for f in setup_schema.fields_of(v["type"])]
        empty[v["id"]] = dict(
            sorted(empty[v["id"]].items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else 99)
        )
    return empty


# ---------------------------------------------------------------- the pick
def _end_of_sitting(g, index, parts):
    """The question the first sitting still ends on, once nothing required is left: the offer to break down another pillar (4.11) while one has nothing
    under it and the person has not chosen their grid, then when and where the grid is looked at tomorrow (8.5) unless answered or said not yet known.
    `(next, question id, part id)`, or None: an older guide without these questions, or nothing left to ask."""
    if any(k not in index for k in ("4.11", "8.5")) or any(k not in parts for k in ("another-goal", "first-day")):
        return None
    empty = _empty_pillars(g)
    if empty and not g.settings.get("grid_chosen_on"):
        q = index["4.11"]
        keys = [
            {"say": f"Break down {p['title']}", "save": {"id": "settings", "fields": {"start_goal": p["id"]}}}
            for p in empty
        ]
        keys.append({"say": "Go to my grid", "save": {"id": "settings", "fields": {"grid_chosen_on": g.today}}})
        offer = {
            "say": f"{q['why']} {q['text']} Not broken down yet: {_words_list([p['title'] for p in empty])}.",
            "good_enough": parts["another-goal"].get("good_enough"),
            "save": {"id": "settings", "field": "grid_chosen_on"},
            "kind": "text",
            "choices": [k["say"] for k in keys],
            "not_yet_known": False,
            "alternatives": keys,
            **({"ai_note": q["ai_note"]} if q.get("ai_note") else {}),
        }
        return offer, "4.11", "another-goal"
    if not g.settings.get("grid_time_and_place") and "grid_time_and_place" not in (
        g.settings.get("not_yet_known") or ()
    ):
        found = (index["8.5"], g.settings, "grid_time_and_place", False, parts["first-day"], None)
        return _next(found, g, []), "8.5", "first-day"
    return None


def _state(query, g, guide, settings, today, focus):  # noqa: C901 - one top-to-bottom pick of the next question; splitting it would scatter the order the rules run in
    """`focus` is a Goal id: `next` is then that goal's own breakdown (its block and routine questions), the key `Break this goal down`."""
    index = {
        x["id"]: x
        for p in guide["sessions"]
        for x in [*p["questions"], *(y for b in p.get("branches") or [] for y in b["questions"])]
    }
    parts = {p["id"]: p for p in guide["sessions"]}
    facts = {r["part"]: r for r in query(gq.PART_FACTS)}
    first = g.first_goal()
    given = {"first": first and first["id"], "month": today[:7], "done_on": str(settings.get("setup_complete_on"))[:10]}
    read = {}

    def rows_for(goal_id):  # every open question, a part about a goal run for `goal_id` (null: for every goal)
        if goal_id not in read:
            if goal_id is None:
                read[None] = query(gq.OPEN_QUESTIONS, {**given, "goal": None})
            else:  # the other parts do not depend on the goal: they are the rows already read, and only the parts about a goal are read again
                about = query(gq.OPEN_QUESTIONS_ABOUT_A_GOAL, {**given, "goal": goal_id})
                read[goal_id] = [r for r in rows_for(None) if r["scope"] != "live_goal"] + about
        return read[goal_id]

    ends_it = (  # the first sitting ends on its own two questions (`_end_of_sitting`): 8.5 is not asked as an optional question before them
        not settings.get("setup_complete_on")
        and all(k in index for k in ("4.11", "8.5"))
        and "first-day" in parts
        and "another-goal" in parts
    )
    short = (  # GR39: the starting pillar's nearest milestone needs its few-minute steps (5.6) before the setup finishes
        None if focus or settings.get("setup_complete_on") or "5.6" not in index else _nearest_milestone_short(g)
    )

    def asks(
        part, goal
    ):  # the open questions of `part` for `goal`, one per node and field: (question, node, field, required)
        seen = set()
        asked_steps = False
        for r in rows_for((goal or {}).get("id") or given["first"]):
            if (
                r["question"] == "5.6"
                and r["target"] is None
                and _steps_not_known(g, (goal or {}).get("id") or given["first"])
            ):
                continue  # GR39: the person said their steps are not yet known
            if ends_it and r["question"] == "8.5":
                continue
            if r["part"] == part["id"] and (r["target"], r["field"]) not in seen:
                seen.add((r["target"], r["field"]))
                asked_steps = asked_steps or (r["question"] == "5.6" and r["target"] is None)
                yield (
                    index[r["question"]],
                    g.views.get(r["target"]) or (g.settings if r["target"] else None),
                    STORED_AS.get(r["field"], r["field"]),
                    r["required"],
                )
        if (
            short
            and not asked_steps
            and goal
            and goal["id"] == short["under"]
            and any(x["id"] == "5.6" for x in part["questions"])
        ):
            yield index["5.6"], None, "title", True

    done = {}  # (part id, goal id) to its open questions

    def asked(part, goal):
        key = (part["id"], (goal or {}).get("id"))
        done.setdefault(key, list(asks(part, goal)))
        return done[key]

    def answered(name):  # the named part has nothing required left, for every goal it is run for
        scopes = _scopes(parts[name], facts[name], g, settings)
        return bool(scopes) and all(not any(a[3] for a in asked(parts[name], goal)) for goal in scopes)

    found, required, left, opened = (
        None,
        False,
        [],
        [],
    )  # `left`: the first sitting's parts with something still to say, in the guide's words
    for part in sorted(guide["sessions"], key=_due_order):
        if not _moment_has_come(part, g, settings, today) or not _needs_hold(facts[part["id"]], g, answered):
            continue
        for goal in _scopes(part, facts[part["id"]], g, settings):
            open_ = asked(part, goal)
            lacks = part["moment"] == FIRST_SITTING and any(a[3] for a in open_)
            required = required or lacks
            if open_ and part["title"] not in opened:
                opened.append(part["title"])
            if lacks and part["title"] not in left:
                left.append(part["title"])
            found = found or (open_[0] + (part, goal) if open_ else None)
    if focus and focus in g.views:
        found = next(
            (
                open_[0] + (part, g.views[focus])
                for part in guide["sessions"]
                if (part["moment"] == FIRST_SITTING and facts[part["id"]]["scope"] == "live_goal")
                or part["id"] == "next-step-unclear"
                for open_ in [asked(part, g.views[focus])]
                if open_
            ),
            None,
        )
    else:
        found = _reopened(g, index, parts) or found
    nodes = sorted(
        (v for v in g.views.values() if v["type"] in m.SCHEMA and v["type"] != "Note"), key=lambda v: v["id"]
    )
    empty = _empty(rows_for(None), nodes, g)
    lacking = next((v for v in nodes if empty[v["id"]]), None)
    reasonless = [r for r in rows_for(given["first"]) if r["field"] == "reason" and r["required"]]
    moved = any(
        v.get("reason_was") for v in g.ring
    )  # the main goal changed: each ring goal's reason (GR8) comes before the new centre's words
    told_as_first = (
        found and found[0]["id"] in ("1.1w", "1.p") and not moved
    )  # in the first sitting the centre's own words come first (GR7)
    priority = None if focus or not g.centre or told_as_first or not reasonless else _reason(reasonless[0], g)
    waiting = None if focus or not g.centre or told_as_first or priority else _waiting_item(g)  # GR39
    if waiting:
        priority = _item_reason(*waiting, g)
    required = required or (settings.get("setup_complete_on") is None and lacking is not None)
    end = (
        None
        if focus or settings.get("setup_complete_on") or required or priority or not g.centre
        else _end_of_sitting(g, index, parts)
    )  # the last two questions: break down another pillar now, and when the grid is looked at tomorrow
    g.asked = (
        end[1] if end else found[0]["id"] if found and not priority else None
    )  # the question `next` poses, for the server only
    g.asked_part = end[2] if end else found[4]["id"] if found and not priority else None
    g.asked_unknown = None if end else (  # GR34: a question that takes `not yet known` and is open until its goal says it was asked: a Note saved now answers it so
        {"id": found[5]["id"], "field": found[0]["when_field"], "question": found[0]["id"]}
        if found and not priority and found[5] and found[0].get("accepts_not_yet_known") and found[0].get("when_field")
        and found[0].get("when_value") == ""
        else {"id": found[1]["id"], "field": found[2], "question": found[0]["id"], "unknown": True}  # GR37: a later Step's date, not yet known
        if found and not priority and found[1] and found[1].get("type") == "Step" and found[2] == "due_date" and found[0].get("accepts_not_yet_known")
        else {"id": short["id"], "field": "steps", "question": "5.6", "unknown": True}  # GR39: the nearest milestone's steps, not yet known
        if short and not priority and found and found[0]["id"] == "5.6" and found[1] is None
        else None
    )  # fmt: skip
    nxt = (
        end[0]
        if end
        else _next(found, g, guide["paths"])
        if found
        else _lacking(lacking, *next(iter(empty[lacking["id"]].items())))
        if lacking and not settings.get("setup_complete_on") and not focus
        else None
    )
    if short and nxt and not priority and found and found[0]["id"] == "5.6" and found[1] is None:
        nxt = {**nxt, "save": {**nxt["save"], "under": short["id"]}}  # the nearest milestone, not the first one saved
    return {
        "next": priority or nxt,
        "also_open": [t for t in opened if t != found[4]["title"]] if found else [],
        "nodes": [_node_out(v, g, list(empty[v["id"]].values())) for v in nodes],
        "left": left,  # plain words for what the first sitting still lacks; empty once there is nothing
        "finished": not required and g.centre is not None and priority is None and end is None,
    }


# ---------------------------------------------------------------- read
CANNOT_SAVE = (
    "Intendora cannot save anything from this AI right now: {why} Ask the person no setup question and collect no answers, "
    "because they would be lost. Say this in one sentence: nothing can be saved yet; open your Intendora app, Settings, "
    "Connected AIs, and approve this AI with writing allowed, then say go on. Ask nothing more until a save works."
)


def _cannot_save(query, caller):
    """The refusal a save by `caller` would meet (GR31), as its plain sentence; None when it can save (the person on the page always can)."""
    connection = caller.get("connection")
    if not connection:
        return None
    try:
        connections.writer_check(query, connection)
    except Refused as refusal:
        return refusal.message
    return None


def read(store, caller, *, now=None, goal=None, record=True):
    """NEEDS as `caller` (`{actor, via, connection}`) reads it; with `goal`, `next` is that goal's own breakdown.

    GR31: a connection that cannot save is given no question, only the words to stop and say why (`can_save` is false).
    `record` False is a read that hands only `next` on (a save's answer): the words it holds are not said to anyone, so none is recorded as said.
    GR29: `addresses` carries the app, the connector and your graph, read from the app."""

    def work(query, ctx):
        why = _cannot_save(query, caller)
        if why is not None:
            return {
                "can_save": False,
                "start": CANNOT_SAVE.format(why=why),
                "next": None,
                "left": [],
                "finished": False,
            }
        return read_state(query, ctx, goal, offered, found.get("app"))

    offered, found = {}, addresses.of(store)
    out = run.read(
        store,
        actor=caller["actor"],
        via=caller["via"],
        connection=caller.get("connection"),
        work=work,
        now=now,
    )
    if (
        record and offered and caller["via"].startswith("ai:")
    ):  # said to an AI: record it in the graph, so no read says it again
        run.service_write(
            store,
            actor=caller["actor"],
            via=caller["via"],
            connection=caller.get("connection"),
            work=lambda tx, _ctx: tx.query(
                "MATCH (s:Settings {key: 'settings'}) SET s += $said RETURN s.key AS key", {"said": offered}
            ),
            now=now,
        )
    if out.get("can_save") is False and found.get("app"):
        out = {**out, "start": f"{out['start']} The app is at {found['app']}"}
    return {**out, "addresses": found}


QUIET_DAY_LOOK_BACK = 62  # days after the first sitting the trigger looks at, at most


def _first_quiet_day(query, nodes, settings, today):
    """A day after the first sitting and before today with a Habit to do and no Done by the person: only while the worst-day list is empty."""
    done_on = settings.get("setup_complete_on")
    if not done_on or settings.get("worst_day") or not any(n["type"] == "Habit" and not n.get("role") for n in nodes):
        return False
    day = datetime.date.fromisoformat(str(done_on)[:10]) + datetime.timedelta(days=1)
    last = min(datetime.date.fromisoformat(str(today)[:10]), day + datetime.timedelta(days=QUIET_DAY_LOOK_BACK))
    while day < last:
        if not query(q.PERSON_DONES_OF_DAY, {"day": day}):
            return True
        day += datetime.timedelta(days=1)
    return False


def _main_goal_changed(nodes, links):
    """After the person changed the main goal: which goals hang under the new one, which links ended (their reasons kept as history) and which goals
    wait for the person's answer, in the words the page uses. None when the main goal never changed or no goal waits for an answer."""
    centre = next((n for n in nodes if n["type"] == "Goal" and n.get("role") == "centre"), None)
    ring = [n for n in nodes if n["type"] == "Goal" and n.get("role") == "pillar"]
    if not centre or not any(n.get("reason_was") or n.get("was_centre") for n in ring):
        return None
    live = {
        k["from_id"] for k in links if k["type"] == "SUPPORTS" and k["to_id"] == centre["id"] and not k.get("ended_at")
    }
    answered = {
        k["from_id"] for k in links if k["type"] == "SUPPORTS" and not k.get("ended_at")
    }  # GR25: a goal that joined the old main goal's block has answered
    under = [n["title"] for n in ring if n["id"] in live]
    waiting = [n["title"] for n in ring if n["id"] not in answered]
    kept = [n["title"] for n in ring if n.get("reason_was")]
    if not waiting:
        return None
    say = f"The main goal was changed by the person, in the app: it is now {centre['title']}."
    say += f" Under it now: {', '.join(under) or 'nothing yet'}."
    if waiting:
        say += (
            f" Waiting for the person's answer, with no link yet: {', '.join(waiting)}. Ask how each helps {centre['title']}, one at a time;"
            f" the answer is theirs, never an earlier reason. If it does not help, they set it aside for later with the choice shown with the question."
        )
    if kept:
        say += f" The earlier reasons of {', '.join(kept)} are kept as history, not lost; the links they were on have ended. {m.REASON_IS_SAID}"
    return {"say": say, "under": under, "waiting": waiting, "ended_reasons_kept_for": kept}


def _compute(query, ctx, goal):
    """The nodes, the links, the graph and the state as the guide reads them."""
    after = {r["from_id"]: r["to_id"] for r in query(q.LIVE_FOLLOWS)}  # what each node follows, from its FOLLOWS link
    nodes = [
        {
            **r["props"],
            **({"predecessor_id": after[r["props"]["id"]]} if r["props"].get("id") in after else {}),
            "type": next(t for t in m.NODE_TYPES if t in r["labels"]),
        }
        for r in query(gq.SETUP_NODES)
    ]
    links = [
        {**r["props"], "type": r["type"], "from_id": r["from_id"], "to_id": r["to_id"]} for r in query(gq.SETUP_LINKS)
    ]
    today = ctx.today().isoformat()
    unclear = [n["id"] for n in nodes if n["type"] == "Goal" and "next_step" in n.get("not_yet_known", ())]
    quiet = _first_quiet_day(query, nodes, ctx.settings, today)
    settings = {**ctx.settings, "triggers": {"first_quiet_day": quiet, "next_step_not_known": unclear}}
    g = _Graph(nodes, links, settings)
    g.today = today
    out = _state(
        query, g, guide_graph.load_current(query) or {"sessions": [], "paths": []}, settings, today, goal
    )  # the guide is the store's graph, read once; a store with none has nothing to ask
    return nodes, links, g, out


def asked_note_question(query, ctx):
    """`(question id, part id, unknown)`: the id of the guide question the setup poses next when it asks for a Note (else None), the id of the part that question is in (None when no question is posed), and, when the question posed takes `not yet known`, `{id, field, question}`: the goal and the field a Note saved now sets (GR34). Only the server holds them."""
    _nodes, _links, g, out = _compute(query, ctx, None)
    note = (out["next"] or {}).get("save", {}).get("type") == "Note"
    return (g.asked if note else None), g.asked_part, g.asked_unknown


def asked_question(query, ctx):
    """The id of the guide question the setup poses next, or None. Only the server holds it: a Note saved with no `answers` is linked to this question when it asks for a Note."""
    return asked_note_question(query, ctx)[0]


KEPT_FOR_LATER = "I've kept that for after your setup; it's in your notes. Back to your goal:"  # GR45: said in front of the question, in these words, when the person asked something tactical and the AI kept it as a Note


def _waiting_proposals(query, ctx, out):
    """GR32: what the person agreed to earlier and an AI proposed: offered back once, while the first sitting is open."""
    if not out["left"] or ctx.settings.get("proposals_offered_on"):
        return 0
    return sum(1 for r in query(q.LIST_PROPOSALS) if r["props"].get("status") == "waiting")


NINE_BY_NINE = "Intendora puts your one main goal in the centre of a 9x9 grid and breaks it down until each day shows what to do next, with your reason on every link. First, your goal."  # GR48: said to the AI in a chat before the first question (the page's empty first screen already shows it)
TERMS = (  # GR48: one sentence per term, in front of the first question that uses it: `(key, the question ids or parts it comes before, a test on the graph instead, the sentence)`
    (
        "pillar",
        {"parts": ("ring",)},
        "A pillar is one of up to eight areas that hold your main goal up: a part of the goal itself, or something it rests on, such as your health or your money. Each one sits around the main goal on your grid.",
    ),
    (
        "three_by_three",
        {"parts": ("block",)},
        "Each pillar opens into a 3x3 of its own, the same shape as your grid, where its milestones, steps and Habits sit around it.",
    ),
    # W10: a Habit or a Step can be saved at the first question of the breakdown, so the three kinds come with the 3x3 sentence that names
    # them; one saved earlier still gets its sentence at the next question (the "graph" test)
    (
        "milestone",
        {"parts": ("block",), "ids": ("5.3", "5.4", "5.6"), "graph": lambda g: bool(g.of("Milestone"))},
        'A milestone is a finish line someone else could check, with a date: "the first chapter is with an editor by 15 January", not "work on the book".',
    ),
    (
        "step",
        {"parts": ("block",), "ids": ("5.2", "5.3", "5.4", "5.6", "6.1"), "graph": lambda g: bool(g.of("Step"))},
        "A step is one thing you do once, in a few minutes.",
    ),
    (
        "habit",
        {"parts": ("block",), "ids": ("5.2", "5.3", "5.4", "5.6", "6.1"), "graph": lambda g: bool(g.of("Habit"))},
        "A Habit is something you repeat, on the days you choose.",
    ),
    (
        "quest",
        {
            "graph": lambda g: bool(g.of("Quest"))
        },  # the first time a series is named and saved: the next question carries it
        "A quest is a few steps that end in one result; its square always shows the next step.",
    ),
    (
        "test_of_done",
        {
            "graph": lambda g: bool((g.centre or {}).get("test_of_done"))
        },  # after the "what would someone else see" answer
        "This line is your test of done: on the day, you check it.",
    ),
)


def _terms_due(g, settings):
    """GR48: `[(key, sentence)]` for the terms whose first question is the one posed next and that were not said earlier in this setup."""
    said = set(settings.get("terms_said") or ())
    due = []
    if (
        g.asked is None
    ):  # a question the guide does not pose (a reason, a choice) carries no term, so none is recorded as said for it
        return due
    for key, where, sentence in TERMS:
        if key in said:
            continue
        if (
            g.asked in where.get("ids", ())
            or g.asked_part in where.get("parts", ())
            or ("graph" in where and where["graph"](g))
        ):
            due.append((key, sentence))
    return due


def _heard_first(query, ctx, out, g=None, ai=True):
    """GR34: the line the person must hear, put in front of the next question's own words: the proposals offered back (GR37: the path is a question of its own).
    GR48: with it, the sentence of each term the question is the first to use, once per setup.
    `(lines, said)`: `said` holds the Settings property that records it, written only when a save answers that question, never on a read."""
    if out["next"] is None:
        return [], {}
    today, lines, said = ctx.today().isoformat(), [], {}
    if ai and ctx.settings.get(
        "kept_for_later_note"
    ):  # GR45: the Note kept for later; said once, when the next question is answered
        lines.append(KEPT_FOR_LATER)
        said["kept_for_later_note"] = ""
    waiting = _waiting_proposals(query, ctx, out) if ai else 0
    if waiting:
        lines.append(WAITING_PROPOSALS.format(n=waiting))
        said["proposals_offered_on"] = today
    due = _terms_due(g, ctx.settings) if g is not None else []
    if due:  # the sentences themselves sit inside the question's words (after the part's title), so `lines` does not carry them
        said["terms_said"] = sorted({*(ctx.settings.get("terms_said") or ()), *(key for key, _ in due)})
    return lines, said


def _answers_the_question(next_step, body, unknown):
    """The save `body` is an answer to the question `next_step` poses: it names a node the question (or one of its keys) saves to, or is the kind of new node it asks for."""
    for save in [next_step["save"], *(a["save"] for a in next_step.get("alternatives") or [])]:
        if save.get("id") and body.get("id") == save["id"]:
            return True
        if not save.get("id") and not body.get("id") and body.get("type") == save.get("type"):
            return True
    return bool(unknown) and not body.get("id") and body.get("type") == "Note"


def heard_by_answer(query, ctx, body, ai=True):
    """GR34: the Settings properties to record as said when the save `body` answers the question that carried a line: `{}` when none did. GR45: the line that says a Note was kept for later is one of them. GR48: so is each term's sentence, for a save by the person on the page as for an AI's (`ai` is False: only the terms)."""
    _nodes, _links, g, out = _compute(query, ctx, None)
    _lines, said = _heard_first(query, ctx, out, g, ai)
    return said if said and _answers_the_question(out["next"], body, g.asked_unknown) else {}


def _words_list(titles):
    """`A`, `A and B`, `A, B and C`."""
    return titles[0] if len(titles) == 1 else ", ".join(titles[:-1]) + " and " + titles[-1]


def _empty_pillars(g):
    """The pillars with nothing under them yet (no view under one, no item waiting for one), in the ring's order."""
    held = {v["under"] for v in g.views.values()} | {v.get("waits_for_id") for v in g.views.values()}
    return [p for p in g.ring if p["id"] not in held]


def first_review_on(habit, start):
    """The first day on or after `start` that is the weekly review Habit's first weekday; None without a Habit or a weekday."""
    weekdays = (habit or {}).get("schedule_weekdays") or []
    if not weekdays or weekdays[0] not in m.WEEKDAYS:
        return None
    return start + datetime.timedelta(days=(m.WEEKDAYS.index(weekdays[0]) - start.weekday()) % 7)


def _handover(query, ctx, g):
    """What is live, what waits and until when, where to start and that notes are kept: the sentences that follow "Your setup is saved."."""
    from intendora.ops import day  # a top-level import is a cycle: day imports header, header imports setup_needs

    empty = _empty_pillars(g)
    waiting_ids = {p["id"] for p in empty}
    live = [p["title"] for p in g.ring if p["id"] not in waiting_ids]
    out = []
    if live:
        out.append(f"Live now: {_words_list(live)}.")
    if empty:
        habit = next(iter(g.of("Habit", role="weekly_review")), None)
        due = first_review_on(habit, ctx.today() + datetime.timedelta(days=DAYS_ON["first_weekly_review"]))
        when = f"your weekly review on {due:%A} {due.day} {due:%B}" if due else "your first weekly review"
        out.append(WAITING_WORDS.format(titles=_words_list([p["title"] for p in empty]), when=when))
    first = next((n for n in day.project(query, ctx, ctx.today())["nodes"] if n.get("suggested_next")), None)
    if first:
        out.append(f"Start here: {first['title']}, the first key under Today; press Done when it is done.")
    if any(v["type"] == "Note" and not v.get("let_go_at") for v in g.views.values()):
        out.append("Everything else you said is kept in your notes, in your words.")
    return " ".join(out)


def _closing_lines(out, settings, today, address, said, handover=""):
    """GR33: when the setup is finished, the app's address and, once, that other agents can connect. `said` collects the Settings property to record."""
    return _closing(settings, today, address, said, handover) if out["finished"] else []


def _closing(settings, today, address, said, handover=""):
    """The closing words as a list of one line: the app's address (or that it is not known) and the other-agents sentence. None once said on an earlier day."""
    given = settings.get("closing_said_on")
    if given is not None and str(given)[:10] != today:
        return []
    if given is None:
        said["closing_said_on"] = today
    local = urllib.parse.urlparse(address or "").hostname in (
        "localhost",
        "127.0.0.1",
        "::1",
    )  # a local address opens on this computer only
    spoken = f"{handover} " if handover else ""
    if address:
        line = (LOCAL_CLOSING_LINE if local else CLOSING_LINE).format(address=address, handover=spoken)
    else:
        line = NO_ADDRESS_LINE + (f' Then say, in these words: "{handover}"' if handover else "")
    return [line + AGENTS_LINE]


def closing_after_save(store, caller, *, now=None):
    """GR33: the words a save that finishes the setup hands back (the same closing words `read` carries), or None when this save did not finish it.
    Said to an AI, they are recorded as said, so a read on the same day still shows them and none on a later day does."""
    found = addresses.of(store)
    said = {}

    def work(query, ctx):
        _nodes, _links, g, out = _compute(query, ctx, None)
        if not out["finished"] or out["next"] is not None:
            return None
        return " ".join(
            _closing(ctx.settings, ctx.today().isoformat(), found.get("app"), said, _handover(query, ctx, g))
        )

    words = run.read(
        store, actor=caller["actor"], via=caller["via"], connection=caller.get("connection"), work=work, now=now
    )
    if words and said and caller["via"].startswith("ai:"):
        run.service_write(
            store,
            actor=caller["actor"],
            via=caller["via"],
            connection=caller.get("connection"),
            work=lambda tx, _ctx: tx.query(
                "MATCH (s:Settings {key: 'settings'}) SET s += $said RETURN s.key AS key", {"said": said}
            ),
            now=now,
        )
    return words or None


def read_state(query, ctx, goal=None, offered=None, address=None):
    """NEEDS inside a read job: the nodes, the links and the triggers the database records, and what the guide still asks of them.

    `offered` is a dict the read adds to with the Settings property that records the closing words it handed out, so the caller can record that they were said.
    GR34: the proposals line goes in front of `next.say`; a save that answers that question records it, a read never does."""
    nodes, links, g, out = _compute(query, ctx, goal)
    changed = _main_goal_changed(nodes, links)
    lines, _said = _heard_first(query, ctx, out, g)
    if (
        lines
    ):  # GR34: in front of the question's own words, for the page and the AI alike; nothing is recorded by a read
        out = {**out, "next": {**out["next"], "say": " ".join([*lines, out["next"]["say"]])}}
    asked = (out["next"] or {}).get("say")
    spoken = _closing_lines(
        out,
        ctx.settings,
        ctx.today().isoformat(),
        address,
        offered if offered is not None else {},
        _handover(query, ctx, g) if out["finished"] else "",
    )  # the page shows the same words
    start = " ".join(  # the one document opens with what is left and the words to say, for the page and the AI alike
        [
            *(
                [LANGUAGE_LINE] if (asked and not out["finished"]) or spoken else []
            ),  # an optional question after the finish is not the setup
            *(
                [
                    f"Not finished yet. Still to do: {', '.join(out['left'])}. Ask the next question now; do not end or pause the setup unless the person asks to stop.",
                    CLARITY_LINE,
                ]
                if out["left"]
                else []
            ),
            *([changed["say"]] if changed else []),
            *spoken,
            *(
                [f"{SAY_NEXT} {NINE_BY_NINE if g.asked == '1.1' and not g.centre else ''} {asked}".replace("  ", " ")]
                if asked
                else []
            ),
        ]
    )
    said = [  # every note the person has not let go of, in their words
        {"id": n["id"], "words": n.get("title") or n.get("text")}
        for n in nodes
        if n["type"] == "Note" and not n.get("let_go_at")
    ]
    out = {**out, "notes": said, "notes_line": NOTES_LINE, **({"main_goal_changed": changed} if changed else {})}
    return {"start": start, **out} if start else out
