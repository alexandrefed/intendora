"""Copy and paste for any chat assistant: the setup prompt (`read_paste_prompt`), a pasted answer turned into ordinary `save` calls (`paste_answer`), the prompt for one empty square (`square_prompt`)."""

import json
import re

from intendora import content, gridfile, view
from intendora import queries as q
from intendora.ops import Invalid, NotFound, OpError, Refused, setup_needs, setup_save
from intendora.ops.links import taken_position_message

PROPOSE_STANCE = (
    "Please propose items for me to review; I decide what to keep."  # the words the prompt opens its ask with
)


# ---------------------------------------------------------------- the door and the part
def _the_person_in_the_app(actor, via, connection):
    if actor != "person" or via != "web" or connection is not None:
        raise Refused(
            "pasting_is_the_persons_act_in_the_app",
            "Copying an answer back is done by the person, in the app.",
            "session",
        )


_FENCE = re.compile(r"```[A-Za-z0-9_-]*[ \t]*\n?(.*?)```", re.S)
_TRAILING = re.compile(r",(\s*[}\]])")
_QUOTES = str.maketrans({"“": '"', "”": '"', "„": '"', "‟": '"', "‘": "'", "’": "'", "‚": "'", "‛": "'"})
SHAPE = '{"saves": [{"type": "Goal", "fields": {"title": "...", "role": "centre"}}, {"type": "Habit", "under": "<id of an earlier thing or $1 for the first save of this block>", "fields": {"title": "..."}, "reason": "..."}]}'


def repair(text):
    """`(the saves, the repairs made)`: the block found in the pasted text after the three repairs a chat assistant's answer needs (a code fence, trailing commas, smart quotes)."""
    repairs = []
    found = _FENCE.search(text) if isinstance(text, str) else None
    if found:
        text = found.group(1)
        repairs.append("a code fence was removed")
    start, end = (text.find("{"), text.rfind("}")) if isinstance(text, str) else (-1, -1)
    if start < 0 or end < start:
        raise Invalid("the_pasted_text_is_not_an_answer_block", "The pasted text holds no answer block.", "text")
    block = text[start : end + 1]
    for fix, said in (
        (lambda t: _TRAILING.sub(r"\1", t), "trailing commas were removed"),
        (lambda t: t.translate(_QUOTES), "curly quotes were straightened"),
    ):
        try:
            value = json.loads(block)
            break
        except ValueError:
            block = fix(block)
            repairs.append(said)
    else:
        try:
            value = json.loads(block)
        except ValueError:
            raise Invalid(
                "the_pasted_text_is_not_an_answer_block", "The pasted text is not an answer block.", "text"
            ) from None
    if not isinstance(value, dict) or not isinstance(value.get("saves"), list):
        raise Invalid("the_pasted_text_is_not_an_answer_block", "The answer block holds no list of saves.", "text")
    return value["saves"], repairs


def read_paste_prompt(store, body, *, actor, via, now=None, connection=None, centre=None):
    """The prompt to copy into a chat assistant: where the setup stands, the next question and the shape of the answer to paste back."""
    del body, now, centre
    _the_person_in_the_app(actor, via, connection)
    needs = setup_needs.read(store, {"actor": actor, "via": via, "connection": connection}, record=False)
    nxt = (needs["next"] or {}).get("say") or "Nothing is waiting: ask what the person wants to add."
    where = "\n".join(f"- {n['type']} {n['title']} ({n['id']})" for n in needs["nodes"]) or "- nothing yet"
    prompt = f"I am setting up Intendora, my goal grid. Please ask me the next question, one at a time, and write my answers as the saves of one block.\n\nWhat is stored:\n{where}\n\nThe next question: {nxt}\n\nAnswer with one JSON block of this shape, and nothing I have not said: {SHAPE}"
    return {"ok": True, "result": {"prompt": prompt}}


def paste_answer(store, body, *, actor, via, now=None, connection=None, centre=None):
    """Turn a pasted block into ordinary `save` calls, one after the other, with the same checks. Stops at the first refusal and says what was saved before it."""
    _the_person_in_the_app(actor, via, connection)
    saves, repairs = repair(body.get("text"))
    made, said, refused = [], [], None
    for number, item in enumerate(saves, 1):
        if not isinstance(item, dict):
            refused = {"item": number, "message": "Each save is an object."}
            break
        under = item.get("under")
        if isinstance(under, str) and re.fullmatch(r"\$\d+", under):
            index = int(under[1:]) - 1
            item = {**item, "under": made[index] if 0 <= index < len(made) else under}
        try:
            out = setup_save.save(
                store,
                {k: v for k, v in item.items() if k != "idempotency_key"},
                actor=actor,
                via=via,
                now=now,
                connection=connection,
                centre=centre,
            )
        except OpError as refusal:
            refused = {"item": number, "message": refusal.message}
            break
        made.append(out["result"]["node"]["id"])
        said.append(out["result"]["saved"])
    return {
        "ok": True,
        "result": {
            "saved": said,
            "repairs": repairs,
            "refused": refused,
            "next": setup_needs.read(store, {"actor": actor, "via": via, "connection": connection}, record=False)[
                "next"
            ],
        },
    }


SQUARE_TITLE_MAX = 60  # a link carries the goal's title at most, so a long one is cut and the link stays short
_GOAL_KEYS = ("title", "test_of_done", "target_date", "result")
_WHY_KEYS = tuple(sorted(view.PRIVATE_KEYS - {"look_back_json"}))


def _square_asked(body):
    """`(parent id, position)` of a square asked for, or a refusal: a position is 1 to 8, the parent exists, the square is empty. Reads only."""
    for name in body:
        if name not in ("parent_id", "position", "idempotency_key"):
            raise Invalid("an_unknown_field_is_refused", f"'{name}' is not a field of this command.", name)
    parent, place = body.get("parent_id"), body.get("position")
    if not isinstance(parent, str) or not parent.strip():
        raise Invalid("parent_id_is_an_id", "Choose the goal this belongs under.", "parent_id")
    problem = gridfile.position_problem(place, "position")
    if problem:
        raise Invalid(problem[1], problem[2], problem[0])
    return parent, place


def _square_instructions(parent, place):
    """The ask itself, said once for both forms: read the square with the connector, one question at a time, end with `propose`, write nothing."""
    return [
        f"I want to fill the empty square at position {place} (of 1 to 8) under {parent}. {PROPOSE_STANCE}",
        "Read the goal and the squares around it with the Intendora connector, so you know what is already there.",
        "Ask me one question at a time to find what belongs in that square: a Goal, Milestone, Quest, Step or Habit.",
        f"When we agree, finish by calling `propose` for that square with parent_id {parent}, position {place}, type, title, reason and fields.",
        "Never write anything yourself: I confirm it in Intendora.",
    ]


def square_prompt(store, body, *, actor, via, now=None, connection=None, centre=None):
    """The words to ask an AI about one empty square, in two forms: `linked` (what a link to the AI's app may carry: the square and the
    instructions, the goal's title at most, nothing private whatever the switch says) and `full` (what `Copy the prompt` copies: the goal, its
    test of done and, when the person lets AIs read it, its why, and what is already around the square; built by `view.ai_filter`, the rule the
    connector's reads meet, never a check of its own). Writes nothing."""
    del centre, now  # unused: the signature is fixed by its callers
    _the_person_in_the_app(actor, via, connection)
    parent, place = _square_asked(body)
    found = store.query(q.NODE_BY_ID, {"id": parent})
    if not found:
        raise NotFound("no_such_node", f"There is no node '{parent}'.", "parent_id")
    if store.query(q.LIVE_CHILDREN_AT_POSITION, {"parent": parent, "position": place, "child": ""})[0]["n"]:
        raise Refused(
            "one_node_per_position_under_a_parent",
            taken_position_message(store.query, parent),
            "position",
        )
    props = found[0]["props"]
    title = str(props.get("title") or "").strip()
    short = title if len(title) <= SQUARE_TITLE_MAX else title[: SQUARE_TITLE_MAX - 1].rstrip() + "…"
    steps = _square_instructions(parent, place)
    linked = "\n".join([f"Goal {parent}" + (f": {short}" if short else ""), *steps])

    around = sorted(store.query(q.PAGE_CHILDREN, {"id": parent}), key=lambda r: r["position"])
    goal = {
        k: props[k] for k in (*_GOAL_KEYS, *_WHY_KEYS, *(k for k in props if k.startswith("purpose_"))) if props.get(k)
    }
    settings = store.query(q.GET_SETTINGS)
    stored = settings[0]["props"].get("ai_reads_why") if settings else None
    seen = view.ai_filter(
        {
            "goal": {"id": parent, **goal},
            "around": [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "position": r["position"],
                    "type": next(iter(r["labels"] or []), None),
                }
                for r in around
            ],
        },
        True if stored is None else bool(stored),
        content.private_questions(content.load_script()),
    )
    lines = [f"My goal {parent}, as Intendora holds it:"]
    lines += [f"- {k.replace('_', ' ')}: {v}" for k, v in seen["goal"].items() if k != "id" and v not in (None, "", [])]
    lines += ["", "What is already in its 3x3:"]
    lines += [f"- position {r['position']}: {r['title']} ({r['id']})" for r in seen["around"]] or ["- nothing yet"]
    full = "\n".join([*lines, "", *steps])
    return {"ok": True, "result": {"linked": linked, "full": full}}
