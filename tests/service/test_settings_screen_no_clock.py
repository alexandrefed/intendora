"""The Settings screen answers with no test clock, as the service runs it, when a backup exists. Written by the lead (no tester could run on 30 Nov).

The fault, seen on the box on 30 Nov: every visit to Settings said "Something went wrong inside Intendora", because the route passes `now=None` in
production (no test clock) and the last backup's day was computed from it (`day_of(None)`). The tests always passed a clock, so none saw it.
"""

import json

from support_backup_restore_export import demo_store

from intendora.ops.backup import CHECK_FILE
from intendora.ops.settings_screen import settings_screen


def a_backup(folder, stamp):
    made = folder / stamp
    made.mkdir(parents=True)
    (made / CHECK_FILE).write_text(json.dumps({"live": {}}), encoding="utf-8")


def test_with_no_clock_the_screen_answers_and_names_the_last_backup(tmp_path):
    store = demo_store(tmp_path)
    try:
        backups = tmp_path / "backups"
        a_backup(backups, "20261129T014500Z")
        out = settings_screen(store, backup_dir=str(backups), now=None)  # as the service calls it
        assert out["backups_are_on"] is True
        assert out["last_backup"] is not None and out["last_backup"]["path"].endswith("20261129T014500Z")
    finally:
        store.close()
