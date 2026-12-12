"""q-split: the queries package takes one file per family, so slices built side by side never edit the same file.
Written by the tester; the builder never edits tests/. What the builder must implement in intendora/queries/__init__.py:

    - Every other `*.py` file in the queries folder (sorted by file name) whose name does not start with an underscore
      is a "family file". Importing intendora.queries imports each one and re-exports its statements.
    - A statement is a module-level name that is all uppercase (name.isupper()) and bound to a str.
      Lowercase names (helpers, functions) are never re-exported.
    - A family file whose uppercase name is not such a value, or whose uppercase name is already defined in __init__.py or in
      another family file, makes `import intendora.queries` raise (any Exception subclass). The message names the
      statement, and for a duplicate it names BOTH files (their stems, e.g. "aa_one" and "bb_two", or "__init__").
    - An uppercase name bound to a non-empty dict whose keys and values are all str is also a statement (re-exported);
      any other non-str value (int, list, empty dict, dict with a non-str key or value) is refused naming it.
    - The 7 existing dict constants (ALL_LINKS, ...) stay in __init__.py.
    - No statement text changes (the hash test).

Two kinds of test: guards that pass today (nothing lost, text unchanged) and checks on a COPY of the package, loaded under
another name, which never write into src/.
"""

import ast
import hashlib
import importlib
import importlib.util
import json
import pathlib
import shutil
import sys
from itertools import count

import pytest

STATEMENTS = (
    "ACKNOWLEDGEMENT_OF",
    "ACK_OUTCOME",
    "AGENT_WORK_WAITING",
    "ALL_NODES",
    "ALL_PROPOSALS",
    "CLEAR_POSITION",
    "COUNT_EVENTS",
    "COUNT_NODES",
    "CREATE_EVENT_ON_NODE",
    "CREATE_EVENT_ON_SETTINGS",
    "CREATE_SETTINGS",
    "DAY_CELLS",
    "DAY_CELLS_AROUND",
    "DAY_EVENTS_OF",
    "DELETE_STEP_OF",
    "EFFECTIVE",
    "EMPTY_REASON_LINKS_OF",
    "EVENTS_ON_NODE",
    "EVENT_BY_KEY",
    "EVENT_FOR_UNDO",
    "EXPORT_EVENTS_PAGE",
    "GET_META",
    "GET_SEQ",
    "GET_SETTINGS",
    "GOALS_WITH_LIVE_OUTSIDE_THE_CENTRE",
    "ID_TAKEN",
    "KEPT_NOTES",
    "LEFT_GRID_LINKS_OF_STEP",
    "LEFT_GRID_UNDER",
    "LIVE_CHILDREN_AT_POSITION",
    "LIVE_EDGES",
    "LIVE_LINKS_BETWEEN",
    "LIVE_PARENT_OF",
    "LIVE_POSITIONED_CHILDREN",
    "LOW_CAPACITY_DAYS",
    "LOW_CAPACITY_MARK_ON",
    "MARKED_THROUGH_AI",
    "META_VERSION_AND_SEQ",
    "NEXT_SEQ",
    "NODES_WITH_REASON_BUT_NO_SOURCE",
    "NODE_BY_ID",
    "NODE_LABELS",
    "PAGE_CENTRE",
    "PAGE_CHILDREN",
    "PAGE_NODE",
    "PAGE_PARENT",
    "PERSON_DONES_OF_DAY",
    "POSITION_TAKEN",
    "PREDECESSOR_OF",
    "PROPOSALS_WAITING",
    "QUEST_STEPS",
    "READINESS_EVENTS",
    "READINESS_SUPPORTERS",
    "REFLECTIONS_BETWEEN",
    "REFLECTION_ON_DAY",
    "REMOVE_DELIVERED_AT",
    "REMOVE_PLACEMENT_REASON",
    "RESOLVED_BEFORE",
    "RESOLVED_ON_STEPS",
    "ROLE_HABITS",
    "ROLL_GET",
    "ROLL_POSITIONED_STEPS",
    "ROLL_SET",
    "SET_APP_VERSION",
    "SET_DELIVERED_AT",
    "SET_META_VERSION",
    "SET_PLACEMENT_SOURCE",
    "SHOW_CONSTRAINTS",
    "STEP_QUEST",
    "SUCCESSORS_OF",
    "UPDATE_NODE",
    "UPDATE_SETTINGS",
    "UPDATE_SUPPORTS_BY_ID",
    "WAITING_AGENT_DONES_ON",
    "WAITING_UNDER",
)
DICT_CONSTANTS = (
    "ALL_LINKS",
    "COUNT_LINKS",
    "CREATE_LINK",
    "CREATE_NODE",
    "LINK_EVENT_TO_EVENT",
    "NODE_LINKS",
    "UPDATE_LINK",
)
# SHA-256 over "name=value" lines, sorted by name, joined by newlines; a dict value is json.dumps(sort_keys=True).
# the FOLLOWS link (ADR 0009) changed PREDECESSOR_OF, SUCCESSORS_OF and the link dicts; a Habit under a Goal now counts as a child and KEPT_NOTES was added; KEPT_NOTES then read every Note that answers no question, whatever its labels (the setup keeps a Note with the label Note only)
TEXT_SHA256 = "8dc4b3e5fc8a03b010afc1bf5d54708b9c11545076948261681cb41944a54412"

REAL = pathlib.Path(importlib.util.find_spec("intendora").submodule_search_locations[0]) / "queries"
_ids = count()


def _value_text(value):
    return value if isinstance(value, str) else json.dumps(value, sort_keys=True)


@pytest.fixture
def make_pkg(tmp_path):
    """Copy the real queries folder, add family files, import the copy as its own package; returns the module."""
    loaded = []

    def make(files):
        name = f"qcopy_{next(_ids)}"
        folder = tmp_path / name
        shutil.copytree(REAL, folder, ignore=shutil.ignore_patterns("__pycache__"))
        for fname, text in files.items():
            (folder / fname).write_text(text, encoding="utf-8")
        spec = importlib.util.spec_from_file_location(
            name, folder / "__init__.py", submodule_search_locations=[str(folder)]
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        loaded.append(name)
        spec.loader.exec_module(module)
        return module

    yield make
    for key in list(sys.modules):
        if any(key == n or key.startswith(n + ".") for n in loaded):
            del sys.modules[key]


# ---- guards: pass today, must still pass after the split


def test_the_real_package_has_82_public_names_and_still_exports_each():
    queries = importlib.import_module("intendora.queries")
    assert len(STATEMENTS) + len(DICT_CONSTANTS) == 82
    for name in STATEMENTS:
        value = getattr(queries, name)
        assert isinstance(value, str) and value.strip(), name
    for name in DICT_CONSTANTS:
        assert isinstance(getattr(queries, name), dict) and getattr(queries, name), name


def _names_bound_in_init(init_file):
    """The uppercase names that __init__.py itself binds at module level (its own source, parsed), never the ones
    a family file adds."""
    tree = ast.parse(pathlib.Path(init_file).read_text(encoding="utf-8"))
    names = set()
    for node in tree.body:
        targets = (
            node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        )
        names |= {t.id for t in targets if isinstance(t, ast.Name) and t.id.isupper()}
    return names


def test_no_statement_of_init_appeared_or_vanished_unannounced():
    assert _names_bound_in_init(REAL / "__init__.py") == set(STATEMENTS) | set(DICT_CONSTANTS)


def test_a_family_file_adding_a_name_leaves_the_init_guard_green(tmp_path):
    folder = tmp_path / "queries"
    shutil.copytree(REAL, folder, ignore=shutil.ignore_patterns("__pycache__"))
    (folder / "zz_new_family.py").write_text('ZZ_NEW_STATEMENT = "MATCH (n) RETURN n"\n', encoding="utf-8")
    assert _names_bound_in_init(folder / "__init__.py") == set(STATEMENTS) | set(DICT_CONSTANTS)


def test_a_statement_added_to_init_turns_the_init_guard_red(tmp_path):
    folder = tmp_path / "queries"
    shutil.copytree(REAL, folder, ignore=shutil.ignore_patterns("__pycache__"))
    with (folder / "__init__.py").open("a", encoding="utf-8") as f:
        f.write('\nZZ_SNEAKED_IN = "x"\n')
    assert _names_bound_in_init(folder / "__init__.py") != set(STATEMENTS) | set(DICT_CONSTANTS)


def test_the_text_of_every_statement_is_unchanged():
    queries = importlib.import_module("intendora.queries")
    names = sorted(STATEMENTS + DICT_CONSTANTS)
    digest = hashlib.sha256("\n".join(f"{n}={_value_text(getattr(queries, n))}" for n in names).encode()).hexdigest()
    assert digest == TEXT_SHA256


# ---- a family file is picked up (fails today)


def test_a_new_family_file_is_exposed_and_the_old_statements_remain(make_pkg):
    pkg = make_pkg({"zz_test_family.py": 'ZZ_TEST_STATEMENT = "MATCH (n:Node) RETURN n"\n'})
    assert pkg.ZZ_TEST_STATEMENT == "MATCH (n:Node) RETURN n"
    assert pkg.DAY_CELLS == importlib.import_module("intendora.queries").DAY_CELLS


def test_without_the_family_file_the_statement_is_absent(make_pkg):
    pkg = make_pkg({})
    assert not hasattr(pkg, "ZZ_TEST_STATEMENT")
    assert pkg.DAY_CELLS


def test_file_names_do_not_decide_whether_a_family_loads(make_pkg):
    pkg = make_pkg({"aa_x.py": 'AA_STATEMENT = "A"\n', "zz_y.py": 'ZZ_STATEMENT = "Z"\n'})
    assert (pkg.AA_STATEMENT, pkg.ZZ_STATEMENT) == ("A", "Z")


# ---- refusals, each beside its twin


def test_a_duplicate_between_two_family_files_is_refused_naming_both_files_and_the_statement(make_pkg):
    with pytest.raises(Exception) as err:
        make_pkg({"aa_one.py": 'SAME_NAME = "one"\n', "bb_two.py": 'SAME_NAME = "two"\n'})
    text = str(err.value)
    assert "aa_one" in text and "bb_two" in text and "SAME_NAME" in text


def test_two_family_files_with_different_names_are_fine(make_pkg):
    pkg = make_pkg({"aa_one.py": 'NAME_ONE = "one"\n', "bb_two.py": 'NAME_TWO = "two"\n'})
    assert (pkg.NAME_ONE, pkg.NAME_TWO) == ("one", "two")


def test_redefining_a_statement_of_init_is_refused_naming_the_file_and_the_statement(make_pkg):
    with pytest.raises(Exception) as err:
        make_pkg({"zz_dup.py": 'DAY_CELLS = "something else"\n'})
    text = str(err.value)
    assert "zz_dup" in text and "__init__" in text and "DAY_CELLS" in text


def test_a_non_string_statement_is_refused_naming_it(make_pkg):
    with pytest.raises(Exception) as err:
        make_pkg({"zz_bad.py": "ZZ_BAD = 5\n"})
    assert "ZZ_BAD" in str(err.value)


def test_a_dict_of_strings_in_a_family_file_is_accepted_and_exposed(make_pkg):
    pkg = make_pkg({"zz_dict.py": 'ZZ_BY_TYPE = {"Goal": "MATCH (g)", "Step": "MATCH (s)"}\n'})
    assert pkg.ZZ_BY_TYPE == {"Goal": "MATCH (g)", "Step": "MATCH (s)"}


@pytest.mark.parametrize(
    ("body", "name"),
    [
        ('ZZ_BAD_DICT = {"a": 1}\n', "ZZ_BAD_DICT"),
        ('ZZ_BAD_KEY = {1: "a"}\n', "ZZ_BAD_KEY"),
        ("ZZ_EMPTY = {}\n", "ZZ_EMPTY"),
        ('ZZ_LIST = ["a"]\n', "ZZ_LIST"),
    ],
)
def test_a_dict_that_is_not_all_strings_or_is_empty_or_a_list_is_refused_naming_it(make_pkg, body, name):
    with pytest.raises(Exception) as err:
        make_pkg({"zz_bad.py": body})
    assert name in str(err.value)


def test_a_family_dict_named_like_an_existing_statement_is_refused_naming_both(make_pkg):
    with pytest.raises(Exception) as err:
        make_pkg({"zz_dup.py": 'CREATE_NODE = {"Goal": "x"}\n'})
    text = str(err.value)
    assert "zz_dup" in text and "__init__" in text and "CREATE_NODE" in text


def test_a_family_dict_and_a_family_string_with_the_same_name_are_refused(make_pkg):
    with pytest.raises(Exception) as err:
        make_pkg({"aa_one.py": 'SAME = "s"\n', "bb_two.py": 'SAME = {"a": "b"}\n'})
    text = str(err.value)
    assert "aa_one" in text and "bb_two" in text and "SAME" in text


def test_a_string_statement_beside_it_is_accepted(make_pkg):
    assert make_pkg({"zz_good.py": 'ZZ_GOOD = "ok"\n'}).ZZ_GOOD == "ok"


def test_lowercase_helpers_are_not_re_exported(make_pkg):
    text = 'helper_text = "x"\n\n\ndef build():\n    return "y"\n\n\nZZ_ONE = "one " + build()\n'
    pkg = make_pkg({"zz_family.py": text})
    assert pkg.ZZ_ONE == "one y"
    assert not hasattr(pkg, "helper_text") and not hasattr(pkg, "build")


def test_a_file_starting_with_an_underscore_is_not_loaded(make_pkg):
    pkg = make_pkg({"_private.py": 'ZZ_HIDDEN = "h"\nZZ_BAD = 5\n', "zz_open.py": 'ZZ_OPEN = "o"\n'})
    assert pkg.ZZ_OPEN == "o"
    assert not hasattr(pkg, "ZZ_HIDDEN")
