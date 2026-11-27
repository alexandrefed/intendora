"""`Keep these answers`: one session's drafts written to the grid as the person's own words, in one transaction (slice 12b; architecture 8.3).

Only the person on the page keeps (actor `person`, via `web`). The engine here does what every session shares: it refuses a Keep that is
out of order or already done, creates the Settings on the first Keep, applies the person's `lines` to the drafts, calls the one build
function of the session, writes what it returns through `nodes.put_node` and `links.put_link` (each event named `keep_session`), joins
the session to `Settings.setup_kept`, and deletes the drafts it consumed. A dry run does all of it and rolls back, so what it returns
is exactly what the real Keep would write.

A part lives in its own module under `ops/keep_sessions/`, which declares `SESSIONS = {<part id>: build}`. A build function is
`build(tx, ctx, drafts, lines, helpers)` and returns a dict with these parts, all optional:

    nodes          file-shaped nodes: `{id, type, title, ..., purposes: {}, look_back: {}, obstacles: []}`. A node whose `id` exists is
                   CHANGED: only the keys given are set, `purposes` and `look_back` merge into what is there. An id `new:<handle>` is made.
                   `not_yet_known` lists property names answered `Not yet known` (kept on the node); `known` lists names now answered.
    links          `{type, from, to, reason, reason_source?, rank?, position?}`; `from` and `to` may be a `new:` handle
    settings       Settings fields to set (`revisit_at_first_monthly` is added to, never replaced)
    held_back      `{key, missing, blocks?, keys?}`: what stays a draft and why; `blocks` makes the whole Keep refuse
    parked         draft keys to park instead of consume
    proposed_reasons, waiting_in_app   lists shown by the page (waiting_in_app: the app-only checks, `{question, kind: "check", key, message}`)

The helpers every later session uses are on the `Helpers` object the build receives; no later slice edits this file.
"""

import dataclasses
import importlib
import json
import pkgutil
import secrets
from datetime import date
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from intendora import content
from intendora import model as m
from intendora import queries as q
from intendora.ops import NotFound, Refused, ids, nodes, run
from intendora.ops import links as links_mod
from intendora.ops import setup_position_5c as position
from intendora.ops.events import append_event

SESSIONS_PACKAGE = "intendora.ops.keep_sessions"
MARKER = {"not_yet_known": True}
OP = "keep_session"
_PREFIX = {"Goal": "g", "Milestone": "m", "Quest": "q", "Step": "s", "Habit": "h"}
_NESTED_PARTS = ("purposes", "look_back", "obstacles")


class Needs(Refused):
    """Something a session needs before it can be kept: `This stays a draft until it has <missing>.`"""

    def __init__(self, rule, missing, key=""):
        super().__init__(rule, f"This stays a draft until it has {missing}.", key)
        self.missing = missing


class Waits(Refused):
    """A Keep that waits for the person on the page: a check only the page answers, or words an AI suggested and they have not confirmed."""

    @property
    def field(self):
        return self.path


class _Dry(Exception):
    """Raised inside the transaction of a dry run, so everything it wrote rolls back; carries the result."""

    def __init__(self, result):
        super().__init__("dry run")
        self.result = result


# ---------------------------------------------------------------- the registry of sessions
def load_sessions(package=SESSIONS_PACKAGE):
    """`{part id: build function}` of every module of `package` whose name does not start with an underscore, in file-name order.

    A key that is not a part of the served script names nothing and is left out.
    """
    folder = importlib.import_module(package)
    found, owner = {}, {}
    for info in sorted(pkgutil.iter_modules(folder.__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{package}.{info.name}")
        for number, build in getattr(module, "SESSIONS", {}).items():
            sid = str(number)
            if sid in owner:
                raise Refused(
                    "a_session_is_kept_by_one_module",
                    f"The part '{sid}' is declared in {owner[sid]}.py and in {info.name}.py.",
                    "SESSIONS",
                    f"Leave the part '{sid}' in one module.",
                )
            owner[sid] = info.name
            found[sid] = build
    script = content.load_script()
    return {sid: build for sid, build in found.items() if position.part_of(script, sid) is not None}


# ---------------------------------------------------------------- reading the drafts
def _load(text, default=None):
    return json.loads(text) if isinstance(text, str) else default


def _is_marker(value):
    return isinstance(value, dict) and value.get("not_yet_known") is True


def _dump(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def _names_for(tx, via, cache):
    """The name of the AI connection a draft came through (`ai:<id>`), as a list; empty for the person's own typing."""
    if not isinstance(via, str) or not via.startswith("ai:"):
        return []
    cid = via[3:]
    if cid not in cache:
        rows = tx.query(q.GET_CONNECTION, {"id": cid})
        cache[cid] = rows[0]["props"].get("name") if rows else None
    return [cache[cid]] if cache[cid] else []


def _view(tx, props, cache):
    status = props.get("status")
    suggestion = _load(props.get("suggestion_json"))
    return {
        "key": props["key"], "session": props["session"], "scope": props["scope"], "question": props["question"],
        "item": props["item"], "status": status, "rev": props.get("rev"),
        "value": None if status == "skipped" else _load(props.get("value_json")),
        "value_source": props.get("value_source") or "person", "alts": _load(props.get("alts_json"), []),
        "suggestion": suggestion, "suggested_by": props.get("suggested_by"), "written_via": props.get("written_via"),
        "came_through": _names_for(tx, props.get("written_via"), cache), "line": None, "waiting": False,
    }  # fmt: skip


def _apply_line(tx, view, line, cache):
    """What the person said on the page, over the draft: new words, another version, or the AI's suggestion."""
    if "value" in line and line["value"] is not None:
        view.update(value=line["value"], value_source="person", came_through=[], status="open")
    elif line.get("version") is not None:
        alts = view["alts"]
        try:
            alt = alts[int(line["version"])]
        except (IndexError, ValueError, TypeError):
            raise Refused("that_version_does_not_exist", f"{view['key']} has no version {line['version']}.", view["key"]) from None
        view.update(
            value=alt.get("value"), value_source="person", status="open",
            came_through=_names_for(tx, alt.get("written_via"), cache),
        )  # fmt: skip
    elif line.get("use_suggestion"):
        if view["suggestion"] is None:
            raise Refused("there_is_no_suggestion_here", f"{view['key']} has no suggestion to use.", view["key"])
        view.update(value=view["suggestion"], value_source="person", status="open")
    else:
        return
    view["line"] = line


def _draft_views(tx, sid, scope, lines, script_questions):
    """`{key: draft view}` of the session's drafts with the person's `lines` applied, and what waits for the person."""
    cache = {}
    views = {
        r["props"]["key"]: _view(tx, r["props"], cache)
        for r in tx.query(q.LIST_DRAFTS_OF_SESSION_SCOPE, {"session": sid, "scope": scope})
    }
    for line in lines:
        key = line.get("key")
        if str(key).startswith("creates|"):  # words on something the session creates (a review's reason): the session's build reads the line itself
            continue
        if key not in views:  # a line may give an answer the draft store has not got
            parts = str(key).split("|")
            if len(parts) != 3 or parts[0] != scope or parts[1] not in script_questions:
                raise NotFound("no_such_draft", f"There is no draft '{key}' in this session.", "lines")
            views[key] = {
                "key": key, "session": sid, "scope": scope, "question": parts[1], "item": parts[2], "status": "open",
                "rev": 0, "value": None, "value_source": "person", "alts": [], "suggestion": None, "suggested_by": None,
                "written_via": "web", "came_through": [], "line": None, "waiting": False,
            }  # fmt: skip
        _apply_line(tx, views[key], line, cache)
    for view in views.values():
        view["waiting"] = view["value_source"] == "suggested_adopted" and view["line"] is None and view["status"] == "open"
    return views


# ---------------------------------------------------------------- what a build function is given besides the drafts
class Helpers:
    """The shared helpers of every session's build function: reading answers, mapping them, ids, positions."""

    NOT_YET_KNOWN = m.NOT_YET_KNOWN
    NOT_ASKED = m.NOT_ASKED
    Needs = Needs

    def __init__(self, tx, script_questions, sid, scope):
        self.tx, self.questions, self.session, self.scope = tx, script_questions, sid, scope
        self.revisit = []  # question ids that come back at the first monthly revision

    # -- ids and the grid
    def new_id(self, kind_or_prefix="Goal"):
        prefix = _PREFIX.get(kind_or_prefix, kind_or_prefix)
        return f"{prefix}-" + "".join(secrets.choice(ids._ALPHABET) for _ in range(8))  # noqa: SLF001

    def centre(self):
        rows = self.tx.query(q.KEEP_CENTRE)
        return rows[0]["props"] if rows else None

    def lowest_free_position(self, parent_id, taken=()):
        """The lowest position 1 to 8 not used under `parent_id` (and not in `taken`); None when all eight are used."""
        used = {r["position"] for r in self.tx.query(q.KEEP_USED_POSITIONS, {"parent": parent_id})} | set(taken)
        return next((p for p in range(1, 9) if p not in used), None)

    # -- reading answers
    @staticmethod
    def key(qid, item="0", scope="centre"):
        return f"{scope}|{qid}|{item}"

    def is_marker(self, value):
        return _is_marker(value)

    def draft(self, drafts, qid, item="0", scope=None):
        return drafts.get(self.key(qid, item, scope or self.scope))

    def answer(self, drafts, qid, item="0", scope=None):
        """The answer as kept: its value, the marker when it was `Not yet known`, None when there is none (absent or skipped)."""
        found = self.draft(drafts, qid, item, scope)
        return None if found is None else found["value"]

    def answered(self, drafts, qid, item="0", scope=None):
        """The answer when it is a real one: None for absent, skipped or `Not yet known`."""
        value = self.answer(drafts, qid, item, scope)
        return None if value is None or _is_marker(value) else value

    def is_unknown(self, drafts, qid, item="0", scope=None):
        return _is_marker(self.answer(drafts, qid, item, scope))

    def items(self, drafts, qid, scope=None):
        """`[(item, draft)]` of a repeated question's numbered items, in number order (the `end` mark is left out)."""
        scope = scope or self.scope
        found = [d for d in drafts.values() if d["question"] == qid and d["scope"] == scope and d["item"].isdigit()]
        return sorted(((d["item"], d) for d in found), key=lambda pair: int(pair[0]))

    def mapped(self, qid, value):
        """The value a question stores: its `value_map` entry for a choice, the value as it is otherwise."""
        table = (self.questions.get(qid) or {}).get("value_map")
        return table.get(value, value) if table and isinstance(value, str) else value

    # -- the draft-to-field mapping
    @staticmethod
    def name_of(path):
        """The name a stored path goes by in a node's `not_yet_known` list."""
        return m.purpose_property(path[len("purposes.") :]) if path.startswith("purposes.") else path

    @staticmethod
    def put(spec, path, value):
        if path.startswith("purposes."):
            spec.setdefault("purposes", {})[path[len("purposes.") :]] = value
        elif path.startswith("look_back."):
            spec.setdefault("look_back", {})[path[len("look_back.") :]] = value
        else:
            spec[path] = value

    def unknown(self, spec, path, qid=None):
        """`path` was answered `Not yet known`: nothing is stored, the node lists the name, and `qid` may come back at the first monthly."""
        spec.setdefault("not_yet_known", []).append(self.name_of(path))
        if qid is not None and qid not in self.revisit:
            self.revisit.append(qid)

    def known(self, spec, path):
        spec.setdefault("known", []).append(self.name_of(path))

    def store(self, spec, drafts, qid, *, item="0", revisit=False):
        """Map one single-answer question into `spec` by the path its script entry stores to. True when a real answer was stored."""
        path = (self.questions[qid].get("stores") or "").split(",")[0].strip()
        value = self.answer(drafts, qid, item)
        if value is None:
            return False
        if _is_marker(value):
            self.unknown(spec, path, qid if revisit else None)
            return False
        self.put(spec, path, self.mapped(qid, value))
        self.known(spec, path)
        return True


# ---------------------------------------------------------------- the writing half
def _spec_properties(spec, existing):
    """The stored properties a node spec gives: a new node's from the file shape, a changed node's merged over what is there."""
    typ = spec.get("type")
    notes = {k: spec[k] for k in ("not_yet_known", "known") if k in spec}
    file_shape = {k: v for k, v in spec.items() if k not in notes}
    if existing is None:
        props = nodes.node_properties({"title": "", **file_shape})
        wanted = list(dict.fromkeys(notes.get("not_yet_known", [])))
        if wanted:
            props["not_yet_known"] = wanted
        return typ, props
    managed = {k: v for k, v in existing.items() if k in m.NODE_FILE_KEYS}
    for key, value in file_shape.items():
        if key in ("id", "type"):
            continue
        if key == "purposes":
            for name, part in value.items():
                managed[m.purpose_property(name)] = part
        elif key == "look_back":
            held = _load(managed.get("look_back_json"), {})
            held.update(value)
            managed["look_back_json"] = _dump(held)
        elif key == "obstacles":
            managed["obstacles_json"] = _dump(value)
        elif key in m.DATE_KEYS and isinstance(value, str):
            managed[key] = date.fromisoformat(value)
        else:
            managed[key] = value
    listed = [n for n in existing.get("not_yet_known") or [] if n not in notes.get("known", [])]
    listed += [n for n in notes.get("not_yet_known", []) if n not in listed]
    if listed or "not_yet_known" in existing:
        managed["not_yet_known"] = listed
    return typ, managed


def _write_nodes(tx, ctx, specs, handles):
    written = []
    for spec in specs:
        spec = dict(spec)
        node_id = handles.get(spec["id"], spec["id"])
        spec["id"] = node_id
        rows = tx.query(q.NODE_BY_ID, {"id": node_id})
        existing = rows[0]["props"] if rows else None
        typ = spec.get("type") or next(t for t in m.NODE_TYPES if t in rows[0]["labels"])
        spec["type"] = typ
        _, props = _spec_properties(spec, existing)
        if nodes.put_node(tx, ctx, props, typ, existing, op=OP):
            written.append(node_id)
    return written


def _write_links(tx, ctx, specs, handles):
    for spec in specs:
        typ = spec.get("type", "SUPPORTS")
        frm, to = handles.get(spec["from"], spec["from"]), handles.get(spec["to"], spec["to"])
        desired = links_mod.link_properties({**spec, "type": typ, "from": frm, "to": to})
        rows = tx.query(q.KEEP_SUPPORTS_BETWEEN, {"from_id": frm, "to_id": to}) if typ == "SUPPORTS" else []
        links_mod.put_link(tx, ctx, typ, frm, to, desired, rows[0]["props"] if rows else None, op=OP)


def _settings_after(stored, changes, key, extra_revisit):
    """The Settings as the Keep leaves them: the build's fields, the session joined to `setup_kept`, the revisit list added to."""
    out = {**stored, **{k: v for k, v in changes.items() if k != "revisit_at_first_monthly"}}
    out["setup_kept"] = [*[str(k) for k in stored.get("setup_kept") or []], key]
    revisit = list(dict.fromkeys([*(stored.get("revisit_at_first_monthly") or []), *changes.get("revisit_at_first_monthly", []), *extra_revisit]))
    if revisit:
        out["revisit_at_first_monthly"] = revisit
    return out


def _session_key(part, scope):
    return f"{part['id']}:{scope}" if position.is_for_a_goal(part) or part.get("repeat") == "per_moment" else str(part["id"])


def _check_zone(zone):
    try:
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError, KeyError, TypeError, OSError):
        raise Refused(
            "a_time_zone_is_a_known_name", f"'{zone}' is not a time zone Intendora knows.", "time_zone",
            "Use a name such as Europe/London.",
        ) from None  # fmt: skip


def _waiting(out, views):
    """The checks only the page answers, then the suggestions the person adopted in the chat and has not yet confirmed."""
    checks = list(out.get("waiting_in_app") or [])
    adopted = [
        {
            "question": v["question"], "kind": "suggestion", "key": v["key"], "words": v["value"],
            "suggested_by": v["suggested_by"] or (v["came_through"][0] if v["came_through"] else None),
        }
        for v in views.values() if v["waiting"]
    ]  # fmt: skip
    return checks, adopted


def keep_session(
    store, body, *, actor, via, now=None, connection=None, centre=None, sessions_package=SESSIONS_PACKAGE
):
    """Keep one session's answers: the write result of 8.1 whose `result` says what was written and what stays a draft.

    `body`: `session` (text), `scope` (`centre`, or a goal's id for Session 5), `lines` (the person's changes on the page: `{key, value}`,
    `{key, version}` or `{key, use_suggestion: true}`), `time_zone` (the first Keep only), `dry_run`, `idempotency_key`.
    """
    if actor != "person" or via != "web":
        raise Refused(
            "keeping_happens_in_the_app", "Keeping happens in Intendora, by you.", "session",
            "Open Intendora and tap Keep these answers.",
        )  # fmt: skip
    sid = str(body.get("session")).strip()
    scope = body.get("scope") or "centre"
    lines = body.get("lines") or []
    if not isinstance(lines, list) or not all(isinstance(line, dict) for line in lines):
        raise Refused("the_lines_are_a_list_of_objects", "`lines` is a list of {key, value | version | use_suggestion}.", "lines")
    registry = load_sessions(sessions_package)
    if sid not in registry:
        raise NotFound("no_such_session", f"The part '{sid}' cannot be kept here.", "session")
    build = registry[sid]
    script = content.load_script()
    part = position.part_of(script, sid)
    if part.get("repeat") == "per_moment" and not body.get("scope"):
        scope = "1"
    dry = bool(body.get("dry_run"))
    key = _session_key(part, scope)
    command = {"keep": sid, "scope": scope, "lines": lines}
    idempotency_key = body.get("idempotency_key") or ids.idempotency_key("keep")
    script_questions = {question["id"]: question for question in content.questions(script, sid)}

    def work(tx, ctx, _before):
        rows = tx.query(q.GET_SETTINGS)
        stored = rows[0]["props"] if rows else None
        if key in {str(k) for k in (stored or {}).get("setup_kept") or []}:
            raise Refused("this_session_is_already_kept", f"The part '{sid}' is already kept.", "session")
        position.check_needs(part, scope, stored or {}, tx.query)
        zone = (stored or {}).get("time_zone")
        if stored is None:
            zone = body.get("time_zone")
            if not zone:
                raise Refused(
                    "the_first_keep_needs_a_time_zone", "The first Keep needs your time zone.", "time_zone",
                    "Send the time zone the page reads, such as Europe/London.",
                )  # fmt: skip
            _check_zone(zone)
        views = _draft_views(tx, sid, scope, lines, script_questions)
        helpers = Helpers(tx, script_questions, sid, scope)
        try:
            out = build(tx, ctx, views, lines, helpers) or {}
        except Needs as needed:
            if not dry:
                raise
            out = {"held_back": [{"key": needed.path, "missing": needed.missing}]}
        held = [dict(h) for h in out.get("held_back") or []]
        blocking = [h for h in held if h.get("blocks")]
        checks, adopted = _waiting(out, views)
        if blocking and not dry:
            raise Refused(
                "this_session_cannot_be_kept_yet",
                "This stays a draft until it has " + " and ".join(h["missing"] for h in blocking) + ".",
                blocking[0]["key"],
            )
        if checks and not dry:
            first = checks[0]
            raise Waits(
                "a_check_waits_in_the_app",
                f"Answer {first['question']} here in Intendora first. {first.get('message', '')}".strip(),
                first["question"],
            )
        if adopted and not dry:
            raise Waits(
                "a_suggested_answer_waits_for_you",
                f"{adopted[0]['question']} holds the words an AI suggested. Use them or write your own.",
                adopted[0]["question"],
            )
        shown_held = [{k: v for k, v in h.items() if k != "blocks"} for h in held]
        result = {
            "kept": False if dry else True, "session": position.as_session(sid), "scope": scope,
            "written": {"nodes": [], "links": [], "settings": {}}, "held_back": shown_held,
            "parked": list(out.get("parked") or []), "proposed_reasons": list(out.get("proposed_reasons") or []),
            "waiting_in_app": [*checks, *adopted],
        }  # fmt: skip
        if out.get("say_once"):
            result["say_once"] = out["say_once"]  # advice that comes once (`few_at_a_time`); the person is told it, never refused for it
        if dry and (blocking or checks or adopted):
            raise _Dry(result)

        # ---- write
        seq0 = tx.query(q.GET_SEQ)[0]["seq"]
        wctx = ctx
        if stored is None:  # the first Keep makes the Settings, and the events after it are on the person's own day
            tx.query(q.CREATE_SETTINGS, {"props": {"key": "settings", "time_zone": zone, "day_start": m.DEFAULT_DAY_START}})
            wctx = dataclasses.replace(ctx, settings={**ctx.settings, "time_zone": zone, "day_start": m.DEFAULT_DAY_START})
            stored = {"key": "settings", "time_zone": zone, "day_start": m.DEFAULT_DAY_START}
        specs = [dict(n) for n in out.get("nodes") or []]
        handles = {s["id"]: helpers.new_id(s.get("type", "Goal")) for s in specs if str(s["id"]).startswith("new:")}
        written_nodes = _write_nodes(tx, wctx, specs, handles)
        _write_links(tx, wctx, list(out.get("links") or []), handles)
        nodes.check_live_goals(tx)
        changes = dict(out.get("settings") or {})
        changes_revisit = [*changes.get("revisit_at_first_monthly", []), *helpers.revisit]
        after = _settings_after(stored, changes, key, changes_revisit)
        tx.query(q.UPDATE_SETTINGS, {"props": after})
        shown = {k: v for k, v in after.items() if stored.get(k) != v}
        append_event(
            tx, wctx, OP, on_settings=True, kind="changed",
            before={k: stored[k] for k in shown if k in stored} or None,
            after={**shown, "command": command}, idempotency_key=idempotency_key,
        )  # fmt: skip

        # ---- the drafts: parked stay as `parked`, held ones stay open, the rest are consumed
        parked = [k for k in result["parked"] if k in views]
        left = {k for h in held for k in [h.get("key"), *(h.get("keys") or [])]}
        for k in parked:
            tx.query(q.SET_DRAFT_STATUS, {"key": k, "status": "parked"})
        consumed = [
            k for k, v in views.items() if k not in left and k not in parked and v["status"] in ("open", "skipped")
        ]
        if consumed:
            tx.query(q.DELETE_DRAFTS, {"keys": consumed})

        # ---- who the words came through, on every node and link event
        names = sorted({n for v in views.values() if v["key"] in consumed for n in v["came_through"]})
        events = tx.query(q.KEEP_EVENTS_SINCE, {"seq": seq0})
        for event in events:
            if names and event["node_id"] is not None:
                tx.query(q.KEEP_SET_CAME_THROUGH, {"id": event["id"], "names": names})
        result["written"] = {
            "nodes": written_nodes,
            "links": [e["link_id"] for e in events if e["link_id"] is not None],
            "settings": shown,
        }
        if dry:
            raise _Dry(result)
        return result, [{k: e[k] for k in ("id", "seq", "kind", "day", "node_id")} for e in events]

    try:
        return run.write(
            store, actor=actor, via=via, op=OP, idempotency_key=idempotency_key, work=work, now=now,
            connection=connection, command=command, centre=centre,
        )  # fmt: skip
    except _Dry as dry_run:
        return {"ok": True, "result": dry_run.result}
