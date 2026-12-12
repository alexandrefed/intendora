"""The person may hand notes to the setup, and may write their graph as one Markdown file to hand over.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_notes_handed_over.py -q -p no:cacheprovider

* The first read's packet carries the instruction, word for word (rule 16 of the script, version 2.2.3), and a read-only tool lists every question of the setup with what it saves.
* `intendora notes` writes every main goal, pillar and reason of a store (both demo stores, copied first) as plain Markdown with no id in it, for the person only.
* A recorded conversation: notes answer the main goal and three pillars, each is saved once in the notes' words with the reasons the notes give; a pillar whose notes are silent about its reason is asked; a thing the person did not confirm is never saved.
"""

import json
import pathlib
import re
import shutil

import pytest
from support_g_world import World
from support_setup_end import WEDNESDAY

from conftest import mod

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
DEMO = ROOT / "demo"

RULE_16 = "Notes handed over. The person may hand you notes, a summary or a file at any moment, from another conversation or another tool. Read all of it before you answer. Match what it says to the setup's questions, in the order the tool that lists every setup question gives them (it says what each saves and which are open now; the others come later or are answered already, which the setup read shows). A notes file's line \"In my own words\" is the person's own wording of the main goal: save it in the same save as the main goal, as its told_as field, so the setup does not ask for it again. For each question the notes answer, say back in one short message what you found, in the person's own words from the notes, and save it once they confirm: one confirmation for each question, never one for each field, and never a second one. Where the notes are silent or unclear, ask that question as usual. Save nothing the person did not say or confirm. Never invent a reason: the reason on a link comes from the notes or from the person, and otherwise stays Not yet known. Every question still gets its turn: a question the notes answer is confirmed, never dropped. At the end, tell the person what came from their notes and what is still open."
POINTER = "The person may hand you notes or a file at any moment: follow guide.for_you.notes_handed_over, and map them to the setup's questions, which the tool that lists every setup question gives in order (guide.for_you.questions holds those open now)."

# the notes a person handed over (invented): they answer the main goal and three pillars, and are silent about the reason of the third
NOTES = """# What I have said so far
My goal: have my pottery stall open every Saturday at the market by June.
It is reached when: I have sold something at the stall on four Saturdays in a row.
Pillars: Make the pots (because a stall with nothing on it teaches me nothing); Sell at the market (because the money has to come from people, not from me); Keep the studio tidy.
Also mentioned, but I have not decided: learn to throw big vases.
"""


@pytest.fixture
def world(tmp_path):
    made = World.open(tmp_path / "store")
    made.clock = WEDNESDAY
    made.new_connection()
    yield made
    made.close()


# ---------------------------------------------------------------- the instruction
def test_the_script_holds_rule_16_word_for_word_and_is_version_2_2_6():
    script = json.loads((ROOT / "src" / "intendora" / "content" / "sessions.json").read_text(encoding="utf-8"))
    assert script["version"] == "2.2.8"
    rule = next(r for r in script["rules"] if r["id"] == 16)
    assert rule["text"] == RULE_16
    assert [r["id"] for r in script["rules"]] == list(range(1, 18))


def test_the_first_read_carries_the_instruction_and_points_to_it(world):
    out = world.needs()
    assert out["guide"]["for_you"]["notes_handed_over"] == RULE_16
    assert POINTER in out["start"]
    assert [q["part"] for q in out["guide"]["for_you"]["questions"]], "the questions open now are listed"


def test_the_page_is_not_told_the_ai_instruction(world):
    out = world.needs("page")
    assert "guide" not in out
    assert "open_questions" not in out and "parts_reached" not in out and "open_question_ids" not in out
    assert POINTER not in out.get("start", "")


def test_a_started_setup_with_an_older_guide_still_gets_the_instruction():
    """A stored guide kept by a setup that has started (so never replaced) may lack rule 16: the packaged script's words are handed over."""
    older = type("G", (), {"guide": {"rules": [{"id": 1, "text": "An older rule."}]}})()
    assert mod("ops.setup_needs")._notes_rule(older) == RULE_16
    held = type("G", (), {"guide": {"rules": [{"id": 16, "text": "As the store holds it."}]}})()
    assert mod("ops.setup_needs")._notes_rule(held) == "As the store holds it."


# ---------------------------------------------------------------- the whole list of questions
def test_the_tool_lists_every_question_in_the_scripts_order_with_what_each_saves(world):
    tool = next(t for t in mod("mcp.setup_tools").TOOLS if t.name == "read_setup_questions")
    assert tool.writes is False
    out = tool.run(world.store, world.caller())
    assert out["ok"] is True
    listed = out["questions"]
    script = json.loads((ROOT / "src" / "intendora" / "content" / "sessions.json").read_text(encoding="utf-8"))
    count = sum(
        1
        for p in script["sessions"]
        for q in [*p["questions"], *(y for b in p.get("branches") or [] for y in b["questions"])]
        if q["text"]
    )
    assert len(listed) == count
    assert [q["part"] for q in listed][0] == script["sessions"][0]["title"]
    assert {q["state"] for q in listed} == {"open", "later"}
    assert [q["state"] for q in listed].count("open") == 1, "a fresh setup has one question open: the main goal"
    for q in listed:
        assert q["ask"] and q["saves"]
        assert not re.search(r"\b\d\.\w+\b", q["saves"]), q


def test_reading_every_question_records_nothing(world):
    before = world.store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"]
    mod("ops.setup_needs").questions(world.store, world.caller(), now=world.clock)
    assert world.store.query("MATCH (e:Event) RETURN count(e) AS n")[0]["n"] == before


# ---------------------------------------------------------------- the notes file
def _copy(tmp_path, name):
    target = tmp_path / name
    shutil.copytree(DEMO / name, target)
    return target


@pytest.mark.parametrize("name", ["store-build", "store-doug"])
def test_the_notes_file_holds_every_main_goal_pillar_and_reason_of_a_demo_store(tmp_path, capsys, name):
    store_dir = _copy(tmp_path, name)
    out_file = tmp_path / "out" / "notes.md"
    code = mod("cli").main(["notes", "--as-person", "--store", str(store_dir), "--out", str(out_file)])
    assert code == 0, capsys.readouterr()
    text = out_file.read_text(encoding="utf-8")
    store = mod("store").open_store(str(store_dir), read_only=True)
    try:
        rows = store.query("MATCH (n:Goal) RETURN n.id AS id, n.title AS title, n.role AS role")
        centres = [r for r in rows if r["role"] == "centre"]
        pillars = [r for r in rows if r["role"] == "pillar"]
        reasons = store.query(
            "MATCH (a:Goal)-[r:SUPPORTS]->(b) WHERE a.role = 'pillar' AND r.ended_at IS NULL RETURN r.reason AS reason"
        )
        ids = [r["id"] for r in store.query("MATCH (n:Node) RETURN n.id AS id")]
    finally:
        store.close()
    assert len(centres) == 1 and pillars, "the demo store holds one main goal and its pillars"
    assert "## My main goal" in text and centres[0]["title"] in text
    for pillar in pillars:
        assert pillar["title"] in text, pillar
    assert reasons, "the demo pillars carry reasons"
    for r in reasons:
        assert " ".join(r["reason"].split()) in text, r
    for node_id in ids:
        assert not re.search(rf"(?<![\w-]){re.escape(node_id)}(?![\w-])", text), (
            f"the id {node_id} is in the notes file"
        )
    assert len(text.splitlines()) > 12 and "[[" not in text


def test_the_notes_file_is_for_the_person_only_and_never_goes_inside_the_store(tmp_path, capsys):
    store_dir = _copy(tmp_path, "store-doug")
    assert (
        mod("cli").main(["notes", "--agent", "some-ai", "--store", str(store_dir), "--out", str(tmp_path / "x.md")])
        != 0
    )
    assert not (tmp_path / "x.md").exists()
    assert (
        mod("cli").main(["notes", "--as-person", "--store", str(store_dir), "--out", str(store_dir / "notes.md")]) != 0
    )
    assert not (store_dir / "notes.md").exists()


def test_the_default_place_is_exports_beside_the_store(tmp_path, capsys):
    store_dir = _copy(tmp_path, "store-doug")
    assert mod("cli").main(["notes", "--as-person", "--store", str(store_dir)]) == 0
    made = list((tmp_path / "exports").glob("intendora-notes-*.md"))
    assert len(made) == 1 and made[0].read_text(encoding="utf-8").startswith("# What I have said about my goals")


# ---------------------------------------------------------------- the recorded conversation
def goals_centre_title(goals):
    return next(n["title"] for n in goals if n.get("role") == "centre")


def _titles(world, role):
    return [n["title"] for n in world.state()["nodes"] if n.get("role") == role]


def test_notes_answer_the_main_goal_and_three_pillars_each_is_saved_once_and_the_silent_step_is_asked(world):
    """The AI reads NOTES, says back what it found for one question at a time and saves each on the person's yes (every save below is one such yes)."""
    first = world.needs()
    assert "guide" in first and first["next"]["save"]["type"] == "Goal"
    # one confirmation for the main goal: its words and its finish line, saved in one save, in the notes' words
    world.ai(
        {
            "type": "Goal",
            "fields": {
                "role": "centre",
                "title": "Have my pottery stall open every Saturday at the market by June",
                "test_of_done": "I have sold something at the stall on four Saturdays in a row",
            },
        }
    )
    # one confirmation for the three pillars together: the two with a reason in the notes carry it, the third has none, so none is invented
    kept = [
        ("Make the pots", "A stall with nothing on it teaches me nothing"),
        ("Sell at the market", "The money has to come from people, not from me"),
    ]
    for title, reason in kept:
        world.ai({"type": "Goal", "fields": {"title": title, "role": "pillar", "lasting": True}, "reason": reason})
    world.ai({"type": "Goal", "fields": {"title": "Keep the studio tidy", "role": "pillar", "lasting": True}})
    state = world.state()
    goals = [n for n in state["nodes"] if n["type"] == "Goal"]
    assert sorted(n["title"] for n in goals if n.get("role") == "pillar") == sorted(
        ["Make the pots", "Sell at the market", "Keep the studio tidy"]
    ), "each pillar is saved once"
    assert len([n for n in goals if n.get("role") == "centre"]) == 1
    assert not any("vases" in str(n.get("title")) for n in state["nodes"]), (
        "what the person did not confirm is never saved"
    )
    reasons = {link["from"]: link.get("reason") for link in state["links"] if link["kind"] == "SUPPORTS"}
    by_title = {n["title"]: n["id"] for n in goals}
    assert reasons[by_title["Make the pots"]] == kept[0][1]
    assert reasons[by_title["Sell at the market"]] == kept[1][1]
    assert not reasons.get(by_title["Keep the studio tidy"]), (
        "no reason was invented for the pillar the notes are silent about"
    )
    # the silent steps are asked: the notes said nothing of how the person would tell the main goal, so the next question is that one, and the reason of the third pillar is still listed as missing
    after = world.needs()
    nxt = after["next"]
    assert nxt["save"].get("field") == "told_as" and nxt["save"]["id"] == by_title[goals_centre_title(goals)], nxt
    assert not [n for n in goals if n.get("role") == "centre" and n.get("told_as")], "nothing was invented for it"
    assert any("Keep the studio tidy" in phrase for phrase in after["guide"]["for_you"]["still_missing"]), after[
        "guide"
    ]["for_you"]["still_missing"]


# ---------------------------------------------------------------- the notes file handed back
def _parse_notes(text):
    """What an AI reading the notes file finds: the main goal's words and finish line, and each pillar with its kind and its reason."""
    centre = re.search(r"## My main goal\n\n\*\*(.+?)\*\*\n\n((?:- .+\n)+)", text)
    facts = dict(line[2:].split(": ", 1) for line in centre.group(2).splitlines())
    pillars = []
    for block in re.split(r"\n### ", text.split("## My pillars\n", 1)[1])[1:]:
        title, _, rest = block.partition("\n")
        got = dict(line[2:].split(": ", 1) for line in rest.splitlines() if re.match(r"- [^:]+: ", line))
        pillars.append((title.strip(), got["Kind"] == "kept up for good", got["Why it helps the main goal"]))
    return centre.group(1), facts["It is reached when"], pillars


@pytest.mark.parametrize("name", ["store-build", "store-doug"])
def test_the_notes_file_of_a_demo_store_handed_back_lands_the_same_main_goal_and_pillars_with_the_same_reasons(
    tmp_path, capsys, name
):
    store_dir = _copy(tmp_path, name)
    out_file = tmp_path / "notes.md"
    assert mod("cli").main(["notes", "--as-person", "--store", str(store_dir), "--out", str(out_file)]) == 0
    title, test_of_done, pillars = _parse_notes(out_file.read_text(encoding="utf-8"))
    assert pillars
    fresh = World.open(tmp_path / "fresh")
    fresh.clock = WEDNESDAY
    fresh.new_connection()
    try:
        fresh.ai({"type": "Goal", "fields": {"role": "centre", "title": title, "test_of_done": test_of_done}})
        for pillar_title, lasting, reason in pillars:
            fresh.ai(
                {
                    "type": "Goal",
                    "fields": {"title": pillar_title, "role": "pillar", "lasting": lasting},
                    "reason": reason,
                }
            )
        landed = fresh.state()
    finally:
        fresh.close()
    source = mod("store").open_store(str(store_dir), read_only=True)
    try:
        was = source.query("MATCH (n:Goal) RETURN n.title AS title, n.role AS role, n.test_of_done AS done")
        why = {
            r["title"]: " ".join(r["reason"].split())
            for r in source.query(
                "MATCH (a:Goal)-[r:SUPPORTS]->(b) WHERE a.role = 'pillar' AND r.ended_at IS NULL RETURN a.title AS title, r.reason AS reason"
            )
        }
    finally:
        source.close()
    centre = next(r for r in was if r["role"] == "centre")
    got_centre = [n for n in landed["nodes"] if n.get("role") == "centre"]
    assert [(n["title"], n["test_of_done"]) for n in got_centre] == [(centre["title"], centre["done"])]
    got = {n["title"]: n["id"] for n in landed["nodes"] if n.get("role") == "pillar"}
    assert sorted(got) == sorted(r["title"] for r in was if r["role"] == "pillar")
    said = {link["from"]: link.get("reason") for link in landed["links"] if link["kind"] == "SUPPORTS"}
    assert {t: " ".join(said[i].split()) for t, i in got.items()} == why


def test_a_relative_path_to_a_folder_outside_a_repository_is_not_refused_from_inside_one(tmp_path, capsys, monkeypatch):
    import subprocess

    repo = tmp_path / "clone"
    (tmp_path / "away").mkdir()
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    store_dir = _copy(tmp_path / "away", "store-doug")
    monkeypatch.chdir(repo)  # the person runs it from inside the clone, with paths that climb out of it
    code = mod("cli").main(["notes", "--as-person", "--store", "../away/store-doug", "--out", "../away/my-notes.md"])
    assert code == 0, capsys.readouterr()
    assert (tmp_path / "away" / "my-notes.md").exists() and store_dir.exists()


def test_a_path_really_inside_a_repository_is_refused_naming_the_place(tmp_path, capsys, monkeypatch):
    import subprocess

    repo = tmp_path / "clone"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    store_dir = _copy(tmp_path / "elsewhere", "store-doug") if (tmp_path / "elsewhere").mkdir() is None else None
    monkeypatch.chdir(repo)
    code = mod("cli").main(["notes", "--as-person", "--store", str(store_dir), "--out", "my-notes.md"])
    assert code != 0 and "clone" in capsys.readouterr().err
