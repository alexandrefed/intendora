"""The README names the file that also gets the sign-in code, and says when to read it."""

import pathlib

SENTENCE = (
    "When Intendora runs in the background (tmux, nohup or a service) and the sign-in code does not show in your terminal, "
    "read it in `signin-codes.log`, in the data folder; only you can read that file."
)


def test_the_readme_says_where_the_sign_in_code_log_is_and_when_to_read_it():
    readme = pathlib.Path(__file__).resolve().parents[2] / "README.md"
    assert SENTENCE in readme.read_text()
