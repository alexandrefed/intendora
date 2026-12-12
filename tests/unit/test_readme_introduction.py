"""Decision 0018 and PRD amendment A-37 (Story 13.1): what the README's introduction says, checked as facts, not as sentences.

The introduction is the README before `## How it uses Relate`: the title, the For judges block and the `## Use case` section. The writer's wording is free; what is pinned is the headline (the owner's
choice, verbatim), that "who" names all three starting points, that "what" names the centre goal, the eight pillars and
Milestones, Quests and Habits, that a not-for line exists, that no word of the glossary's "Never used for it" column is in the
README or CREDITS.md, and the glossary's "Square" entry. Each pattern has a good and a bad sample sentence below it, so a pattern
that matches everything (or nothing) cannot let the check pass.
"""

import importlib.util
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
README = ROOT / "README.md"
CREDITS = ROOT / "CREDITS.md"
GLOSSARY = ROOT / "docs" / "GLOSSARY.md"
HEADLINE = "Set your goal. Do your Squares. Reach it."


def readme():
    return README.read_text(encoding="utf-8")


def introduction():
    text = readme()
    cut = re.search(r"^## How it uses Relate\s*$", text, re.M)
    assert cut, "the README has no '## How it uses Relate' heading"
    return text[: cut.start()]


def visible_lines(html_and_markdown):
    """The lines a reader sees: tags dropped (a <br> is a line break), emphasis marks and heading marks dropped, empties dropped."""
    t = re.sub(r"<br\s*/?>", "\n", html_and_markdown)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", t)
    lines = [re.sub(r"^[#\s]+|[*_]+", "", line).strip() for line in t.splitlines()]
    return [line for line in lines if line]


def paragraph(label):
    """The introduction's paragraph that opens with the bold label (such as `**Who it is for.**`)."""
    for block in re.split(r"\n\s*\n", introduction()):
        if re.match(rf"\s*\*\*{label}", block):
            return " ".join(block.split())
    raise AssertionError(f"the introduction has no paragraph that opens with a bold '{label}...' label")


# ----------------------------------------------------------------------------------------------------------- (a) the headline


def test_the_headline_is_the_first_text_after_the_title_and_exactly_the_owners_words():
    lines = [line for line in visible_lines(introduction()) if " · " not in line]  # the navigation row is not text
    assert lines[0] == "Intendora", lines[:3]
    assert lines[1] == HEADLINE, lines[1]
    assert readme().count(HEADLINE) >= 1


def test_the_old_headline_that_puts_the_ai_first_is_gone():
    assert "Your AI as a goal coach" not in readme()
    assert HEADLINE in readme()  # must-allow beside it: the new one is there


# ---------------------------------------------------------------------------------------- (b) who: the three starting points

NO_GOAL = re.compile(
    r"(no|without a|do(es)?n.t have a|do(es)?n.t know (what|which) (goal|to aim)|can.?t (fix|pick|choose|name|decide on)( a| your)? goal"
    r"|cannot (fix|pick|choose|name|decide on)( a| your)? goal|not (yet )?(have|found|chosen) a goal)[^.;]*",
    re.I,
)
TOO_MANY = re.compile(
    r"too many (goals|things|projects|priorities)|many goals at once|several goals at once|goals at once", re.I
)
NO_PATH = re.compile(
    r"(one|a|single|main) goal[^.;]{0,80}\b(no|without|but no|not)\b[^.;]{0,30}\b(path|way|plan|route|idea how|how to)",
    re.I,
)


def test_the_three_patterns_match_their_own_kind_of_sentence_and_not_the_others():
    """Guards the checks below: each pattern accepts a sentence of its kind and refuses a sentence of another kind."""
    assert NO_GOAL.search("You have no goal yet.") and NO_GOAL.search("People with no goal yet.")
    assert NO_GOAL.search("You cannot pick a goal.")
    assert not NO_GOAL.search("Anyone with one goal that matters, a sport or a craft.")
    assert TOO_MANY.search("You carry too many goals at once.") and TOO_MANY.search("too many goals")
    assert not TOO_MANY.search("Anyone with one goal that matters.")
    assert NO_PATH.search("You have one goal and no path to it.") and NO_PATH.search(
        "One goal, but no way to reach it."
    )
    assert not NO_PATH.search("Anyone with one goal that matters, who keeps losing it in the noise of the day.")


def test_who_it_is_for_says_what_the_person_feels_and_what_the_app_does_about_it():
    # The owner's wording: three lines on what the person feels, then one sentence on what the app does about it. It is a
    # label, a short list and a closing sentence, so read everything up to the next bold label.
    found = re.search(r"\*\*Who.*?(?=\n\*\*What)", introduction(), re.S)
    assert found, "the introduction has no 'Who it is for' before 'What it does'"
    who = " ".join(found.group(0).split())
    for feeling in ("ambitions", "picture where you want to be", "getting closer"):
        assert feeling in who, f"the 'who' part leaves out: {feeling}\n{who}"
    for does in ("focus", "set your goal", "break it into pieces"):
        assert does in who, f"the 'who' part leaves out what the app does: {does}\n{who}"


# ------------------------------------------------------------------------------------------------------------- (c) what


def test_what_it_does_names_the_centre_goal_the_eight_pillars_and_milestones_quests_habits():
    what = paragraph(r"What")
    assert re.search(r"(centre|main) goal", what), what  # the owner's word for the gold square is "the main goal"
    assert re.search(r"(eight|\b8\b) pillars", what), what
    for word in ("Milestones", "Quests", "Habits"):
        assert word in what, f"'{word}' is not in the 'what' paragraph:\n{what}"


# ------------------------------------------------------------------------------------------------------------- (d) not for


def test_a_not_for_sentence_exists_in_the_introduction():
    text = " ".join(" ".join(visible_lines(introduction())).split())
    assert re.search(r"(^|[.!?:]\s+)(Not for|It is not for)\b", text), (
        "no sentence starts with 'Not for' or 'It is not for'"
    )
    # must-refuse sample: "for" later in a sentence is not enough
    assert not re.search(r"(^|[.!?:]\s+)(Not for|It is not for)\b", "A tool for people who want it. Who it is for.")
    assert re.search(r"(^|[.!?:]\s+)(Not for|It is not for)\b", "Who it is for. Not for teams or contests.")


# ------------------------------------------------------------------------------ (e) no glossary "never used" word in README


def guard():
    spec = importlib.util.spec_from_file_location(
        "glossary_guard_for_readme", ROOT / "tests" / "unit" / "test_glossary_words_never_used.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# Exact phrases a forbidden word is allowed in, each with its reason, per file. Keep this list short: the glossary wins.
README_ALLOWED = {
    (
        "README.md",
        "~/.local/share/intendora",
    ): "the Linux data folder is named by the XDG standard, not a word the product chooses",
    (
        "README.md",
        "validate(data) and GridFileInvalid",
    ): "code identifiers of the file tree: a function and an exception name, not prose",
    (
        "README.md",
        "the tasks in a notes folder that point at an archived or missing goal",
    ): "describes the `tasks-check` command, which reads the to-do lists of a notes app, not Intendora's Steps (renamed with it)",
}
URL = re.compile(r"https?://[^\s)\"'>]+")  # an address is not words a person reads
assert all(README_ALLOWED.values())


def readme_violations(source, text):
    g = guard()
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = g._without_identifiers(URL.sub(" ", text))
    for (src, phrase), _ in README_ALLOWED.items():
        if src == source:
            text = text.replace(phrase, " ")
    return g.violations(source, "text", text, g.forbidden_words())


def test_the_guard_bites_on_readme_shaped_text_and_lets_clean_text_through():
    """Must-refuse and must-allow in one: a sentence with a retired word fails; the allowed path alone passes."""
    assert [w for _, _, w, _, _ in readme_violations("README.md", "Break the goal into sub-goals.")] == ["sub-goal"]
    assert readme_violations("README.md", "Add one Habit to this Goal; the grid shows the next Step.") == []
    assert readme_violations("README.md", "Your grid is in ~/.local/share/intendora on Linux.") == []
    assert (
        readme_violations("README.md", "[Relate](https://pypi.org/project/relate-db/) holds it.") == []
    )  # a link target
    assert [w for _, _, w, _, _ in readme_violations("README.md", "Each project has a routine.")] == [
        "project",
        "routine",
    ]


def test_no_word_the_glossary_forbids_is_in_the_readme():
    found = readme_violations("README.md", readme())
    assert not found, "\n".join(f"'{w}' (glossary term: {t}) in: ...{a}..." for _, _, w, t, a in found)


def test_no_word_the_glossary_forbids_is_in_the_credits():
    found = readme_violations("CREDITS.md", CREDITS.read_text(encoding="utf-8"))
    assert not found, "\n".join(f"'{w}' (glossary term: {t}) in: ...{a}..." for _, _, w, t, a in found)


def test_the_glossary_forbids_share_so_the_readme_check_has_that_word_to_bite_on():
    """The builder's glossary table lists `share` as a word never used; without it the README check above would not see it."""
    words = guard().forbidden_words()
    assert "share" in words, "docs/GLOSSARY.md does not list `share` in a 'Never used for it' cell"


# --------------------------------------------------------------------------------------------- (f) the glossary's Square entry


def glossary_table_rows():
    rows = []
    for line in GLOSSARY.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else []
        if len(cells) == 4 and cells[0] not in {"Term", ""} and not set(cells[0]) <= set("-: "):
            rows.append(cells)
    return rows


def test_the_glossary_has_a_square_entry_with_a_capital_about_today_distinct_from_the_place():
    rows = glossary_table_rows()
    capital = [r for r in rows if r[0] == "Square"]
    lower = [r for r in rows if r[0] == "square"]
    assert len(capital) == 1, f"expected one row whose term is exactly 'Square', found {len(capital)}"
    assert re.search(r"\btoday\b", capital[0][1], re.I), (
        f"the Square row does not say what it asks 'today': {capital[0][1]}"
    )
    assert len(lower) == 1 and lower[0][1] != capital[0][1], (
        "the lowercase 'square' (the place) row must stay, with its own meaning"
    )
    assert not re.search(r"\btoday\b", lower[0][1], re.I), "the place's meaning must not be the day's ask"


def test_the_starting_and_connecting_words_have_rows():
    terms = [r[0].lower() for r in glossary_table_rows()]
    for word in ("guide", "connection", "local route", "public address", "web ai"):
        assert any(t.startswith(word) for t in terms), f"no glossary row for '{word}'"


# ------------------------------------------------------------------ the one security sentence (security review of 1 Dec, issue 2)

ONLY_YOU = re.compile(
    r"[^.!?\n]*\bonly you\b[^.!?\n]*\b(machine|computer)\b[^.!?\n]*|[^.!?\n]*\b(machine|computer)\b[^.!?\n]*\bonly you\b[^.!?\n]*",
    re.I,
)


def test_the_readme_says_to_run_it_on_a_machine_only_you_use():
    """The page on 127.0.0.1 trusts every program on that machine, so the README says once where to run it."""
    assert ONLY_YOU.search("Run Intendora on a computer only you use.")
    assert ONLY_YOU.search("Use a machine that only you can log in to.")
    assert not ONLY_YOU.search("Anyone with one goal that matters, on any computer.")  # must-refuse sample
    assert not ONLY_YOU.search("Only you decide. The computer is yours.")  # two sentences, not one
    assert ONLY_YOU.search(readme()), "no sentence says Intendora should run on a machine or computer only you use"
