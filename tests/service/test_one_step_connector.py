"""The connector gives the AI one step at a time: why, the question, how, the shape of the answer. Written by the tester; the builder never edits tests/.

The contract (the plan's five conditions):
    1. The connector's `read_session_script` answers the current step alone: `{why, question, how, answer_shape, ai, position}`, chosen by the same
       position logic the page uses. The page's own setup read (`ops.setup_read.read_session_script`, as the person and as an AI) keeps the whole part.
    2. `save_draft` (through the connector) carries the next step in the same shape; after the part's last question it says the part is done; a refusal
       names the same step again.
    3. A question of `sessions-v2.json` may carry `why` (words) and `how` (anchors into the guide); `how` is served as the text cut from the guide,
       byte for byte; an unknown anchor fails at load (`content.check_script`, which `serve` runs at start).
    4. `how_to_run` is at most 350 words and still holds the invariants; the part's guide sections stay one call away.
    5. `why`, `how` and `question` pass `view.ai_filter`, with `ai_reads_why` on and off.

Field names and shapes that are DERIVED here (the plan names the six fields and nothing else; the builder may not bend them, and may ask the lead to
rename one in a pin-change commit):
    * the step lives at the top level of the connector's read: `out["why"]`, `out["question"]`, `out["how"]`, `out["answer_shape"]`, `out["ai"]`,
      `out["position"]`. `question` is the question's object from the file (its `id` and `text` are pinned), `answer_shape` and `ai` are that question's own
      `answer_shape` (None when it has none) and `ai`. Other top-level keys (`ok`, `drafts`, `placeholders`, `ai_reads_why`, `how_to_run`, ...) are free.
    * the read has no `questions` list and no `method` list: the rest of the part is not pushed.
    * in a question of the file, `why` is a non-empty string and `how` a list of anchors; an anchor is a guide heading slug, optionally followed by `#` and
      a paragraph anchor (the paragraph part is not pinned here: no test serves one). Served, `how` is a list of `{"section": slug, "text": the guide's
      section, byte for byte}` in the order named, the same shape `method` had. A question with no `why` serves `why: None`; with no `how`, `how: []`
      (nothing is ever invented).
    * the answer of `save_draft` carries the next step as a top-level `next`, with the same six fields; at the end of the part `next["question"]` is None
      and `next["position"]["question_id"]` is None. A refused save carries the step again as `error["detail"]["step"]`.
    * `read_method_guide` takes an optional `session` (a part's id) and then returns `{"method": [{"section", "text"}, ...]}`, the part's sections,
      each byte for byte the guide's own; with no `session` it returns the whole guide, as today.
    * the page's setup read and an AI's read at the operations level (`ops.setup_read.read_session_script`) keep returning the whole part: the step is
      cut in the connector's tool, not in the operation.
"""

import copy
import json
import re
import time

import pytest
from fastmcp.exceptions import ToolError
from support_connector_reads import close_world, make_world
from support_connector_serve import refusal_in, run_client, text_of
from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import MARK, QUESTION, ScriptSwap, fixture_value, read

from conftest import ROOT, mod
from intendora import content, view

CONTENT = ROOT / "src" / "intendora" / "content"
STEP_KEYS = {"why", "question", "how", "answer_shape", "ai", "position"}
PAUSE = 0.25  # the connector's limiter: 5 a second after a burst; one client, a quarter of a second apart, as test_session_tools_5c does


def paced():
    """A quarter of a second between two requests: the connector's limiter allows a burst of 20, then 5 a second, and a walk makes about 28."""
    time.sleep(PAUSE)


# ---------------------------------------------------------------- the guide cut by heading slug (as test_method_per_part cuts it)
def heading_slug(heading):
    short = re.split(r"[:,]", re.sub(r"^\d+\.\s*", "", heading), maxsplit=1)[0]
    return re.sub(r"[^a-z0-9]+", "-", short.lower()).strip("-")


def guide_sections(text):
    lines = text.split("\n")
    if lines and lines[0] == "---" and "---" in lines[1:]:
        lines = lines[lines.index("---", 1) + 1 :]
    lines = "\n".join(lines).lstrip("\n").split("\n")
    starts = [i for i, line in enumerate(lines) if line.startswith("## ")]
    return {
        heading_slug(lines[a][3:]): "\n".join(lines[a:b]).strip()
        for a, b in zip(starts, [*starts[1:], len(lines)], strict=True)
    }


SECTIONS = guide_sections((CONTENT / "guide-v2.md").read_text(encoding="utf-8"))


def served_how(slugs):
    return [{"section": s, "text": SECTIONS[s]} for s in slugs]


# ---------------------------------------------------------------- the file's questions
def file_questions(part_id):
    """Every question of a part in the file: its own, then its branches' (what the part's script holds)."""
    part = next(p for p in content.load_script()["sessions"] if p["id"] == part_id)
    return [*part["questions"], *[x for b in part.get("branches", []) for x in b.get("questions", [])]]


def other_texts(part_id, qid):
    """The words of every question of the part but this one, as a test could find them in an answer. Only texts long enough to be found by chance never."""
    mine = QUESTION[qid]["text"]
    return [
        x["text"]
        for x in file_questions(part_id)
        if x["id"] != qid and len(x["text"]) >= 25 and x["text"] not in mine and mine not in x["text"]
    ]


# ---------------------------------------------------------------- driving the connector with ONE client (the limiter counts every request)
def calls(w, plan):
    """Run `plan`, a list of `(tool, arguments)`, in one client. Each answer is the parsed JSON, or `("refused", error body)` when the call was refused."""

    async def go(client):
        out = []
        for name, arguments in plan:
            paced()
            try:
                out.append(json.loads(text_of(await client.call_tool(name, arguments))))
            except ToolError as exc:  # a refusal comes back as the tool's error
                out.append(("refused", refusal_in(exc)))
        return out

    return run_client(w.live, w.token, go)


def answer_of(qid, part="centre"):
    """The arguments of a save for question `qid` that the store accepts: the fixture's own answer, a skip where optional, else `Not yet known`."""
    args = {"session": part, "question": qid}
    try:
        args["value"] = fixture_value(qid)
    except IndexError:  # the fixture has no plain answer for this question
        if QUESTION[qid].get("optional"):
            args["skip"] = True
        else:
            args["value"] = MARK
    return args


def walk(w, part="centre", limit=14):
    """Read, then save the answer to the question the step names, until the part is done (or `limit`). Returns `[(step read, save answer)]`; the last save is None."""

    async def go(client):
        trace = []
        for _ in range(limit):
            paced()
            out = json.loads(text_of(await client.call_tool("read_session_script", {"session": part})))
            qid = out["position"]["question_id"]
            if qid is None:
                trace.append((out, None))
                break
            paced()
            saved = json.loads(text_of(await client.call_tool("save_draft", answer_of(qid, part))))
            trace.append((out, saved))
        return trace

    return run_client(w.live, w.token, go)


def ai_read(w, **kw):
    """The operation's own read as this connection's AI (what the connector's tool starts from): whole part."""
    who = {"actor": "agent:walker", "via": f"ai:{w.connection_id}", "connection": w.connection_id}
    return mod("ops.setup_read").read_session_script(w.store, now=NOW_MON, **who, **kw)


def step_of(out):
    return {k: out[k] for k in STEP_KEYS}


@pytest.fixture
def world(tmp_path):
    w = make_world(tmp_path)
    yield w
    close_world(w)


@pytest.fixture
def swap():
    s = ScriptSwap()
    yield s
    s.restore()


def fixture_script(extra):
    """The real script with `why`/`how` put on the named questions (derived fixtures: the mechanism is proved on these, not on the real content)."""
    script = copy.deepcopy(content.load_script())
    for part in script["sessions"]:
        for x in part["questions"]:
            x.update(extra.get(x["id"], {}))
    return script


TWO = {
    "1.1": {"why": "FIXTURE-WHY-ONE: you write the goal first.", "how": ["setting-a-goal"]},
    "1.1b": {
        "why": "FIXTURE-WHY-TWO: a short name sits in the middle.",
        "how": ["setting-a-goal", "the-habits"],
    },
}


# ================================================================ 1. one read, the current step, nothing else
def test_the_connector_answers_the_current_step_with_the_six_fields(world):
    out = world.call("read_session_script", {})
    assert set(out) >= STEP_KEYS, f"the step is missing {STEP_KEYS - set(out)}"
    assert out["question"]["id"] == "1.1" == out["position"]["question_id"]
    assert out["question"]["text"] == QUESTION["1.1"]["text"]
    assert out["ai"] == QUESTION["1.1"]["ai"] == "save"
    assert out["answer_shape"] == QUESTION["1.1"].get("answer_shape")
    assert out["position"]["session"] == "centre" and out["position"]["label"]
    assert out["how_to_run"] == content.connector_text()  # what was served beside the step stays served


def test_no_other_question_of_the_part_is_anywhere_in_the_connectors_answer(world):
    out = world.call("read_session_script", {"session": "centre"})
    assert "questions" not in out and "method" not in out, "the part's whole list, or its whole method, is still pushed"
    dump = json.dumps(out, ensure_ascii=False)
    others = other_texts("centre", "1.1")
    assert len(others) >= 10, "the check would be vacuous: the part has more questions than that"
    assert [t for t in others if t in dump] == [], "another question of the part reaches the AI"
    assert QUESTION["1.1"]["text"] in dump, "the current question's words are in the answer (must-allow)"


def test_a_read_with_no_part_named_is_one_step_too_the_same_as_naming_the_open_part(world):
    out = world.call("read_session_script", {})
    assert set(out) >= STEP_KEYS and "questions" not in out
    assert out["position"] == world.call("read_session_script", {"session": "centre"})["position"]


def test_the_page_read_still_returns_the_whole_part_unchanged(world):
    page = read(world.store)  # the person, via the web: what the page's setup read serves
    ids = [x["id"] for x in file_questions("centre")]
    assert len(ids) >= 10 and [x["id"] for x in page["questions"]] == ids
    assert all(x == QUESTION[x["id"]] for x in page["questions"]), "a question object of the page's read was changed"
    assert {"questions", "position", "drafts", "placeholders", "how_to_run"} <= set(page)
    # the operation, asked as an AI, is the whole part too: only the connector's tool cuts the step (other tests read it so)
    assert [x["id"] for x in ai_read(world, session="centre")["questions"]] == ids


def test_the_step_is_the_one_the_page_logic_names_at_every_point_of_the_part(world):
    trace = walk(world)
    assert len(trace) >= 6, "the walk did not get through the part"
    ids = []
    for out, _ in trace:
        assert set(out) >= STEP_KEYS and "questions" not in out
        qid = out["position"]["question_id"]
        ids.append(qid)
        if qid is not None:
            assert out["question"] == QUESTION[qid], "the question is not the file's own object"
            assert out["ai"] == QUESTION[qid]["ai"] and out["answer_shape"] == QUESTION[qid].get("answer_shape")
    assert len(set(ids)) == len(ids), f"a step came twice: {ids}"
    assert ids[:5] == ["1.1", "1.1b", "1.2", "1.3a", "1.4a"] and ids[5] == "1.8a", "the order is the page's order"
    assert "1.4b" not in ids, "a question only the person answers (ai: none) was named to the AI"
    assert ids[-1] is None
    # the page's own position, asked after the same saves, is the connector's position (one logic, called twice)
    assert ai_read(world, session="centre")["position"] == trace[-1][0]["position"]
    assert any(out.get("answer_shape") for out, _ in trace if out["position"]["question_id"]), (
        "no step carried a shape: the check cannot fail"
    )


def test_the_ai_skips_the_check_only_the_person_answers_but_the_page_does_not(world):
    walk(world, limit=5)  # 1.1 .. 1.4a saved
    ai = world.call("read_session_script", {"session": "centre"})
    page = read(world.store, session="centre")
    assert page["position"]["question_id"] == "1.4b", "the page names the person's own check"
    assert ai["position"]["question_id"] == "1.8a" and ai["question"]["id"] == "1.8a"
    assert ai["position"]["to_answer_in_app"] == ["1.4b"]


# ================================================================ 2. save carries the next step
def test_each_save_carries_the_next_step_in_the_same_shape_and_it_is_what_a_read_gives(world):
    trace = walk(world)
    saves = [(out, saved) for out, saved in trace if saved is not None]
    assert len(saves) >= 6
    for i, (out, saved) in enumerate(saves):
        assert saved["ok"] is True
        nxt = saved["next"]
        assert set(nxt) >= STEP_KEYS, f"the save of {out['position']['question_id']} carries no step"
        assert nxt["position"]["question_id"] != out["position"]["question_id"], "the step did not move on"
        assert step_of(nxt) == step_of(trace[i + 1][0]), "the next step of a save is not the one a read gives next"
        assert "questions" not in nxt
    assert saves[0][1]["next"]["question"]["id"] == "1.1b"
    assert saves[1][1]["next"]["question"]["id"] == "1.2"


def test_after_the_last_question_the_save_says_the_part_is_done(world):
    trace = walk(world)
    last_save = trace[-2][1]
    nxt = last_save["next"]
    assert nxt["question"] is None and nxt["position"]["question_id"] is None, "the part is not said to be done"
    assert nxt["why"] is None and nxt["how"] == [] and nxt["answer_shape"] is None and nxt["ai"] is None
    assert nxt["position"] == trace[-1][0]["position"], "the done position is the one a read gives"
    # beside it: a save in the middle of the part does not say done
    assert trace[0][1]["next"]["question"] is not None


def test_a_refused_save_names_the_same_step_again_and_nothing_moves(world):
    first, saved, refused, after = calls(
        world,
        [
            ("read_session_script", {"session": "centre"}),
            ("save_draft", answer_of("1.1")),
            ("save_draft", {"session": "centre", "question": "1.1b", "value": {"not": "a text"}}),
            ("read_session_script", {"session": "centre"}),
        ],
    )
    assert saved["next"]["question"]["id"] == "1.1b"
    assert isinstance(refused, tuple) and refused[0] == "refused", "a value of the wrong shape was accepted"
    error = refused[1]
    assert error["rule"] == "a_draft_value_has_the_wrong_shape"
    again = error["detail"]["step"]
    assert set(again) >= STEP_KEYS and again["question"]["id"] == "1.1b"
    assert again == step_of(saved["next"]), "the refusal names a different step than the one just asked"
    assert step_of(after) == again, "the refused save moved the position"


# ================================================================ 3. why and how, served from the file, how cut from the guide
def test_why_and_how_are_served_for_the_question_that_carries_them_how_byte_for_byte_from_the_guide(swap, tmp_path):
    swap.use(fixture_script(TWO))
    w = make_world(tmp_path)
    try:
        first, saved, second = calls(
            w,
            [
                ("read_session_script", {"session": "centre"}),
                ("save_draft", answer_of("1.1")),
                ("read_session_script", {"session": "centre"}),
            ],
        )
        assert first["question"]["id"] == "1.1"
        assert first["why"] == TWO["1.1"]["why"]
        assert first["how"] == served_how(["setting-a-goal"]), "not the guide's own words, byte for byte"
        nxt = saved["next"]
        assert nxt["question"]["id"] == "1.1b" and nxt["why"] == TWO["1.1b"]["why"]
        assert nxt["how"] == served_how(["setting-a-goal", "the-habits"]), (
            "not in the order named, or not byte for byte"
        )
        assert step_of(second) == step_of(nxt)
        # must-refuse beside the must-allow: the first step carries nothing of the second question's why or of a section it did not name
        dump = json.dumps(first, ensure_ascii=False)
        assert "FIXTURE-WHY-TWO" not in dump and SECTIONS["the-habits"] not in dump
        assert "questions" not in first and "method" not in first
    finally:
        close_world(w)


def test_a_question_with_no_why_and_no_how_serves_none_and_an_empty_list_never_an_invention(swap, tmp_path):
    script = fixture_script(TWO)
    for part in script[
        "sessions"
    ]:  # the real content gives 1.2 a why and a how since A2: the fixture takes them away to keep the case
        for x in part["questions"]:
            if x["id"] == "1.2":
                for k in ("why", "how", "ai_note"):
                    x.pop(k, None)
    swap.use(script)
    w = make_world(tmp_path)
    try:
        plan = [("read_session_script", {"session": "centre"})]
        plan += [
            ("save_draft", answer_of("1.1")),
            ("save_draft", answer_of("1.1b")),
            ("read_session_script", {"session": "centre"}),
        ]
        *_, at_1_2 = calls(w, plan)
        assert at_1_2["question"]["id"] == "1.2"
        assert at_1_2["why"] is None and at_1_2["how"] == []
    finally:
        close_world(w)


def test_the_file_holds_anchors_never_the_methods_own_words_so_the_words_live_once():
    script = fixture_script(TWO)
    assert content.check_script(script) == [], "a good why and how are refused"
    asked = [x for p in script["sessions"] for x in p["questions"] if "how" in x]
    assert {"1.1", "1.1b"} <= {x["id"] for x in asked}  # the fixture's two, among the real content's (A2)
    for x in asked:  # nothing of the method's wording is copied into the file: an anchor is a name, not text
        assert all(isinstance(a, str) and not re.search(r"\s", a) and a.split("#")[0] in SECTIONS for a in x["how"])


def test_an_unknown_anchor_fails_at_load_and_a_known_one_does_not():
    bad = fixture_script({"1.1": {"why": "w", "how": ["setting-a-goal", "no-such-section"]}})
    problems = content.check_script(bad)
    assert problems and any("1.1" in line and "no-such-section" in line for line in problems), problems
    assert content.check_script(fixture_script({"1.1": {"why": "w", "how": ["setting-a-goal"]}})) == []


def test_the_start_check_of_the_server_reports_the_unknown_anchor(swap):
    routes = mod("web.routes.setup")
    assert routes.script_problems() == []
    swap.use(fixture_script({"1.1b": {"why": "w", "how": ["no-such-section"]}}))
    problems = mod("web.routes.setup").script_problems()
    assert problems and any("1.1b" in line and "no-such-section" in line for line in problems), problems


@pytest.mark.parametrize("bad", ["", "   ", 5, ["a list"]])
def test_a_why_that_is_not_words_fails_at_load(bad):
    problems = content.check_script(fixture_script({"1.1": {"why": bad, "how": ["setting-a-goal"]}}))
    assert problems and any("1.1" in line and "why" in line for line in problems), problems
    assert (
        content.check_script(fixture_script({"1.1": {"why": "a real why"}})) == []
    )  # a why with words, and no how, is fine


def test_the_real_file_keeps_its_why_and_how_to_the_same_rules():
    """Vacuous while the content has none; holds the content that comes later (the strong model writes it) to the rules."""
    for part in content.load_script()["sessions"]:
        for x in [*part["questions"], *[y for b in part.get("branches", []) for y in b.get("questions", [])]]:
            if "why" in x:
                assert isinstance(x["why"], str) and x["why"].strip(), x["id"]
            for anchor in x.get("how", []):
                assert anchor.split("#")[0] in SECTIONS, (x["id"], anchor)
    assert content.check_script(content.load_script()) == []


# ================================================================ 4. how_to_run: the loop and the invariants, 350 words; the guide stays one call away
def instructions(name):
    return (CONTENT / name).read_text(encoding="utf-8")


def test_how_to_run_is_at_most_350_words_in_the_file_and_as_served(world):
    for text in (content.connector_text(), instructions("connector-v2.md"), instructions("connector.md")):
        assert len(text.split()) <= 350, f"{len(text.split())} words"
    served = world.call("read_session_script", {"session": "centre"})["how_to_run"]
    assert served == content.connector_text() and len(served.split()) <= 350
    # the invariants of the loop are still said (must-allow beside the cap: a text cut to nothing cannot pass)
    for pattern, what in (
        (r"one question (per message|at a time)", "one question at a time"),
        (r"Not yet known", "`Not yet known`"),
        (r"invent", "never invent"),
        (r"the person (writes|decides)", "the person decides"),
        (r"refus", "what to do with a refusal"),
        (r"save_and_suggest", "suggestions only where the question allows"),
        (r"read_session_script", "the read tool"),
        (r"save_draft", "the save tool"),
        (r"read_method_guide", "where to read more"),
    ):
        assert re.search(pattern, served, re.I), f"how_to_run no longer says: {what}"


def test_read_method_guide_with_a_part_returns_its_sections_byte_for_byte(world):
    plain, with_part, other = calls(
        world,
        [
            ("read_method_guide", {}),
            ("read_method_guide", {"session": "centre"}),
            ("read_method_guide", {"session": "routine"}),
        ],
    )
    assert "guide" in plain and len(re.findall(r"^## ", plain["guide"], re.M)) == 11, (
        "without a part it is the whole guide, as today"
    )
    centre = next(p for p in content.load_script()["sessions"] if p["id"] == "centre")
    assert [m["section"] for m in with_part["method"]] == centre["method"]
    assert [m["text"] for m in with_part["method"]] == [SECTIONS[s] for s in centre["method"]]
    assert "guide" not in with_part, "a part asked for, the whole guide came"
    assert [m["section"] for m in other["method"]] != [m["section"] for m in with_part["method"]]


# ================================================================ 5. privacy: the new fields go through the one filter, the switch on or off
def test_why_how_and_question_pass_the_privacy_filter_unchanged_and_the_filter_still_filters(swap, tmp_path):
    swap.use(fixture_script(TWO))
    private = content.private_questions(content.load_script())
    on = make_world(tmp_path, name="on")
    off = make_world(tmp_path, reads_why=False, name="off")
    try:
        served_on = calls(on, [("read_session_script", {"session": "centre"})])[0]
        served_off = calls(off, [("read_session_script", {"session": "centre"})])[0]
        step = step_of(served_on)
        assert step["why"] == TWO["1.1"]["why"] and step["how"] == served_how(["setting-a-goal"])
        assert view.ai_filter({"step": step}, False, private) == {"step": step}, (
            "the filter would change the step: it holds person data"
        )
        assert view.ai_filter({"step": step}, True, private) == {"step": step}
        assert step_of(served_off) == step, "the switch off hides the why, the how or the question"
        assert served_off["ai_reads_why"] is False
        # the filter is not a no-op in the same place: a private key goes with the switch off and stays with it on
        probe = {"step": step, "price": "1000"}
        assert view.ai_filter(probe, False, private) == {"step": step}
        assert view.ai_filter(probe, True, private) == probe
    finally:
        close_world(on)
        close_world(off)
