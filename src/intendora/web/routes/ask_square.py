"""The words to ask an AI about an empty square (Ask my AI), served at `POST /api/ops/square_prompt`: the page's own, for the person in the app."""

from intendora.ops.paste import square_prompt

OPERATIONS = {"square_prompt": square_prompt}
PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only, as placing a node by hand is; the page asks for the words only where Add here is
