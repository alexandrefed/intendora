"""The `group_under` operation, served at `POST /api/ops/group_under` (node group-middle): the person groups some children under a new middle Goal."""

from intendora.ops.links import group_under

OPERATIONS = {"group_under": group_under}
PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only: grouping goals under a middle Goal is done on the computer
