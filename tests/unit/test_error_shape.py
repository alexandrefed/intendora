"""Slice 2b: one error shape for every refusal (architecture 8.1; plan, "Names every slice shares", Errors).
Written by the tester; the builder never edits tests/. Names the tests expect:
    intendora.ops.Refused(rule, message, path="", fix="") and, with the same arguments, Invalid, NotFound, Conflict,
        Unavailable (all in intendora.ops)
    intendora.ops.result.error_body(exc) -> {"ok": False, "error": {code, rule, message, field, fix, nothing_written: True}}
        `field` is the exception's path. relate.IntegrityError -> refused with the constraint's own name as the rule;
        NothingMatched -> refused / nothing_matched; anything else -> internal / something_went_wrong.
    intendora.ops.result.HTTP_STATUS and intendora.ops.result.EXIT: the two tables of the plan, as dicts.
Derived: a constraint error names the constraint it is about (not always one fixed name), and an unknown error never
claims it is the person's fault.
"""

import pytest
import relate

from conftest import mod

KEYS = {"code", "rule", "message", "field", "fix", "nothing_written"}


def ops():
    return mod("ops")


def error_body(exc):
    return mod("ops.result").error_body(exc)


def check_shape(body):
    assert set(body) == {"ok", "error"} and body["ok"] is False, body
    err = body["error"]
    assert set(err) == KEYS, err
    assert isinstance(err["nothing_written"], bool)
    assert isinstance(err["message"], str) and err["message"].strip(), err
    assert isinstance(err["field"], str) and isinstance(err["fix"], str), err
    return err


# ---------------------------------------------------------------- the five classes
CLASSES = [
    ("Invalid", "invalid"),
    ("Refused", "refused"),
    ("NotFound", "not_found"),
    ("Conflict", "conflict"),
    ("Unavailable", "unavailable"),
]


@pytest.mark.parametrize("name,code", CLASSES)
def test_each_error_class_gives_its_code_rule_field_and_fix(name, code):
    exc = getattr(ops(), name)("a_rule_of_its_own", "Plain words about it.", path="position", fix="Do this instead.")
    err = check_shape(error_body(exc))
    assert err == {
        "code": code,
        "rule": "a_rule_of_its_own",
        "message": "Plain words about it.",
        "field": "position",
        "fix": "Do this instead.",
        "nothing_written": True,
    }


@pytest.mark.parametrize("name,code", CLASSES)
def test_path_and_fix_are_optional_and_come_out_as_empty_text(name, code):  # derived
    err = check_shape(error_body(getattr(ops(), name)("a_rule", "A message.")))
    assert err["code"] == code and err["field"] == "" and err["fix"] == ""


def test_refused_keeps_its_old_arguments_and_gains_a_fix():
    r = ops().Refused("a_rule", "A message.", "links[3]")  # the old positional form still works
    assert (r.rule, r.message, r.path, r.fix) == ("a_rule", "A message.", "links[3]", "")
    assert ops().Refused("a_rule", "A message.", fix="Try again.").fix == "Try again."


@pytest.mark.parametrize("name,code", CLASSES)
def test_the_five_classes_are_exceptions_with_the_same_attributes(name, code):
    exc = getattr(ops(), name)("r", "m", path="p", fix="f")
    assert isinstance(exc, Exception)
    assert (exc.rule, exc.message, exc.path, exc.fix) == ("r", "m", "p", "f")


# ---------------------------------------------------------------- what is not ours
def test_nothing_matched_is_a_refusal_with_its_own_rule():
    err = check_shape(error_body(mod("ops.events").NothingMatched("the node n-1 was not found")))
    assert err["code"] == "refused" and err["rule"] == "nothing_matched"
    assert "n-1" in err["message"]  # the words it was raised with are kept


@pytest.fixture
def store(tmp_path, demo):
    s = mod("store").open_store(str(tmp_path / "store"))
    mod("loader").load_grid(s, demo)
    yield s
    s.close()


LINK = "MATCH (a:Node {id:'g-meals'}), (b:Node {id:'g-kitchen'}) CREATE (a)-[:SUPPORTS {%s}]->(b)"


def real_error(store, props):
    with pytest.raises(relate.IntegrityError) as err:
        store.query(LINK % props)
    return err.value


def test_a_constraint_refusal_from_the_database_names_the_constraint(store):
    exc = real_error(store, "id:'l-twin', reason:'r', parent_id:'g-kitchen', position:1, rank:1")
    err = check_shape(error_body(exc))
    assert err["code"] == "refused" and err["rule"] == "one_node_per_position_under_a_parent"


def test_another_constraint_gives_its_own_name_not_a_fixed_one(store):  # derived: the twin of the case above
    exc = real_error(store, "id:'l-bare', parent_id:'g-kitchen', position:7, rank:1")  # no reason
    err = check_shape(error_body(exc))
    assert err["code"] == "refused" and err["rule"] == "a_link_needs_a_reason"


def test_an_error_nobody_expected_is_internal_and_does_not_claim_nothing_was_written():
    err = check_shape(error_body(RuntimeError("the disk melted")))
    assert err["code"] == "internal" and err["rule"] == "something_went_wrong"
    # nothing vouches that its transaction rolled back, so it may have been saved: it says so and does not claim otherwise (test_error_truth.py has the rolled-back twin)
    assert err["nothing_written"] is False
    assert "may or may not have been saved" in err["message"] and "Nothing was written" not in err["message"]


def test_a_relate_error_that_is_not_a_constraint_is_not_called_a_refusal():  # derived
    err = check_shape(error_body(relate.OperationalError("something else broke")))
    assert err["code"] != "refused"


# ---------------------------------------------------------------- the two tables
def test_the_http_status_table_is_the_plan_s():
    assert mod("ops.result").HTTP_STATUS == {
        "invalid": 422, "refused": 409, "not_found": 404, "conflict": 409, "unavailable": 503, "internal": 500,
    }  # fmt: skip


def test_the_exit_code_table_is_the_plan_s():
    assert mod("ops.result").EXIT == {
        "invalid": 2, "refused": 2, "conflict": 2, "not_found": 3, "unreachable": 4, "locked": 5, "internal": 1,
    }  # fmt: skip


@pytest.mark.parametrize(
    "exc_name,status",
    [("Invalid", 422), ("Refused", 409), ("NotFound", 404), ("Conflict", 409), ("Unavailable", 503)],
)
def test_every_error_class_lands_on_its_own_http_status(exc_name, status):
    code = error_body(getattr(ops(), exc_name)("r", "m"))["error"]["code"]
    assert mod("ops.result").HTTP_STATUS[code] == status


def test_an_unexpected_error_lands_on_500():
    code = error_body(RuntimeError("x"))["error"]["code"]
    assert mod("ops.result").HTTP_STATUS[code] == 500
