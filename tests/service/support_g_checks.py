"""Graph setup, the walker's twelve checks (brief 5b, Part 2). Written by the tester (g-tester); no builder edits it. Not a test file.

Every walk finding becomes a check here, run after EVERY call of the simulated AI (encode-lessons-in-structure). Each check is a function over what the store holds, never over a typed list of titles or answers (ADR 0005); a violation raises `Violation(number, words)`.

    1  nothing the person said is lost                       7  page, AI and Home card agree on `next`
    2  the centre's id changes only on a page-door call (H1 f1)    8  no code in any text a person or the AI reads
    3  no stored text field equals the id of a node (H1)        9  every Habit has a goal, by id
    4  no Goal both live and set aside; a goal named once exists once (H1 f3)
    5  each `saved` line equals the words of the stored node (H1 f2)
    6  flags the person gave are stored on the centre (K1 f1)        12  from any state, answering `next` reaches `finished` within 300 calls (in the walker)

`Snap` is one read of the store: the same for the new tools (typed nodes) and for forgejo/setup/f5 (Draft nodes), so the F5Door runs these very checks.
"""

import contextlib
import json
import re
from dataclasses import dataclass, field

from support_g_world import ai_only_words_of, leaks_in, person_words_of

NODE_LABELS = ("Goal", "Milestone", "Step", "Habit", "Note", "Quest")
PLAIN_KEYS = {
    "id",
    "type",
    "status",
    "role",
    "kind",
    "is_node",
    "centre",
    "rev",
    "owner",
    "colour",
    "icon",
    "schedule_kind",
    "mode",
}
CENTRE_ROLE = "centre"
NOISE = (
    "Event",
    "Guide",
    "Meta",
    "Connection",
    "Path",
    "StartingPoint",
    "Idempotency",
    "Key",
)  # labels that hold the app's own text, never the person's


class Violation(AssertionError):  # noqa: N818  (named for what it is: a rule of the walks was broken)  # noqa: N818  (named for what it is in the checks: a rule of the walks was broken)
    def __init__(self, number, words):
        super().__init__(f"check {number}: {words}")
        self.number, self.words = number, words


def strings_in(value):
    """Every string inside `value`, looking inside the JSON a property may hold as text."""
    if isinstance(value, str):
        yield value
        if value[:1] in "[{":
            with contextlib.suppress(ValueError):
                yield from strings_in(json.loads(value))
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings_in(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from strings_in(v)


@dataclass
class Snap:
    nodes: list = field(default_factory=list)  # {type, is_node, id, ...props}
    links: list = field(default_factory=list)  # {kind, from, to, ...props}
    other: list = field(
        default_factory=list
    )  # every other node's properties (drafts of f5, the run, the settings): only for "was it said" and "was it leaked"

    @classmethod
    def of(cls, store):
        snap = cls()
        rows = store.query("MATCH (n) RETURN labels(n) AS labels, properties(n) AS p")
        for r in rows:
            kinds = [x for x in r["labels"] if x in NODE_LABELS]
            if kinds:
                snap.nodes.append({**r["p"], "type": kinds[0], "is_node": "Node" in r["labels"]})
            elif not any(x.startswith(NOISE) for x in r["labels"]):
                snap.other.append({**r["p"], "label": (r["labels"] or [""])[0]})
        for r in store.query(
            "MATCH (a)-[r]->(b) WHERE type(r) IN ['SUPPORTS','ABOUT'] RETURN type(r) AS k, a.id AS f, b.id AS t, properties(r) AS p"
        ):
            snap.links.append({**r["p"], "kind": r["k"], "from": r["f"], "to": r["t"]})
        return snap

    def by_id(self):
        return {n["id"]: n for n in self.nodes if "id" in n}

    def ids(self):
        return set(self.by_id())

    def strings(self):
        for n in [*self.nodes, *self.links, *self.other]:
            yield from strings_in({k: v for k, v in n.items() if k not in ("id",)})

    def centre(self):
        found = [
            n["id"]
            for n in self.nodes
            if n["type"] == "Goal" and (n.get("role") == CENTRE_ROLE or n.get("centre") is True)
        ]
        return found[0] if len(found) == 1 else (tuple(sorted(found)) if found else None)

    def parent_of(self, node_id):
        return [k["to"] for k in self.links if k["kind"] == "SUPPORTS" and k["from"] == node_id]


# ---------------------------------------------------------------- the checks
def check_1_nothing_lost(snap, said):
    """`said`: {key: text}, the latest words the person gave for each (node, field) still alive."""
    held = list(snap.strings())
    for key, text in said.items():
        if not any(text in s for s in held):
            raise Violation(1, f"the person said {text!r} ({key}) and no stored title, field, `said` or Note holds it")


def check_2_centre_only_by_the_page(before, after, door, snap=None):
    """The person decides the main goal: its id changes only on a page-door call, and no AI call records the person's yes for them (`snap` is given to look for that, as f5 allowed it)."""
    if before is not None and after != before and door != "page":
        raise Violation(
            2, f"the centre's id changed from {before!r} to {after!r} on a call of the {door}, not the page"
        )
    for o in snap.other if snap is not None else []:
        if (
            o.get("label") == "SetupRun"
            and o.get("centre_confirmed") is True
            and str(o.get("path_set_by") or "").startswith("ai:")
        ):
            raise Violation(
                2, f"the AI ({o.get('path_set_by')}) set the path and recorded the person's yes to the main goal itself"
            )


def check_3_no_id_as_text(snap):
    ids = snap.ids()
    for n in snap.nodes:
        for key, value in n.items():
            if (
                key in PLAIN_KEYS or key.endswith("_id") or not isinstance(value, str)
            ):  # a field that points at another node by id (`predecessor_id`) is meant to hold one
                continue
            if value in ids:
                raise Violation(3, f"{n['type']} {n.get('id')!r} holds the id {value!r} as its {key!r}")
    for link in snap.links:
        if isinstance(link.get("reason"), str) and link["reason"] in ids:
            raise Violation(3, f"a link holds the id {link['reason']!r} as its reason")


def check_4_one_role_one_goal(snap):
    goals = [n for n in snap.nodes if n["type"] == "Goal"]
    titles = {}
    for g in goals:
        t = (g.get("title") or "").strip().lower()
        if t:
            if t in titles:
                raise Violation(4, f"the goal {g['title']!r} exists twice ({titles[t]!r} and {g.get('id')!r})")
            titles[t] = g.get("id")
        if g.get("live") is True and g.get("role") in ("later", "set_aside", "parked"):
            raise Violation(4, f"{g.get('id')!r} is both live and set aside")
        if g.get("live") is True and g.get("parked_reason"):
            raise Violation(4, f"{g.get('id')!r} is both live and parked")


def check_5_saved_is_the_stored_node(saved, stored, others):
    """`saved`: the line the call returned; `stored`: the node as re-read; `others`: the titles of the other nodes, except its parent."""
    if saved is None:
        raise Violation(5, "the call returned no `saved` line")
    title = (stored.get("title") or stored.get("text") or "").strip()
    if title and title not in saved:
        raise Violation(5, f"saved says {saved!r}, and the stored node's title is {title!r}")
    for other in others:
        if other and other != title and other in saved:
            raise Violation(5, f"saved {saved!r} names another node, {other!r}")


def check_6_flags_on_the_centre(snap, flags_given):
    if not flags_given:
        return
    centre = snap.by_id().get(snap.centre()) if isinstance(snap.centre(), str) else None
    if centre is None:
        raise Violation(6, f"flags were given {flags_given!r} and no single centre holds them")
    held = list(strings_in(centre.get("flags") or []))
    missing = [f for f in flags_given if f not in held]
    if missing:
        raise Violation(6, f"the person gave flags {missing!r} and the centre {snap.centre()!r} holds {held!r}")


NOT_READ = object()  # the Home card was not read in this call


def _the_question(next_step):
    """The question itself: what it saves and its words, without the lines an AI is handed in `guide.say` (a kind's sentence, the kept-for-later line, the waiting proposals)."""
    if next_step is None:
        return None
    from intendora.ops import setup_needs

    say = next_step["say"]
    for line in (setup_needs.KEPT_FOR_LATER, *(sentence for _k, _w, sentence in setup_needs.TERMS)):
        say = say.replace(line, "")
    say = re.sub(r"^\d+ things were proposed earlier .*?This is said once\. ", "", say)
    return {**next_step, "say": " ".join(say.split())}


def check_7_agree(ai, page, home=NOT_READ):
    """`ai` and `page` are the two `next` documents; `home` is the Home card's line (the words of `next`, or None when finished)."""
    if _the_question(ai) != _the_question(page):
        raise Violation(7, f"the AI reads the next step as {ai!r} and the page as {page!r}")
    if home is not NOT_READ and home != (page["say"] if page else None):
        raise Violation(7, f"the Home card says {home!r} and the next step says {(ai or {}).get('say')!r}")


def check_8_no_code(texts, ai_only_texts=()):
    """`texts` are read by a person or said as they are: checked in full. `ai_only_texts` are the packet's `for_you` part, where the names of the fields the AI writes are allowed."""
    found = []
    for t in texts:
        found += [f"{name} in {t[:90]!r}" for name in leaks_in(t)]
    for t in ai_only_texts:
        found += [f"{name} in {t[:90]!r}" for name in leaks_in(t, ai_only=True)]
    if found:
        raise Violation(8, "; ".join(found[:3]))


def check_1b_named_habits_exist(snap, intents):
    """Nothing lost, the worst case of walks F8, G7 and M1: a Habit the person named (with its minimum) must be a Habit node by the end, with its words, under a goal by id.

    `intents`: `[{"title", "minimum"}]`, what the person said in the chat; the AI may have said it saved them and not have."""
    habits = [n for n in snap.nodes if n["type"] == "Habit"]
    for intent in intents:
        found = [h for h in habits if intent["title"] in list(strings_in(h)) or h.get("title") == intent["title"]]
        if not found:
            raise Violation(
                1,
                f"the person named the Habit {intent['title']!r} (minimum {intent['minimum']!r}) and no Habit node holds it by the end",
            )
        if not any(intent["minimum"] in list(strings_in(h)) for h in found):
            raise Violation(1, f"the Habit {intent['title']!r} exists and its minimum {intent['minimum']!r} is lost")
        if not any(snap.parent_of(h["id"]) for h in found):
            raise Violation(9, f"the Habit {intent['title']!r} exists with no goal")


def check_9_habit_has_a_goal(snap):
    by_id = snap.by_id()
    for n in snap.nodes:
        if n["type"] != "Habit":
            continue
        if (
            by_id.get(n.get("waits_for_id")) is not None
        ):  # GR39: saved without its reason, it waits for it under the goal it names
            continue
        parents = [by_id.get(p) for p in snap.parent_of(n["id"])]
        if not [p for p in parents if p is not None and p["type"] in ("Goal", "Milestone")]:
            raise Violation(9, f"the Habit {n['id']!r} has no goal by id (parents {snap.parent_of(n['id'])!r})")


def words_read_by_a_person(*results):
    """Every sentence in the results a person or the AI reads (values, not the keys)."""
    out = []
    for r in results:
        out += [t for t in person_words_of(r) if len(t) > 2]
    return out


def words_read_by_an_ai_only(*results):
    """The sentences of the `for_you` part of the results, which no person reads."""
    out = []
    for r in results:
        out += [t for t in ai_only_words_of(r) if len(t) > 2]
    return out


def check_13_named_steps_saved(snap, named):
    """R20 (walk round 2): every milestone or step the person named in one turn is a stored node, each under its goal, by the end of that turn.

    `named`: `[{"title", "type"}]`, what the person said in the chat in the turn."""
    for item in named:
        found = [n for n in snap.nodes if n["type"] == item["type"] and n.get("title") == item["title"]]
        if not found:
            raise Violation(
                13,
                f"the person named the {item['type']} {item['title']!r} and the store holds none by the end of the turn",
            )
        if not any(
            snap.parent_of(n["id"]) or n.get("waits_for_id") for n in found
        ):  # GR39: saved without its reason it waits for the goal it names
            raise Violation(13, f"the {item['type']} {item['title']!r} was saved with no goal above it")


def check_14_finished_means_complete(snap, settings, finished):
    """Round 1 (GR23): when the read says `finished`, the setup is complete: the start goal is set when a ring goal exists, the centre has its own words (told_as), the path is set, a Habit of the person's own and a review day exist."""
    if not finished:
        return
    goals = [n for n in snap.nodes if n["type"] == "Goal"]
    centre = [g for g in goals if g.get("role") == CENTRE_ROLE]
    habits = [n for n in snap.nodes if n["type"] == "Habit"]
    missing = []
    if not centre or not centre[0].get("told_as"):
        missing.append("the centre's own words (told_as)")
    if not settings.get("path"):
        missing.append("Settings.path")
    main_goal_changed = any(
        g.get("was_centre") for g in goals
    )  # GR8: the goal to start with may have become the main goal or been removed; the read then falls back to the first ring goal and does not ask again
    if any(g.get("role") == "pillar" for g in goals) and not settings.get("start_goal") and not main_goal_changed:
        missing.append("the goal to start with (Settings.start_goal)")
    if not any(h.get("role") != "weekly_review" for h in habits):
        missing.append("a Habit of the person's own")
    if not any(h.get("role") == "weekly_review" for h in habits):
        missing.append("a review day")
    if missing:
        raise Violation(14, "the read says finished and the setup lacks " + ", ".join(missing))


def part_of_say(say, order):
    """The first-sitting part a `say` opens with (the guide's part title), or None for a question that belongs to no part."""
    for title in order:
        if say and say.startswith(f"{title}. "):
            return title
    return None


def check_15_part_never_moves_back(farthest, say, order):
    """The part asked never goes back in the guide's order (`order`: the first sitting's part titles, in the guide's order). Returns the farthest part reached; the caller resets it to None at a centre change (a re-ask)."""
    if (
        "For the nearest milestone:" in (say or "")
    ):  # GR39: asked again whenever another milestone becomes the nearest, and the step it brings is dated in the same part: the walk of the parts starts over
        return None
    part = part_of_say(say, order)
    if part is None:
        return farthest
    if farthest is not None and order.index(part) < order.index(farthest):
        raise Violation(15, f"the part {part!r} is asked after the part {farthest!r}, which comes later in the guide")
    return part if farthest is None or order.index(part) > order.index(farthest) else farthest


def check_16_answered_not_asked_again(answered, asked):
    """`answered`: {(node id, field)} the person has answered; `asked`: the read's `next.save` (or None)."""
    key = (asked or {}).get("id"), (asked or {}).get("field")
    if key in answered:
        raise Violation(16, f"{key[1]} of {key[0]} was answered and is asked again")


def check_17_the_answer_fits_what_next_asks(nxt, body, field):
    """`body_for` answers the question as `next` asks it: `next.kind` is the field's kind, and `next.choices` lists exactly the field's choices (in plain words), the answer being one of them."""
    save = nxt["save"]
    if "field" not in save:
        return
    kind = field.kind if field is not None else "text"
    kind = (
        "text" if kind == "ref" else kind
    )  # GR32: the one to start with is a text field whose keys carry the pillars' ids
    if nxt.get("kind") != kind:
        raise Violation(17, f"next asks a {nxt.get('kind')!r} and the field {save['field']!r} is a {kind!r}")
    if kind == "choice" and field.choices:
        value = (body.get("fields") or {}).get(save["field"])
        if value not in field.choices or len(nxt.get("choices") or []) != len(field.choices):
            raise Violation(
                17,
                f"the answer {value!r} and the choices {nxt.get('choices')!r} are not those of the field: {field.choices!r}",
            )


def check_18_other_goals_asked(question_answered, snap, finished):
    """w55 (GR22): when the read says `finished` and a goal sits around the centre, the guide's question "any other goals?" (4.o1) was answered, by goals said or by the choice that there are none."""
    if (
        finished
        and not question_answered
        and any(n["type"] == "Goal" and n.get("role") == "pillar" for n in snap.nodes)
    ):
        raise Violation(18, "the read says finished and the person was never asked whether there are other goals")


def check_20_no_item_linked_without_a_reason(snap, finished):
    """GR39, GR44 and GR45: when the setup is finished, no pillar is linked to the main goal and no Milestone, Step, Quest or Habit is linked under the main goal, a pillar or a milestone without the person's reason (or their `not yet known`): saved without one it waited on its square, and the question asked how it helps until it was answered. The system's own review Habits carry the system's reason."""
    if not finished:
        return
    by_id = snap.by_id()
    for link in snap.links:
        child, parent = by_id.get(link["from"]), by_id.get(link["to"])
        if not child or not parent or link["kind"] != "SUPPORTS" or link.get("ended_at"):
            continue
        if (
            child["type"] == "Goal" and child.get("role") == "pillar" and parent.get("role") == "centre"
        ):  # GR44: a pillar is linked to the main goal only with the person's reason, or their `not yet known`
            if link.get("reason_source") == "not_asked" or not str(link.get("reason") or "").strip():
                raise Violation(
                    20,
                    f"the setup is finished and the pillar {child['id']!r} is linked to the main goal with no reason of the person's",
                )
            continue
        if child["type"] not in ("Milestone", "Step", "Quest", "Habit"):
            continue
        if (
            parent["type"] != "Milestone"
            and parent.get("role") != "pillar"
            and not (parent.get("role") == "centre" and child["type"] != "Habit")
        ):  # GR45: the main goal too, except for a Habit (the goal's own routine)
            continue
        if parent.get(
            "was_centre"
        ):  # it was the main goal when the item was saved under it: a change of main goal made it a pillar after
            continue
        if link.get("reason_source") == "not_asked" or not str(link.get("reason") or "").strip():
            raise Violation(
                20,
                f"the setup is finished and the {child['type']} {child['id']!r} is linked under {parent['id']!r} with no reason of the person's",
            )
    waiting = [n["id"] for n in snap.nodes if n.get("waits_for_id")]
    if waiting:
        raise Violation(20, f"the setup is finished and {waiting[0]!r} still waits for the reason that links it")


def check_21_nearest_milestone_has_its_steps(snap, settings, finished):
    """GR39: when the setup is finished, the starting pillar's nearest milestone (earliest date) has at least as many Steps under it, its own or its quests', as its daily number (1 when absent), or its steps were said to be not yet known."""
    if not finished:
        return
    by_id = snap.by_id()
    start = settings.get("start_goal")
    if (
        start not in by_id or by_id[start].get("role") != "pillar"
    ):  # a start goal that is no longer a pillar (the main goal changed): the setup falls back to another pillar, which the walk does not follow
        return
    under = {}
    for link in snap.links:
        if link["kind"] == "SUPPORTS" and not link.get("ended_at"):
            under.setdefault(link["to"], []).append(link["from"])
    milestones = [by_id[i] for i in under.get(start, []) if by_id[i]["type"] == "Milestone"]
    if not milestones:
        return
    near = min(milestones, key=lambda n: (str(n.get("target_date") or "9999"), n["id"]))
    kids = under.get(near["id"], [])
    quests = [i for i in kids if by_id[i]["type"] == "Quest"]
    steps = [i for i in [*kids, *(k for q in quests for k in under.get(q, []))] if by_id[i]["type"] == "Step"]
    if "steps" not in (near.get("not_yet_known") or []) and len(steps) < (near.get("daily_target") or 1):
        raise Violation(
            21,
            f"the setup is finished and the nearest milestone {near['id']!r} has {len(steps)} steps, fewer than its daily number",
        )


def check_19_closing_words(start, finished, said_before):
    """GR33: the read that first says `finished` carries the closing words for the AI to say: the app's address to open on the phone and add to the home screen (or plainly that it is not known), and that other agents can connect. `said_before` is whether an earlier read already said them."""
    if not finished or said_before:
        return
    text = start or ""
    where = "home screen" in text or "does not know its own address" in text
    if not (where and "connect other agents" in text):
        raise Violation(19, f"the read says finished and its words lack the closing: {text[-300:]!r}")


ALL = {
    13: check_13_named_steps_saved,
    "1b": check_1b_named_habits_exist,
    1: check_1_nothing_lost, 2: check_2_centre_only_by_the_page, 3: check_3_no_id_as_text, 4: check_4_one_role_one_goal,
    5: check_5_saved_is_the_stored_node, 6: check_6_flags_on_the_centre, 7: check_7_agree, 8: check_8_no_code,
    9: check_9_habit_has_a_goal, 14: check_14_finished_means_complete, 15: check_15_part_never_moves_back,
    16: check_16_answered_not_asked_again, 17: check_17_the_answer_fits_what_next_asks,
    18: check_18_other_goals_asked, 19: check_19_closing_words, 20: check_20_no_item_linked_without_a_reason,
    21: check_21_nearest_milestone_has_its_steps,
}  # fmt: skip

ID_LIKE = re.compile(r"^[a-z][a-z0-9-]{1,63}$")
