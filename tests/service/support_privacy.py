"""Step 5c5: the planted store and the helpers shared by test_privacy.py. Written by the tester; the builder never edits tests/.

A distinct marker string is planted in every private field of the centre Goal (architecture 7.5 Goal row, AD-23), in the obstacle plans, in the before and after text of one
event on the centre, and in a draft of every private question that takes plain text (the list of architecture 8.3: `stores` or `stores_also` under `purposes.`, `look_back.`
or `obstacles`). `ai_reads_why` is set as the test asks. Every marker is invented; none is a real person's text.
"""

import json

from support_record_and_patch import NOW_MON
from support_setup_drafts_and_tools import body, loaded_store, save, set_setting

from conftest import mod

PURPOSE_FIELDS = (
    "purpose_for_me_counted", "purpose_for_me_uncounted", "purpose_for_others_counted", "purpose_for_others_uncounted",
    "purpose_whose_goal", "purpose_my_part", "sentence_by_date", "sentence_for_others", "named_person", "why_more",
    "price", "price_worth_it",
)  # fmt: skip
FIELD_MARKERS = {field: f"MK5C5-{field.replace('_', '-')}-x91" for field in PURPOSE_FIELDS}
LOOK_BACK_MARKER = "MK5C5-look-back-successes-x91"
OBSTACLE_WHEN, OBSTACLE_WILL = "MK5C5-obstacle-when-x91", "MK5C5-obstacle-iwill-x91"
EVENT_MARKER = "MK5C5-event-why-x91"
# the private questions that take a plain text answer through `save_draft` (the others need a choice or a list)
DRAFT_QUESTIONS = (
    "1.3a", "1.3b", "1.5", "1.8b", "2.1", "2.2", "2.3", "2.4", "2.5", "2.6", "2.7a", "3.3", "3.4", "3.6", "3.8", "7.1",
)  # fmt: skip
DRAFT_MARKERS = {q: f"MK5C5-draft-{q.replace('.', '-')}-x91" for q in DRAFT_QUESTIONS}

PRIVATE_MARKERS = [
    *FIELD_MARKERS.values(), LOOK_BACK_MARKER, EVENT_MARKER, OBSTACLE_WHEN, OBSTACLE_WILL, *DRAFT_MARKERS.values(),
]  # fmt: skip
OBSTACLE_MARKERS = [OBSTACLE_WHEN, OBSTACLE_WILL]


def plant(store):
    """Plant every marker. The fields are written as Cypher (no operation sets them all), the event through the real event writer, the drafts through the real `save_draft`."""
    sets = ", ".join(f"n.{field} = ${field}" for field in FIELD_MARKERS)
    params = {
        **FIELD_MARKERS,
        "look_back_json": json.dumps({"successes": [LOOK_BACK_MARKER]}),
        "obstacles_json": json.dumps([{"when": OBSTACLE_WHEN, "i_will": OBSTACLE_WILL}]),
    }
    done = store.query(
        f"MATCH (n:Node {{id: 'g-centre'}}) SET {sets}, n.look_back_json = $look_back_json, n.obstacles_json = $obstacles_json RETURN count(n) AS n",
        params,
    )
    assert done[0]["n"] == 1

    def write_event(tx):
        ctx = mod("ops.context").context_for(tx.query, "person", "web", now=NOW_MON)
        mod("ops.events").append_event(
            tx,
            ctx,
            "edit_node",
            node_id="g-centre",
            before={"why_more": EVENT_MARKER},
            after={"why_more": EVENT_MARKER + "-after"},
        )

    store.transaction(write_event)
    for question, marker in DRAFT_MARKERS.items():
        save(store, body(question, marker, item="0", scope="centre"))


def planted_store(path, reads_why=False):
    store = loaded_store(path)
    plant(store)
    set_setting(store, "ai_reads_why", reads_why)
    return store


def parts_with_drafts():
    """The setup parts that hold a planted draft question."""
    from support_setup_drafts_and_tools import SESSION_OF

    return sorted({SESSION_OF[q] for q in DRAFT_QUESTIONS})


def leaks(text, markers=PRIVATE_MARKERS):
    """The markers found in a text."""
    return [m for m in markers if m in text]
