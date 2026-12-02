"""`POST /api/ops/add_successor` and `POST /api/ops/change_successor`: what comes next after a Goal or a Milestone (the door serves every operation of `OPERATIONS`)."""

from intendora.ops.successors import add_successor, change_successor

OPERATIONS = {"add_successor": add_successor, "change_successor": change_successor}

PHONE_ROUTES = []
PHONE_OPERATIONS = []  # like create_node, done on the computer's page
