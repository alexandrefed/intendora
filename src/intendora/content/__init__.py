"""The setup session script and the method guide, as shipped in the package, and the check that the script is sound.

`load_script()` is a new parsed dict on every call, so a caller may change it. `check_script(script)` returns one line per
problem, `<question id> <field>: <rule>` (a field no question stores is named `<entity> <field>: <rule>`); an empty list
means the script is good. Nothing here holds a version string or the words of a condition beyond the forms it understands.
"""

import json
import re
from importlib import resources

from intendora import model
from intendora.content import shapes

_PRIVATE_PREFIXES = ("purposes.", "look_back.", "obstacles")

# The service's own triggers: a part's `suggested_from.trigger` must be one of these (N11).
TRIGGERS = ("first_quiet_day", "next_step_not_known")
# The keys of `keep_writes_forms` that are the vocabulary's own notes, not a way to write.
_FORM_NOTES = ("test", "note")

# What a question stores that is not a plain property of a node: the structure inside a list or a record.
_STRUCTURE = (
    "schedule",
    "schedule.weekdays",
    "draft_only",
    "steps[].title",
    "steps[].pos",
    "look_back.successes[].what",
    "look_back.successes[].area",
    "look_back.setbacks.what_happened",
    "look_back.setbacks.differently",
    "look_back.habits_in_the_way[].habit",
    "look_back.habits_in_the_way[].replaced_by",
    "obstacles[].when",
    "obstacles[].i_will",
)
_NESTED_PROPERTIES = frozenset(("purposes", "look_back", "obstacles", "schedule"))


def _derived_names():
    """Every name a question may store, derived from the model's vocabularies and the Settings fields."""
    node = (set(model.COMMON_KEYS) | {k for keys in model.TYPE_KEYS.values() for k in keys}) - _NESTED_PROPERTIES
    names = set(node) | set(_STRUCTURE)
    names |= {f"settings.{k}" for k in model.SETTINGS_KEYS}
    names |= {f"purposes.{k}" for k in model.PURPOSE_KEYS}
    names |= {f"look_back.{k}" for k in model.LOOK_BACK_KEYS}
    names |= {f"links[].{k}" for k in model.LINK_KEYS["SUPPORTS"]}
    names |= set(model.EXTRA_NAMES)
    return frozenset(names)


KNOWN_NAMES = _derived_names()
# What the database needs for each kind of thing, so some question must ask for it.
REQUIRED = {
    "centre": ("title", "test_of_done"),
    "related_goal": ("title",),
    "milestone": ("title", "test_of_done"),
    "habit": ("title", "minimum"),
    "step": ("title",),
    "quest": ("title",),
}
_EXPRESSIONS = (
    re.compile(r"the centre Goal has a date and question (?P<q>\d+\.\w+) has an answer other than Not yet known"),
)
_CONDITION_FORMS = (
    {"question", "equals"},
    {"question", "answered"},
    {"question", "picked.live"},
    {"entity_count", "greater_than"},
    {"scope.ongoing"},
    {"entity"},
    {"entity", "origin_not"},
    {"first_run"},
)


def _packaged(name):
    return resources.files(__name__).joinpath(name)


def script_bytes():
    return _packaged("sessions.json").read_bytes()


def load_script():
    return json.loads(script_bytes().decode("utf-8"))


def guide_text():
    return _packaged("guide.md").read_text(encoding="utf-8")


def connector_text():
    path = _packaged("connector.md")
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _walk(script):
    """`(part id, question)` for every question: a part's own, then its branches', then the captures (part id None)."""
    for part in script["sessions"]:
        for q in part["questions"]:
            yield part["id"], q
        for branch in part.get("branches", []):
            for q in branch.get("questions", []):
                yield part["id"], q
    for q in script.get("captures", []):
        yield None, q


def questions(script, part):
    """The question objects of one part in file order, its branches' questions after them; `[]` for an id that is no part."""
    return [q for pid, q in _walk(script) if pid is not None and pid == part]


def _names(value):
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return []


def _stored(q):
    return _names(q.get("stores")) + [n for item in q.get("stores_also") or [] for n in _names(item)]


def private_questions(script):
    """The ids of the questions whose answers are kept private: their paths start with purposes., look_back. or obstacles."""
    return frozenset(q["id"] for _, q in _walk(script) if any(n.startswith(_PRIVATE_PREFIXES) for n in _stored(q)))


def _condition_problems(qid, field, cond, ids):
    if not isinstance(cond, dict):
        return [f"{qid} {field}: a_condition_is_not_understood"]
    if set(cond) == {"expression"}:
        text = cond["expression"]
        match = next((m for r in _EXPRESSIONS if isinstance(text, str) and (m := r.fullmatch(text))), None)
        if match is None:
            return [f"{qid} {field}: a_condition_is_not_understood"]
        return [] if match["q"] in ids else [f"{qid} {field}: a_question_points_at_nothing"]
    if set(cond) not in _CONDITION_FORMS:
        return [f"{qid} {field}: a_condition_is_not_understood"]
    ref = cond.get("question")
    if ref is not None and ref not in ids:
        return [f"{qid} {field}: a_question_points_at_nothing"]
    return []


def _part_problems(script, ids):
    problems = []
    part_ids = {p["id"] for p in script["sessions"]}
    for part in script["sessions"]:
        pid = part["id"]
        needs = part.get("needs") or {}
        for field in ("kept", "kept_same_scope"):
            named = needs.get(field) or []
            for name in [named] if isinstance(named, str) else named:
                if name not in part_ids:
                    problems.append(f"{pid} needs: a_part_needs_a_part_that_does_not_exist {name}")
        trigger = (part.get("suggested_from") or {}).get("trigger")
        if trigger is not None and trigger not in TRIGGERS:
            problems.append(f"{pid} suggested_from: a_trigger_is_not_understood {trigger}")
        for branch in part.get("branches", []):
            bid = branch.get("id", pid)
            if branch.get("when"):
                problems += _condition_problems(bid, "when", branch["when"], ids)
            for ref in branch.get("replaces_questions") or []:
                if ref not in ids:
                    problems.append(f"{bid} replaces_questions: a_question_points_at_nothing {ref}")
    return problems


def check_script(script):
    """One line per problem in the script; `[]` when it is good. The script is not changed."""
    problems = _part_problems(script, {q["id"] for _, q in _walk(script)})
    found = list(_walk(script))
    ids = {q["id"] for _, q in found}
    forms = {k for k in script.get("keep_writes_forms") or {} if k not in _FORM_NOTES}
    covered = {}
    for _, q in found:
        qid = q["id"]
        if not q.get("entity"):
            problems.append(f"{qid} entity: a_question_needs_an_entity")
        for field in ("stores", "stores_also"):
            raw = q.get(field)
            for name in _names(raw) if field == "stores" else [n for item in raw or [] for n in _names(item)]:
                if name not in KNOWN_NAMES:
                    problems.append(f"{qid} {field}: a_question_stores_an_unknown_name {name}")
        covered.setdefault(q.get("entity"), set()).update(_stored(q))
        target = q.get("check_of")
        if target is not None and target not in ids:
            problems.append(f"{qid} check_of: a_question_points_at_nothing")
        if q.get("when"):
            problems += _condition_problems(qid, "when", q["when"], ids)
        for variant in q.get("text_variants") or []:
            if variant.get("when"):
                problems += _condition_problems(qid, "text_variants", variant["when"], ids)
        for write in q.get("keep_writes") or []:
            if forms and write.get("writes") not in forms:
                problems.append(f"{qid} keep_writes: a_keep_write_is_not_understood {write.get('writes')}")
        if q.get("answer_shape") and shapes.entry(q) is None:
            problems.append(f"{qid} answer_shape: a_draft_value_has_the_wrong_shape")
        elif shapes.entry(q) is None:
            problems.append(f"{qid} kind: a_draft_value_has_the_wrong_shape")
    for entity, fields in REQUIRED.items():
        for field in fields:
            if field not in covered.get(entity, ()):
                problems.append(f"{entity} {field}: a_required_field_has_no_question")
    return problems
