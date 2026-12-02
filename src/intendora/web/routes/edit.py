"""The `edit_node` and `edit_link` operations, served at `POST /api/ops/<name>` (step 10a1). The door decides who is calling."""

from intendora.ops.links import edit_link
from intendora.ops.nodes import edit_node

OPERATIONS = {"edit_node": edit_node, "edit_link": edit_link}
PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only: editing a node or link is done on the computer
