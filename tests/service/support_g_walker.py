"""Graph setup, the simulated AI (brief 5b, Part 2). Written by the tester (g-tester); no builder edits it. Not a test file.

`Walk(tmp_path, seed, path)` drives the new tools and the page's operations in a random valid order, seeded by `random.Random(seed)`, over the four starting paths, and runs the twelve checks of
`support_g_checks.py` after EVERY call. On a failure it prints the seed, the path and the call list as a replay script (`replay_script(walk)`), then raises.

    Walk(...).run(calls=60)   random actions (below), then the end game: answer `next` until `finished`, within 300 calls (check 12)
    seeds(path)                the seeds of the gate: 20 per path, 200 with INTENDORA_G_NIGHTLY=1

Actions, each only when valid in the state the store is in:
    ai_next, ai_other_field (a field the setup did not ask next, read from its own nodes), page_answers, ai_corrects, ai_names_several, person_changes_centre (the page key), ai_tries_to_change_centre (must be refused),
    ai_habit_for_a_goal, ai_not_yet_known, ai_natural_mistake (must succeed within two tries from the refusal's own words), reconnect (a new connection resumes at the same `next`),
    later_moment (after `finished`, the clock moves forward and the AI answers that moment's `next`).
The AI never reads a title to find a node: it answers the ids it was given, or the candidates a refusal listed.
"""

import datetime
import json
import os
import random
import sys

from support_g_checks import ALL, NOT_READ, Snap, Violation, words_read_by_a_person, words_read_by_an_ai_only
from support_g_world import (
    NOT_YET_KNOWN,
    Person,
    World,
    body_for,
    field_of,
    starts_with_the_asked_goal,
    type_holding,
)

from conftest import mod

NIGHTLY = os.environ.get("INTENDORA_G_NIGHTLY") == "1"
SEEDS = range(200 if NIGHTLY else 20)
MAX_TO_FINISH = 300
WEIGHTS = {
    "ai_next": 6, "ai_other_field": 2, "page_answers": 2, "ai_corrects": 1, "ai_names_several": 1, "person_changes_centre": 1,
    "ai_tries_to_change_centre": 1, "person_names_a_habit_for_a_set_aside_goal": 2, "person_names_a_habit_by_other_words": 2, "person_names_a_habit_before_its_goal": 2, "person_names_several_steps": 2, "ai_slips_an_id_in_as_words": 1, "ai_habit_for_a_goal": 1, "ai_not_yet_known": 1, "ai_natural_mistake": 1, "reconnect": 1, "later_moment": 4,
}  # fmt: skip
PROTECTED = ("role", "under")
OTHER_GOALS_ANSWERED = "MATCH (:Note)-[:ANSWERS]->(:GuideQuestion {key: '4.o1'}) RETURN 1 AS n"  # check 18


def seeds(path):
    return [(path, s) for s in SEEDS]


def replay_script(walk):
    lines = [
        f"# replay: seed={walk.seed} path={walk.path}",
        "rng = random.Random(seed)  # the same seed re-draws the same actions",
        "calls:",
    ]
    lines += [
        f"  {n:03d} {name:<14} as {who:<4} {json.dumps(body, default=str)}"
        for n, (name, who, body) in enumerate(walk.world.calls)
    ]
    return "\n".join(lines)


class Walk:
    def __init__(self, tmp_path, seed, path, http=False, *, world=None, rng=None, person=None, checked=True):
        self.seed, self.path, self.checked = seed, path, checked
        self.rng = rng or random.Random(f"{path}-{seed}")
        self.person = person or Person(self.rng, path)
        self.world = world or World.open(tmp_path / f"store-{path}-{seed}")
        self.said = {}  # (node id, field) -> the person's latest words
        self.flags = []  # flags the person gave
        self.last_centre = None
        self.intents = []  # Habits the person named in the chat: what must not be lost (check 1)
        self.answered = set()  # (node id, field) the person has answered since the main goal last changed (check 16)
        self.farthest = None  # the farthest first-sitting part asked since then (check 15)
        self.parts_watched = False  # the walker's own random actions open new nodes in earlier parts: only the end game, which answers `next` alone, is watched
        self.order = [p["title"] for p in mod("content").load_script()["sessions"] if p["moment"] == "first_sitting"]
        self.repeats_nothing = (
            random.Random(f"{path}-{seed}-repeats-nothing").random() < 0.4
        )  # GR34: some people repeat nothing for the start pillar; its own draw, so no other walk's words move
        self.client = None
        if http:
            from starlette.testclient import TestClient

            app = mod("web.app").create_app(
                self.world.store, allowed_origins=["http://testserver"], clock=lambda: self.world.clock
            )
            self.client = TestClient(app, base_url="http://testserver")
            self.client.__enter__()

    @classmethod
    def around(cls, world, rng, person):
        """The AI of a test that has its own store: it answers `next` through `finish`, with no checks after the calls and no hand on the world's life."""
        walk = cls(None, 0, person.path, world=world, rng=rng, person=person, checked=False)
        walk.repeats_nothing = (
            False  # a finished store of a test has Habits; the random walks and the GR34 tests choose to repeat nothing
        )
        return walk

    def close(self):
        if self.client is not None:
            self.client.__exit__(None, None, None)
        self.world.close()

    # ------------------------------------------------------------ every call goes through here, and every call is checked
    def call(self, door, name, body, expect_refusal=False):
        """One operation as `door`; returns (out, refusal). A refusal the walker did not expect is raised, as is an allow it expected to be a refusal."""
        fields = body.get("fields") if isinstance(body, dict) else None
        if body.get("type") == "Goal" and fields and fields.get("role") == "later" and not fields.get("predecessor_id"):
            fields.setdefault(
                "target_date", "2028-01"
            )  # a goal set aside is saved with its date; without one it becomes a note
        if door == "ai" and name == "save" and isinstance(body, dict):
            starts_with_the_asked_goal(
                self.world, body
            )  # GR22: a correct AI has the start goal chosen before a breakdown
        if not self.checked:
            return self.operate(door, name, body), None
        before = Snap.of(self.world.store)
        centre_before = before.centre()
        op_error = mod("ops").OpError
        out = refusal = None
        try:
            out = self.operate(door, name, body)
        except op_error as e:
            refusal = e
        if refusal is not None and not expect_refusal:
            raise Violation(
                "walk",
                f"{name} as the {door} was refused: {refusal.rule}: {refusal.message} {getattr(refusal, 'detail', None)}; body {json.dumps(body, default=str)[:300]}",
            )
        if refusal is None and expect_refusal:
            raise Violation(
                "walk", f"{name} as the {door} was allowed and had to be refused: {json.dumps(body, default=str)[:300]}"
            )
        self.after(door, name, body, out, refusal, before, centre_before)
        return out, refusal

    def operate(self, door, name, body):
        world = self.world
        if name == "save":
            return world.ai(body) if door == "ai" else world.page(body)
        if name == "remove":
            return world.ai_remove(body) if door == "ai" else world.page_remove(body)
        raise AssertionError(f"there is no operation {name}: Keep was removed")

    def after(self, door, name, body, out, refusal, before, centre_before):
        world = self.world
        snap = Snap.of(world.store)
        if refusal is not None:
            assert Snap.of(world.store).nodes == before.nodes, "a refused call changed the store"
        if centre_before is not None and snap.centre() != centre_before:
            self.answered.clear()  # a main-goal change asks the ring goals' reasons and the centre's words again (GR8)
            self.farthest = None
        if out is not None and name == "save":
            self.remember(body, out, snap)
            self.mark_answered(body, out)
        if out is not None and name == "remove" and body.get("id"):
            self.said = {k: v for k, v in self.said.items() if k[0] != body["id"]}
        ALL[1](snap, self.said)
        ALL[2](centre_before, snap.centre(), door)
        ALL[3](snap)
        ALL[4](snap)
        ALL[9](snap)
        if out is not None and name == "save" and out["result"]["node"]["id"] != "settings":
            node = out["result"]["node"]
            stored = snap.by_id()[node["id"]]
            parent = [snap.by_id()[p]["title"] for p in snap.parent_of(node["id"]) if p in snap.by_id()]
            others = [n.get("title") for n in snap.nodes if n["id"] != node["id"] and n.get("title") not in parent]
            ALL[5](out["result"].get("saved"), stored, others)
        ALL[6](snap, self.flags)
        closing_said = bool(world.state()["settings"].get("closing_said_on"))
        if closing_said and not getattr(
            self, "closing_checked", False
        ):  # an AI save of this step recorded the words: its answer carries them
            if door == "ai" and out is not None and name in ("save", "remove"):
                ALL[19]((out.get("result") or {}).get("start"), True, False)
            self.closing_checked = True
        ai, page = world.needs("ai"), world.needs("page")
        if not closing_said:  # else the first finished read of the setup carries them
            ALL[19](ai.get("start"), ai["finished"], False)
            self.closing_checked = getattr(self, "closing_checked", False) or ai["finished"]
        self._ai_read = (len(world.calls), world.clock, ai)  # the next step reads this again while nothing has moved
        page_next, home_say = page["next"], NOT_READ
        if self.client is not None:
            page = self.client.get("/api/setup/state").json()
            page = page.get("result", page)
            page_next = page["next"]
            home_say = ((self.client.get("/api/day").json()["header"].get("setup") or {}).get("next") or {}).get("say")
        ALL[7](ai["next"], page_next, home_say)
        ALL[14](snap, world.state()["settings"] if ai["finished"] else {}, ai["finished"])
        ALL[20](snap, ai["finished"])
        ALL[21](snap, world.state()["settings"], ai["finished"])
        if self.parts_watched:
            self.farthest = ALL[15](self.farthest, (ai["next"] or {}).get("say"), self.order)
        ALL[16](self.answered, (ai["next"] or {}).get("save"))
        ALL[18](bool(world.store.query(OTHER_GOALS_ANSWERED)), snap, ai["finished"])
        read = (out, refusal.message if refusal else None, ai, page, getattr(refusal, "detail", None))
        ALL[8](words_read_by_a_person(*read), words_read_by_an_ai_only(*read))
        self.last_centre = snap.centre()

    def mark_answered(self, body, out):
        key = out["result"]["node"]["id"]
        for name, value in (body.get("fields") or {}).items():
            if value != NOT_YET_KNOWN:  # "Not yet known" is an answer that leaves the field to be asked later
                self.answered.add((key, name))
        self.answered.update((key, name) for name in ("reason", "square") if name in body)

    def answers(self, nxt, body):
        """Check 17: `body_for` answers the question as `next` asks it (its kind, its choices)."""
        save = nxt["save"]
        if "field" in save:
            node_type = type_holding(self.world, save["id"], save["field"])
            # a Habit's questions are drawn from the Goal's table (plain text where the Goal has no such field)
            own, goals = field_of(node_type, save["field"]), field_of("Goal", save["field"])
            row = goals if node_type == "Habit" and (goals is None) == (nxt.get("kind") == "text") else own
            ALL[17](nxt, body, row)

    def remember(self, body, out, snap):
        """What the person said in this save, as the checks need it (check 1 and check 6)."""
        node = out["result"]["node"]
        key = node["id"]
        if key == "settings":  # the one settings record is not a node of the person's grid
            return
        node_type = snap.by_id()[key]["type"]
        for name, value in (body.get("fields") or {}).items():
            f = field_of(node_type, name)
            if isinstance(value, str) and value != NOT_YET_KNOWN and (f is None or f.kind == "text"):
                self.said[(key, name)] = value.strip()
            if name == "flags" and isinstance(value, list):
                self.flags = list(value)
        if isinstance(body.get("reason"), str):
            self.said[(key, "reason")] = body["reason"].strip()

    # ------------------------------------------------------------ small helpers over the store
    def nodes(self):
        return Snap.of(self.world.store).nodes

    def goals(self, status=None):
        return [n for n in self.nodes() if n["type"] == "Goal" and (status is None or n.get("status") == status)]

    # ------------------------------------------------------------ the actions
    def ai_needs(self):
        """What the AI reads next: the read the last checked call already made, while no call or clock change came after it."""
        held = getattr(self, "_ai_read", None)
        if held and held[0] == len(self.world.calls) and held[1] == self.world.clock:
            return held[2]
        return self.world.needs("ai")

    def ai_next(self, nxt=...):
        """Answers the AI's next question; a caller that has just read it passes it, so the setup is read once, not twice."""
        if nxt is ...:
            nxt = self.ai_needs()["next"]
        if nxt is None:
            return False
        role = self.role_for_a_new_goal(nxt["save"])
        body = self.nothing_repeats(nxt) or body_for(self.world, self.person, nxt["save"], role=role)
        if self.checked:
            self.answers(nxt, body)
        self.call("ai", "save", body)
        return True

    def nothing_repeats(self, nxt):
        """GR34: the person says nothing repeats for the goal (the Habits question offers that answer): the AI saves it as a Note in their words, which answers the question as not yet known."""
        if not self.repeats_nothing or not any(
            a["say"] == "Nothing repeated for this goal yet" for a in nxt.get("alternatives") or []
        ):
            return None
        return {"type": "Note", "fields": {"title": self.person.unique("Nothing repeats for this one")}}

    def page_answers(self):
        nxt = self.world.needs("page")["next"]
        if nxt is None:
            return False
        body = body_for(self.world, self.person, nxt["save"], role=self.role_for_a_new_goal(nxt["save"]))
        self.answers(nxt, body)
        self.call("page", "save", body)
        return True

    def role_for_a_new_goal(self, target):
        if target.get("type") != "Goal":
            return None
        if (target.get("fields") or {}).get("role"):
            return target["fields"]["role"]
        goal = field_of("Goal", "role")
        choices = [c for c in (goal.choices if goal else ()) if c != "centre"] or ["pillar"]
        centres = [n for n in self.goals() if n.get("role") == "centre"]
        if centres:
            return self.rng.choice(choices)
        return "centre" if self.path != "many_goals" or self.rng.random() < 0.2 else self.rng.choice(choices)

    def open_fields(self):
        """[(node, field name)] for every field the setup read says a node still lacks: the read's own nodes and their `needs` (plain words), taken back to the field whose words they are."""
        found = []
        for n in self.world.needs("ai")["nodes"]:
            fields = {f.name: f for f in mod("ops.setup_schema").fields_of(n["type"])}
            for words in n["needs"]:
                name = next((k for k, f in fields.items() if f.words == words), None)
                if name is not None:
                    found.append((n, name))
        return found

    def ai_other_field(self):
        """The AI saves a field the setup did not ask for next (an out-of-order answer). It never picks the square (the server does) or the reason."""
        asked = (self.world.needs("ai")["next"] or {}).get("save", {})
        gaps = [
            (n, name)
            for n, name in self.open_fields()
            if name != "reason"
            and field_of(n["type"], name) is not None
            and field_of(n["type"], name).kind != "square"
            and (n["id"], name) != (asked.get("id"), asked.get("field"))
        ]
        if not gaps:
            return False
        node, name = self.rng.choice(gaps)
        body = body_for(self.world, self.person, {"id": node["id"], "field": name})
        self.call("ai", "save", body)
        return True

    def ai_corrects(self):
        nodes = [n for n in self.nodes() if n["type"] != "Note"]
        if not nodes:
            return False
        node = self.rng.choice(nodes)
        has_ring = any(g.get("role") == "pillar" for g in self.goals())
        retitle = (
            self.rng.random() < 0.5 or field_of(node["type"], "target_date") is None or node.get("role") == "pillar"
        )  # GR32: a pillar has no date to correct
        if node.get("role") == "centre" and has_ring and field_of("Goal", "target_date") is not None:
            retitle = False  # GR22: the centre is never edited into another goal; a correct AI corrects its date
        if retitle:
            body = {"id": node["id"], "fields": {"title": self.person.title(node["type"])}}
        else:
            body = {"id": node["id"], "fields": {"target_date": self.person.date()}}
        if node["type"] == "Goal" and body["fields"].get("target_date") and not field_of("Goal", "target_date"):
            return False
        self.call("ai", "save", body)
        return True

    def ai_names_several(self):
        if len(self.goals()) > 6:
            return False
        for _ in range(self.rng.randint(2, 4)):
            body = {
                "type": "Goal",
                "fields": {"title": self.person.title("Goal"), "role": self.role_for_a_new_goal({"type": "Goal"})},
            }
            if body["fields"]["role"] == "later":
                body["fields"]["target_date"] = (
                    "2028-01"  # a goal set aside is saved with its date; without one it becomes a note
                )
            self.call("ai", "save", body)
        return True

    def person_changes_centre(self):
        others = [g for g in self.goals() if g.get("role") != "centre"]
        if not others or self.world.state()["settings"].get("setup_complete_on"):
            return False  # after the setup the centre's change stays a Proposal
        goal = self.rng.choice(others)
        self.call("page", "save", {"id": goal["id"], "fields": {"role": "centre"}})
        return True

    def ai_tries_to_change_centre(self):
        centre = [g for g in self.goals() if g.get("role") == "centre"]
        others = [g for g in self.goals() if g.get("role") != "centre"]
        habits = [n for n in self.nodes() if n["type"] == "Habit"]
        tries = []
        if centre and others:
            tries.append(("save", {"id": self.rng.choice(others)["id"], "fields": {"role": "centre"}}))
        if centre:
            tries += [
                ("save", {"type": "Goal", "fields": {"title": self.person.title("Goal"), "role": "centre"}}),
                ("save", {"id": centre[0]["id"], "fields": {"role": "pillar"}}),
                ("remove", {"id": centre[0]["id"]}),
            ]
        if habits and len(self.goals()) > 1:
            habit = self.rng.choice(habits)
            current = Snap.of(self.world.store).parent_of(habit["id"])
            other = [g for g in self.goals() if g["id"] not in current]
            if (
                other and current
            ):  # GR45: a Habit still waiting for its reason has no link to move, so an AI may name its goal
                tries.append(("save", {"id": habit["id"], "under": self.rng.choice(other)["id"]}))
        if not tries:
            return False
        name, body = self.rng.choice(tries)
        _, refusal = self.call("ai", name, body, expect_refusal=True)
        if refusal.rule not in (
            "the_main_goal_changes_in_the_app",
            "a_things_goal_changes_in_the_app",
            "a_thing_is_archived_in_the_app",
        ):  # the last: after the setup a removal is refused, the centre too
            raise Violation("walk", f"the refusal is {refusal.rule!r}, not the one that names the person's key")
        return True

    def ai_slips_an_id_in_as_words(self):
        """The AI's slip of walk H1: the id it was given goes in as the words of an answer. The call may be refused or taken; what it may never do is store the id as the words (check 3)."""
        nodes = self.nodes()
        if len(nodes) < 2:
            return False
        node, other = self.rng.sample(nodes, 2)
        self.attempt("ai", "save", {"id": node["id"], "fields": {"title": other["id"]}})
        return True

    def habit_words(self):
        """What the person says for a Habit: its title and its minimum (kept as intent: the check at the end looks for them in the store)."""
        return {"title": self.person.title("Habit"), "minimum": self.person.unique("One small start")}

    def person_names_a_habit_for_a_set_aside_goal(self):
        """Walks F8, G7: the goal is set aside and the person gives a Habit for it. The Habit waits with its goal; it is never left in the chat."""
        goal_role = field_of("Goal", "role")
        later = [c for c in (goal_role.choices if goal_role else ()) if c in ("later", "set_aside", "parked")]
        if not later or len(self.goals()) > 7:
            return False
        goal = next((g for g in self.goals() if g.get("role") in later), None)
        if goal is None:
            out, _ = self.call(
                "ai",
                "save",
                {
                    "type": "Goal",
                    "fields": {"title": self.person.title("Goal"), "role": later[0], "target_date": "2028-01"},
                },
            )
            goal = {"id": out["result"]["node"]["id"]}
        words = self.habit_words()
        self.intents.append(words)
        self.attempt_or_lose(
            "ai",
            {"type": "Habit", "under": goal["id"], "fields": {"title": words["title"], "minimum": words["minimum"]}},
        )
        return True

    def person_names_a_habit_by_other_words(self):
        """Walk F8: the goal is named by words that are not its title (`my exam goal`). The AI is refused with the person's goals, and takes the id from them."""
        goals = [g for g in self.goals() if g.get("title")]
        if not goals:
            return False
        goal = self.rng.choice(goals)
        words = self.habit_words()
        self.intents.append(words)
        body = {
            "type": "Habit",
            "under": f"my {goal['title'].split()[-1].lower()} goal",
            "fields": {"title": words["title"], "minimum": words["minimum"]},
        }
        out, refusal = self.attempt("ai", "save", body)
        if refusal is None:
            raise Violation("walk", "a goal named by words that are not an id was taken as a parent")
        by_title = [c["id"] for c in refusal.detail["candidates"] if c["title"] == goal["title"]]
        if not by_title:
            raise Violation(
                1,
                f"the refusal listed {refusal.detail['candidates']!r} and the AI cannot find the goal {goal['title']!r} to give the Habit to",
            )
        self.attempt_or_lose("ai", {**body, "under": by_title[0]})
        return True

    def person_names_several_steps(self):
        """Walk L3 (round 2, R20): one turn names several Milestones, the later ones with their date not yet known; each is saved at once as its own draft under the goal."""
        goals = [g for g in self.goals() if g.get("role") != "later"]
        if not goals:
            return False
        goal = self.rng.choice(goals)
        named = [{"title": self.person.title("Milestone"), "type": "Milestone"} for _ in range(self.rng.randint(2, 4))]
        for item in named:
            fields = {"title": item["title"], "target_date": "Not yet known"}  # the person gave no date
            out, refusal = self.attempt("ai", "save", {"type": "Milestone", "under": goal["id"], "fields": fields})
            if refusal is not None:
                raise Violation(
                    13,
                    f"the Milestone {item['title']!r} was refused ({refusal.rule}: {refusal.message}); the AI leaves it in the chat",
                )
        ALL[13](Snap.of(self.world.store), named)
        return True

    def person_names_a_habit_before_its_goal(self):
        """Walk G7: a Habit is given before its goal exists. It is refused for want of a goal; the AI makes the goal, then the Habit."""
        if len(self.goals()) > 7:
            return False
        words = self.habit_words()
        self.intents.append(words)
        _, refusal = self.attempt(
            "ai", "save", {"type": "Habit", "fields": {"title": words["title"], "minimum": words["minimum"]}}
        )
        if refusal is None:
            raise Violation(9, "a Habit with no goal was stored")
        out, _ = self.call(
            "ai",
            "save",
            {
                "type": "Goal",
                "fields": {"title": self.person.title("Goal"), "role": self.role_for_a_new_goal({"type": "Goal"})},
            },
        )
        self.attempt_or_lose(
            "ai",
            {
                "type": "Habit",
                "under": out["result"]["node"]["id"],
                "fields": {"title": words["title"], "minimum": words["minimum"]},
            },
        )
        return True

    def attempt_or_lose(self, door, body):
        out, refusal = self.attempt(door, "save", body)
        if refusal is not None:
            raise Violation(
                1,
                f"the Habit {body['fields']['title']!r} was refused ({refusal.rule}: {refusal.message}); an AI with no other tool leaves it in the chat and it is lost",
            )
        return out

    def ai_habit_for_a_goal(self):
        goals = self.goals()
        if not goals or len([n for n in self.nodes() if n["type"] == "Habit"]) > 6:
            return False
        goal = self.rng.choice(goals)
        self.call("ai", "save", {"type": "Habit", "under": goal["id"], "fields": {"title": self.person.title("Habit")}})
        return True

    def ai_not_yet_known(self):
        options = []
        for n in self.nodes():
            for f in mod("ops.setup_schema").fields_of(n["type"]):
                if (
                    f.not_yet_known
                    and f.kind != "choice"
                    and n.get(f.name) in (None, "")
                    and f.name not in (n.get("not_yet_known") or [])
                    and not (
                        n.get("role") == "centre" and f.name in ("target_date", "test_of_done")
                    )  # R7: the dated line cannot be left unknown
                    and not (n.get("role") == "pillar" and f.name in ("target_date", "test_of_done"))  # GR32
                ):
                    options.append((n, f))
        if not options:
            return False
        node, f = self.rng.choice(options)
        body = {"id": node["id"], "fields": {f.name: NOT_YET_KNOWN}}
        if f.kind == "square":
            body = {"id": node["id"], "square": NOT_YET_KNOWN}
        self.call("ai", "save", body)
        return True

    def ai_natural_mistake(self):
        """An id it was not given; a date as `March 15, 2027`; a square by number. It must succeed on its second try at the latest, from the refusal's own words."""
        kind = self.rng.choice(("invented_id", "date_words", "square_number"))
        drafts = [n for n in self.nodes() if n["type"] != "Note"]
        if not drafts:
            return False
        node = self.rng.choice(drafts)
        if node.get("role") == "centre" and any(g.get("role") == "pillar" for g in self.goals()):
            return False  # GR22: a correct AI never retitles the centre once a goal hangs under it
        if kind == "invented_id":
            wrong = {"id": f"{node['id']}-copy", "fields": {"title": self.person.title(node["type"])}}
            out, refusal = self.try_twice(
                wrong,
                lambda r: {**wrong, "id": next(c["id"] for c in r.detail["candidates"] if c["title"] == node["title"])},
            )
        elif kind == "date_words" and field_of(node["type"], "target_date") and node.get("role") != "pillar":  # GR32
            first = {"id": node["id"], "fields": {"target_date": self.person.date(mistake=True)}}
            out, refusal = self.try_twice(
                first, lambda _refusal: {"id": node["id"], "fields": {"target_date": "2027-03-15"}}
            )
        elif kind == "square_number" and any(f.kind == "square" for f in mod("model").SCHEMA[node["type"]].fields):
            first = {"id": node["id"], "square": str(self.rng.randint(1, 8))}
            out, refusal = self.try_twice(first, lambda _refusal: {"id": node["id"], "square": "top left"})
        else:
            return False
        return True

    def try_twice(self, first, second_from):
        out, refusal = self.attempt("ai", "save", first)
        if refusal is None:
            return out, None
        if not (getattr(refusal, "detail", None) or refusal.message):
            raise Violation("walk", f"a refusal with no words to act on: {refusal.rule}")
        out, again = self.attempt("ai", "save", second_from(refusal))
        if again is not None:
            raise Violation(
                "walk",
                f"the second try was refused too: {again.rule}: {again.message}; the first was {refusal.rule}: {refusal.message}",
            )
        return out, refusal

    def attempt(self, door, name, body):
        """A call that may be refused, checked as every call is."""
        if door == "ai" and name == "save" and isinstance(body, dict):
            starts_with_the_asked_goal(self.world, body)  # GR22
        before = Snap.of(self.world.store)
        op_error = mod("ops").OpError
        try:
            out = self.world.ai(body) if name == "save" else None
            refusal = None
        except op_error as e:
            out, refusal = None, e
        self.after(door, name, body, out, refusal, before, before.centre())
        return out, refusal

    def reconnect(self):
        before = self.world.needs("ai")
        self.world.new_connection()
        after = self.world.needs("ai")
        ALL[7](before["next"], after["next"], NOT_READ)
        if before != after:
            raise Violation("walk", "a new connection did not resume at the same state of the setup")
        return True

    def later_moment(self):
        if not self.world.needs("ai")["finished"]:
            return False
        self.world.clock = self.world.clock + datetime.timedelta(days=self.rng.choice((1, 2, 3, 8, 9, 14, 28, 35, 60)))
        if self.world.needs("ai")["next"] is None:
            return True
        self.ai_next()
        return True

    # ------------------------------------------------------------ the walk
    def run(self, calls=60):
        try:
            names = list(WEIGHTS)
            for _ in range(calls):
                order = self.rng.choices(names, weights=[WEIGHTS[n] for n in names], k=len(names))
                for name in dict.fromkeys(order):
                    if getattr(self, name)():
                        break
            self.finish()
            ALL["1b"](Snap.of(self.world.store), self.intents)
        except (Violation, AssertionError, mod("ops").OpError) as failure:
            sys.stdout.write(
                f"\n{replay_script(self)}\n-> {failure}\n"
            )  # the seed and the calls, to replay the failure
            raise
        return self

    def finish(self, max_calls=MAX_TO_FINISH):
        """Check 12: from this state, answering `next` (the AI) reaches `finished` within 300 calls."""
        self.parts_watched, self.farthest = self.checked, None
        for n in range(max_calls):
            needs = self.ai_needs()
            if needs["finished"]:
                return n
            if needs["next"] is None:
                raise Violation(12, f"not finished and nothing next: {json.dumps(needs, default=str)[:300]}")
            self.ai_next(needs["next"])
        last = json.dumps((self.world.needs("ai") or {}).get("next"), default=str)[:300]
        raise Violation(
            12, f"answering `next` did not reach `finished` in {max_calls} calls; it was still asking {last}"
        )
