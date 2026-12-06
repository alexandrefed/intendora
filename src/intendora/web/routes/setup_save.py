"""The `save` and `remove` operations, served at `POST /api/ops/<name>`: the page's own, the same body the AI sends."""

from intendora.ops.setup_save import remove, save

OPERATIONS = {"save": save, "remove": remove}
PHONE_ROUTES = []
PHONE_OPERATIONS = ["save", "remove"]
