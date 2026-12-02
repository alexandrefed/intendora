"""`GET /api/traceability`, the page's read of the traceability lists (step 16b; Story 11.2). Written by the tester; the builder never edits tests/.

Pinned: the route is in the hosted route golden as a GET (`tests/fixtures/hosted-signin-golden/routes.json`, changed here; `test_hosted_signin_pin` compares it with the app's table); it is computer only, so it is declared by no phone route and
`test_phone_door.py`'s expected sets stay as they are (the twin: `/api/node/{node_id}` is a declared phone route); the person gets `{"ok": true, "lists": ..., "titles": ...}`; an agent caller is answered through the page door's `AiReadFilter`
(`view.ai_filter`), so with `ai_reads_why` off its answer is the filter of the person's.
"""

import pytest
from support_backup_restore_export import demo_store
from support_readiness_and_acknowledge import AGENT
from support_record_and_patch import CLOCK_MON, ORIGIN, good, post

from conftest import mod


@pytest.fixture
def store(tmp_path):
    s = demo_store(tmp_path)
    yield s
    s.close()


@pytest.fixture
def page(client, store):
    return client(store, allowed_origins=[ORIGIN], clock=CLOCK_MON)


def test_it_is_answered_as_a_read_only_and_is_in_no_phone_route(page):
    assert page.get("/api/traceability").status_code == 200
    for method in ("POST", "PUT", "DELETE", "PATCH"):
        answer = page.request(method, "/api/traceability", headers={"Origin": ORIGIN}, json={})
        assert answer.status_code in (404, 405), (method, answer.status_code)
    reach = mod("web.phone_reach")
    routes, _operations = reach.collect("intendora.web.routes")
    declared = {*reach.APP_PHONE_ROUTES, *routes}
    assert "/api/node/{node_id}" in declared  # the twin: a page read that is on the phone
    assert "/api/traceability" not in declared  # computer only


def test_the_person_gets_the_lists_with_their_titles(page):
    answer = page.get("/api/traceability")
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["ok"] is True and {"lists", "titles"} <= set(body)


def test_an_agent_is_answered_through_the_page_doors_filter(page):
    first = page.get("/api/traceability")
    assert first.status_code == 200, first.text
    person = first.json()
    good(post(page, "set_settings", {"ai_reads_why": False, "idempotency_key": "off-1"}))
    private = mod("content").private_questions(mod("content").load_script())
    agent = page.get("/api/traceability", headers=AGENT)
    assert agent.status_code == 200, agent.text
    assert agent.json() == mod("view").ai_filter(person, False, private)
    assert "ok" in agent.json() and "lists" in agent.json()  # the filter takes nothing the lists need
