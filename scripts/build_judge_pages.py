"""Build the two standalone pages for a reader with a browser and no server: the setup replay and the graph underneath.

    uv run python scripts/build_judge_pages.py            writes docs/setup-replay.html and docs/graph-underneath.html
    uv run python scripts/build_judge_pages.py --check    fails when either file differs from what this build would write

Both pages are generated, never edited by hand. One invented person, Doug (`demo/doug-grid.json`), answers the setup's questions; each answer is made as a real call through the app's own operations on an
empty scratch store, and the pages show what the store gave back. The questions are read from the packaged script (`src/intendora/content/sessions.json`), and every number (what the store holds,
how many rules the script has) is counted, so a change to the script or the schema changes the pages the next time this runs, and `--check` (and a test) says so.
"""

import argparse
import json
import re
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from intendora import schema
from intendora.ops import OpError, connections, record, setup_needs, setup_save
from intendora.store import open_store

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 7, 10, 0, tzinfo=ZoneInfo("Europe/Paris"))
TEMPLATES = ROOT / "scripts" / "judge_pages"
OUT = {"replay": ROOT / "docs" / "setup-replay.html", "graph": ROOT / "docs" / "graph-underneath.html"}
KINDS = ("Goal", "Milestone", "Step", "Habit", "Note", "Quest")
# The named constraints that guard what a kind of change writes. Each name is checked against the schema below, so a renamed constraint fails the build.
RULES_NODE = ["a_node_needs_a_unique_id", "a_node_needs_a_title"]
RULES_GOAL = [*RULES_NODE, "a_goal_needs_a_role"]
RULES_LINK = ["a_link_needs_a_reason", "a_square_is_a_number", "one_node_per_position_under_a_parent"]
RULES_EVENT = [
    "an_event_needs_a_kind",
    "an_event_needs_an_actor",
    "a_command_is_recorded_once",
    "an_event_has_one_place_in_order",
]


def short(text, n=30):
    text = text.strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def words(node):
    """The fields an AI saves for a title: the short title the square shows, and the person's own words kept beside it."""
    return {
        "title": node["title"],
        **({"title_original": node["title_original"]} if node.get("title_original") else {}),
    }


def title_of(node):
    return node.get("title_original") or node["title"]


QUESTION_IDS = {
    "goal": "1.1",
    "finish": "1.4a",
    "pillar": "4.1",
    "reason": "4.3",
    "start": "4.7",
    "milestone": "5.1",
    "step": "5.6",
    "habit": "6.1",
    "days": "6.5b",
}


def script_question(key, fills):
    """The reference wording of one question, read from the packaged script; its [placeholders] filled with Doug's own words. A placeholder with no word fails the build."""
    doc = json.loads((ROOT / "src" / "intendora" / "content" / "sessions.json").read_text(encoding="utf-8"))
    for part in doc["sessions"]:
        for q in part["questions"] + [x for b in (part.get("branches") or []) for x in b["questions"]]:
            if q["id"] == QUESTION_IDS[key]:
                text = q["text"]
                for name, value in fills.items():
                    text = text.replace(f"[{name}]", value)
                if re.search(r"\[[a-z ]+\]", text):
                    raise SystemExit(f"question {key} still holds a placeholder: {text}")
                return text
    raise SystemExit(f"the script has no question {QUESTION_IDS[key]} for {key}")


class Doug:
    """What the invented person says, read from his committed grid: the grid is the single source of his words."""

    def __init__(self):
        grid = json.loads((ROOT / "demo" / "doug-grid.json").read_text(encoding="utf-8"))
        self.nodes = {n["id"]: n for n in grid["nodes"]}
        self.settings = grid["settings"]
        by_from = {}
        for link in grid["links"]:
            if link["type"] == "SUPPORTS":
                by_from.setdefault(link["to"], []).append(link)
        centre = next(n for n in grid["nodes"] if n["type"] == "Goal" and n.get("role") != "pillar")
        self.main = centre
        links = sorted(
            (link for link in by_from[centre["id"]] if self.nodes[link["from"]].get("role") == "pillar"),
            key=lambda link: link["position"],
        )
        self.pillars = [(self.nodes[link["from"]], link["reason"]) for link in links[:3]]
        first = self.pillars[0][0]
        self.milestone = next(
            self.nodes[link["from"]] for link in by_from[first["id"]] if self.nodes[link["from"]]["type"] == "Milestone"
        )
        self.step = next(
            self.nodes[link["from"]]
            for link in by_from[self.milestone["id"]]
            if self.nodes[link["from"]]["type"] == "Step"
        )
        self.steps_under_milestone = len(by_from[self.milestone["id"]])
        habit_links = [
            (self.nodes[link["from"]], link["to"])
            for pid in (p[0]["id"] for p in self.pillars)
            for link in by_from.get(pid, [])
            if self.nodes[link["from"]]["type"] == "Habit"
        ]
        self.habit, self.habit_pillar = habit_links[
            0
        ]  # the first Habit one of the three pillars holds, under the pillar the grid puts it under
        self.start = self.settings["start_goal"]
        assert self.start == first["id"], "the demo's start goal is its first pillar"


class Run:
    """One empty store and one approved AI; every call goes through the app's own operations and is written down."""

    def __init__(self, path):
        self.store = open_store(str(path))
        schema.ensure(self.store)
        made = connections.connect_ai(
            self.store, {"name": "ChatGPT", "read_only": False}, actor="person", via="web", now=NOW
        )["result"]["connection"]
        slug = made.get("slug") or connections.slug_of("ChatGPT")
        self.ai = {"actor": f"agent:{slug}", "via": f"ai:{made['id']}", "connection": made["id"]}
        self.page = {"actor": "person", "via": "web"}
        self.names = {}  # the store's own id -> the demo grid's id, so a page names things as the grid does

    def close(self):
        self.store.close()

    def snapshot(self):
        nodes = {}
        for r in self.store.query(
            "MATCH (n) WHERE n:Goal OR n:Milestone OR n:Step OR n:Habit OR n:Note OR n:Quest RETURN labels(n) AS labels, properties(n) AS p"
        ):
            kind = next(x for x in r["labels"] if x in KINDS)
            nodes[r["p"]["id"]] = {**r["p"], "type": kind}
        links = {}
        for r in self.store.query("MATCH (a)-[r:SUPPORTS]->(b) RETURN a.id AS f, b.id AS t, properties(r) AS p"):
            links[(r["f"], r["t"])] = dict(r["p"])
        events = self.store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
        return {"nodes": nodes, "links": links, "events": events}

    def next_say(self, who="ai"):
        out = setup_needs.read(self.store, self.ai if who == "ai" else self.page, now=NOW)
        return (out.get("next") or {}).get("say"), out

    def save(self, body, who="ai"):
        try:
            return setup_save.save(self.store, body, now=NOW, **(self.ai if who == "ai" else self.page)), None
        except OpError as refusal:
            return None, {"rule": refusal.rule, "message": refusal.message}


def tidy(value, names):
    """The store's ids replaced by the grid's, in anything that is shown."""
    text = json.dumps(value, ensure_ascii=False)
    for real in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<![\w-]){re.escape(real)}(?![\w-])", names[real], text)
    return json.loads(text)


def ai_line(spec, habit_title):
    """What the AI asks at a step: the script's own wording of that question."""
    if not spec.get("q"):
        return None
    text = script_question(*spec["q"])
    return f"For {habit_title}: {text}" if spec["q"][0] == "days" else text


def run_setup(tmp):
    doug = Doug()
    run = Run(tmp / "scratch-store")
    steps, graph = [], []
    first_say, _ = run.next_say()
    ask = first_say
    steps.append(
        {
            "caption": "The store, not the AI, decides the next question.",
            "ai": None,
            "me": "Set up my Intendora",
            "call": {"tool": "read_setup", "kind": "where the setup stands", "value": None, "under": None},
            "store": "It gives the AI the first question.",
            "nextq": ask,
            "counts": counts(run.snapshot()),
            "view": "overview",
            "new": None,
            "refused": None,
            "raw": {"call": {"tool": "read_setup", "arguments": {}}, "store_answered": {"next_question": ask}},
        }
    )

    def do(spec):
        before = run.snapshot()
        body = spec["body"](run) if callable(spec["body"]) else spec["body"]
        if spec.get("record"):
            try:
                out = record.record_event(run.store, body, now=NOW, **run.page)
                refused = None
            except OpError as refusal:
                out, refused = None, {"rule": refusal.rule, "message": refusal.message}
        else:
            out, refused = run.save(body)
        after = run.snapshot()
        if spec.get("grid_id"):
            made = [
                i
                for i in after["nodes"]
                if i not in before["nodes"] and after["nodes"][i]["title"] == body["fields"]["title"]
            ]
            if len(made) != 1:
                raise SystemExit(
                    f"the call should have made one node titled {body['fields']['title']!r}, it made {len(made)}"
                )
            run.names[made[0]] = spec["grid_id"]
        # the store's answer is what `result.saved` and `next.say` hold: the wording is the store's own
        result = (out or {}).get("result") or {}
        saved_line = result.get("saved") or (result.get("recorded") if isinstance(result, dict) else None)
        steps_entry = {
            "caption": spec["caption"],
            "ai": ai_line(spec, title_of(doug.habit)),
            "me": spec["me"],
            "call": spec["call"],
            "store": spec["store"](after) if callable(spec["store"]) else spec["store"],
            "nextq": None,
            "counts": counts(after),
            "view": spec["view"],
            "new": spec["new"](run, after) if callable(spec["new"]) else spec["new"],
            "refused": refused,
            "raw": {
                "call": {"tool": spec["call"]["tool"], "arguments": body},
                "store_answered": {"refused": refused}
                if refused
                else ({"saved": saved_line} if not spec.get("record") else {"recorded": "a done on the step"}),
            },
        }
        steps.append(steps_entry)
        graph.append({"spec": spec, "before": before, "after": after, "refused": refused, "body": body, "out": out})
        return after

    def ids_of(after, title):
        return next(i for i, n in after["nodes"].items() if n["title"] == title)

    main_title = doug.main["title"]
    p1, p2, p3 = doug.pillars

    def pos_of(after, real):
        link = next(v for (f, t), v in after["links"].items() if f == real)
        return link.get("position")

    def new_of(kind, grid_id):
        def f(run_, after):
            real = next(i for i, g in run_.names.items() if g == grid_id)
            out = {"kind": kind, "id": grid_id}
            if kind == "goal":
                out["role"] = "centre"
            else:
                out["pos"] = pos_of(after, real)
            if kind in ("milestone", "habit"):
                parent_real = next(t for (f, t) in after["links"] if f == real)
                out["parent"] = run_.names[parent_real]
                out["ppos"] = pos_of(after, parent_real)
            return out

        return f

    do(
        {
            "body": {"type": "Goal", "fields": {"role": "centre", "title": main_title}},
            "grid_id": doug.main["id"],
            "caption": "Doug's own words are saved as the main goal, exactly as typed.",
            "q": ("goal", {}),
            "me": main_title,
            "call": {"tool": "save", "kind": "the main goal", "value": short(main_title), "under": None},
            "store": "Saved.",
            "view": "overview",
            "new": new_of("goal", doug.main["id"]),
        }
    )
    main_real = next(real for real, g in run.names.items() if g == doug.main["id"])
    do(
        {
            "body": {"id": main_real, "fields": {"test_of_done": doug.main["test_of_done"]}},
            "caption": "The store wants a finish line someone else could check.",
            "q": ("finish", {}),
            "me": doug.main["test_of_done"],
            "call": {
                "tool": "save",
                "kind": "the finish line",
                "value": short(doug.main["test_of_done"]),
                "under": None,
            },
            "store": "Saved on the main goal.",
            "view": "overview",
            "new": {"kind": "mark", "id": doug.main["id"]},
        }
    )
    do(
        {
            "body": {"type": "Goal", "fields": {"role": "pillar", **words(p1[0])}},
            "grid_id": p1[0]["id"],
            "caption": "A pillar is saved under the main goal and takes its place on the grid.",
            "q": ("pillar", {}),
            "me": title_of(p1[0]),
            "call": {"tool": "save", "kind": "a pillar", "value": short(title_of(p1[0])), "under": "the main goal"},
            "store": "Saved.",
            "view": "overview",
            "new": new_of("pillar", p1[0]["id"]),
        }
    )
    p1_real = next(real for real, g in run.names.items() if g == p1[0]["id"])
    do(
        {
            "body": {"id": p1_real, "reason": p1[1]},
            "caption": "Its reason is kept on the link between the two, in Doug's words.",
            "q": ("reason", {"centre goal": main_title}),
            "me": p1[1],
            "call": {"tool": "save", "kind": "a reason", "value": short(p1[1]), "under": "that link"},
            "store": "Saved on the link.",
            "view": "overview",
            "new": lambda _run, after: {
                "kind": "reason",
                "id": p1[0]["id"],
                "pos": pos_of(after, p1_real),
                "text": p1[1],
            },
        }
    )
    for pillar, caption in (
        (p2, "Doug names a second pillar; the AI saves it with its reason in one call."),
        (p3, "A third. Each pillar gets its own place around the main goal."),
    ):
        do(
            {
                "body": {"type": "Goal", "fields": {"role": "pillar", **words(pillar[0])}, "reason": pillar[1]},
                "grid_id": pillar[0]["id"],
                "caption": caption,
                "me": f"{title_of(pillar[0])}. {pillar[1]}",
                "call": {
                    "tool": "save",
                    "kind": "a pillar, with its reason",
                    "value": short(title_of(pillar[0])),
                    "under": "the main goal",
                },
                "store": "Saved.",
                "view": "overview",
                "new": new_of("pillar", pillar[0]["id"]),
            }
        )
    do(
        {
            "skip_graph": True,
            "body": {"id": "settings", "fields": {"start_goal": p1_real}},
            "caption": "Doug picks where to start. The view goes into that pillar's own block.",
            "q": ("start", {}),
            "me": title_of(p1[0]),
            "call": {"tool": "save", "kind": "where to start", "value": short(title_of(p1[0])), "under": None},
            "store": "Saved.",
            "view": f"pillar:{p1[0]['id']}",
            "new": {"kind": "view", "id": p1[0]["id"]},
        }
    )
    m = doug.milestone
    do(
        {
            "body": {"type": "Milestone", "fields": words(m), "under": p1_real},
            "grid_id": m["id"],
            "caption": "A milestone goes in the pillar's block, with a folded corner.",
            "q": ("milestone", {"pillar": title_of(p1[0])}),
            "me": title_of(m),
            "call": {"tool": "save", "kind": "a milestone", "value": short(title_of(m)), "under": title_of(p1[0])},
            "store": "Saved.",
            "view": f"pillar:{p1[0]['id']}",
            "new": new_of("milestone", m["id"]),
        }
    )
    m_real = next(real for real, g in run.names.items() if g == m["id"])
    st = doug.step
    do(
        {
            "body": {"type": "Step", "fields": words(st), "under": m_real},
            "grid_id": st["id"],
            "caption": "A milestone has a block of its own. The first step goes there.",
            "q": ("step", {}),
            "me": title_of(st),
            "call": {"tool": "save", "kind": "a step", "value": short(title_of(st)), "under": title_of(m)},
            "store": "Saved.",
            "view": "milestone",
            "new": new_of("step", st["id"]),
        }
    )
    st_real = next(real for real, g in run.names.items() if g == st["id"])
    hb = doug.habit
    hp_real = next(real for real, g in run.names.items() if g == doug.habit_pillar)
    hp_title = title_of(doug.nodes[doug.habit_pillar])
    hview = f"pillar:{doug.habit_pillar}"
    do(
        {
            "body": {"type": "Habit", "fields": words(hb), "under": hp_real},
            "grid_id": hb["id"],
            "caption": f"A habit goes in a pillar's block, with a dashed edge. Doug puts this one under {hp_title}.",
            "q": ("habit", {}),
            "me": title_of(hb),
            "call": {"tool": "save", "kind": "a habit", "value": short(title_of(hb)), "under": hp_title},
            "store": "Saved.",
            "view": hview,
            "new": new_of("habit", hb["id"]),
        }
    )
    hb_real = next(real for real, g in run.names.items() if g == hb["id"])
    cue = hb.get("cue") or hb.get("minimum") or ""
    refused_step = do(
        {
            "body": {"id": hb_real, "fields": {"schedule": {"kind": "daily"}}},
            "caption": "The store refused: a schedule needs days of the week, or daily.",
            "q": ("days", {}),
            "me": f"Every evening at 7, at my desk. {cue}".strip(),
            "call": {"tool": "save", "kind": "its schedule", "value": "kind: daily", "under": None},
            "store": "Refused.",
            "view": hview,
            "new": {"kind": "sched", "id": hb["id"], "ok": False},
        }
    )
    if graph[-1]["refused"]:
        do(
            {
                "body": {"id": hb_real, "fields": {"schedule": "daily"}},
                "caption": "The AI tries again, with the word daily. The store accepts.",
                "me": "",
                "call": {"tool": "save", "kind": "its schedule", "value": "daily", "under": None},
                "store": "Saved.",
                "view": hview,
                "new": {"kind": "sched", "id": hb["id"], "ok": True},
            }
        )
    else:  # the store took the first form: say what happened, nothing more
        steps[-1]["caption"] = "The store accepts the schedule."
        steps[-1]["store"] = "Saved."
        steps[-1]["new"] = {"kind": "sched", "id": hb["id"], "ok": True}
    del refused_step
    do(
        {
            "body": {"kind": "done", "node_id": st_real, "idempotency_key": "judge-page-1"},
            "record": True,
            "caption": "Next day: Doug says the step is done. The store records it and the square rises.",
            "me": f"Done: {title_of(st)}",
            "call": {"tool": "record_event", "kind": "a done", "value": short(title_of(st)), "under": None},
            "store": lambda after: f"Recorded. {after['events']} event held.",
            "view": "milestone",
            "new": {"kind": "done", "id": st["id"]},
        }
    )
    steps.append(
        {
            "caption": "What you just saw, and what to do next.",
            "ai": None,
            "me": None,
            "call": {"tool": "", "kind": "", "value": None, "under": None},
            "store": "",
            "nextq": None,
            "counts": counts(run.snapshot()),
            "view": "overview",
            "new": None,
            "refused": None,
            "raw": {},
            "close": True,
        }
    )
    # the first step shows the first question; later steps show the question just asked, so no step repeats it
    final = run.snapshot()
    names = dict(run.names)
    graph_steps = graph_page(graph, names)
    run.close()
    return doug, tidy(steps, names), graph_steps, final, names


def counts(snap):
    return {"things": len(snap["nodes"]), "links": len(snap["links"]), "events": snap["events"]}


KIND_WORD = {
    "Goal": "Pillar",
    "Milestone": "Milestone",
    "Step": "Step",
    "Habit": "Habit",
    "Quest": "Quest",
    "Note": "Note",
}


def kind_of(node):
    if node["type"] == "Goal":
        return "Main goal" if node.get("role") == "centre" else "Pillar"
    return KIND_WORD[node["type"]]


def graph_page(graph, names):
    out = []
    for g in graph:
        if g["spec"].get("skip_graph"):
            continue  # a setting is not a thing in the plan
        spec, before, after, body = g["spec"], g["before"], g["after"], g["body"]
        base = {
            "caption": spec["caption"],
            "said": short(spec["me"] or spec["call"]["value"] or "", 56),
            "call": f"{spec['call']['tool']} · {spec['call']['kind']}",
        }
        if spec.get("record"):
            ev = after["nodes"]
            target = ev[body["node_id"]]
            hero = {
                "type": "event",
                "event": {
                    "seq": str(after["events"]),
                    "kind": "done",
                    "actor": "the person",
                    "day": NOW.date().isoformat(),
                },
                "target": {"kind": kind_of(target), "title": target["title"]},
                "link": {"name": "ON", "word": "is about"},
            }
            rules = RULES_EVENT
            note = None
        elif g["refused"]:
            hero = {
                "type": "refuse",
                "rule": g["refused"]["rule"],
                "message": g["refused"]["message"],
                "asked": 'schedule: {kind: "daily"}',
            }
            rules = []
            note = "This is the setup's own rule, not a Relate constraint. Relate's constraints refuse by name in the same way."
        else:
            new_ids = [i for i in after["nodes"] if i not in before["nodes"]]
            changed = [i for i in after["nodes"] if i in before["nodes"] and after["nodes"][i] != before["nodes"][i]]
            link_changed = [
                k for k in after["links"] if k in before["links"] and after["links"][k] != before["links"][k]
            ]
            new_links = [k for k in after["links"] if k not in before["links"]]
            note = None
            if new_ids:
                node = after["nodes"][new_ids[0]]
                link = next((v for (f, t), v in after["links"].items() if f == new_ids[0]), None)
                if link is None:
                    hero = {
                        "type": "node",
                        "child": {"kind": kind_of(node), "title": node["title"], "id": new_ids[0]},
                        "props": [f"role: {node['role']}"] if node.get("role") else [],
                    }
                    rules = RULES_GOAL
                else:
                    parent = after["nodes"][next(t for (f, t) in after["links"] if f == new_ids[0])]
                    hero = {
                        "type": "add",
                        "child": {"kind": kind_of(node), "title": node["title"], "id": new_ids[0]},
                        "link": {
                            "name": "SUPPORTS",
                            "word": "supports",
                            "reason": link.get("reason") or "",
                            "square": link.get("position"),
                        },
                        "parent": {
                            "kind": None,
                            "title": "Main goal" if parent.get("role") == "centre" else parent["title"],
                        },
                    }
                    rules = (RULES_GOAL if node["type"] == "Goal" else RULES_NODE) + RULES_LINK
                    if len(new_links) != 1:
                        raise SystemExit(f"a new node came with {len(new_links)} links")
            elif (
                link_changed
                and not [c for c in changed if set(after["nodes"][c]) - {"rev"} != set()]
                or (link_changed and "reason" in body)
            ):
                f, t = link_changed[0]
                child, parent = after["nodes"][f], after["nodes"][t]
                hero = {
                    "type": "linkedit",
                    "child": {"kind": kind_of(child), "title": child["title"]},
                    "parent": {"title": "Main goal" if parent.get("role") == "centre" else parent["title"]},
                    "link": {
                        "name": "SUPPORTS",
                        "word": "supports",
                        "square": after["links"][(f, t)].get("position"),
                        "before": before["links"][(f, t)].get("reason") or "(empty)",
                        "after": after["links"][(f, t)].get("reason"),
                    },
                }
                rules = ["a_link_needs_a_reason"]
            else:
                node_id = changed[0]
                b, a = before["nodes"][node_id], after["nodes"][node_id]
                field = next(k for k in a if k not in ("rev", "updated_at") and a.get(k) != b.get(k))
                shown = a[field]
                if isinstance(shown, dict) and shown.get("kind") == "daily":
                    shown = "daily"
                hero = {
                    "type": "edit",
                    "target": {"kind": kind_of(a), "title": a["title"]},
                    "field": field,
                    "before": b.get(field) or "(empty)",
                    "after": shown,
                    "rev": [b.get("rev"), a.get("rev")],
                }
                rules = []
                note = (
                    "No named constraint guards this field. The setup's own rule asks for it: a finish line cannot be left as Not yet known."
                    if field == "test_of_done"
                    else "No named constraint guards this field; the setup's own rule accepted the word daily."
                )
        known = {d.split(" ")[2] for d in schema.DDL if d.startswith("CREATE CONSTRAINT")}
        missing = [r for r in rules if r not in known]
        if missing:
            raise SystemExit(f"constraints the page names but the schema does not declare: {missing}")
        tree = []
        for i, n in after["nodes"].items():
            link = next(((t, v) for (f, t), v in after["links"].items() if f == i), None)
            tree.append(
                {
                    "id": i,
                    "kind": kind_of(n),
                    "title": n["title"],
                    "parent": link[0] if link else None,
                    "pos": link[1].get("position") if link else None,
                }
            )
        raw_changed = {
            "new_nodes": [
                {
                    "id": i,
                    "type": after["nodes"][i]["type"],
                    "title": after["nodes"][i]["title"],
                    "role": after["nodes"][i].get("role"),
                }
                for i in after["nodes"]
                if i not in before["nodes"]
            ],
            "new_links": [
                {"from": f, "to": t, "reason": v.get("reason") or "", "position": v.get("position")}
                for (f, t), v in after["links"].items()
                if (f, t) not in before["links"]
            ],
            "fields": [
                {
                    "id": i,
                    "title": after["nodes"][i]["title"],
                    "changed": {
                        k: [before["nodes"][i].get(k), after["nodes"][i].get(k)]
                        for k in after["nodes"][i]
                        if k != "updated_at" and before["nodes"][i].get(k) != after["nodes"][i].get(k)
                    },
                }
                for i in after["nodes"]
                if i in before["nodes"] and after["nodes"][i] != before["nodes"][i]
            ],
            "link_fields": [
                {
                    "from": f,
                    "to": t,
                    "changed": {
                        k: [before["links"][(f, t)].get(k), after["links"][(f, t)].get(k)]
                        for k in after["links"][(f, t)]
                        if before["links"][(f, t)].get(k) != after["links"][(f, t)].get(k)
                    },
                }
                for (f, t) in after["links"]
                if (f, t) in before["links"] and after["links"][(f, t)] != before["links"][(f, t)]
            ],
            "refused": g["refused"],
        }
        out.append(
            {
                **base,
                "hero": hero,
                "before": counts(before),
                "after": counts(after),
                "rules": rules,
                "rules_note": note,
                "tree": tree,
                "raw": {"call": {"tool": spec["call"]["tool"], "arguments": body}, "changed": raw_changed},
            }
        )
    return {"steps": tidy(out, names)}


def icons_for(doug):
    src = (ROOT / "src" / "intendora" / "web" / "static" / "js" / "icons.js").read_text(encoding="utf-8")
    wanted = {"target", "flag-pennant", "arrow-fat-line-right", "repeat", "check"} | {
        p[0]["icon"] for p in doug.pillars
    }
    found = {}
    for name in sorted(wanted):
        m = re.search(rf"^\s*'{re.escape(name)}': '(.*)',?$", src, re.M)
        if not m:
            raise SystemExit(f"icon {name} is not in icons.js")
        found[name] = m.group(1).replace("\\'", "'")
    return found


def build():
    tmp = Path(tempfile.mkdtemp(prefix="judge-pages-"))
    try:
        doug, replay_steps, graph_data, final, names = run_setup(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    script = json.loads((ROOT / "src" / "intendora" / "content" / "sessions.json").read_text(encoding="utf-8"))
    ids = {n["id"]: n for n in [doug.main, *[p[0] for p in doug.pillars], doug.milestone, doug.step, doug.habit]}
    titles = {i: title_of(n) for i, n in ids.items()}
    tile = {}
    for i, n in ids.items():
        entry = {"t": n["title"]}
        if n["type"] == "Milestone":
            entry["by"] = datetime.fromisoformat(n["target_date"]).strftime("By %-d %b")
            entry["ct"] = f"0/{doug.steps_under_milestone}"
        if n["type"] == "Habit":
            entry["ct"] = "0/1"
        tile[i] = entry

    def j(value):
        return json.dumps(value, ensure_ascii=False)

    replay = (TEMPLATES / "replay.html.tpl").read_text(encoding="utf-8")
    for token, value in (
        ("@@DATA@@", j({"steps": replay_steps})),
        ("@@TITLES@@", j(titles)),
        ("@@PILLAR_ICON@@", j({p[0]["id"]: p[0]["icon"] for p in doug.pillars})),
        ("@@TILE@@", j(tile)),
        ("@@ICONS@@", j(icons_for(doug))),
        ("@@P1@@", j(doug.pillars[0][0]["id"])),
        ("@@M1@@", j(doug.milestone["id"])),
        ("@@VERSION@@", str(script["version"])),
    ):
        replay = replay.replace(token, value)
    graph = (TEMPLATES / "graph.html.tpl").read_text(encoding="utf-8").replace("@@DATA@@", j(graph_data))
    return {"replay": replay, "graph": graph}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="fail when a page differs from what this build would write")
    args = ap.parse_args(argv)
    pages = build()
    for key, text in pages.items():
        if args.check:
            if not OUT[key].exists() or OUT[key].read_text(encoding="utf-8") != text:
                print(
                    f"{OUT[key].relative_to(ROOT)} is not what the build writes: run uv run python scripts/build_judge_pages.py",
                    file=sys.stderr,
                )
                return 1
        else:
            OUT[key].write_text(text, encoding="utf-8")
            print(f"wrote {OUT[key].relative_to(ROOT)} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
