"""Graph setup, the tester's shared world. Written by the tester (g-tester); no builder edits it. Not a test file, and it asserts nothing of its own.

The names it relies on are those of section 1 of the build brief, nothing else:
    model.SCHEMA, Field, NodeType                      (1.1)
    ops.setup_schema.parse / problems / missing / new_id     (1.2)
    ops.setup_save.save / remove                      (1.4)   `save(store, body, *, actor, via, now=None, connection=None, centre=None)`
    ops.setup_needs.compute / read                   (1.5)
Where the brief gives a shape only in words, the shape used here is named "derived" in the docstring of the test that needs it, and the builders are told in the tester's message.
Everything is imported inside functions, so a missing module fails the test that uses it and not the collection.

Self-contained on purpose: lane 4 deletes several old support files, and nothing here imports one of them (the F5Door, which needs them, lives in `support_g_f5door.py`).

    World(tmp_path)         a blank store (the constraints of `schema.ensure`), one approved AI connection, the person on the page
        .ai(body)           `ops.setup_save.save` as the AI                       .page(body)   the same body as the person on the page
        .ai_remove / .page_remove   the other operation
        .needs(who="ai")    NEEDS, through `ops.setup_needs.read`                .state()    every node, link and the Settings as the store holds them
        .events()           how many Events the store holds                     .caller(who)   `{connection, actor, via}`
    refusal_of(fn)          call `fn`, fail when it does not refuse, return the OpError (`.rule`, `.message`, `.detail`)
    Person(rng, path)       what the invented person says, in words, field by field, for the four starting paths
    answer_next(world, rng, person, door="ai")   answer `next` once; returns the call as a dict (kept for the replay script)
    run_to_finished(world, rng, person)           the AI answers `next` until `finished`
"""

import json
import random
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from conftest import mod

TZ = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=TZ)
PAGE = {"actor": "person", "via": "web"}
NOT_YET_KNOWN = "Not yet known"
# The one place the wording of read_setup lives for the tests (test_g_tools and test_one_message_server both read it).
READ_SETUP_DESCRIPTION = "Where the person's setup stands, and where it starts when they say Set up my Intendora: their goals, Milestones, steps and Habits so far, what each still needs, and the next question."


# Anything a person or an AI reads must hold none of these (check 8): a question id, a handle, a placeholder, a rule name, a failed render.
def _guide_question_ids():
    """Every question id the guide itself holds (sessions.json), letters after the dot included ("4.o1", "1.d1", "5.r"): a renamed id cannot slip past the shape."""
    found, todo = set(), [json.loads(SESSIONS.read_text())]
    while todo:
        item = todo.pop()
        if isinstance(item, dict):
            if isinstance(item.get("id"), str) and re.fullmatch(r"[1-8L]\.[0-9a-z]+", item["id"]):
                found.add(item["id"])
            todo.extend(item.values())
        elif isinstance(item, list):
            todo.extend(item)
    return found


SESSIONS = Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / "sessions.json"
QUESTION_ID = re.compile(
    r"\b[1-8]\.[0-9a-z]+\b|\bL\.[0-9]\b|\b(?:" + "|".join(sorted(map(re.escape, _guide_question_ids()))) + r")\b"
)
LEAKS = (
    ("a question id", QUESTION_ID),
    ("a handle", re.compile(r"\bnew:[0-9a-z.]+")),
    ("a placeholder", re.compile(r"\[[a-z][a-z ]+\]|<id:|\{\{|\}\}")),
    ("a snake_case name", re.compile(r"\b[a-z]+(?:_[a-z]+)+\b")),
    ("a failed render", re.compile(r"\b(undefined|null|NaN|None)\b")),
)
GUIDE_NAMES = re.compile(
    r"\bguide(?:\.[a-z_]+)+|\b(?:daily_time|days_a_week|review_weekday|told_as|comes_back|reason_words|how_often_said|days_said|title_original)\b"
)  # and the names of the save's own fields the AI is told to write
LEAK_KEYS = ("item", "scope", "session", "handle", "question")


def leaks_in(text, ai_only=False):
    """What a person or an AI must never read in `text`: the names of the leaks found.

    `ai_only` is true only for text no person reads: the guide's `for_you` part, which tells the AI which fields to write and where to look (`guide.for_you.still_missing`, `days_a_week`).
    Those names are allowed there and nowhere else: the page's words and the lines to say are checked in full."""
    if ai_only:
        text = GUIDE_NAMES.sub("", text)
    return [f"{name} ({m.group(0)!r})" for name, pattern in LEAKS for m in [pattern.search(text)] if m]


DATA_KEYS = (
    "id",
    "ids",
    "field",
    "fields",
    "type",
    "save",
    "group",
    "status",
    "kind",
    "role",
    "ok",
    "rule",
    "rev",
    "seq",
    "day",
    "patch",  # the page's own diff, with its key names
    "undo",
    "events",
    "addresses",  # GR29: the app, connector and graph addresses are given as they are, when the person asks
)


def words_of(value):
    """Every string a person or an AI reads in a result: the sentences, never the keys of a dict nor the values of data keys (ids, field and group names are data)."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            if k not in DATA_KEYS:
                yield from words_of(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from words_of(v)


# The AI's own instructions, where it is told which fields to write and where to look: a packet's `for_you`, the `start` of a read, a question's `ai_note`.
AI_ONLY_KEYS = ("for_you", "start", "ai_note")


def person_words_of(value):
    """`words_of` without the AI-only parts: what a person reads, or an AI is told to say."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k not in DATA_KEYS and k not in AI_ONLY_KEYS:
                yield from person_words_of(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from person_words_of(v)
    elif isinstance(value, str):
        yield value


def ai_only_words_of(value):
    """The strings under an AI-only key, at any depth: the part of a packet only an AI reads."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k in AI_ONLY_KEYS:
                yield from words_of(v)
            elif k not in DATA_KEYS:
                yield from ai_only_words_of(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from ai_only_words_of(v)


def refusal_of(fn, *args, **kwargs):
    """Call `fn`; return the refusal it raises. Fails, saying so, when the call was allowed: a must-refuse case that passes the call is a failed check."""
    op_error = mod("ops").OpError
    try:
        out = fn(*args, **kwargs)
    except op_error as refusal:
        return refusal
    raise AssertionError(f"the call was allowed and should have been refused: {json.dumps(out, default=str)[:300]}")


def problem_fields(problems):
    return [p["field"] for p in problems]


PATH_KEYS = (
    "test_becomes_goal",
    "one_in_the_centre",
    "kept_as_it_is",
    "direction_and_dated_line",
)  # the keys of the guide's four Path nodes


@dataclass
class World:
    """One store, one approved AI connection, the person on the page."""

    store: object
    connection: str
    slug: str
    calls: list = field(default_factory=list)  # every call made through this world, as a replay script
    clock: object = NOW  # the app's "now" for every call; the walker moves it forward after the setup is finished

    @classmethod
    def open(cls, path, name="ChatGPT"):
        store = mod("store").open_store(str(path))
        mod("schema").ensure(store)
        made = mod("ops.connections").connect_ai(
            store, {"name": name, "read_only": False}, actor="person", via="web", now=NOW
        )["result"]["connection"]
        return cls(store, made["id"], made.get("slug") or mod("ops.connections").slug_of(name))

    def close(self):
        self.store.close()

    def who(self, who):
        if who == "page":
            return dict(PAGE)
        return {"actor": f"agent:{self.slug}", "via": f"ai:{self.connection}", "connection": self.connection}

    def caller(self, who="ai"):
        return self.who(who)

    # ---- the three operations
    def new_connection(self, name=None):
        """The AI opens a new connection (a new chat): same store, another connection id. The old one stays approved."""
        self.chats = getattr(self, "chats", 0) + 1
        name = name or f"Claude chat {self.chats}"  # a name is used by one connection at a time
        made = mod("ops.connections").connect_ai(
            self.store, {"name": name, "read_only": False}, actor="person", via="web", now=self.clock
        )["result"]["connection"]
        self.connection = made["id"]
        self.slug = made.get("slug") or mod("ops.connections").slug_of(name)
        self.calls.append(("new_connection", "page", {"name": name}))

    def _call(self, name, who, body, now=None):
        self.calls.append((name, who, json.loads(json.dumps(body, default=str))))
        return getattr(mod("ops.setup_save"), name)(self.store, body, now=now or self.clock, **self.who(who))

    def ai(self, body):
        return self._call("save", "ai", body)

    def page(self, body):
        return self._call("save", "page", body)

    def ai_remove(self, body):
        return self._call("remove", "ai", body)

    def page_remove(self, body):
        return self._call("remove", "page", body)

    def needs(self, who="ai", now=None):
        self.calls.append(("read_setup", who, {}))
        kw = {
            "now": now if now is not None else self.clock
        }  # one clock for every reader, the app's (NOW) unless a test moved it
        return mod("ops.setup_needs").read(self.store, self.who(who), **kw)

    # ---- what the store holds
    def state(self):
        rows = self.store.query(
            "MATCH (n) WHERE n:Goal OR n:Milestone OR n:Step OR n:Habit OR n:Note OR n:Quest "
            "RETURN labels(n) AS labels, properties(n) AS p"
        )
        nodes = []
        for r in rows:
            kinds = [x for x in r["labels"] if x in ("Goal", "Milestone", "Step", "Habit", "Note", "Quest")]
            nodes.append({**r["p"], "type": kinds[0], "is_node": "Node" in r["labels"]})
        links = self.store.query(
            "MATCH (a)-[r:SUPPORTS|ABOUT]->(b) RETURN type(r) AS kind, a.id AS frm, b.id AS to, properties(r) AS p"
        )
        links = [{"kind": r["kind"], "from": r["frm"], "to": r["to"], **r["p"]} for r in links]
        settings = self.store.query("MATCH (s:Settings {key:'settings'}) RETURN properties(s) AS p")
        return {"nodes": nodes, "links": links, "settings": settings[0]["p"] if settings else {}}

    def node(self, node_id):
        found = [n for n in self.state()["nodes"] if n.get("id") == node_id]
        assert len(found) == 1, f"{node_id}: {len(found)} nodes hold that id"
        return found[0]

    def count_nodes(self):
        return len(self.state()["nodes"])

    def events(self):
        return self.store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]

    def set_setting(self, name, value):
        self.store.query(f"MERGE (s:Settings {{key:'settings'}}) SET s.{name} = $v", {"v": value})


# ---------------------------------------------------------------- the invented person
GOAL_WORDS = (
    "Pass the bar exam", "Sail the old dinghy", "Start a reading club",
    "Walk the coast path", "Learn to steam-bend wood", "Write a harbour book",
    "Run a half marathon", "Save a flat deposit", "Learn Portuguese", "Build a garden shed",
)  # fmt: skip  # at most 24 characters: a title an AI saves is 28 at most, with the counter after it
STEP_WORDS = (
    "Email the club secretary",
    "Buy the first plank",
    "Book the exam centre",
    "Print the route map",
    "Call the harbour office",
)
HABIT_WORDS = ("Read ten pages", "Walk after supper", "Practise scales", "Write one page", "Stretch for five minutes")
TEXT_WORDS = (
    "I would know because the whole thing is on paper", "It matters to my family and to me", "Nothing much, a quiet evening is enough",
    "Only if the weather lets me", "It would be a relief to have it done", "Ten minutes is a fair start",
)  # fmt: skip
MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
SQUARES = ("top left", "top middle", "top right", "right", "bottom right", "bottom middle", "bottom left", "left")
WEEKDAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
PATHS = ("no_goal", "many_goals", "one_goal", "direction")
FLAG_WORDS = (
    "the date is fixed by someone else", "other people depend on this goal", "I have tried this before and stopped",
    "it needs money I do not have yet", "my health could get in the way", "I am unsure it is the right goal",
)  # fmt: skip


class Person:
    """What the invented person says. `path` is one of the four starting paths; the words come from the seed's `random.Random`, never the clock.

    Every free text is made unique (a counter at its end), so that "nothing the person said is lost" (check 1) can look the exact words up in the store.
    """

    def __init__(self, rng, path):
        assert path in PATHS, path
        self.rng, self.path, self.said, self._n = rng, path, [], 0
        pool = list(GOAL_WORDS)
        rng.shuffle(pool)
        self.goals = pool
        self.named = 1 if path != "many_goals" else rng.randint(2, 5)
        self.kinds = True  # GR37: some pillars are finishing; a test that fixes its draws by seed turns this off, and every pillar is lasting

    def unique(self, base):
        self._n += 1
        return f"{base} ({self._n:04d})"  # fixed width: "(7)" inside "(71)" would read as the same words to the old-reason refusal

    def short_unique(self, base):
        """A title an AI saves: 28 characters at most, so the counter is three digits with no brackets."""
        self._n += 1
        return f"{base} {self._n:03d}"

    def title(self, node_type):
        if node_type == "Goal":
            base = self.goals[self._n % len(self.goals)]
        else:
            base = self.rng.choice({"Habit": HABIT_WORDS, "Step": STEP_WORDS}.get(node_type, STEP_WORDS))
        return self.short_unique(base)

    def date(self, as_month=False, mistake=False):
        """The person's date: ISO by default (the form every door reads); the same day in words when `mistake` (an AI's natural slip)."""
        year = self.rng.choice((2027, 2028))
        month = self.rng.randrange(12)
        day = self.rng.randint(1, 28)
        if as_month:
            return f"{year}-{month + 1:02d}"
        return f"{MONTHS[month]} {day}, {year}" if mistake else f"{year}-{month + 1:02d}-{day:02d}"

    def value(self, f, mistake=False):
        """The person's words for one field of the schema: by kind, never by name."""
        kind = f.kind
        if kind == "text":
            if f.name == "title":  # a title an AI saves is a few words, 28 characters at most
                return self.short_unique(self.rng.choice(STEP_WORDS))
            return self.unique(self.rng.choice(TEXT_WORDS))
        if kind == "date":
            return self.date(as_month=self.rng.random() < 0.3, mistake=mistake)
        if kind == "choice":
            return self.rng.choice(
                f.choices or PATH_KEYS
            )  # a path field has no choices of its own: the guide holds them
        if kind == "square":
            return self.rng.choice(SQUARES) if not mistake else str(self.rng.randint(1, 8))
        if kind == "weekdays":
            return [d.lower() for d in self.rng.sample(WEEKDAY_NAMES, self.rng.randint(1, 3))]
        if kind == "bool":  # GR37: a pillar is lasting or finishing; the person says one of the two plain names
            # its own draw: no other answer of the walk moves
            return random.Random(f"bool-{self._n}").choice((True, False)) if self.kinds else True
        if kind == "number":
            return str(self.rng.randint(1, 5))
        if kind == "plans":
            return [{"when": self.unique("it rains"), "i_will": self.unique("walk indoors")}]
        if kind == "list":
            if f.choices:
                return self.rng.sample(list(f.choices), self.rng.randint(1, min(4, len(f.choices))))
            if f.name == "flags":
                return self.rng.sample(FLAG_WORDS, self.rng.randint(1, 4))
            return [self.unique("a thing"), self.unique("another thing")]
        raise AssertionError(f"a field kind the tester does not know: {kind!r} ({f.name})")


def field_of(node_type, name):
    """The `Field` of `SCHEMA[node_type]` named `name`, or None."""
    for f in mod("ops.setup_schema").fields_of(node_type):
        if f.name == name:
            return f
    return None


def type_holding(world, node_id, name):
    """The type of the node `node_id`; when no node holds that id (a setting is answered on the person's own record), the first row of the table that has a field `name`."""
    found = [n for n in world.state()["nodes"] if n.get("id") == node_id]
    if found:
        return found[0]["type"]
    row = next((t for t in mod("model").SCHEMA if field_of(t, name) is not None), None)
    assert row is not None, (
        f"next asks for {name!r} of {node_id!r}: no node holds that id and no row of the table has that field"
    )
    return row


def _kind_said(person, node_type, fields):
    """GR37: the AI says a new pillar's kind with the pillar in some walks; in the rest it is asked (4.k). Its own draw, so no other walk's words move."""
    if node_type != "Goal" or fields.get("role") != "pillar":
        return {}
    if not person.kinds:
        return {"lasting": True}
    kind = random.Random(f"kind-{fields['title']}")
    return {"lasting": kind.choice((True, False))} if kind.random() < 0.5 else {}


def _field_body(world, person, target, mistake, not_yet_known):
    """The `save` body that fills one field."""
    node_id, name = target["id"], target["field"]
    if name == "path_kept_on":  # GR37: the person keeps the path the setup took; the day is recorded
        return {"id": node_id, "fields": {name: world.clock.date().isoformat()}}
    if (
        name == "reviews_offered"
    ):  # the offer of the two reviews near the end of the first sitting: the invented person takes them
        return {"id": node_id, "fields": {name: "yes"}}
    if (
        name == "start_goal"
    ):  # GR32: 4.7 is answered with one of the pillars, by its id (the keys `Start with <pillar>` carry the same save)
        pillars = [n for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "pillar"]
        return {"id": node_id, "fields": {name: person.rng.choice(pillars)["id"]}}
    node_type = type_holding(world, node_id, name)
    f = field_of(node_type, name)
    if not_yet_known and f is not None and f.not_yet_known:
        value = NOT_YET_KNOWN
    elif name == "reason":
        value = person.unique(person.rng.choice(TEXT_WORDS))
        return {"id": node_id, "reason": value}
    elif f is None:
        raise AssertionError(f"next asks for {name!r} of a {node_type}, which the schema has no field for")
    elif name == "test_of_done" and any(
        n.get("id") == node_id and n.get("role") == "pillar" for n in world.state()["nodes"]
    ):
        value = person.unique(
            "It is done when it is on paper"
        )  # a finishing pillar's line: no draw, so no other answer of the walk moves
    else:
        value = person.value(f, mistake=mistake)
    if name == "square" or (f is not None and f.kind == "square"):
        return {"id": node_id, "square": value}
    return {"id": node_id, "fields": {name: value}}


def _new_node_body(person, target, role):
    """The `save` body that creates one node."""
    node_type = target["type"]
    schema = mod("model").SCHEMA[node_type]
    fields = {}
    title_name = "title"
    fields[title_name] = (
        person.title(node_type) if node_type != "Note" else person.unique(person.rng.choice(TEXT_WORDS))
    )
    for name in schema.to_create:
        if name in fields or name == "under":
            continue
        f = field_of(node_type, name)
        if f is not None:
            fields[name] = role if (name == "role" and role) else person.value(f)
    fields.update(
        target.get("fields") or {}
    )  # the read's `next.save` is the body `save` takes: role and predecessor_id sit in `fields`
    fields.update(_kind_said(person, node_type, fields))
    if node_type == "Goal" and fields.get("role") == "later" and not fields.get("predecessor_id"):
        fields["target_date"] = (
            "2028-01"  # a goal set aside is saved with its date; without one the words become a note
        )
    body = {"type": node_type, "fields": fields}
    for key in ("under", "answers"):
        if target.get(key):
            body[key] = target[key]
    return body


def body_for(world, person, target, *, mistake=False, not_yet_known=False, role=None):
    """The `save` body that answers one `next.save` target (`{"id", "field"}` to fill a field, `{"type", "under"}` to create a node).

    The reason and the square travel in their own keys of the body (1.4); every other field in `fields`.
    """
    if "field" in target:
        return _field_body(world, person, target, mistake, not_yet_known)
    return _new_node_body(person, target, role)


def starts_with_the_asked_goal(world, body):
    """GR22: a correct AI asks "The one to start with" before it breaks a goal down; the invented person starts with the goal the question is about."""
    if body.get("type") not in ("Milestone", "Step", "Habit") or not body.get("under"):
        return
    goal = world.store.query("MATCH (g:Goal {id: $id, role: 'pillar'}) RETURN g.id AS id", {"id": body["under"]})
    chosen = world.store.query("MATCH (s:Settings) RETURN s.start_goal AS g")
    if goal and not (chosen and chosen[0]["g"]):
        world.ai({"id": "settings", "fields": {"start_goal": body["under"]}})


def answer_next(world, rng, person, door="ai", **how):
    """Answer `next` once as `door` ("ai" or "page"); return `{"door", "body", "out"}`. Fails when there is nothing to answer."""
    needs = world.needs(door)
    nxt = needs["next"]
    assert nxt is not None, "next is empty: nothing to answer"
    role = how.pop("role", None)
    if nxt["save"].get("type") == "Goal" and role is None:
        centres = [n for n in world.state()["nodes"] if n["type"] == "Goal" and n.get("role") == "centre"]
        goal = field_of("Goal", "role")
        choices = list(goal.choices) if goal and goal.choices else ["centre"]
        role = rng.choice([c for c in choices if c != "centre"] or choices) if centres else "centre"
    body = body_for(world, person, nxt["save"], role=role, **how)
    if door == "ai":
        starts_with_the_asked_goal(world, body)
    call = world.ai if door == "ai" else world.page
    return {"door": door, "body": body, "out": call(body), "next": nxt}


def run_to_finished(world, rng, person, max_calls=300):
    """The AI answers `next` until NEEDS says `finished`: the walker's own loop (`Walk.finish`). Returns the number of AI calls."""
    from support_g_walker import Walk

    return Walk.around(world, rng, person).finish(max_calls)


def answer_the_end(world):
    """0.3.9: the setup's two last questions. While `next` is the offer to break down another pillar, go to the grid; while it is the first-day question, answer `Not yet known`.

    Returns the number answered (zero when the setup has no such question next, as in a store before they existed or one that asks them
    earlier or never). Used by a test that only needs the setup finished, not the two questions themselves.
    """
    answered = 0
    for _ in range(4):
        nxt = world.needs("ai")["next"]
        field_name = ((nxt or {}).get("save") or {}).get("field")
        if field_name == "grid_chosen_on":
            world.ai({"id": "settings", "fields": {"grid_chosen_on": world.clock.date().isoformat()}})
        elif field_name == "grid_time_and_place":
            world.ai({"id": "settings", "fields": {"grid_time_and_place": NOT_YET_KNOWN}})
        else:
            break
        answered += 1
    return answered
