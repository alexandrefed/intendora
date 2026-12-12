"""The grid file `intendora-grid/1`: checked as a whole, before anything is written.

validate(data) returns a list of problems, each {"path", "rule", "message"}; an empty list means the file is valid.
Rule ids are plain-English sentences, the same style the database uses for its constraint names.
"""

import json
import re
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from intendora import model as m


class GridFileInvalid(Exception):
    """The file broke one or more rules; `.problems` lists them all and nothing was written."""

    def __init__(self, problems):
        self.problems = problems
        super().__init__(format_problems(problems))


_PHOTO_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}-[0-9a-f]{12}\.(jpg|png)$")  # ops/photo.py names a kept photo so


def format_problems(problems):
    return "\n".join(f"{p['path'] or '(file)'}: {p['rule']}: {p['message']}" for p in problems)


class _Check:
    def __init__(self):
        self.problems = []

    def add(self, path, rule, message):
        self.problems.append({"path": path, "rule": rule, "message": message})

    # ---- value kinds. Each returns True when the value is usable.
    def text(self, value, path, _required=False, _rule=None):
        if value is None:
            return False
        if not isinstance(value, str):
            self.add(path, "a_value_has_the_wrong_type", "This must be text.")
            return False
        return True

    def boolean(self, value, path):
        if value is None:
            return False
        if not isinstance(value, bool):
            self.add(path, "a_value_has_the_wrong_type", "This must be true or false.")
            return False
        return True

    def integer(self, value, path, low=None):
        if value is None:
            return False
        if isinstance(value, bool) or not isinstance(value, int):
            self.add(path, "a_value_has_the_wrong_type", "This must be a whole number.")
            return False
        if low is not None and value < low:
            self.add(path, "a_number_is_out_of_range", f"This must be {low} or more.")
            return False
        return True

    def day(self, value, path):
        if value is None:
            return
        ok = isinstance(value, str) and len(value) == 10
        if ok:
            try:
                date.fromisoformat(value)
            except ValueError:
                ok = False
        if not ok:
            self.add(path, "a_date_is_year_month_day", "A date is written YYYY-MM-DD.")

    def keys(self, obj, allowed, path):
        for k in obj:
            if k not in allowed:
                self.add(
                    f"{path}.{k}" if path else k, "an_unknown_key_is_refused", f"'{k}' is not part of this file format."
                )

    def weekday(self, value, path):
        if not (isinstance(value, str) and value in m.WEEKDAYS):
            self.add(
                path, "a_weekday_is_a_lowercase_english_name", "Use a lowercase English day name such as 'monday'."
            )
            return False
        return True


def validate(data):
    c = _Check()
    if not isinstance(data, dict):
        c.add("", "the_file_is_one_object", "The file must hold one JSON object.")
        return c.problems
    _top(c, data)
    nodes = data.get("nodes") if isinstance(data.get("nodes"), list) else []
    links = data.get("links") if isinstance(data.get("links"), list) else []
    index = _nodes(c, nodes)
    _centre(c, nodes)
    _links(c, links, index)
    _reachability(c, nodes, links, index)
    _successors(c, nodes, index)
    _settings(c, data.get("settings"), index, nodes)
    return c.problems


# ---------------------------------------------------------------- top level
def _top(c, data):
    if data.get("format") != m.FORMAT:
        c.add("format", "the_file_names_its_format", f'The file must say "format": "{m.FORMAT}".')
    c.keys(data, ("format", "note", "settings", "nodes", "links"), "")
    if "note" in data:
        c.text(data["note"], "note")
    for key, kind in (("settings", dict), ("nodes", list), ("links", list)):
        if key not in data:
            c.add(key, "a_required_field_is_missing", f"The file needs '{key}'.")
        elif not isinstance(data[key], kind):
            c.add(key, "a_value_has_the_wrong_type", f"'{key}' must be {'an object' if kind is dict else 'a list'}.")


# ---------------------------------------------------------------- nodes
def _nodes(c, nodes):
    """Check each node on its own. Returns {id: (index, node)} for the nodes with a usable id (the first wins)."""
    index = {}
    for i, n in enumerate(nodes):
        path = f"nodes[{i}]"
        if not isinstance(n, dict):
            c.add(path, "a_node_is_an_object", "Each node must be an object.")
            continue
        nid = n.get("id")
        if nid is None:
            c.add(f"{path}.id", "a_required_field_cannot_be_null", "A node needs an id.")
        elif not isinstance(nid, str) or not m.ID_FORM.match(nid):
            c.add(
                f"{path}.id",
                "an_id_has_the_allowed_form",
                "An id is 2 to 64 characters: a lowercase letter, then lowercase letters, digits or '-'.",
            )
        elif nid in index:
            c.add(
                f"{path}.id", "a_node_needs_a_unique_id", f"The id '{nid}' is already used by nodes[{index[nid][0]}]."
            )
        else:
            index[nid] = (i, n)
        typ = n.get("type")
        if typ not in m.NODE_TYPES:
            c.add(f"{path}.type", "a_node_type_is_known", "A node is a Goal, Milestone, Quest, Step or Habit.")
            c.keys(n, m.COMMON_KEYS, path)
            continue
        c.keys(n, m.COMMON_KEYS + m.TYPE_KEYS[typ], path)
        _common(c, n, path)
        if n.get("image") is not None and not (isinstance(n["image"], str) and _PHOTO_NAME.fullmatch(n["image"])):
            c.add(
                f"{path}.image",
                "a_photo_name_is_refused",
                "A photo is named by its square and its content, as Intendora names it.",
            )
        {"Goal": _goal, "Milestone": _milestone, "Quest": _quest, "Step": _step, "Habit": _habit}[typ](c, n, path)
        if "predecessor_id" in n:
            c.text(n["predecessor_id"], f"{path}.predecessor_id")
        pr = n.get("placement_reason")
        if pr is not None and c.text(pr, f"{path}.placement_reason") and not pr.strip():
            c.add(f"{path}.placement_reason", "a_reason_cannot_be_empty", "A placement reason cannot be empty.")
        _placement_source(c, n, path)
    return index


def _common(c, n, path):
    if "title" not in n:
        c.add(f"{path}.title", "a_required_field_is_missing", "A node needs a title.")
    elif n["title"] is None:
        c.add(f"{path}.title", "a_required_field_cannot_be_null", "A title cannot be null.")
    elif c.text(n["title"], f"{path}.title") and not n["title"].strip():
        c.add(f"{path}.title", "a_title_is_not_empty", "A title cannot be empty.")
    for key in ("important", "urgent"):
        if key in n and n[key] is None:
            c.add(
                f"{path}.{key}", "a_required_field_cannot_be_null", f"'{key}' is true or false; leave it out for false."
            )
        else:
            c.boolean(n.get(key), f"{path}.{key}")
    if "owner" in n and n["owner"] is None:
        c.add(f"{path}.owner", "a_required_field_cannot_be_null", "An owner is 'person' or 'agent:<name>'.")
    elif "owner" in n and (not isinstance(n["owner"], str) or not m.OWNER_FORM.match(n["owner"])):
        c.add(f"{path}.owner", "an_owner_is_person_or_an_agent", "An owner is 'person' or 'agent:<name>'.")
    c.text(n.get("description"), f"{path}.description")
    c.text(n.get("title_original"), f"{path}.title_original")


def _need_text(c, n, path, key, rule, message):
    """A required text field: missing, null or blank all break the named rule."""
    v = n.get(key)
    if v is None or (isinstance(v, str) and not v.strip()):
        c.add(f"{path}.{key}", rule, message)
    else:
        c.text(v, f"{path}.{key}")


def _goal(c, n, path):
    centre = n.get("centre") is True
    c.boolean(n.get("centre"), f"{path}.centre")
    c.boolean(n.get("live"), f"{path}.live")
    c.boolean(n.get("lasting"), f"{path}.lasting")
    if centre:
        _need_text(
            c, n, path, "test_of_done", "the_centre_needs_a_test_of_done", "The centre goal needs a test of done."
        )
    elif n.get("lasting") is False and n.get("role") != "later":  # GR37: a finishing pillar has its finish line
        _need_text(
            c,
            n,
            path,
            "test_of_done",
            "a_finishing_pillar_needs_a_test_of_done",
            "A finishing pillar needs a test of done.",
        )
    elif n.get("role") != "later" and not n.get(
        "predecessor_id"
    ):  # a lasting pillar: the Milestones under it carry the finish lines; a goal that follows another is not one
        for key in ("test_of_done", "target_date"):
            if n.get(key) is not None:
                c.add(
                    f"{path}.{key}",
                    "a_pillar_has_no_test_of_done",
                    "A lasting pillar has no test of done or date: the Milestones under it carry the finish lines.",
                )
    else:
        c.text(n.get("test_of_done"), f"{path}.test_of_done")
    for key in ("floor", "stretch", "colour", "icon"):
        c.text(n.get(key), f"{path}.{key}")
    if n.get("colour") is not None and isinstance(n["colour"], str) and not m.COLOUR_FORM.match(n["colour"]):
        c.add(f"{path}.colour", "a_colour_is_a_hex_value", "A colour is written #RRGGBB.")
    for key in ("target_date", "floor_date"):
        c.day(n.get(key), f"{path}.{key}")
    for key in ("purposes", "look_back", "obstacles"):
        if n.get(key) is not None and not centre:
            c.add(f"{path}.{key}", "that_field_belongs_to_the_centre", f"'{key}' is written on the centre goal only.")
    if centre:
        _purposes(c, n.get("purposes"), f"{path}.purposes")
        _look_back(c, n.get("look_back"), f"{path}.look_back")
        _obstacles(c, n.get("obstacles"), f"{path}.obstacles")


def _purposes(c, p, path):
    if p is None:
        return
    if not isinstance(p, dict):
        c.add(path, "a_value_has_the_wrong_type", "'purposes' must be an object.")
        return
    c.keys(p, m.PURPOSE_KEYS, path)
    for k, v in p.items():
        if k in m.PURPOSE_KEYS:
            c.text(v, f"{path}.{k}")
    if p.get("whose_goal") is not None and p["whose_goal"] not in m.WHOSE_GOAL:
        c.add(f"{path}.whose_goal", "whose_goal_is_mine_or_expected", "Use 'mine' or 'expected'.")
    if isinstance(p.get("price_worth_it"), str) and p["price_worth_it"] not in m.PRICE_WORTH_IT:
        c.add(f"{path}.price_worth_it", "a_price_is_worth_it_yes_no_or_not_sure", "Use 'yes', 'no' or 'not_sure'.")


def _look_back(c, lb, path):
    if lb is None:
        return
    if not isinstance(lb, dict):
        c.add(path, "a_value_has_the_wrong_type", "'look_back' must be an object.")
        return
    c.keys(lb, m.LOOK_BACK_KEYS, path)
    for k in ("closest_done", "likely_story", "reference_case", "help_needed"):
        c.text(lb.get(k), f"{path}.{k}")
    _successes(c, lb.get("successes"), f"{path}.successes")
    _setbacks(c, lb.get("setbacks"), f"{path}.setbacks")
    hits = lb.get("habits_in_the_way")
    if hits is None:
        return
    if not isinstance(hits, list):
        c.add(f"{path}.habits_in_the_way", "a_value_has_the_wrong_type", "This must be a list.")
        return
    for j, h in enumerate(hits):
        hp = f"{path}.habits_in_the_way[{j}]"
        if not isinstance(h, dict):
            c.add(hp, "a_value_has_the_wrong_type", "Each entry is an object with 'habit' and 'replaced_by'.")
            continue
        c.keys(h, ("habit", "replaced_by"), hp)
        c.text(h.get("habit"), f"{hp}.habit")
        c.text(h.get("replaced_by"), f"{hp}.replaced_by")


def _successes(c, items, path):
    if items is None:
        return
    if not isinstance(items, list):
        c.add(path, "a_value_has_the_wrong_type", "'successes' is a list of {what, area}.")
        return
    for j, e in enumerate(items):
        ep = f"{path}[{j}]"
        if not isinstance(e, dict):
            c.add(ep, "a_value_has_the_wrong_type", "Each success is an object with 'what' and 'area'.")
            continue
        c.keys(e, ("what", "area"), ep)
        c.text(e.get("what"), f"{ep}.what")
        if e.get("area") is not None and e["area"] not in m.SUCCESS_AREAS:
            c.add(f"{ep}.area", "a_success_area_is_mind_skills_health_or_daily_life",
                  "An area is 'mind', 'skills', 'health' or 'daily_life'.")  # fmt: skip


def _setbacks(c, sb, path):
    if sb is None:
        return
    if not isinstance(sb, dict):
        c.add(path, "a_value_has_the_wrong_type", "'setbacks' is an object with 'what_happened' and 'differently'.")
        return
    c.keys(sb, ("what_happened", "differently"), path)
    for k in ("what_happened", "differently"):
        c.text(sb.get(k), f"{path}.{k}")


def _obstacles(c, ob, path):
    if ob is None:
        return
    if not isinstance(ob, list):
        c.add(path, "a_value_has_the_wrong_type", "'obstacles' must be a list.")
        return
    for j, o in enumerate(ob):
        op = f"{path}[{j}]"
        if not isinstance(o, dict):
            c.add(op, "a_value_has_the_wrong_type", "Each obstacle is an object with 'when' and 'i_will'.")
            continue
        c.keys(o, ("when", "i_will"), op)
        c.text(o.get("when"), f"{op}.when")
        c.text(o.get("i_will"), f"{op}.i_will")


def _milestone(c, n, path):
    _need_text(c, n, path, "test_of_done", "a_milestone_needs_a_test_of_done", "A milestone needs a test of done.")
    if n.get("target_date") is None:
        c.add(f"{path}.target_date", "a_milestone_needs_a_date", "A milestone needs a target date.")
    c.day(n.get("target_date"), f"{path}.target_date")
    c.day(n.get("floor_date"), f"{path}.floor_date")
    c.integer(n.get("daily_target"), f"{path}.daily_target", low=0)  # GR37: how many steps of it a day, 1 when absent
    for key in ("floor", "stretch"):
        c.text(n.get(key), f"{path}.{key}")


def _quest(c, n, path):
    _need_text(c, n, path, "result", "a_quest_needs_a_result", "A quest needs a result.")
    c.integer(n.get("daily_target"), f"{path}.daily_target", low=0)
    c.day(n.get("due_date"), f"{path}.due_date")


def _step(c, n, path):
    c.day(n.get("due_date"), f"{path}.due_date")
    c.text(n.get("decision"), f"{path}.decision")
    if n.get("minutes") is not None and n["minutes"] not in m.STEP_MINUTES:
        c.add(f"{path}.minutes", "a_step_size_is_5_15_30_or_60", "A step takes 5, 15, 30 or 60 minutes.")
    c.integer(n.get("picked"), f"{path}.picked", low=1)


def _habit(c, n, path):
    _need_text(c, n, path, "minimum", "a_habit_needs_a_minimum", "A habit needs a minimum.")
    if n.get("daily_target") is None:
        c.add(f"{path}.daily_target", "a_habit_needs_a_daily_target", "A habit needs a daily target.")
    c.integer(n.get("daily_target"), f"{path}.daily_target", low=0)
    mode = n.get("mode")
    if mode is not None and mode not in ("count", "time_slots", "slot"):
        c.add(f"{path}.mode", "a_mode_is_count_or_time_slots", "A mode is 'count' or 'time_slots'.")
    slots = n.get("time_slots")
    if slots is not None and (not isinstance(slots, list) or not all(isinstance(s, str) and s.strip() for s in slots)):
        c.add(f"{path}.time_slots", "time_slots_are_a_list_of_names", "Time slots are a list of names.")
    if mode in ("time_slots", "slot") and not (isinstance(slots, list) and slots):
        c.add(f"{path}.time_slots", "time_slots_mode_needs_time_slots", "A time-slots Habit names at least one slot.")
    c.text(n.get("when_where"), f"{path}.when_where")
    c.text(n.get("month_result"), f"{path}.month_result")
    c.boolean(n.get("evening"), f"{path}.evening")
    role = n.get("role")
    if role is not None and role not in m.ROLES:
        c.add(
            f"{path}.role",
            "a_role_is_weekly_review_or_monthly_revision",
            "A role is 'weekly_review' or 'monthly_revision'.",
        )
    _schedule(c, n.get("schedule"), f"{path}.schedule")


def _weekly(c, s, path):
    """A habit done a number of times a week on any day: `per_week` 1 to 7, and no days."""
    for key in ("weekdays", "nth", "weekday"):
        if s.get(key) is not None:
            c.add(f"{path}.{key}", "a_weekly_schedule_takes_no_days", "A weekly schedule names no days.")
    if c.integer(s.get("per_week"), f"{path}.per_week", low=1) and s["per_week"] > 7:
        c.add(f"{path}.per_week", "a_number_is_out_of_range", "A week has 7 days: use 1 to 7.")


def _schedule(c, s, path):
    if s is None:
        return
    if not isinstance(s, dict):
        c.add(path, "a_value_has_the_wrong_type", "'schedule' must be an object.")
        return
    c.keys(s, ("kind", "weekdays", "nth", "weekday", "per_week"), path)
    kind = s.get("kind")
    if kind not in m.SCHEDULE_KINDS:
        c.add(
            f"{path}.kind",
            "a_schedule_is_daily_weekdays_or_monthly",
            "A schedule is 'daily', 'weekdays', 'weekly' or 'monthly'.",
        )
        return
    if kind == "daily":
        for key in ("weekdays", "nth", "weekday"):
            if s.get(key) is not None:
                c.add(f"{path}.{key}", "a_daily_schedule_takes_no_days", "A daily schedule names no days.")
    if kind == "weekly":
        _weekly(c, s, path)
    if kind == "weekdays":
        days = s.get("weekdays")
        if not isinstance(days, list) or not days:
            c.add(f"{path}.weekdays", "a_weekdays_schedule_names_its_days", "Name at least one weekday.")
        else:
            for j, d in enumerate(days):
                c.weekday(d, f"{path}.weekdays[{j}]")
    if kind == "monthly":
        nth = s.get("nth")
        if nth is not None and (isinstance(nth, bool) or nth not in (1, 2, 3, 4, -1)):
            c.add(f"{path}.nth", "the_nth_weekday_is_1_to_4_or_last", "Use 1 to 4, or -1 for the last.")
        if s.get("weekday") is not None:
            c.weekday(s["weekday"], f"{path}.weekday")


# ---------------------------------------------------------------- the centre
def _centre(c, nodes):
    centres = [
        i for i, n in enumerate(nodes) if isinstance(n, dict) and n.get("type") == "Goal" and n.get("centre") is True
    ]
    if not centres:
        c.add("nodes", "there_is_exactly_one_centre", 'One goal must be marked "centre": true.')
    for i in centres[1:]:
        c.add(f"nodes[{i}].centre", "there_is_exactly_one_centre", f"The centre is already nodes[{centres[0]}].")


# ---------------------------------------------------------------- links
def position_problem(position, path):
    """`(path, rule, message)` when a link's position is not a whole number from 1 to 8, else None (the file's rule, shared with a proposed link)."""
    if isinstance(position, bool) or not isinstance(position, int):
        return (path, "a_value_has_the_wrong_type", "A position is a whole number, or null.")
    if not 1 <= position <= 8:
        return (path, "a_position_is_1_to_8", "A position is 1 to 8.")
    return None


def _links(c, links, index):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    seen = set()
    positions = {}
    places = {}
    quest_of = {}
    for i, link in enumerate(links):
        path = f"links[{i}]"
        if not isinstance(link, dict):
            c.add(path, "a_link_is_an_object", "Each link must be an object.")
            continue
        typ = link.get("type")
        if typ not in m.LINK_KEYS:
            c.add(f"{path}.type", "a_link_type_is_known", "A link is SUPPORTS, REQUIRES, BLOCKS or STEP_OF.")
            continue
        c.keys(link, m.LINK_KEYS[typ], path)
        if typ == "STEP_OF":
            _step_of(c, link, path, index, places, quest_of)
            continue
        ends = {}
        for end in ("from", "to"):
            v = link.get(end)
            if v is None or not isinstance(v, str) or v not in index:
                c.add(
                    f"{path}.{end}", "a_link_must_name_a_known_node", f"'{end}' must be the id of a node in this file."
                )
            else:
                ends[end] = index[v][1]
        reason = link.get("reason")
        if reason is None:
            c.add(f"{path}.reason", "a_link_needs_a_reason", "Every link has a reason.")
        elif not isinstance(reason, str):
            c.add(f"{path}.reason", "a_value_has_the_wrong_type", "A reason is text.")
        elif not reason.strip():
            c.add(f"{path}.reason", "a_reason_cannot_be_empty", "A reason cannot be empty.")
        _reason_source(c, link, path, reason)
        if len(ends) == 2:
            blocker = {"REQUIRES": "to", "BLOCKS": "from"}.get(typ)
            if blocker and ends[blocker].get("type") == "Habit":
                c.add(path, "a_habit_cannot_be_a_blocker", "A Habit is never done, so it cannot block or be required.")
            key = (typ, link["from"], link["to"])
            if key in seen:
                c.add(path, "a_link_is_listed_once", "This link is already listed.")
            seen.add(key)
            if link["from"] == link["to"]:
                c.add(path, "a_link_cannot_join_a_node_to_itself", "A link needs two different nodes.")
            elif typ == "SUPPORTS" and ends["to"].get("type") not in m.SUPPORTS_PAIRS.get(ends["from"].get("type"), ()):
                c.add(path, "that_link_is_not_allowed_between_these_types",
                      f"A {ends['from'].get('type')} cannot support a {ends['to'].get('type')}.")  # fmt: skip
        if typ == "SUPPORTS":
            c.integer(link.get("rank"), f"{path}.rank")
            pos = link.get("position")
            if pos is not None:
                problem = position_problem(pos, f"{path}.position")
                if problem:
                    c.add(*problem)
                elif isinstance(link.get("to"), str):
                    first = positions.setdefault((link["to"], pos), i)
                    if first != i:
                        c.add(f"{path}.position", "one_node_per_position_under_a_parent",
                              f"Position {pos} is already used under this parent by links[{first}].")  # fmt: skip


def _placement_source(c, n, path):
    """`placement_reason_source`: whose words a waiting successor's reason is. Same vocabulary as a link's source."""
    if n.get("placement_reason_source") is None or "placement_reason_source" not in m.TYPE_KEYS.get(n.get("type"), ()):
        return  # not set; or on a type that cannot carry it, where the unknown-key rule already speaks
    key = f"{path}.placement_reason_source"
    v, reason = n["placement_reason_source"], n.get("placement_reason")
    if reason is None:
        c.add(key, "an_unknown_key_is_refused", "A source goes beside a placement reason; there is none.")
    elif not isinstance(v, str) or not m.REASON_SOURCE_FORM.match(v):
        c.add(key, "a_reason_source_is_person_suggested_or_not_yet_known",
              "Use 'person', 'not_yet_known', 'suggested:system' or 'suggested:agent:<name>'.")  # fmt: skip
    elif v == "not_yet_known" and reason != m.NOT_YET_KNOWN:
        c.add(
            key,
            "a_not_yet_known_reason_says_not_yet_known",
            f"'not_yet_known' goes only with the text '{m.NOT_YET_KNOWN}'.",
        )


def _reason_source(c, link, path, reason):
    if "reason_source" not in link:
        return
    v = link["reason_source"]
    rule, say = (
        "a_reason_source_is_person_suggested_or_not_yet_known",
        "Use 'person', 'not_yet_known', 'suggested:system' or 'suggested:agent:<name>'.",
    )
    if not isinstance(v, str) or not m.REASON_SOURCE_FORM.match(v):
        c.add(f"{path}.reason_source", rule, say)
    elif v == "not_yet_known" and reason != m.NOT_YET_KNOWN:
        c.add(f"{path}.reason_source", rule, f"'not_yet_known' goes only with the reason text '{m.NOT_YET_KNOWN}'.")


def _step_of(c, link, path, index, places, quest_of):
    ok = True
    for end, typ in (("step", "Step"), ("quest", "Quest")):
        v = link.get(end)
        if not isinstance(v, str) or v not in index:
            c.add(f"{path}.{end}", "a_link_must_name_a_known_node", f"'{end}' must be the id of a node in this file.")
            ok = False
        elif index[v][1].get("type") != typ:
            c.add(path, "a_step_of_link_joins_a_step_to_a_quest", "STEP_OF joins a Step to a Quest.")
            ok = False
    pos = link.get("pos")
    if isinstance(pos, bool) or not isinstance(pos, int) or pos < 1:
        c.add(
            f"{path}.pos",
            "a_place_in_a_quest_is_a_whole_number_from_1",
            "'pos' is the Step's place in the Quest, from 1.",
        )
        return
    if not ok:
        return
    first = places.setdefault((link["quest"], pos), path)
    if first != path:
        c.add(f"{path}.pos", "one_step_per_place_in_a_quest", f"Place {pos} in this Quest is already taken by {first}.")
    if quest_of.setdefault(link["step"], link["quest"]) != link["quest"]:
        c.add(f"{path}.quest", "a_step_belongs_to_one_quest", "A Step belongs to one Quest.")


# ---------------------------------------------------------------- reachability
def _reachability(c, nodes, links, _index):
    centre_ids = {
        n.get("id") for n in nodes if isinstance(n, dict) and n.get("type") == "Goal" and n.get("centre") is True
    }
    related = {
        x["from"]
        for x in links
        if isinstance(x, dict)
        and x.get("type") == "SUPPORTS"
        and x.get("to") in centre_ids
        and isinstance(x.get("from"), str)
    }
    for i, n in enumerate(nodes):
        if (
            isinstance(n, dict)
            and n.get("type") == "Goal"
            and n.get("live") is not None
            and n.get("centre") is not True
            and n.get("id") not in related
        ):
            c.add(f"nodes[{i}].live", "live_is_only_for_a_related_goal",
                  "'live' belongs to a goal that supports the centre directly.")  # fmt: skip
    linked = set()
    supports_from = {
        x["from"]
        for x in links
        if isinstance(x, dict) and x.get("type") == "SUPPORTS" and isinstance(x.get("from"), str)
    }
    for i, n in enumerate(nodes):
        reason = n.get("placement_reason") if isinstance(n, dict) else None
        if isinstance(reason, str) and (not n.get("predecessor_id") or n.get("id") in supports_from):
            c.add(f"nodes[{i}].placement_reason", "a_placement_reason_is_only_for_a_waiting_successor",
                  "A placement reason belongs to a node that waits behind its predecessor and supports nothing yet.")  # fmt: skip
    for link in links:
        if not isinstance(link, dict):
            continue
        if link.get("type") == "SUPPORTS" and isinstance(link.get("from"), str):
            linked.add(link["from"])
        elif link.get("type") == "STEP_OF" and isinstance(link.get("step"), str):
            linked.add(link["step"])
    for i, n in enumerate(nodes):
        if not isinstance(n, dict) or n.get("type") not in m.NODE_TYPES or not isinstance(n.get("id"), str):
            continue
        if n.get("centre") is True or n["id"] in linked or n.get("predecessor_id"):
            continue
        c.add(f"nodes[{i}]", "a_node_must_be_linked_to_something",
              "A node must support something, belong to a Quest, or wait as the successor of another node.")  # fmt: skip


# ---------------------------------------------------------------- successors
def _successors(c, nodes, index):
    first_for = {}
    for i, n in enumerate(nodes):
        if not isinstance(n, dict) or not isinstance(n.get("predecessor_id"), str):
            continue
        pid, path = n["predecessor_id"], f"nodes[{i}].predecessor_id"
        if pid not in index:
            c.add(path, "a_predecessor_must_be_a_known_node", "A predecessor must be the id of a node in this file.")
            continue
        if pid in first_for:
            c.add(path, "one_successor_per_node", f"'{pid}' already has a successor (nodes[{first_for[pid]}]).")
        else:
            first_for[pid] = i
    pred = {
        n["id"]: n["predecessor_id"]
        for n in nodes
        if isinstance(n, dict) and isinstance(n.get("id"), str) and isinstance(n.get("predecessor_id"), str)
    }
    for i, n in enumerate(nodes):
        if not isinstance(n, dict) or n.get("id") not in pred:
            continue
        cur, steps = n["id"], 0
        while cur in pred and steps <= len(pred):
            cur, steps = pred[cur], steps + 1
            if cur == n["id"]:
                c.add(
                    f"nodes[{i}].predecessor_id",
                    "a_successor_chain_cannot_loop",
                    "This node is its own ancestor in the chain.",
                )
                break


# ---------------------------------------------------------------- settings
def _days_a_week(c, value):
    if value is not None and (isinstance(value, bool) or value not in range(1, 8)):
        c.add("settings.days_a_week", "days_a_week_is_1_to_7", "Use a whole number from 1 to 7.")


def _settings(c, s, index, nodes):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    if not isinstance(s, dict):
        return
    c.keys(s, m.SETTINGS_KEYS, "settings")
    tz = s.get("time_zone")
    if tz is None:
        c.add("settings.time_zone", "a_required_field_cannot_be_null", "Settings need a time zone.")
    else:
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError, TypeError, OSError):
            c.add("settings.time_zone", "a_time_zone_is_a_known_name", "Use an IANA name such as 'Europe/Paris'.")
    for key in ("day_start", "daily_time"):
        v = s.get(key)
        if v is not None and not (isinstance(v, str) and m.CLOCK_FORM.match(v)):
            c.add(f"settings.{key}", "a_clock_time_is_hh_mm", "Write the time as HH:MM.")
    _days_a_week(c, s.get("days_a_week"))
    if s.get("sharpest_hours") is not None and s["sharpest_hours"] not in m.SHARPEST_HOURS:
        c.add(
            "settings.sharpest_hours",
            "sharpest_hours_are_one_of_the_choices",
            "Choose morning, midday, afternoon, evening or it varies.",
        )
    if "day_start" in s and s["day_start"] is None:
        pass  # null means not set: the default 04:00 applies
    for key in ("grid_time_and_place", "morning_sentence", "worst_day_note"):
        c.text(s.get(key), f"settings.{key}")
    if s.get("agent_company") is not None and s["agent_company"] not in m.AGENT_COMPANY:
        c.add("settings.agent_company", "an_agent_company_is_one_of_the_allowed_values",
              "Use 'daily_question', 'weekly_review' or 'nothing'.")  # fmt: skip
    wd = s.get("worst_day")
    if wd is not None:
        if not isinstance(wd, list):
            c.add("settings.worst_day", "a_value_has_the_wrong_type", "'worst_day' is a list of Habit ids.")
        else:
            for j, hid in enumerate(wd):
                if not isinstance(hid, str) or hid not in index or index[hid][1].get("type") != "Habit":
                    c.add(
                        f"settings.worst_day[{j}]",
                        "the_worst_day_names_habits_in_this_file",
                        "Each entry is the id of a Habit in this file.",
                    )
    rw = s.get("review_weekday")
    if rw is not None and c.weekday(rw, "settings.review_weekday"):
        for n in nodes:
            if isinstance(n, dict) and n.get("role") == "weekly_review" and n.get("type") == "Habit":
                sch = n.get("schedule") if isinstance(n.get("schedule"), dict) else {}
                if sch.get("kind") != "weekdays" or sch.get("weekdays") != [rw]:
                    c.add("settings.review_weekday", "the_review_weekday_must_agree_with_the_weekly_review_habit",
                          f"The weekly review Habit '{n.get('id')}' is scheduled differently.")  # fmt: skip


def load_json(path):
    """Read a grid file from disk. Raises GridFileInvalid when it is not JSON."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        raise GridFileInvalid([{"path": "", "rule": "the_file_is_json", "message": f"Not valid JSON: {e}"}]) from e
    except UnicodeDecodeError as e:
        raise GridFileInvalid(
            [{"path": "", "rule": "the_file_is_json", "message": f"Not readable as UTF-8 text: {e}"}]
        ) from e
