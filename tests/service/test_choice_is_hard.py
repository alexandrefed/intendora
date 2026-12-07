"""When the choice is hard: the optional offer at the end of the guide's section 5 (Alexandre accepted the 5/25 rule on 1 Dec; setup script 2.0.8).
Written by the lead.

The offer is the wording of the owner's review page of 1 Dec, first topic, word for word: no number of items, no "avoid"
said to the person, no name. It is the LAST bullet of section 5, so the questions that link to its bullets by number still land; the two choice
questions (4.7, the one to start with; 4.5, which ones first) point at it in their ai_note and serve it in their `how`.
"""

from intendora import content

BULLET = (
    "- **When the choice is hard.** Offer this once, and only if they want it: `Write down everything that pulls at your time, whether or not it"
    " serves [centre goal]. Mark the few that matter most now. The others wait on purpose: they are not for spare moments, and you will look at"
    " them again at your monthly review.` The marked ones are the candidates. Save each of the others with `Not now, later`, in the person's"
    " words. Never ask for a number of items, and never say avoid."
)


def question(qid):
    return next(q for p in content.load_script()["sessions"] for q in p["questions"] if q["id"] == qid)


def test_the_offer_is_the_last_bullet_of_section_5_word_for_word():
    section = next(t for t in content.guide_sections().values() if t.startswith("## 5. "))
    bullets = [line for line in section.split("\n") if line.startswith("- ")]
    assert bullets[-1] == BULLET  # must-match
    quoted = BULLET.split("`")[1]
    assert "avoid" not in quoted.lower() and not any(ch.isdigit() for ch in quoted)  # what the person hears
    assert tuple(map(int, content.load_script()["version"].split("."))) >= (2, 0, 8)
    assert content.check_script(content.load_script()) == []  # every anchor still lands


def test_the_two_choice_questions_point_at_it_and_serve_it():
    for qid in ("4.7", "4.5"):
        q = question(qid)
        assert "When the choice is hard" in q["ai_note"], qid
        assert "the-pillars-around-the-centre#8" in q["how"], qid
        assert "When the choice is hard" in content.how_for({"how": ["the-pillars-around-the-centre#8"]})[0]["text"]
