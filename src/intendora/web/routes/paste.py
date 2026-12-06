"""The setup's copy and paste, served at `POST /api/ops/<name>`: the page's own, for the person in the app."""

from intendora.ops.paste import paste_answer, read_paste_prompt

OPERATIONS = {"read_paste_prompt": read_paste_prompt, "paste_answer": paste_answer}
PHONE_ROUTES = []
PHONE_OPERATIONS = []  # computer-only: pasting an assistant's answer is done on the computer
