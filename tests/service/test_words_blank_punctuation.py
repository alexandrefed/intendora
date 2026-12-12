"""A blank filled with a title that ends in punctuation does not double the question's own punctuation; the title stays as stored.

Run: mac-heavy env PYTHONPATH=tests/service:tests/browser:tests INTENDORA_TAILSCALE_APP_BINARY=/nonexistent/tailscale uv run pytest tests/service/test_words_blank_punctuation.py -q -p no:cacheprovider
"""

from types import SimpleNamespace

from conftest import mod


def said(title, text="How does this help [centre goal]?"):
    g = SimpleNamespace(centre={"title": title})
    return mod("ops.setup_needs")._words(text, g, None)


def test_a_title_ending_in_a_full_stop_does_not_double_the_question_mark():
    assert said("Reach 1000 users.") == "How does this help Reach 1000 users?"


def test_a_title_ending_in_a_question_mark_does_not_double_it():
    assert said("Can I reach 1000 users?") == "How does this help Can I reach 1000 users?"


def test_a_title_keeps_its_ending_where_nothing_follows_and_a_plain_title_is_untouched():
    assert said("Reach 1000 users.", "Your goal is [centre goal]") == "Your goal is Reach 1000 users."
    assert said("Row across the lake") == "How does this help Row across the lake?"
