"""What Keep writes for each question of the eight parts whose questions version 1.5 already mapped (slice 12b; split by question in 5a-position).

A mapping reads the drafts of one question (or of the pair 3.1 and 3.2) and puts what that question stores into the node spec of the centre,
the links, the Settings or the lists of what waits. A part's build (`build_for(part id)`) runs the mappings of the questions that part holds, in
the file's order, and then its own rules: the centre's title and test of done, the obstacle plan of `cost-and-obstacles`, the date check of
`two-weeks-in`, the 1.4b check of `centre`. No mapping assumes another part has been kept: each writes only its own fields on the kept centre.

The stores new in version 2 are mapped here too (1.9 `purposes.reasons`, 3.9 and 3.9b `look_back.still_possible`); only the detour's 1.d1 to 1.d4 stay parked drafts: nothing is lost.
"""

NO_GOAL = "I do not have a goal yet"  # 1.1's alternative answer: the detour takes over, so it is no title
PARKED_QUESTIONS = frozenset({"1.d1", "1.d2", "1.d3", "1.d4"})
_JUST_STORED = (
    "1.3a",
    "1.3b",
    "1.5",
    "1.6a",
    "1.7",
    "1.8a",
    "1.8b",
    "2.1",
    "2.2",
    "2.3",
    "2.4",
    "2.5",
    "2.6",
    "2.7a",
    "2.7b",
)


class Parts:
    """What one build collects while its mappings run."""

    def __init__(self, spec):
        self.spec = spec
        self.before = []  # nodes written before the centre's change (a Step the help part makes)
        self.links = []
        self.settings = {}
        self.waiting = []


def _look(spec):
    return spec.setdefault("look_back", {})


def _stored(qid, revisit=False):
    def mapping(out, drafts, h):
        h.store(out.spec, drafts, qid, revisit=revisit)

    return mapping


def map_3_1(out, drafts, h):
    """3.1 by item, each with the area 3.2 gave for the same item."""
    spec, successes = out.spec, []
    for item, _ in h.items(drafts, "3.1"):
        text = h.answered(drafts, "3.1", item)
        if text is None:
            if h.is_unknown(drafts, "3.1", item):
                h.unknown(spec, "look_back.successes", "3.1")
            continue
        entry = {"what": text}
        area = h.answered(drafts, "3.2", item)
        if area is not None:
            entry["area"] = h.mapped("3.2", area)
        elif h.is_unknown(drafts, "3.2", item) and "3.2" not in h.revisit:
            h.revisit.append("3.2")
        successes.append(entry)
    if successes:
        _look(spec)["successes"] = successes
        h.known(spec, "look_back.successes")


def _setback(qid, part):
    def mapping(out, drafts, h):
        text = h.answered(drafts, qid)
        if text is not None:
            _look(out.spec).setdefault("setbacks", {})[part] = text
            h.known(out.spec, "look_back.setbacks")
        elif h.is_unknown(drafts, qid):
            h.unknown(out.spec, f"look_back.setbacks.{part}", qid)

    return mapping


def map_3_5(out, drafts, h):
    habits = []
    for item, _ in h.items(drafts, "3.5"):
        entry = h.answer(drafts, "3.5", item)
        if isinstance(entry, dict) and not entry.get("not_yet_known"):
            habits.append({"habit": entry["habit"], "replaced_by": entry["replaced_by"]})
        elif h.is_unknown(drafts, "3.5", item):
            h.unknown(out.spec, "look_back.habits_in_the_way", "3.5")
    if habits:
        _look(out.spec)["habits_in_the_way"] = habits
        h.known(out.spec, "look_back.habits_in_the_way")


def _look_text(qid, part):
    def mapping(out, drafts, h):
        text = h.answered(drafts, qid)
        if text is not None:
            _look(out.spec)[part] = text
            h.known(out.spec, f"look_back.{part}")
        elif h.is_unknown(drafts, qid):
            h.unknown(out.spec, f"look_back.{part}", qid)

    return mapping


def map_3_7(out, drafts, h):
    plans = [
        d["value"]
        for _, d in h.items(drafts, "3.7")
        if isinstance(d["value"], dict) and not d["value"].get("not_yet_known")
    ]
    if not plans:
        raise h.Needs("an_obstacle_plan_is_needed", "an obstacle plan", h.key("3.7", "1"))
    out.spec["obstacles"] = plans


def map_2_7b(out, drafts, h):
    h.store(out.spec, drafts, "2.7b")
    if h.answer(drafts, "2.7b") == "Not sure yet":
        h.revisit.append("2.7b")


def map_3_8b(out, drafts, h):
    """The date check only the page answers: shown only when the kept centre has a date and 3.8 has a real answer."""
    if h.centre().get("target_date") is None or h.answered(drafts, "3.8") is None:
        return
    choice = h.answer(drafts, "3.8b")
    picked = choice.get("choice") if isinstance(choice, dict) else None
    if picked == "Change my date" and choice.get("target_date"):
        out.spec["target_date"] = choice["target_date"]
        h.known(out.spec, "target_date")
    elif picked != "Keep my date":
        out.waiting.append(
            {
                "question": "3.8b", "kind": "check", "key": h.key("3.8b"),
                "message": "Keep your date, or change it, once you have seen it beside your own example.",
            }
        )  # fmt: skip


def map_6_10(out, drafts, h):
    text = h.answered(drafts, "6.10")
    if text is not None:
        out.settings["morning_sentence"] = text


def map_1_9(out, drafts, h):
    """1.9: the choices ticked, each through the question's `value_map`; an empty list means none is true and is stored as it is."""
    ticked = h.answer(drafts, "1.9")
    if isinstance(ticked, list):
        out.spec.setdefault("purposes", {})["reasons"] = [h.mapped("1.9", x) for x in ticked]
        h.known(out.spec, "purposes.reasons")
    elif h.is_unknown(drafts, "1.9"):
        h.unknown(out.spec, "purposes.reasons")


def _still_possible(out):
    return _look(out.spec).setdefault("still_possible", {})


def map_3_9(out, drafts, h):
    answer = h.answered(drafts, "3.9")
    if answer is not None:
        _still_possible(out)["answer"] = h.mapped("3.9", answer)
        h.known(out.spec, "look_back.still_possible.answer")
    elif h.is_unknown(drafts, "3.9"):
        h.unknown(out.spec, "look_back.still_possible.answer", "3.9")


def map_3_9b(out, drafts, h):
    """3.9b: the choice, its reason, and with `Move the date` the new target date on the centre goal."""
    choice = h.answer(drafts, "3.9b")
    if not isinstance(choice, dict) or h.is_marker(choice):
        if h.is_unknown(drafts, "3.9b"):
            h.unknown(out.spec, "look_back.still_possible.change", "3.9b")
        return
    picked = h.mapped("3.9b", choice.get("choice"))
    if picked is None:
        return
    still = _still_possible(out)
    still["change"] = picked
    h.known(out.spec, "look_back.still_possible.change")
    if isinstance(choice.get("reason"), str) and choice["reason"].strip():
        still["reason"] = choice["reason"]
        h.known(out.spec, "look_back.still_possible.reason")
    if picked == "move_the_date" and choice.get("target_date"):
        out.spec["target_date"] = choice["target_date"]
        h.known(out.spec, "target_date")


def map_7_1(out, drafts, h):
    if h.answered(drafts, "7.1") is not None:
        _look(out.spec)["help_needed"] = h.answered(drafts, "7.1")
        h.known(out.spec, "look_back.help_needed")
    elif h.is_unknown(drafts, "7.1"):
        h.unknown(out.spec, "look_back.help_needed")


def map_7_2(out, drafts, h):
    request = h.answered(drafts, "7.2")
    if request is None:
        return
    step = "new:7.2.0"
    out.before.append({"id": step, "type": "Step", "title": request, "owner": "person"})
    out.links.append(
        {
            "type": "SUPPORTS",
            "from": step,
            "to": h.centre()["id"],
            "reason": h.NOT_YET_KNOWN,
            "reason_source": "not_yet_known",
        }
    )  # no position: it does not sit on the grid, and nobody has said which goal of the centre's it moves yet


def map_7_3(out, drafts, h):
    company = h.answered(drafts, "7.3")
    if company is not None:
        out.settings["agent_company"] = h.mapped("7.3", company)


MAPPINGS = {
    "1.2": _stored("1.2", revisit=True),
    **{qid: _stored(qid) for qid in _JUST_STORED if qid != "2.7b"},
    "2.7b": map_2_7b,
    "3.1": map_3_1,
    "3.3": _setback("3.3", "what_happened"),
    "3.4": _setback("3.4", "differently"),
    "3.5": map_3_5,
    "3.6": _look_text("3.6", "likely_story"),
    "3.7": map_3_7,
    "3.8": _look_text("3.8", "reference_case"),
    "3.8b": map_3_8b,
    "1.9": map_1_9,
    "3.9": map_3_9,
    "3.9b": map_3_9b,
    "6.10": map_6_10,
    "7.1": map_7_1,
    "7.2": map_7_2,
    "7.3": map_7_3,
}  # a question that is not here is not stored by this slice (3.2 is read by 3.1)


def _centre_spec(drafts, h):
    """The centre Goal of the first Keep (made, or changed when a centre exists) or the held-back words saying what it lacks."""
    title, test = h.answered(drafts, "1.1"), h.answered(drafts, "1.4a")
    if title == NO_GOAL:
        title = None
    held = []
    if not title:
        held.append({"key": h.key("1.1"), "missing": "a title", "blocks": True})
    if not test:
        held.append({"key": h.key("1.4a"), "missing": "a test of done", "blocks": True})
    if held:
        return None, held
    existing = h.centre()
    short = h.answered(drafts, "1.1b") if "1.1b" in h.questions else None
    spec = {
        "id": existing["id"] if existing else "new:centre",
        "type": "Goal",
        "title": short or title,  # 1.1b's words are the title when answered; 1.1's words are then kept as told_as
        "centre": True,
        "test_of_done": test,
    }
    if short:
        spec["told_as"] = title
    h.known(spec, "title")
    h.known(spec, "test_of_done")
    return spec, []


def _parked(drafts, h):
    return [d["key"] for d in drafts.values() if d["question"] in PARKED_QUESTIONS and d["question"] in h.questions]


def build_for(part_id):
    """The build function of one part: the mappings of the questions it holds, then its own rules."""

    def build(tx, ctx, drafts, lines, h):  # noqa: ARG001
        parked = _parked(drafts, h)
        if part_id == "centre":
            spec, held = _centre_spec(drafts, h)
            if held:
                return {"held_back": held, "parked": parked}
        else:
            spec = {"id": h.centre()["id"], "type": "Goal"}
        out = Parts(spec)
        for qid in h.questions:
            mapping = MAPPINGS.get(qid)
            if mapping is not None:
                mapping(out, drafts, h)
        if part_id == "centre":
            check = h.draft(drafts, "1.4b")
            if (
                check is None or check["value"] != "Yes"
            ):  # the page asks `If this line is true on [date], is it done?` and nothing else may answer it
                out.waiting.append(
                    {
                        "question": "1.4b", "kind": "check", "key": h.key("1.4b"),
                        "message": "Say whether the test of done is right: Yes, or rewrite it.",
                    }
                )  # fmt: skip
        nodes = [*out.before, spec]
        return {
            "nodes": nodes,
            "links": out.links,
            "settings": out.settings,
            "parked": parked,
            "waiting_in_app": out.waiting,
        }

    return build
