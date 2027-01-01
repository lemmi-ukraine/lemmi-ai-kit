"""`stand_in`: a program that a test puts first on the search path, started on every system as the real one is."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from stand_in import handing_on, older_git, stand_in

from lemmi_ai_kit.programs import find_program

# Says what it was given: its arguments, and its standard input as it came.
_TELLS = (
    "import json, sys\n"
    "said = {'arguments': sys.argv[1:], 'input': sys.stdin.buffer.read().hex()}\n"
    "print(json.dumps(said))\n"
    "sys.exit(7)\n"
)
# What a launcher can spoil on its way: blanks, quotes, an empty one, other alphabets, a shell's signs.
_ARGUMENTS = ["a b", 'say "x"', "it's", "", "ї/é", "$HOME %PATH% *", "C:\\x\\", "-c"]


def _first(folder: Path) -> str:
    return f"{folder}{os.pathsep}{os.environ['PATH']}"


def test_it_is_found_as_the_program_and_gets_what_the_program_gets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made = stand_in(tmp_path / "a folder's $HOME", "git", _TELLS)

    monkeypatch.setenv("PATH", _first(made.parent))
    # The kit's own lookup, which takes one file name alone on Windows, and that of everybody else.
    found = Path(find_program("git"))
    assert found.samefile(made)
    assert Path(str(shutil.which("git"))).samefile(made)
    done = subprocess.run(
        [str(found), *_ARGUMENTS],
        input=b"\x00one\r\ntwo",
        capture_output=True,
        timeout=60,
        check=False,
    )

    assert (done.returncode, done.stderr) == (7, b"")
    said = json.loads(done.stdout)
    assert said == {"arguments": _ARGUMENTS, "input": b"\x00one\r\ntwo".hex()}


def test_it_loads_in_a_python_that_came_without_ensurepip() -> None:
    """The one of Debian and Ubuntu may. Each test file that plants a program loads this one, and a file that does not
    load stops the whole run."""
    loads = "import sys; sys.modules['ensurepip'] = None; import stand_in"
    done = subprocess.run(
        [sys.executable, "-B", "-c", loads],
        cwd=Path(__file__).parent,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert done.returncode == 0, done.stderr


def test_handing_on_runs_its_own_lines_and_then_the_real_program(
    tmp_path: Path,
) -> None:
    real = stand_in(tmp_path / "real", "tool", _TELLS)
    first = (
        f"open({str(tmp_path / 'seen')!r}, 'w').write(' '.join(sys.argv[1:]))\n"
        "os.environ.pop('PLANTED', None)\n"
    )
    in_front = stand_in(tmp_path / "front", "tool", handing_on(str(real), first))

    done = subprocess.run(
        [str(in_front), "one", "two three"],
        input=b"said",
        capture_output=True,
        timeout=60,
        check=False,
    )

    assert (done.returncode, done.stderr) == (7, b"")
    said = json.loads(done.stdout)
    assert said == {"arguments": ["one", "two three"], "input": b"said".hex()}
    assert (tmp_path / "seen").read_text() == "one two three"


def test_what_its_lines_take_out_of_the_environment_the_real_program_lacks(
    tmp_path: Path,
) -> None:
    asks = handing_on(sys.executable, "os.environ.pop('PLANTED', None)\n")
    made = stand_in(tmp_path, "python-here", asks)
    command = [str(made), "-c", "import os; print(os.environ.get('PLANTED'))"]
    env = {**os.environ, "PLANTED": "there"}

    done = subprocess.run(command, env=env, capture_output=True, text=True, timeout=60)
    control = subprocess.run(
        [sys.executable, *command[1:]],
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )

    assert (done.stdout.strip(), control.stdout.strip()) == ("None", "there"), done


def test_two_stand_ins_share_a_folder(tmp_path: Path) -> None:
    for name in ("one", "two"):
        stand_in(tmp_path, name, f"print({name!r})\n")

    said = [
        subprocess.run(
            [find], capture_output=True, text=True, timeout=60
        ).stdout.strip()
        for name in ("one", "two")
        if (find := shutil.which(name, path=str(tmp_path)))
    ]

    assert said == ["one", "two"]


def test_the_older_git_does_not_know_the_variable_that_forbids_a_fetch(
    tmp_path: Path,
) -> None:
    says = ("-c", 'alias.says=!echo "[$GIT_NO_LAZY_FETCH]"', "says")
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1"}

    said = [
        subprocess.run(
            [git, *says], env=env, capture_output=True, text=True, timeout=60
        ).stdout.strip()
        for git in (str(older_git(tmp_path / "older")), str(shutil.which("git")))
    ]

    assert said == ["[]", "[1]"]
