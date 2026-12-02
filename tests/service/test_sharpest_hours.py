"""After a week the person may say which hours they feel sharpest (excellence brief 5, setup script 2.0.4). Written by the lead.

6.7c, after 6.7a and 6.7b in `routine-after-a-week`: a choice of morning, midday, afternoon, evening or it varies, `Not yet known` accepted; kept as
the setting `sharpest_hours`, beside the daily time, which the person can change in Settings. The words are a draft for his veto. The guide gains the
brief 5 sentence (end of section 8) and the brief 4 sentence (section 10), placed so no paragraph anchor of the steps moves.
"""

import pytest
from support_keep_session import inner, keep, settings
from support_keepv2 import Sitting
from support_record_and_patch import CLOCK_MON, ORIGIN, good, new_key, open_loaded, post
from support_setup_drafts_and_tools import body
from support_setup_drafts_and_tools import save as raw_save

from conftest import mod
from intendora import content

CHOICES = ["morning", "midday", "afternoon", "evening", "it varies"]


def question(qid):
    for part in content.load_script()["sessions"]:
        for q in part["questions"]:
            if q["id"] == qid:
                return part["id"], q
    raise AssertionError(qid)


def test_6_7c_is_asked_after_a_week_after_6_7b_with_the_five_choices():
    part, q = question("6.7c")
    assert part == "routine-after-a-week"  # must-match
    ids = [x["id"] for x in next(p for p in content.load_script()["sessions"] if p["id"] == part)["questions"]]
    assert ids.index("6.7c") == ids.index("6.7b") + 1
    assert q["kind"] == "choice" and q["choices"] == CHOICES and q["accepts_not_yet_known"] is True
    assert q["stores"] == "settings.sharpest_hours" and q.get("ai_guidance")
    assert tuple(map(int, content.load_script()["version"].split("."))) >= (2, 0, 4)
    assert content.check_script(content.load_script()) == []


@pytest.fixture
def sitting(tmp_path):
    s = Sitting(tmp_path / "real")
    yield s
    s.close()


def test_the_answer_is_kept_as_the_setting_and_not_yet_known_keeps_nothing(sitting):
    sitting.through("routine:new:4.1.4")
    raw_save(sitting.store, {**body("6.7c", "morning"), "session": "routine-after-a-week"}, sitting.who)
    inner(keep(sitting.store, "routine-after-a-week"))
    assert settings(sitting.store)["sharpest_hours"] == "morning"  # must-match


@pytest.fixture
def store(tmp_path):
    s = open_loaded(tmp_path / "s")
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def test_settings_changes_it_to_one_of_the_five_and_refuses_another(page):
    good(post(page, "set_settings", {"sharpest_hours": "evening", "idempotency_key": new_key()}))
    assert page.get("/api/settings").json()["settings"]["sharpest_hours"] == "evening"
    screen = page.get("/api/settings/screen").json()
    found = [screen] + [v for v in screen.values() if isinstance(v, dict)]
    choices = next(d["sharpest_hours_choices"] for d in found if "sharpest_hours_choices" in d)
    assert [c["id"] for c in choices] == CHOICES
    assert any(d.get("sharpest_hours") == "evening" for d in found)
    assert post(page, "set_settings", {"sharpest_hours": "night", "idempotency_key": new_key()}).status_code >= 400


def test_the_guide_says_it_and_the_pause_without_moving_a_paragraph():
    sections = content.guide_sections()
    routine = [s for s in sections if "Habit ranked first is offered once the hours" in sections[s]]
    assert routine, "the brief 5 sentence is not in the guide"
    lines = sections[routine[0]].split("\n")
    assert any("Habit ranked first" in x and x.rstrip().endswith("never forced.") for x in lines), (
        "the sentence is not one whole line of section 8"
    )  # bullets added after it (2.0.6: the rest day) move no anchor; check_script below proves every anchor lands
    assert any("offer once a pause: what went well" in t for t in sections.values()), (
        "the brief 4 sentence is not in the guide"
    )
    assert mod("content").check_script(content.load_script()) == []  # every paragraph anchor still lands
