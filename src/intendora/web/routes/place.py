"""The operations of step 10b1, served at `POST /api/ops/<name>`: place, move, retire, archive and make live. The door decides who is calling."""

from intendora.ops.links import link, retire_link_op
from intendora.ops.nodes import archive_node, create_node, set_live
from intendora.ops.placement import move_position, place_waiting, swap_positions

OPERATIONS = {
    "create_node": create_node,
    "link": link,
    "retire_link": retire_link_op,
    "move_position": move_position,
    "swap_positions": swap_positions,
    "place_waiting": place_waiting,
    "archive_node": archive_node,
    "set_live": set_live,
}

PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only: placing, moving, retiring and archiving are done on the computer
