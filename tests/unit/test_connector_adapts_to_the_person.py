"""The AI's general instructions say it may adapt how it asks, and that the grid's own rules still hold (the owner's words, 12 Dec)."""

import pathlib

TEXT = (pathlib.Path(__file__).resolve().parents[2] / "src" / "intendora" / "content" / "connector.md").read_text(
    "utf-8"
)
SENTENCE = "If the person asks to work another way, adapt how you ask; the grid's own rules still hold."


def test_the_sentence_is_there_whole():
    assert SENTENCE in " ".join(TEXT.split())


def test_every_other_instruction_is_still_there():
    flat = " ".join(TEXT.split())
    for kept in (
        "Read first: read_setup.",
        "Ask one question per message",
        "never recite",
        "Save what they say at once; their words are the confirmation.",
        "Name a kind of square only once it is saved and on the grid.",
        "never on a promise",
        "One page link at most per message",
        "Follow guide.for_you.reminders.",
        "save with items for a batch they agreed",
        "Never praise, score or blame.",
    ):
        assert kept in flat, kept
