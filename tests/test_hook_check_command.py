"""The command that starts each registered hook once and says which ones answer on this computer.

Each case runs the command as a person does, `python -m lemmi_ai_kit hook-check`, in a copy of Core made
for the test, so that a hook can be planted dead in it:

- in order: every registered script reads `confirmed`, and the exit code is 0, whatever the last calls are
  that stand below it (`tests/test_hook_log.py` has the cases of these);
- a runner too old: a stand-in for `uv` stands in front of the real one, and every line names its version;
- dead: each script fails in a way of its own, 14 in two copies, and none of them reads `confirmed`. The
  first copy holds the ways that give no answer, the second those that give another answer than the
  planted call asks for, or the right one with a failing exit code. A script that is confirmed there
  would be a proof of nothing;
- a guard that refuses everything, and one that answers a harmless call with anything at all.

Each copy costs one start of `uv` for each hook, so the cases of one copy share a run.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

import pytest

from lemmi_ai_kit import hook_check

COMMAND = "hook-check"
_CORE = Path(__file__).resolve().parents[1] / "plugins" / "core"
# What a run of the command and of its hooks reads; the bundled search binary alone has 67 MB.
_PARTS = ("hooks", "src", ".claude-plugin", "skills/task-learnings/scripts")
_CONFIRMED, _UNPROVEN = "confirmed", "unproven"

_DRAIN = "gate_learnings_drain.py"
_PREFIX = "gate_shell_prefix.py"
_NUDGE = "nudge_learnings_drain.py"
_MEMORY = "remind_memory_lessons.py"
_README = "remind_readme_reads.py"
_CARD = "reorient_after_compact.py"
_COUNTER = "record_session_usage.py"
_ALL = {_DRAIN, _PREFIX, _NUDGE, _MEMORY, _README, _CARD, _COUNTER}


class Checked(NamedTuple):
    code: int
    out: str

    def lines(self, verdict: str) -> dict[str, str]:
        """What stands behind the name of each script with this verdict."""
        found: dict[str, str] = {}
        for line in self.out.splitlines():
            first, _, rest = line.partition(" ")
            if first == verdict:
                script, _, said = rest.strip().partition(": ")
                found[script] = said
        return found


def _copy_of_core(folder: Path) -> Path:
    core = folder / "a core"  # with a space, as a user's own folder can have one
    for part in _PARTS:
        shutil.copytree(
            _CORE / part, core / part, ignore=shutil.ignore_patterns("__pycache__")
        )
    return core


def _check(core: Path, *options: str, in_front: Path | None = None) -> Checked:
    """The command, run in the copy `core`, with the folder `in_front` before all others on PATH. No shell
    says where it was started, or the last calls of the project that these tests run in would be shown."""
    if shutil.which("uv") is None:
        pytest.skip("uv is not on PATH, and the registered commands start with it")
    path = os.environ["PATH"]
    done = subprocess.run(
        [sys.executable, "-B", "-m", "lemmi_ai_kit", COMMAND, *options],
        cwd=core / "src",
        env={
            **os.environ,
            "PATH": path if in_front is None else f"{in_front}{os.pathsep}{path}",
            "PYTHONPATH": str(core / "src"),
            "PWD": "",
        },
        capture_output=True,
        timeout=300,
        check=False,
    )
    assert done.stderr == b"", done.stderr[-600:]
    return Checked(done.returncode, done.stdout.decode("utf-8"))


def test_a_set_up_in_order_is_confirmed_and_leaves_nothing_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    core, tmpdir = _copy_of_core(tmp_path), tmp_path / "tmp"
    tmpdir.mkdir()
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmpdir))
    project = tmp_path / "a project"
    (project / ".ai" / "tmp").mkdir(parents=True)
    log = project / ".ai" / "tmp" / "hooks.log"
    log.write_bytes(
        b"2026-12-01T09:12:40Z gate_learnings_drain: let through, session 1a2b3c4d, 200 ms\n"
    )
    checked = _check(core, "--project", str(project))
    assert set(checked.lines(_CONFIRMED)) == _ALL, checked.out
    assert (checked.lines(_UNPROVEN), checked.code) == ({}, 0)
    assert "7 of 7 confirmed" in checked.out
    # What it cannot prove stands below the verdicts, whatever they are.
    assert "not that your agent client calls them" in checked.out
    assert str(core) in checked.out
    lines = checked.out.splitlines()
    guard = lines[lines.index(f"Last calls in {project.resolve()}:") + 1]
    assert guard.startswith("- gate_learnings_drain.py: "), checked.out
    assert guard.endswith(" days ago (2026-12-01T09:12:40Z), let through"), guard
    assert not [p.name for p in tmpdir.iterdir() if p.name.startswith("lemmi-ai-kit")]


def test_a_runner_too_old_leaves_each_hook_unproven_with_that_reason(
    tmp_path: Path,
) -> None:
    """The stand-in does what an old uv does with the registered command: it takes `python` for a
    package, finds none and ends with 1."""
    if hook_check.shell()[0].lower().endswith("powershell.exe"):
        pytest.skip("the stand-in for uv is a shell script")
    old = tmp_path / "old"
    old.mkdir()
    stand_in = old / "uv"
    stand_in.write_text(
        '#!/bin/sh\n[ "$1" = --version ] && echo "uv 0.5.25 (planted)" && exit 0\n'
        "echo 'python was not found in the package registry' >&2\nexit 1\n",
        encoding="utf-8",
        newline="\n",
    )
    stand_in.chmod(0o755)
    checked = _check(_copy_of_core(tmp_path), in_front=old)
    unproven = checked.lines(_UNPROVEN)
    assert (set(unproven), checked.lines(_CONFIRMED)) == (_ALL, {}), checked.out
    for script, said in unproven.items():
        assert "0.5.25" in said and "0.5.26" in said, (script, said)
    assert checked.code == 1


# ------------------------------------------------------------------------------- the dead hooks


def _script(text: str) -> Callable[[Path, str], None]:
    def plant(core: Path, script: str) -> None:
        (core / "hooks" / script).write_text(text, encoding="utf-8", newline="\n")

    return plant


def _reply(reply: object) -> Callable[[Path, str], None]:
    return _script(f"print({json.dumps(reply)!r})\n")


def _context(text: str) -> dict[str, Any]:
    return {"hookSpecificOutput": {"additionalContext": text}}


def _fails_inside(core: Path, script: str) -> None:
    path = core / "hooks" / script
    ending = '\n\nif __name__ == "__main__":\n'
    head, found, tail = path.read_text(encoding="utf-8").rpartition(ending)
    assert found
    fault = "\n\ndef decide(*_: object) -> str:\n    raise KeyError\n"
    path.write_text(head + fault + ending + tail, encoding="utf-8", newline="\n")


def _is_gone(core: Path, script: str) -> None:
    (core / "hooks" / script).unlink()


def _registrations(core: Path) -> list[Path]:
    return [core / "hooks" / name for name in ("hooks.json", "claude-code-hooks.json")]


def _is_not_registered(core: Path, script: str) -> None:
    for path in _registrations(core):
        data = json.loads(path.read_text(encoding="utf-8"))
        for groups in data["hooks"].values():
            for group in groups:
                group["hooks"] = [
                    h for h in group["hooks"] if script not in h["command"]
                ]
        path.write_text(json.dumps(data), encoding="utf-8")


def _ends_badly(core: Path, script: str) -> None:
    """It gives the right answer, and then a failing exit code."""
    with (core / "hooks" / script).open("a", encoding="utf-8", newline="\n") as end:
        end.write("    raise SystemExit(1)\n")


_LIMIT = 8  # seconds: enough for a start of Python on a busy computer
_BEATS = "beats.txt"  # grows while the hook that never ends still runs


def _never_ends(core: Path, script: str) -> None:
    beat = f"open({str(core / _BEATS)!r}, 'a').write('.')"
    _script(f"import time\nfor _ in range(600):\n    {beat}\n    time.sleep(0.1)\n")(
        core, script
    )
    for path in _registrations(core):
        data = json.loads(path.read_text(encoding="utf-8"))
        for groups in data["hooks"].values():
            for hook in (h for group in groups for h in group["hooks"]):
                if script in hook["command"]:
                    hook["timeout"] = _LIMIT
        path.write_text(json.dumps(data), encoding="utf-8")


class _Dead(NamedTuple):
    plant: Callable[[Path, str], None]
    reason: str  # a part of what the line has to say


_NO_ANSWER = {
    _DRAIN: _Dead(_script(""), "printed nothing"),
    _PREFIX: _Dead(_fails_inside, "its script failed (KeyError)"),
    _NUDGE: _Dead(_is_gone, "its script is missing"),
    _MEMORY: _Dead(_is_not_registered, "not registered"),
    _README: _Dead(_script("def broken(:\n"), "on stderr: SyntaxError"),
    _CARD: _Dead(_never_ends, f"no answer within {_LIMIT} seconds"),
    _COUNTER: _Dead(_script("pass\n"), "counted nothing"),
}
_ALLOWS = {"hookSpecificOutput": {"permissionDecision": "allow"}}
_ANOTHER_ANSWER = {
    _DRAIN: _Dead(_reply(_ALLOWS), "another answer"),
    _PREFIX: _Dead(_script("print('a line that is no JSON')\n"), "another answer"),
    # It speaks, but not of the store that was planted.
    _NUDGE: _Dead(_reply(_context("The lessons store is due.")), "another answer"),
    # Its command passes the script's exit code on. A guard's ends with 0, so there the client takes the
    # refusal all the same.
    _MEMORY: _Dead(_ends_badly, "with exit 1: "),
    _README: _Dead(_reply(_context(" ")), "another answer"),
    _CARD: _Dead(_script("print('# a card of another note')\n"), "another answer"),
    _COUNTER: _Dead(_script("print('counted')\n"), "another answer"),
}


@pytest.mark.parametrize(
    "dead", [_NO_ANSWER, _ANOTHER_ANSWER], ids=["no answer", "another answer"]
)
def test_a_dead_hook_is_never_confirmed_and_its_line_says_why(
    dead: dict[str, _Dead], tmp_path: Path
) -> None:
    assert set(dead) == _ALL
    core = _copy_of_core(tmp_path)
    for script, (plant, _reason) in dead.items():
        plant(core, script)
    checked = _check(core)
    assert checked.lines(_CONFIRMED) == {}, checked.out
    unproven = checked.lines(_UNPROVEN)
    assert set(unproven) == _ALL, checked.out
    for script, (_plant, reason) in dead.items():
        assert reason in unproven[script], (script, unproven[script])
    assert checked.code == 1
    # The hook that ran out of time is ended, and not only the shell above it.
    if dead is _NO_ANSWER:
        beats = core / _BEATS
        size = beats.stat().st_size
        time.sleep(1)
        assert (size > 0, beats.stat().st_size) == (True, size)


def test_a_guard_that_does_not_let_a_harmless_call_through_is_not_confirmed(
    tmp_path: Path,
) -> None:
    """Both give the refusal that the first planted call asks for."""
    core = _copy_of_core(tmp_path)
    for script in _ALL - {_DRAIN, _PREFIX}:
        _is_not_registered(core, script)
    refusal = {"hookSpecificOutput": {"permissionDecision": "deny"}}
    _reply(refusal)(core, _DRAIN)
    _script(
        "import json, sys\n"
        "command = json.load(sys.stdin)['tool_input']['command']\n"
        f"print({json.dumps(refusal)!r} if command[:2] == 'cd' else 'hm')\n"
    )(core, _PREFIX)
    checked = _check(core)
    unproven = checked.lines(_UNPROVEN)
    assert (set(unproven), checked.code) == (_ALL, 1), checked.out
    assert unproven[_DRAIN] == ("it also refuses `ls -la`, which it has to let through")
    assert unproven[_PREFIX].startswith("for `ls -la`: another answer"), unproven
    # Nobody said which project is meant, and the command stands in the plugin's folder.
    last = checked.out.splitlines()[-1]
    assert "is not known here" in last and "--project" in last, last


def test_a_project_that_is_no_folder_is_a_wrong_use(tmp_path: Path) -> None:
    checked = _check(_copy_of_core(tmp_path), "--project", str(tmp_path / "gone"))
    assert checked.code == 2
    assert "--project is not a directory" in checked.out


def test_a_registration_that_cannot_be_read_is_no_verdict(tmp_path: Path) -> None:
    core = _copy_of_core(tmp_path)
    (core / "hooks" / "hooks.json").write_text("{", encoding="utf-8")
    checked = _check(core)
    assert checked.code == 2
    assert checked.out.startswith("error: ") and "hooks.json" in checked.out
    assert _CONFIRMED not in checked.out


def test_each_registered_script_has_a_planted_call() -> None:
    """A hook that Core gains needs a call here too, or the command could only call it unproven."""
    assert {hook.script for hook in hook_check.registered(_CORE)} == set(
        hook_check.CALLS
    )
