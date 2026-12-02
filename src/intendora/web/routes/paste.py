"""The two operations of copy and paste (step 14a), served at `POST /api/ops/<name>`: the page's own, for the person in the app."""

from intendora.ops.paste import propose_pasted, read_paste_prompt

OPERATIONS = {"read_paste_prompt": read_paste_prompt, "propose_pasted": propose_pasted}
PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only: pasting an assistant's answer is done on the computer
