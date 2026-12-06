"""Sharpening the goal-finding (Alexandre's "yes to all", 1 Dec, on the review page "Sharpening goal-finding and refining"; setup script
2.0.9). Written by the lead.

Three changes before the filing, the page's wording word for word, as the last three bullets of the guide's section 3 (so no anchor moves):
a person with no goal can take their test as a first, checkable goal (1.d4's why says so); a vague goal is kept as the direction it is and one
dated line becomes the goal (1.1b's why, and its AI note asks the follow-up); when asked for help after their own list, the AI offers up to three
lines that differ in kind, each with its small test (1.d2's AI note no longer forbids it). Each question serves its bullet in `how`.
"""

from intendora import content

TEST_GOAL = (
    "- **When the person has no goal yet,** the test they picked can be their first goal: `By [date], I will have tried ___ and written down"
    " whether I want more of it.` A date a few weeks away gives the grid room; the date is theirs."
)
DIRECTION = (
    "- **When the answer is a direction, not a finish,** say once that it sounds like something they will keep up rather than finish, and that"
    " it is kept as said. Then ask: `What one thing, true by a date, would show you are going that way?` If they would rather keep the"
    " direction as a goal, it can sit around the centre as an ongoing goal."
)
THREE_LINES = (
    "- **If the person asks for help after writing their own lists,** offer up to three lines built only from what they wrote, differing in"
    " kind: one that carries on what they already do, one for if that path closed, one for if money and other people's opinion did not count."
    " Give each with the small test that would show whether it fits. Label them as suggestions; never pick for them."
)


def question(qid):
    for p in content.load_script()["sessions"]:
        for q in [*p["questions"], *[x for b in p.get("branches", []) for x in b.get("questions", [])]]:
            if q["id"] == qid:
                return q
    raise AssertionError(qid)


def test_section_3_ends_on_the_three_bullets_word_for_word_and_every_anchor_lands():
    section = next(t for t in content.guide_sections().values() if t.startswith("## 3. "))
    lines = [x for x in section.split("\n") if x.strip()]
    assert lines[-3:] == [TEST_GOAL, DIRECTION, THREE_LINES]  # must-match
    assert tuple(map(int, content.load_script()["version"].split("."))) >= (2, 0, 9)
    assert content.check_script(content.load_script()) == []


def test_each_question_says_its_part_and_serves_its_bullet():
    d4, b1, d2 = question("1.d4"), question("1.1b"), question("1.d2")
    assert d4["why"].endswith(
        "If you like, this test can be your first goal: you can write it that way when you come back to the first question."
    )
    # T1 pin change (seed 2.0.13): 1.2 is asked before 1.1b, so the why now points at the test of done asked a little later
    assert b1["why"].endswith("the line that shows you are going that way is your test of done, asked a little later.")
    assert "What one thing, true by a date, would show you are going that way?" in b1["ai_note"]
    assert "do not add goals of your own" not in d2["ai_note"] and "up to three lines" in d2["ai_note"]
    served = {qid: content.how_for(question(qid))[0]["text"] for qid in ("1.d4", "1.1b", "1.d2")}
    assert served == {"1.d4": TEST_GOAL, "1.1b": DIRECTION, "1.d2": THREE_LINES}
