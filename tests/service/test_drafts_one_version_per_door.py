"""A stale save from a door that already holds a version replaces that version, so two bursts of the person's typing leave one version of hers,
not one per pause; a version from another door is kept beside it (check 69 still holds), and typing back the held value drops her version.
Written by the lead (no tester could run on 30 Nov).

The fault, found by the two-versions page tests on 30 Nov (test_typing_in_two_bursts_leaves_one_version_of_hers_not_one_per_pause): each
stale save appended a version, so a person editing an AI's answer in two bursts got two versions of her own beside the AI's.
"""

from support_setup_drafts_and_tools import body, draft, save
from test_drafts import ai, store  # noqa: F401  (the fixtures)

AI_WORDS = "Forty minutes, whenever."


def test_two_bursts_from_the_page_over_an_ai_answer_leave_one_version_of_hers(store, ai):  # noqa: F811
    save(store, body("6.7a", AI_WORDS), ai)  # rev 1, written through the AI
    first = save(store, body("6.7a", "An hour", base_rev=0))  # her first burst, over the AI's words: a version
    second = save(store, body("6.7a", "An hour a day.", base_rev=0))  # her second burst
    assert first["result"]["conflict"] is True and second["result"]["conflict"] is True
    d = draft(store, "centre|6.7a|0")
    assert d["value"] == AI_WORDS and d["rev"] == 1
    assert [(a["value"], a["written_via"]) for a in d["alts"]] == [
        ("An hour a day.", "web")
    ]  # must-match: one, the latest


def test_a_version_from_another_door_is_kept_beside_hers(store, ai):  # noqa: F811
    save(store, body("6.7a", "Half an hour."))  # rev 1, on the page
    save(store, body("6.7a", "Half an hour, weekdays.", base_rev=1))  # rev 2
    save(store, body("6.7a", AI_WORDS, base_rev=1), ai)  # stale, through the AI
    save(store, body("6.7a", "An hour", base_rev=1))  # stale, the page
    save(store, body("6.7a", "An hour a day.", base_rev=1))  # stale, the page again
    d = draft(store, "centre|6.7a|0")
    assert [(a["value"], a["written_via"]) for a in d["alts"]] == [(AI_WORDS, f"ai:{ai.id}"), ("An hour a day.", "web")]


def test_typing_back_the_held_value_drops_her_version(store, ai):  # noqa: F811
    save(store, body("6.7a", AI_WORDS), ai)
    save(store, body("6.7a", "An hour", base_rev=0))
    out = save(store, body("6.7a", AI_WORDS, base_rev=0))  # she types the AI's words again: no disagreement left
    assert out["result"]["conflict"] is False
    d = draft(store, "centre|6.7a|0")
    assert d["value"] == AI_WORDS and d["alts"] == []
