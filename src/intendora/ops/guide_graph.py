"""The guide as a graph in the store. The graph is the source; a file is an export.

`seed(tx, script)` writes the packaged script once (a second call finds the guide and writes nothing). `load(query)` builds the
script dict back from the graph, `export(query)` writes it as JSON, and `edit(...)` changes one text field of a question or part
and records who, when and why. Every item keeps its own fields as properties (a list or a record as `j_<field>` JSON) and its field
order in `order_json`, so `load(seed(x)) == x` holds field for field; the edges (order, needs, then, uses...) are written from the
same fields and are what a reader walks. The condition evaluator stays Python code, reading the loaded dict.
"""

import hashlib
import json
import logging

from intendora import content
from intendora import queries as q
from intendora.ops import Invalid, NotFound, ids
from intendora.ops.context import context_for
from intendora.ops.events import to_json
from intendora.queries import guide as gq

GUIDE_KEY = "guide"
# top-level script keys that become nodes; every other key stays on the Guide node
_LISTS = {"sessions": "GuidePart", "moments": "GuideMoment", "methods": "GuideMethod", "starting_points": "StartingPoint", "paths": "Path"}  # fmt: skip
_SCALAR = (str, bool, int, float)


def canonical(script):
    """The one text a script is exported as: field order kept, two-space indent, the person's characters kept, one final newline."""
    return json.dumps(script, indent=2, ensure_ascii=False) + "\n"


def digest(script):
    return hashlib.sha256(canonical(script).encode("utf-8")).hexdigest()


def _encode(item, key, skip=()):
    """`{key, order_json, <scalar>, j_<other>}` for one item; the fields in `skip` are children kept as edges."""
    if item.get("key", key) != key or "order_json" in item:
        raise ValueError("a guide item may not carry the field 'order_json', nor a 'key' other than its own")
    props = {"key": key, "order_json": json.dumps(list(item), ensure_ascii=False)}
    for field, value in item.items():
        if field in skip:
            continue
        if isinstance(value, _SCALAR):
            props[field] = value
        else:
            props[f"j_{field}"] = json.dumps(value, ensure_ascii=False)
    return props


def _decode(props, children=None):
    out = {}
    for field in json.loads(props["order_json"]):
        if children is not None and field in children:
            out[field] = children[field]
        elif field in props:
            out[field] = props[field]
        else:
            out[field] = json.loads(props[f"j_{field}"])
    return out


class _Plan:
    """The rows and edges a script becomes, before anything is written."""

    def __init__(self):
        self.rows = {label: [] for label in gq.GUIDE_CREATE_BY_LABEL}
        self.edges = {key: [] for key in gq.GUIDE_CREATE_EDGE}

    def edge(self, a_label, edge, b_label, a, b, **props):
        self.edges[f"{a_label}.{edge}.{b_label}"].append({"a": a, "b": b, "props": props})


def _layout(part, index):
    """`(sequence, branches)`: a static port of `onboarding_map.ordered()` (the app's `setup_order._ordered`, without a run's facts).

    `sequence` is the part's own questions followed by the ones it asks also (those belong to other parts: only an ASKS edge is made).
    Each branch is `{anchor, first, ids, rejoin, when, label}`: a detour (`when` names a question it replaces) is drawn right after that
    question; another branch goes before the first question asked once per thing; a branch that only skips questions has no ids and its
    conditional edge jumps past them. `rejoin` is where the branch ends, None when the part does.
    """
    seq = [q["id"] for q in part["questions"]]
    for qid in (part.get("asks_also") or {}).get("questions") or []:
        if qid in index and qid not in seq:
            seq.append(qid)
    out = []
    for branch in part.get("branches") or []:
        ids = [q["id"] for q in branch.get("questions", [])]
        when = branch.get("when") or {}
        replaced = [seq.index(i) for i in branch.get("replaces_questions") or [] if i in seq]
        skipped = [seq.index(i) for i in branch.get("skips_questions") or [] if i in seq]
        if replaced and set(when) == {"question", "equals"} and when["question"] in seq:
            anchor, rejoin_at = when["question"], max(replaced) + 1
        elif skipped:
            anchor, rejoin_at = seq[max(min(skipped) - 1, 0)], max(skipped) + 1
        else:
            at = next((i for i, q in enumerate(part["questions"]) if q.get("for_each")), len(seq))
            anchor, rejoin_at = seq[max(at - 1, 0)], at
        rejoin = seq[rejoin_at] if rejoin_at < len(seq) else None
        first = ids[0] if ids else rejoin
        out.append(
            {"anchor": anchor, "first": first, "ids": ids, "rejoin": rejoin, "when": when, "label": branch["id"]}
        )
    return seq, out


def _placed(part, index):
    """`[(question dict, slot)]` for the nodes this part owns, in the order a person meets them (branches after their anchor)."""
    seq, branches = _layout(part, index)
    main = {q["id"]: q for q in part["questions"]}
    inner = {q["id"]: (q, f"branch:{b['id']}") for b in part.get("branches") or [] for q in b.get("questions", [])}
    placed = []
    for qid in seq:
        if qid in main:
            placed.append((main[qid], "main"))
        for branch in branches:
            if branch["anchor"] == qid:
                placed += [inner[i] for i in branch["ids"]]
    return placed


def _plan_parts(plan, parts, index):
    seen = set()
    for n, part in enumerate(parts):
        stored = (
            {
                **part,
                "branches": [{**b, "questions": [q["id"] for q in b.get("questions", [])]} for b in part["branches"]],
            }
            if "branches" in part
            else part
        )
        needs, given = part.get("needs") or {}, part.get("suggested_from") or {}
        facts = {  # what `next` reads of a part, as plain properties of its node (the lists beside them stay in `j_*`)
            "needs_exists": ",".join(needs.get("exists") or []),
            "scope_is": needs.get("scope_is") or "",
            "trigger": given.get("trigger") or "",
        }
        plan.rows["GuidePart"].append({**_encode(stored, part["id"], skip=("questions",)), **facts})
        plan.edge("Guide", "HAS_PART", "GuidePart", GUIDE_KEY, part["id"], order=n)
        for i, (question, slot) in enumerate(_placed(part, index)):
            if question["id"] in seen:
                raise ValueError(f"the question {question['id']} is in two parts")
            seen.add(question["id"])
            plan.rows["GuideQuestion"].append({**_encode(question, question["id"]), "slot": slot, "part": part["id"]})
            plan.edge("GuidePart", "ASKS", "GuideQuestion", part["id"], question["id"], order=i)
        seq, _ = _layout(part, index)
        owned = {q["id"] for q in part["questions"]}
        for k, qid in enumerate(
            i for i in seq if i not in owned
        ):  # asked also: owned by another part, which this part only asks it of
            plan.edge("GuidePart", "ASKS", "GuideQuestion", part["id"], qid, order=len(seq) + 100 + k)
        for kind in ("kept", "kept_same_scope"):
            for needed in (part.get("needs") or {}).get(kind, []):
                plan.edge("GuidePart", "NEEDS", "GuidePart", part["id"], needed, kind=kind, value=needed)


def _plan_captures(plan, captures):
    for capture in captures:
        plan.rows["GuideQuestion"].append({**_encode(capture, capture["id"]), "slot": "capture"})


def _plan_derived_methods(plan, script):
    """A script that names no `methods` gets one method node per guide section a part or question cites, linked from them.

    The node holds the section's key (its slug), name (its heading), the path of its source text and its first 80 words; it is not part of
    the script, so the export leaves it out. The guide text stays the one source of the method.
    """
    sections = content.guide_sections()
    headings = {
        content.heading_slug(h): h
        for h in (line[3:] for line in content.guide_body().split("\n") if line.startswith("## "))
    }
    used = []
    for part in script["sessions"]:
        questions = part["questions"]
        for slug in part.get("method") or []:
            used.append((questions[0]["id"], slug))
        for question in questions:
            used += [(question["id"], str(a).partition("#")[0]) for a in question.get("how") or []]
    for slug in dict.fromkeys(slug for _, slug in used if slug in sections):
        words = sections[slug].split("\n", 1)[-1].split()
        plan.rows["GuideMethod"].append(
            {
                "key": slug,
                "name": headings[slug],
                "guide_heading": headings[slug],
                "source": "content/guide.md",
                "text": " ".join(words[:80]),
                "derived": True,
            }
        )
    for qid, slug in dict.fromkeys(used):
        if slug in sections:
            plan.edge("GuideQuestion", "USES", "GuideMethod", qid, slug, case="any")


def _plan_moments(plan, moments, parts):
    for n, moment in enumerate(moments):
        plan.rows["GuideMoment"].append(_encode(moment, moment["id"]))
        plan.edge("Guide", "HAS_MOMENT", "GuideMoment", GUIDE_KEY, moment["id"], order=n)
        for i, part in enumerate(p for p in parts if p.get("moment") == moment["id"]):
            plan.edge("GuideMoment", "OFFERS", "GuidePart", moment["id"], part["id"], order=i)


def _method_uses(method):
    """`[(label, key, case)]` the method's `uses` names: starting points and paths (case any), and questions with their case (a path key, a flag or any)."""
    uses = method.get("uses") or {}
    out = [("StartingPoint", k, "any") for k in uses.get("starting_points", [])]
    out += [("Path", k, "any") for k in uses.get("paths", [])]
    out += [("GuideQuestion", u["question"], u.get("case", "any")) for u in uses.get("questions", [])]
    return out


def _plan_methods_and_paths(plan, script):
    for field in ("methods", "starting_points", "paths"):
        keys = [i["key"] for i in script.get(field, [])]
        if len(set(keys)) != len(keys):
            raise ValueError(f"the script's {field} repeat a key")
    for pos, point in enumerate(script.get("starting_points", [])):
        plan.rows["StartingPoint"].append({**_encode(point, point["key"]), "pos": pos})
    for pos, path in enumerate(script.get("paths", [])):
        plan.rows["Path"].append({**_encode(path, path["key"]), "pos": pos})
        plan.edge("Path", "FROM", "StartingPoint", path["key"], path["starting_point"])
        for edge, field in (("STARTS", "questions"), ("ADDS", "adds"), ("LEAVES_OUT", "leaves_out")):
            for i, qid in enumerate(path.get(field) or []):
                plan.edge("Path", edge, "GuideQuestion", path["key"], qid, order=i)
    for pos, method in enumerate(script.get("methods", [])):
        plan.rows["GuideMethod"].append({**_encode(method, method["key"]), "pos": pos})
        for label, key, case in _method_uses(method):
            plan.edge(label, "USES", "GuideMethod", key, method["key"], case=case)


def seed(tx, script):
    """Write the script as the guide graph unless the store has one already; returns True when it wrote."""
    if tx.query(gq.GUIDE_EXISTS):
        return False
    plan = _Plan()
    index = {
        q["id"]: q
        for p in script["sessions"]
        for q in [*p["questions"], *(x for b in p.get("branches") or [] for x in b.get("questions", []))]
    }
    _plan_parts(plan, script["sessions"], index)
    _plan_moments(plan, script.get("moments", []), script["sessions"])
    _plan_captures(plan, script.get("captures", []))
    _plan_methods_and_paths(plan, script)
    if "methods" not in script:
        _plan_derived_methods(plan, script)
    guide = _encode(
        {**script, "captures": [c["id"] for c in script.get("captures", [])]} if "captures" in script else script,
        GUIDE_KEY,
        skip=tuple(_LISTS),
    )
    guide["seed_sha256"] = digest(script)
    tx.query(gq.GUIDE_CREATE, {"props": guide})
    for label, batch in plan.rows.items():
        if batch:
            tx.query(gq.GUIDE_CREATE_BY_LABEL[label], {"rows": batch})
    for key, batch in plan.edges.items():
        if batch:
            tx.query(gq.GUIDE_CREATE_EDGE[key], {"rows": batch})
    return True


def load(query):
    """The script dict built from the graph; None when the store has no guide."""
    head = query(gq.GUIDE_PROPS)
    if not head:
        return None
    by_label = {
        label: {r["props"]["key"]: r["props"] for r in query(cypher)} for label, cypher in gq.GUIDE_ALL_OF.items()
    }
    questions = {key: _decode(props) for key, props in by_label["GuideQuestion"].items()}
    in_order = sorted(query(gq.GUIDE_ASKS_ORDER), key=lambda r: r["ord"])
    main_of = {}
    for r in in_order:
        if (
            by_label["GuideQuestion"][r["key"]]["slot"] == "main"
            and by_label["GuideQuestion"][r["key"]]["part"] == r["part"]
        ):
            main_of.setdefault(r["part"], []).append(questions[r["key"]])

    def part(props):
        out = _decode(props, {"questions": main_of.get(props["key"], [])})
        for branch in out.get("branches") or []:
            branch["questions"] = [questions[i] for i in branch["questions"]]
        return out

    def ordered(cypher, label):
        return [by_label[label][r["key"]] for r in sorted(query(cypher), key=lambda r: r["ord"])]

    def by_pos(rows):
        return sorted(rows.values(), key=lambda p: p.get("pos", 0))

    top = json.loads(head[0]["props"]["order_json"])
    children = {
        "sessions": [part(p) for p in ordered(gq.GUIDE_HAS_PART_ORDER, "GuidePart")],
        "moments": [_decode(p) for p in ordered(gq.GUIDE_HAS_MOMENT_ORDER, "GuideMoment")],
        "methods": [_decode(p) for p in by_pos(by_label["GuideMethod"]) if "order_json" in p],
        "starting_points": [_decode(p) for p in by_pos(by_label["StartingPoint"])],
        "paths": [_decode(p) for p in by_pos(by_label["Path"])],
    }
    guide = _decode(head[0]["props"], {k: v for k, v in children.items() if k in top})
    if "captures" in guide:
        guide["captures"] = [questions[i] for i in guide["captures"]]
    return guide


_READ = {}  # (version, seed hash, last edit) to the guide read from that graph: a guide read costs several queries and only an edit or a new seed changes it


def load_current(query):
    """The store's guide, read from the graph; the parsed guide (read only) is kept only while the graph's own stamp (version, seed, last edit) is the same."""
    stamp = query(gq.GUIDE_STAMP)
    if not stamp:
        return None
    key = tuple(stamp[0].values())
    if key not in _READ:
        _READ.clear()
        _READ[key] = load(query)
    return _READ[key]


def export(query):
    """The graph as the script's JSON text (byte-stable: the same graph always gives the same bytes)."""
    script = load(query)
    return None if script is None else canonical(script)


def check(query):
    """One line per problem in the graph; an empty list means the graph is sound. Runs at start."""
    if not query(gq.GUIDE_EXISTS):
        return ["the guide: the store has no guide graph"]
    problems = [
        f"method {r['key']}: no question, path or starting point uses it" for r in query(gq.GUIDE_METHODS_WITHOUT_USE)
    ]
    problems += [
        f"path {r['key']}: it starts from no starting point" for r in query(gq.GUIDE_PATHS_WITHOUT_STARTING_POINT)
    ]
    problems += [f"question {r['key']}: no part asks it" for r in query(gq.GUIDE_QUESTIONS_NOT_ASKED)]
    script = load(query)
    count = {edge: query(cypher)[0]["n"] for edge, cypher in gq.GUIDE_EDGE_COUNT.items()}
    declared = sum(len(_method_uses(m)) for m in script.get("methods", []))
    if script.get("methods") and count["USES"] != declared:
        problems.append(
            f"uses: {declared} are named and {count['USES']} are linked (a use names something that is missing)"
        )
    for edge, field in (("STARTS", "questions"), ("ADDS", "adds"), ("LEAVES_OUT", "leaves_out")):
        named = sum(len(p.get(field) or []) for p in script.get("paths", []))
        if count[edge] != named:
            problems.append(
                f"{edge.lower()}: {named} are named and {count[edge]} are linked (a path names a question that is missing)"
            )
    return problems


def seed_if_absent(store):
    """Seed the packaged script into a store that has no guide; True when it wrote. One transaction."""
    if store.query(gq.GUIDE_EXISTS):
        return False
    return store.transaction(lambda tx: seed(tx, content.packaged_script()))


def _version_key(text):
    return tuple(int(part) for part in str(text).split(".") if part.isdigit())


def reseed_if_older(store, *, now=None):
    """Bring an older stored guide up to the packaged one, only while no setup has started; True when it replaced the guide.

    No setup going on (no node saved by it, or its `setup_complete_on` is written): the guide graph is replaced by the packaged script in one transaction and a `guide_edited` event on the new
    Guide says who (the app) and why. A setup that has started keeps its guide: one warning names both versions and a migration is left to do it.
    """
    stored = store.query(gq.GUIDE_EXISTS)
    script = content.packaged_script()
    if not stored or _version_key(stored[0]["version"]) >= _version_key(script["version"]):
        return False
    old, new = stored[0]["version"], script["version"]
    settings = store.query(q.GET_SETTINGS)
    done = settings and settings[0]["props"].get("setup_complete_on")
    if store.query(gq.SETUP_GOING_ON)[0]["n"] and not done:
        why_kept = "a setup has started"
    elif store.query(gq.GUIDE_HAND_EDITS)[0]["n"]:
        why_kept = "the guide has hand edits"
    else:
        why_kept = None
    if why_kept:
        logging.getLogger(__name__).warning(
            "the stored guide is %s and the packaged guide is %s; %s, so the stored guide is kept", old, new, why_kept
        )
        return False

    def work(tx):
        replace(
            tx,
            script,
            context_for(tx.query, "system", "app", now=now),
            f"Guide updated from {old} to {new} before any setup started",
        )

    store.transaction(work)
    return True


def replace(tx, script, ctx, why):
    """The guide graph is dropped and seeded again from `script`; each Note keeps its link to the question it answers, by key (a key the new guide lacks leaves the note saved and unlinked). One `guide_edited` event says why."""
    old = (tx.query(gq.GUIDE_EXISTS) or [{"version": None}])[0]["version"]
    linked = tx.query("MATCH (n:Note)-[:ANSWERS]->(g:GuideQuestion) RETURN n.id AS id, g.key AS key")
    for cypher in gq.GUIDE_DROP.values():
        tx.query(cypher)
    seed(tx, script)
    for row in linked:
        tx.query(
            "MATCH (n:Note {id: $id}), (g:GuideQuestion {key: $key}) CREATE (n)-[:ANSWERS]->(g) RETURN n.id AS id", row
        )
    _record(tx, ctx, ctx.clock(), why, {"version": old}, {"version": script["version"]})


_LOCKED_FIELDS = ("key", "id", "order_json")


def _find(query, key):
    """`(label, properties)` of the question or part with this key, else None."""
    for label in ("GuideQuestion", "GuidePart"):
        rows = query(f"MATCH (n:{label} {{key: $k}}) RETURN properties(n) AS props", {"k": key})
        if rows:
            return label, rows[0]["props"]
    return None


def edit(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Change one text field of a guide question or part and record who, when and why (a `guide_edited` event on the Guide).

    `body` is `{key, field, value, idempotency_key, why?}`: `key` a question id or part id (centre); `why` the reason, kept as the
    event's note. A value equal to the stored one writes nothing. Returns `{key, field, before, after, changed}`. Nothing here ships to
    others: the export shows the change as a diff the owner reviews.
    """
    del centre  # the handler's signature is fixed; these are unused here
    found = _find(store.query, str(body.get("key")))
    if found is None:
        raise NotFound("no_such_guide_node", f"There is no guide question or part '{body.get('key')}'.", "key")
    label, props = found
    field, value = body.get("field"), body.get("value")
    if not isinstance(field, str) or field in _LOCKED_FIELDS or not isinstance(props.get(field), str):
        names = sorted(k for k, v in props.items() if isinstance(v, str) and k not in _LOCKED_FIELDS)
        raise Invalid(
            "a_guide_field_is_known",
            f"'{body['key']}' has no text field '{field}'. Its fields: {', '.join(names)}.",
            "field",
        )
    if not isinstance(value, str):
        raise Invalid("a_guide_edit_is_text", "The new words are text.", "value")
    why = (body.get("why") or "").strip() or None
    key = body["key"]
    if props[field] == value:
        return {"key": key, "field": field, "before": value, "after": value, "changed": False}

    def work(tx):
        ctx = context_for(tx.query, actor, via, now=now, connection=connection)
        cypher = gq.GUIDE_SET_QUESTION_FIELD if label == "GuideQuestion" else gq.GUIDE_SET_PART_FIELD
        tx.query(cypher, {"key": key, "props": {field: value}})
        at = ctx.clock()
        tx.query(gq.GUIDE_TOUCH, {"at": at.isoformat()})
        _record(
            tx,
            ctx,
            at,
            why,
            {"item": key, "field": field, "text": props[field]},
            {"item": key, "field": field, "text": value},
            body.get("idempotency_key"),
        )

    store.transaction(work)
    bind(store)
    return {"key": key, "field": field, "before": props[field], "after": value, "changed": True}


def _record(tx, ctx, at, why, before, after, idempotency_key=None):
    """The `guide_edited` event, on the Guide, with who (actor and door), when and why (the note). The same fields as every event."""
    props = {
        "id": ids.event_id(), "seq": tx.query(q.NEXT_SEQ)[0]["seq"], "kind": "guide_edited", "op": "edit_guide", "at": at,
        "day": ctx.day(at), "actor": ctx.actor, "via": ctx.via, "idempotency_key": idempotency_key or ids.idempotency_key("ev"),
        "before_json": to_json(before), "after_json": to_json(after),
    }  # fmt: skip
    if why:
        props["note"] = why
    tx.query(gq.GUIDE_EVENT, {"props": props})


def bind(store):
    """Make `content.load_script()` return this store's guide (loaded now, refreshed after every edit)."""
    script = load(store.query)
    content.bind_guide(None if script is None else canonical(script), alive=store.is_alive)


def migrate_seed(tx):
    """Schema 3: the store gets the guide, seeded from the packaged script."""
    seed(tx, content.packaged_script())
