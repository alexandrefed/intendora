"""Slice 4b (plan section 1b): the text of the systemd unit and of the macOS LaunchAgent that Intendora writes. Pure: no stub, no child process.

Names the builder must provide, in the new module `intendora.service`:
    unit_text(program, data_home=None) -> str        the systemd user unit; `program` is an absolute path, `data_home` the INTENDORA_HOME
                                                      folder when one was set during the guide, else None
    plist_text(program, data_home, home_was_set=False) -> str or bytes
                                                      the LaunchAgent as a property list (plistlib can read it); `data_home` is where the
                                                      log goes, always given; `home_was_set` is True when INTENDORA_HOME was set during
                                                      the guide, and only then does EnvironmentVariables carry it (the unit's rule; owner's
                                                      ruling B of the orchestrator)

Each refusal sits next to its allowed twin: a unit with no `After=default.target` also has the `[Install]` it needs; an `Environment=` line
that is absent without a data folder is present with one.

Contracts chosen where the plan is silent:
  - the Description line is the one the plan prints, because `service --remove` knows a unit is Intendora's by it (so it is pinned whole);
  - `StartLimitIntervalSec=60` is under [Unit] (the plan prints it there; newer systemd ignores it under [Service]);
  - the property list's label is `org.intendora`, the name of the file the plan writes (`org.intendora.plist`).
"""

import os
import plistlib

import pytest
from support_service import DESCRIPTION, unit_lines, unit_value

PROGRAM = "/home/someone/.local/bin/intendora"
DATA = "/srv/intendora-data"


def unit(program=PROGRAM, data_home=None):
    from intendora import service

    return service.unit_text(program, data_home)


def plist(program=PROGRAM, data_home=DATA, home_was_set=False):
    from intendora import service

    raw = service.plist_text(program, data_home, home_was_set)
    return plistlib.loads(raw if isinstance(raw, bytes) else raw.encode())


@pytest.mark.parametrize(
    "section, key, value",
    [
        ("Unit", "StartLimitIntervalSec", "60"),
        ("Service", "Type", "simple"),
        ("Service", "ExecStart", f"{PROGRAM} start --remembered"),
        ("Service", "UMask", "0077"),
        ("Service", "Restart", "on-failure"),
        ("Service", "RestartSec", "5"),
        ("Service", "MemoryHigh", "768M"),
        ("Service", "MemoryMax", "1G"),
        ("Service", "NoNewPrivileges", "yes"),
        ("Install", "WantedBy", "default.target"),
    ],
)
def test_the_unit_holds_each_setting_of_the_boxs_own_unit_in_its_own_section(section, key, value):
    assert unit_value(unit(), section, key) == value


def test_the_unit_has_no_after_default_target_because_that_is_an_ordering_cycle_systemd_breaks_by_dropping_a_start_job():
    text = unit()
    assert os.path.isabs(unit_value(text, "Service", "ExecStart").split()[0])
    after = [v for sec in unit_lines(text).values() for k, v in sec if k == "After"]
    assert not any("default.target" in v for v in after), after
    assert (
        unit_value(text, "Install", "WantedBy") == "default.target"
    )  # the twin: the boot target is there, as an [Install] and not as an After


def test_the_start_limit_window_is_under_unit_and_not_under_service():
    sections = unit_lines(unit())
    assert ("StartLimitIntervalSec", "60") in sections["Unit"]
    assert all(k != "StartLimitIntervalSec" for k, _ in sections["Service"])


def test_the_description_is_the_line_that_says_who_wrote_the_unit_and_how_to_remove_it():
    assert unit_value(unit(), "Unit", "Description") == DESCRIPTION


@pytest.mark.parametrize("data_home", [None, DATA])
def test_the_environment_line_is_there_only_when_the_data_folder_was_set(data_home):
    lines = [(k, v) for sec in unit_lines(unit(data_home=data_home)).values() for k, v in sec if k == "Environment"]
    assert lines == ([] if data_home is None else [("Environment", f"INTENDORA_HOME={data_home}")])


def test_only_the_program_path_differs_between_two_units_for_two_programs():
    other = "/opt/tools/bin/intendora"
    one, two = unit(), unit(other)
    assert one != two
    assert one.replace(PROGRAM, other) == two


def test_the_plist_is_a_property_list_with_the_label_the_program_and_the_remembered_start():
    doc = plist()
    assert doc["Label"] == "org.intendora"
    assert doc["ProgramArguments"] == [PROGRAM, "start", "--remembered"]


def test_the_plist_starts_at_login_and_restarts_only_after_a_failure():
    doc = plist()
    assert doc["RunAtLoad"] is True
    assert doc["KeepAlive"] == {"SuccessfulExit": False}  # a clean exit (the person stopped it) is not restarted


def test_the_plist_writes_its_log_in_the_data_folder_and_keeps_files_private():
    doc = plist(data_home=DATA)
    assert doc["StandardOutPath"] == f"{DATA}/intendora.log"
    assert doc["StandardErrorPath"] == f"{DATA}/intendora.log"
    assert doc["Umask"] == 0o077  # the plan's `Umask` 63, which is the same number


def test_the_plist_follows_the_program_and_the_data_folder_it_is_given():
    doc = plist("/opt/tools/bin/intendora", "/elsewhere")
    assert doc["ProgramArguments"][0] == "/opt/tools/bin/intendora"
    assert doc["StandardOutPath"] == "/elsewhere/intendora.log"


def test_the_plist_carries_the_data_folder_in_its_environment_when_it_was_set():
    assert plist(home_was_set=True)["EnvironmentVariables"] == {"INTENDORA_HOME": DATA}


def test_the_plist_has_no_environment_when_the_data_folder_was_not_set():
    assert "EnvironmentVariables" not in plist(home_was_set=False)  # the log path still names the default folder
    assert plist(home_was_set=False)["StandardOutPath"] == f"{DATA}/intendora.log"
