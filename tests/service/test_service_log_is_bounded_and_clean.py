"""The Mac service log stays small and holds no sign-in code.

launchd sends the service's output to one file that nothing ever trimmed, and an address with `?code=...&state=...` in a failure line
stayed there for good.
"""

import subprocess
import sys

from conftest import mod


def log():
    return mod("ops.service_log")


def test_redact_hides_codes_and_tokens_in_an_address():
    line = "GET /callback?code=abc123&state=xyz789 failed; access_token=SECRET Bearer tok.en-1"
    out = log().redact(line)
    for secret in ("abc123", "xyz789", "SECRET", "tok.en-1"):
        assert secret not in out
    assert "/callback?" in out and "failed" in out


def test_a_line_with_nothing_secret_is_unchanged():
    assert log().redact("Starting on port 8765") == "Starting on port 8765"


def test_a_log_over_the_limit_is_cut_to_its_newest_lines(tmp_path):
    path = tmp_path / "intendora.log"
    path.write_text("".join(f"line {i}\n" for i in range(5000)))
    log().trim(path, limit=10_000, keep=2_000)
    text = path.read_text()
    assert len(text.encode()) <= 2_100 and text.endswith("line 4999\n") and text.startswith("line ")
    assert (tmp_path / "intendora.log.1").exists()


def test_a_small_log_is_left_alone(tmp_path):
    path = tmp_path / "intendora.log"
    path.write_text("one\n")
    log().trim(path, limit=10_000, keep=2_000)
    assert path.read_text() == "one\n" and not (tmp_path / "intendora.log.1").exists()


def test_what_a_service_prints_reaches_the_file_without_the_code(tmp_path):
    path = tmp_path / "intendora.log"
    path.write_text("old\n")
    root = str(log().__file__).split("/intendora/")[0]
    code = (
        f"import sys; sys.path.insert(0, {root!r})\n"
        "from intendora.ops import service_log\n"
        f"service_log.attach({str(path)!r})\n"
        "print('visit /cb?code=SECRETCODE&state=SECRETSTATE', flush=True)\n"
        "print('boom code=SECRETCODE', file=sys.stderr, flush=True)\n"
    )
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    text = path.read_text()
    assert "old" in text and "visit /cb?" in text and "boom" in text
    assert "SECRETCODE" not in text and "SECRETSTATE" not in text


def test_a_remembered_start_on_a_mac_takes_over_the_log(monkeypatch, tmp_path):
    cli, seen = mod("cli"), []
    monkeypatch.setenv("INTENDORA_HOME", str(tmp_path))
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(log(), "attach_if_stdout_is", seen.append)
    monkeypatch.setattr(mod("guide"), "start_remembered", lambda _args=None: 0)
    assert cli.start_entry(type("A", (), {"remembered": True})()) == 0
    assert [str(p) for p in seen] == [str(tmp_path / "intendora.log")]


def _run_with_stdout(tmp_path, stdout):
    path = tmp_path / "intendora.log"
    path.write_text("old\n")
    root = str(log().__file__).split("/intendora/")[0]
    code = (
        f"import sys; sys.path.insert(0, {root!r})\n"
        "from intendora.ops import service_log\n"
        f"print('attached' if service_log.attach_if_stdout_is({str(path)!r}) else 'left alone', flush=True)\n"
        "print('visit /cb?code=SECRETCODE', flush=True)\n"
    )
    done = subprocess.run([sys.executable, "-c", code], stdout=stdout, stderr=subprocess.PIPE, text=True, check=False)
    return path, done


def test_a_start_run_by_hand_keeps_its_output(tmp_path):
    path, done = _run_with_stdout(tmp_path, subprocess.PIPE)
    assert done.returncode == 0, done.stderr
    assert "left alone" in done.stdout and "SECRETCODE" in done.stdout  # nothing was taken over
    assert path.read_text() == "old\n"


def test_a_start_that_launchd_pointed_at_the_log_takes_it_over(tmp_path):
    path = tmp_path / "intendora.log"
    path.write_text("old\n")
    with open(path, "a") as handle:  # what launchd does with StandardOutPath
        _, done = _run_with_stdout(tmp_path, handle)
    assert done.returncode == 0, done.stderr
    text = path.read_text()
    assert "attached" in text and "visit /cb?" in text and "SECRETCODE" not in text
