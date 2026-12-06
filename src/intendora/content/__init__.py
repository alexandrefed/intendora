"""The setup session script and the method guide, as shipped in the package, and the check that the script is sound.

`load_script()` is a new parsed dict on every call, so a caller may change it. `check_script(script)` returns one line per
problem, `<question id> <field>: <rule>` (a field no question stores is named `<entity> <field>: <rule>`); an empty list
means the script is good. Nothing here holds a version string or the words of a condition beyond the forms it understands.
"""

import json
import re
from importlib import resources

from intendora import model

_PRIVATE_PREFIXES = ("purposes.", "look_back.", "obstacles")

# The service's own triggers: a part's `suggested_from.trigger` must be one of these (N11).
TRIGGERS = ("first_quiet_day", "next_step_not_known")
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
# The six flags a path may record beside itself (decision 18) and the longest a method's text may be (decision 34, point 12).
# The names are plain words: an AI's safety check read `ctrl` as an attempt to steer a classifier (walk F5). The old short names are still understood on the way in.
FLAG_NAMES = {
    "own": "someone_elses_goal",
    "ctrl": "not_in_their_hands",
    "cap": "little_time",
    "weary": "tired_of_trying",
    "date": "no_date_yet",
    "test": "no_test_yet",
}
FLAGS = tuple(FLAG_NAMES.values())


def flag_name(flag):
    """The plain name of a flag given by its old short name or its plain one; anything else comes back as it was."""
    return FLAG_NAMES.get(flag, flag)


METHOD_WORDS = 80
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


_BOUND = {"text": None, "alive": None}


def packaged_script():
    """The script as shipped in the package: the seed a new store starts from. A new parsed dict on every call."""
    return json.loads(script_bytes().decode("utf-8"))


def bind_guide(text, alive=None):
    """Make `load_script()` return this guide (the store's, as JSON text); `None` goes back to the packaged seed.

    `alive()` says whether the store the guide came from is still open; once it is not, the packaged seed is served again.
    """
    _BOUND.update(text=text, alive=alive)


def load_script():
    """The guide the app runs on: the bound store's, else the packaged seed. A new parsed dict on every call, so a caller may change it."""
    if _BOUND["alive"] is not None and not _BOUND["alive"]():
        bind_guide(None)
    text = _BOUND["text"]
    return json.loads(text) if text is not None else packaged_script()


def guide_text():
    return _packaged("guide.md").read_text(encoding="utf-8")


def guide_body():
    """The guide after its frontmatter's closing `---` line."""
    lines = guide_text().split("\n")
    if lines and lines[0] == "---" and "---" in lines[1:]:
        lines = lines[lines.index("---", 1) + 1 :]
    return "\n".join(lines).lstrip("\n")


def heading_slug(heading):
    """A guide heading's name for a part to cite: its text without the number, cut at the first `:` or `,`, lower-cased, hyphenated."""
    short = re.split(r"[:,]", re.sub(r"^\d+\.\s*", "", heading), maxsplit=1)[0]
    return re.sub(r"[^a-z0-9]+", "-", short.lower()).strip("-")


def guide_sections():
    """`{slug: the section's own text}` in the guide's order: each from its `## ` heading line to the next one, trimmed."""
    lines = guide_body().split("\n")
    starts = [i for i, line in enumerate(lines) if line.startswith("## ")]
    return {
        heading_slug(lines[a][3:]): "\n".join(lines[a:b]).strip()
        for a, b in zip(starts, [*starts[1:], len(lines)], strict=True)
    }


def method_for(part):
    """`[{"section": slug, "text": the guide's words}]` for the sections a part names, in its order; a slug the guide lacks is an error."""
    sections = guide_sections()
    missing = [slug for slug in part.get("method") or [] if slug not in sections]
    if missing:
        raise ValueError(f"part {part.get('id')} names no guide heading: {missing}")
    return [{"section": slug, "text": sections[slug]} for slug in part.get("method") or []]


def how_for(question):
    """`[{"section": slug, "text": the guide's words}]` for the anchors a question's `how` names, in its order, byte for byte the guide's own.

    An anchor is a guide heading's slug, optionally followed by `#` and a paragraph anchor; the whole section is served. A question with no
    `how` serves `[]`: nothing is invented. An unknown anchor is a load error (check_script), so here it is skipped, never guessed.
    """
    sections = guide_sections()
    out = []
    for anchor in (question or {}).get("how") or []:
        slug, _, para = str(anchor).partition("#")
        if slug not in sections:
            continue
        text = sections[slug]
        if para:  # the n-th non-empty line after the heading, from 1, HTML comments not counted: that paragraph alone
            lines = [x for x in text.split("\n")[1:] if x.strip() and not x.strip().startswith("<!--")]
            if not (para.isdigit() and 1 <= int(para) <= len(lines)):
                continue
            text = lines[int(para) - 1]
        out.append({"section": slug, "text": text})
    return out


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


def _named(item, *fields):
    return [f for f in fields if not (isinstance(item.get(f), str) and item[f].strip())]


def _starting_problems(script, ids):
    """The three starting points and the four paths: each is named, a path belongs to a starting point and starts on questions that exist."""
    points, paths = script.get("starting_points") or [], script.get("paths") or []
    point_keys = {p.get("key") for p in points}
    path_keys = {p.get("key") for p in paths}
    problems = []
    for point in points:
        problems += [
            f"{point.get('key')} {f}: a_starting_point_is_words" for f in _named(point, "key", "name", "how_to_tell")
        ]
        problems += [
            f"{point.get('key')} paths: a_starting_point_names_a_path_that_does_not_exist {k}"
            for k in point.get("paths") or []
            if k not in path_keys
        ]
    for path in paths:
        key = path.get("key")
        problems += [f"{key} {f}: a_path_is_words" for f in _named(path, "key", "name", "note")]
        if path.get("starting_point") not in point_keys:
            problems.append(f"{key} starting_point: a_path_names_a_starting_point_that_does_not_exist")
        for qid in path.get("questions") or []:
            if qid not in ids:
                problems.append(f"{key} questions: a_question_points_at_nothing {qid}")
        if not path.get("questions"):
            problems.append(f"{key} questions: a_path_starts_on_a_question")
    return problems


def _method_problems(script, ids):
    """The method texts: each is short, names a guide heading and is used by a path, a flag or a question that exists."""
    paths = {p.get("key") for p in script.get("paths") or []}
    points = {p.get("key") for p in script.get("starting_points") or []}
    known, seen, problems = guide_sections(), set(), []
    for method in script.get("methods") or []:
        key = method.get("key")
        if key in seen:
            problems.append(f"{key} key: a_method_key_is_used_twice")
        seen.add(key)
        problems += [f"{key} {f}: a_method_is_words" for f in _named(method, "key", "name", "text", "source")]
        if len(str(method.get("text") or "").split()) > METHOD_WORDS:
            problems.append(f"{key} text: a_method_text_is_at_most_{METHOD_WORDS}_words")
        if method.get("guide_heading") not in known:
            problems.append(f"{key} guide_heading: a_method_names_no_guide_heading {method.get('guide_heading')}")
        uses = method.get("uses") or {}
        if not (uses.get("paths") or uses.get("flags") or uses.get("starting_points") or uses.get("questions")):
            problems.append(f"{key} uses: a_method_is_used_by_nothing")
        problems += [
            f"{key} uses: a_method_names_a_path_that_does_not_exist {k}"
            for k in uses.get("paths") or []
            if k not in paths
        ]
        problems += [
            f"{key} uses: a_method_names_a_flag_that_does_not_exist {k}"
            for k in uses.get("flags") or []
            if flag_name(k) not in FLAGS
        ]
        problems += [
            f"{key} uses: a_method_names_a_starting_point_that_does_not_exist {k}"
            for k in uses.get("starting_points") or []
            if k not in points
        ]
        for use in uses.get("questions") or []:
            if not isinstance(use, dict) or use.get("question") not in ids or not use.get("case"):
                problems.append(f"{key} uses: a_method_names_a_question_without_its_case {use}")
    return problems


def check_script(script):  # noqa: C901 - one top-to-bottom sequence of checks; splitting it would scatter the order the rules run in
    """One line per problem in the script; `[]` when it is good. The script is not changed."""
    problems = _part_problems(script, {q["id"] for _, q in _walk(script)})
    all_ids = {q["id"] for _, q in _walk(script)}
    problems += _starting_problems(script, all_ids) + _method_problems(script, all_ids)
    known = guide_sections()
    for part in script["sessions"]:
        problems += [
            f"{part['id']} method: a_method_names_no_guide_heading {s}"
            for s in part.get("method") or []
            if s not in known
        ]
    found = list(_walk(script))
    ids = {q["id"] for _, q in found}
    for _, q in found:  # the one-step read serves a question's own `why` (words) and `how` (anchors into the guide)
        if "why" in q and not (isinstance(q["why"], str) and q["why"].strip()):
            problems.append(f"{q['id']} why: a_why_is_words")
        how = q.get("how", [])
        if not isinstance(how, list):
            problems.append(f"{q['id']} how: a_how_is_a_list_of_guide_anchors")
            continue
        problems += [
            f"{q['id']} how: a_how_names_no_guide_heading {a}"
            for a in how
            if not isinstance(a, str) or a.split("#", 1)[0] not in known
        ]
        problems += [
            f"{q['id']} how: a_how_names_no_paragraph {a}"
            for a in how
            if isinstance(a, str) and "#" in a and a.split("#", 1)[0] in known and not how_for({"how": [a]})
        ]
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
    for entity, fields in REQUIRED.items():
        for field in fields:
            if field not in covered.get(entity, ()):
                problems.append(f"{entity} {field}: a_required_field_has_no_question")
    return problems
