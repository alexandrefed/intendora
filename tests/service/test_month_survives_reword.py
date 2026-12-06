"""Walk F4: a goal given a month ("September 2028") stays a month through a reword of its short name and the page.

The reword of the short name moved the centre's date to `2028-09-30` and the page showed "30 September 2028", a day nobody gave. Ported onto `save`: a correction after Keep changes a field of the kept goal
and leaves its date alone.
"""

from types import SimpleNamespace

from support_setup import Sitting

from conftest import mod


def _centre_date(s, goal):
    """The date the setup read hands out for the centre goal."""
    read = mod("ops.setup_needs").read(s.store, dict(s.who.kw))
    nodes = [n for n in _walk(read) if isinstance(n, dict) and n.get("id") == goal and "fields" in n]
    assert nodes, read
    return nodes[0]["fields"]["target_date"]


def _walk(x):
    yield x
    for v in x.values() if isinstance(x, dict) else x if isinstance(x, list) else ():
        yield from _walk(v)


def test_a_month_stays_a_month_after_a_reworded_title(tmp_path):
    s = Sitting(tmp_path / "k")
    try:
        s.centre()
        goal = s.ids["centre"]
        before = s.store.query("MATCH (n:Node {id: $id}) RETURN properties(n) AS p", {"id": goal})[0]["p"]
        assert (
            str(before["target_date"]) == "2028-09-30" and before["date_precision"] == "month"
        )  # stored as its last day with precision month (the last merge); what is handed out is YYYY-MM
        assert _centre_date(s, goal) == "2028-09"
        out = mod("ops.setup_save").save(
            s.store, {"id": goal, "fields": {"title": "A reworded short name"}}, actor="person", via="web"
        )
        assert out["ok"], out
        after = s.store.query("MATCH (n:Node {id: $id}) RETURN properties(n) AS p", {"id": goal})[0]["p"]
        assert after["title"] == "A reworded short name"
        assert str(after["target_date"]) == "2028-09-30" and after["date_precision"] == "month", after
        assert _centre_date(s, goal) == "2028-09"
    finally:
        s.close()


def test_a_question_with_a_month_date_says_by_not_on():
    """Walk F7: `If this line is true on September 2028, is it done?`: a month is not a day to be on."""
    words = mod("ops.setup_needs")._words
    month = SimpleNamespace(centre={"title": "x", "target_date": "2028-09"})
    day = SimpleNamespace(centre={"title": "x", "target_date": "2028-09-30"})
    text = "If this line is true on [date], is it done?"
    assert words(text, month, None) == "If this line is true by September 2028, is it done?"
    assert words(text, day, None) == "If this line is true on 30 September 2028, is it done?"
