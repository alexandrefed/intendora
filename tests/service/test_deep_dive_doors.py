"""16c doors: the three reads of the deep dive are declared, not on the phone, and answered to an agent through the page door's one privacy filter. Written by the tester; the builder never edits tests/.

(1) The hosted route table lists `GET /api/audits`, `GET /api/graph` and `GET /api/history` (tests/fixtures/hosted-signin-golden/routes.json, checked by test_hosted_signin_pin.py).
(2) Each is declared in its route module's `PHONE_ROUTES` or deliberately not: the module `deep_16c` says `PHONE_ROUTES = []` and `PHONE_OPERATIONS = []` in writing (computer-only), so none of the three is on a phone's reach
    while the day's own read is (the twin), which keeps the reach table of test_phone_door.py true.
(3) A caller that is an agent is answered through `AiReadFilter` (`view.ai_filter`) on each of the three paths, one assertion each; the person in the app is not (the twin). The answers carry no private key today,
    so the check is that the filter ran, by a spy that calls through, and that an agent's answer is the person's answer filtered.
"""

import pytest
from support_backup_restore_export import demo_store
from support_record_and_patch import CLOCK_MON, ORIGIN

from conftest import mod

PATHS = ["/api/graph?page=1", "/api/history?node_id=s-clean-out&page=1", "/api/audits"]
AGENT = {"Intendora-Agent": "helper"}


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def test_the_deep_dive_module_declares_no_phone_reach_in_writing():
    import importlib

    module = importlib.import_module("intendora.web.routes.deep_dive")
    assert module.PHONE_ROUTES == [] and module.PHONE_OPERATIONS == []


@pytest.mark.parametrize("path", PATHS)
def test_each_of_the_three_reads_answers_the_person_and_only_as_a_read(page, path):
    assert page.get(path).status_code == 200, path
    for method in ("POST", "PUT", "DELETE"):
        answer = page.request(method, path, headers={"Origin": ORIGIN}, json={})
        assert answer.status_code in (404, 405), (method, path, answer.status_code)


def test_none_of_the_three_reads_is_on_a_phones_reach_and_the_days_own_read_is():
    routes, _operations = mod("web.phone_reach").collect("intendora.web.routes")
    reach = set(routes) | set(mod("web.phone_reach").APP_PHONE_ROUTES)
    for path in ("/api/graph", "/api/history", "/api/audits"):
        assert path not in reach, f"{path} reaches a phone"
    assert "/api/day" in reach  # the twin: the table is the real one


@pytest.mark.parametrize("path", PATHS)
def test_an_agent_is_answered_through_the_filter_and_the_person_is_not(page, monkeypatch, path):
    seen = []
    view = mod("view")
    original = view.ai_filter

    def spy(result, *rest):
        seen.append(result)
        return original(result, *rest)

    monkeypatch.setattr(view, "ai_filter", spy)
    person = page.get(path)
    assert person.status_code == 200 and person.json()["ok"] is True and seen == [], "the person's answer was filtered"
    agent = page.get(path, headers=AGENT)
    assert agent.status_code == 200 and len(seen) >= 1, "the agent's answer did not pass the filter"
    assert agent.json() == original(person.json(), True, mod("content").private_questions(mod("content").load_script()))
