"""One module per slice, each declaring `SESSIONS`: a dict from a session number to the function that builds its Keep.

`ops/keep.py` loads every module of this package whose name does not start with an underscore, in file-name order. A session
declared by two modules refuses the Keep (`a_session_is_kept_by_one_module`) and names both files. A build function takes
`(tx, ctx, drafts, lines, helpers)` and returns `{nodes, links, settings, held_back, parked, proposed_reasons}`; see `ops/keep.py`.
"""
