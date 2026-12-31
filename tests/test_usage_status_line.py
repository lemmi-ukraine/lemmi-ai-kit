"""`usage_status_line.py` keeps the usage figures of a status line where every session can read them.

The host hands a status line the used share and the reset of each usage window. The script saves them,
one file for each session, and `--read` gives the newest reading or says why there is none. Three
states are planted because each would pass for a fresh figure: an idle session that goes on repeating
its last one, a figure older than ten minutes, and a window that has been reset since. A fault never
costs the person their status line: the script then prints nothing on standard output and ends with 0,
and the line that the recipe has them enter, run here as `limit-recovery.md` prints it, shows their own
line first and alone.

Every case starts the real script with a configuration folder and a home of its own, so none reads or
writes the figures of the person who runs the tests. Ages are planted in the saved file, minutes clear
of a boundary, with no fake clock.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

_SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "plugins/orchestration/skills/orchestrate/scripts/usage_status_line.py"
)
_RECIPE = _SCRIPT.parents[1] / "references" / "limit-recovery.md"
_MINUTE = 60
_HOUR = 3600


def _environment(tmp_path: Path, *, config: bool = True) -> dict[str, str]:
    environment = dict(os.environ)
    environment.pop("CLAUDE_CONFIG_DIR", None)
    for name in ("HOME", "USERPROFILE"):
        environment[name] = str(tmp_path / "home")
    if config:
        environment["CLAUDE_CONFIG_DIR"] = str(tmp_path / "config")
    return environment


def _run(
    tmp_path: Path, *args: str, given: str = "", config: bool = True
) -> "subprocess.CompletedProcess[str]":
    return subprocess.run(
        [sys.executable, "-B", "-E", str(_SCRIPT), *args],
        input=given,
        capture_output=True,
        encoding="utf-8",
        env=_environment(tmp_path, config=config),
        timeout=60,
        check=False,
    )


def _given(
    share: object = 34.5,
    *,
    session: object = "s-1",
    resets_in: float = 2 * _HOUR,
    **more: object,
) -> str:
    """The host's input with a 5-hour window, and further windows by name."""
    windows: dict[str, object] = {
        "five_hour": {
            "used_percentage": share,
            "resets_at": int(time.time() + resets_in),
        },
        **more,
    }
    return json.dumps({"session_id": session, "rate_limits": windows})


def _week(share: float) -> dict[str, float]:
    return {"used_percentage": share, "resets_at": int(time.time() + 60 * _HOUR)}


def _saved(tmp_path: Path, session: str = "s-1") -> Path:
    return tmp_path / "config" / "usage-figures" / f"{session}.json"


def _age(path: Path, minutes: float, *names: str) -> None:
    """Move the named times of a saved file back, as if it had been written then."""
    held = json.loads(path.read_bytes())
    for name in names or ("moved_at", "ran_at"):
        held[name] -= minutes * _MINUTE
    path.write_text(json.dumps(held), encoding="utf-8")


def test_the_share_the_reset_and_two_times_are_saved_and_shown(tmp_path: Path) -> None:
    given = _given(34.5, seven_day=_week(61))
    before = time.time()
    done = _run(tmp_path, given=given)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.startswith("usage 5h 34.5% until ")
    assert ", 7d 61% until " in done.stdout and len(done.stdout.splitlines()) == 1
    held = json.loads(_saved(tmp_path).read_bytes())
    assert held["windows"] == json.loads(given)["rate_limits"]
    assert before <= held["moved_at"] == held["ran_at"] <= time.time()
    assert [path.name for path in _saved(tmp_path).parent.iterdir()] == ["s-1.json"]

    read = _run(tmp_path, "--read")
    assert read.returncode == 0
    lines = read.stdout.splitlines()
    assert lines[0].startswith("five_hour: 34.5% used, resets in 1")
    assert lines[1].startswith("seven_day: 61% used, resets in 3")
    assert lines[2] == "moved 0 min ago"
    # With two accounts the figure may be the other one's, and only the output reaches a session.
    assert lines[3].startswith("from the session whose figures moved last; ")
    assert "the other account's" in lines[3] and len(lines) == 4


def test_an_idle_session_that_repeats_its_figure_does_not_make_it_young(
    tmp_path: Path,
) -> None:
    given = _given()
    _run(tmp_path, given=given)
    _age(_saved(tmp_path), 25)
    moved_at = json.loads(_saved(tmp_path).read_bytes())["moved_at"]

    done = _run(tmp_path, given=given)
    assert done.stdout.endswith(" (25 min old)\n")
    held = json.loads(_saved(tmp_path).read_bytes())
    assert held["moved_at"] == moved_at and held["ran_at"] > moved_at + 24 * _MINUTE
    read = _run(tmp_path, "--read")
    assert read.returncode == 2
    assert read.stdout.startswith("NO READING: the newest figures moved 25 min ago")
    assert "last ran 0 min ago" in read.stdout


def test_a_window_that_is_gone_from_the_input_is_no_new_figure(tmp_path: Path) -> None:
    """The host drops a window at its reset, with no answer behind it."""
    week = _week(61)
    _run(tmp_path, given=_given(seven_day=week))
    _age(_saved(tmp_path), 25)
    left = json.dumps({"session_id": "s-1", "rate_limits": {"seven_day": week}})
    assert _run(tmp_path, given=left).stdout.endswith(" (25 min old)\n")


def test_a_figure_that_moves_is_young_again(tmp_path: Path) -> None:
    _run(tmp_path, given=_given(34))
    _age(_saved(tmp_path), 25)
    assert "old" not in _run(tmp_path, given=_given(35)).stdout
    assert _run(tmp_path, "--read").returncode == 0


def test_an_idle_session_never_hides_the_figure_of_a_working_one(
    tmp_path: Path,
) -> None:
    idle = _given(12, session="idle")
    _run(tmp_path, given=idle)
    _age(_saved(tmp_path, "idle"), 5)
    _run(tmp_path, given=_given(48, session="working"))
    assert _run(tmp_path, given=idle).stdout.startswith("usage 5h 48% until ")
    assert _run(tmp_path, "--read").stdout.startswith("five_hour: 48% used")


@pytest.mark.parametrize(
    ("days_apart", "minutes", "code"),
    [(2, 5, 2), (2, 12, 0), (0, 5, 0)],
    ids=["two accounts", "the other one old", "one account"],
)
def test_two_young_weeks_with_other_resets_are_no_reading(
    tmp_path: Path, days_apart: int, minutes: int, code: int
) -> None:
    """The week of an account has one reset, so two of them are two accounts."""
    other = _week(20)
    other["resets_at"] += days_apart * 24 * _HOUR
    _run(tmp_path, given=_given(20, session="a", seven_day=other))
    _age(_saved(tmp_path, "a"), minutes)
    _run(tmp_path, given=_given(93, session="b", seven_day=_week(61)))
    read = _run(tmp_path, "--read")
    assert read.returncode == code
    two = read.stdout == "NO READING: two accounts are in use\n"
    assert two is (code == 2)


def test_a_figure_repeated_under_a_new_session_id_keeps_its_age(tmp_path: Path) -> None:
    first = _given(50, session="before", seven_day=_week(61))
    _run(tmp_path, given=first)
    _age(_saved(tmp_path, "before"), 60)
    _run(tmp_path, given=first.replace('"before"', '"after"'))
    read = _run(tmp_path, "--read")
    assert (read.returncode, "moved 60 min ago" in read.stdout) == (2, True)

    _run(tmp_path, given=_given(51, session="third"))
    assert _run(tmp_path, "--read").returncode == 0


@pytest.mark.parametrize(("minutes", "code"), [(8, 0), (12, 2), (-5, 2)])
def test_a_reading_older_than_ten_minutes_is_none(
    tmp_path: Path, minutes: int, code: int
) -> None:
    _run(tmp_path, given=_given())
    _age(_saved(tmp_path), minutes)
    assert _run(tmp_path, "--read").returncode == code


def test_a_window_past_its_reset_is_none(tmp_path: Path) -> None:
    done = _run(tmp_path, given=_given(96, resets_in=-_MINUTE))
    assert (done.returncode, done.stdout) == (0, "")
    read = _run(tmp_path, "--read")
    assert (read.returncode, "has been reset" in read.stdout) == (2, True)

    _run(tmp_path, given=_given(97, resets_in=-_MINUTE, seven_day=_week(61)))
    read = _run(tmp_path, "--read")
    assert read.returncode == 0
    lines = read.stdout.splitlines()
    assert lines[0] == "five_hour: no reading"
    assert lines[1].startswith("seven_day: 61% used")


def test_without_a_saved_figure_there_is_no_reading(tmp_path: Path) -> None:
    read = _run(tmp_path, "--read")
    assert read.returncode == 2
    assert read.stdout.startswith("NO READING: no session has saved a figure")


@pytest.mark.parametrize(
    "given",
    [
        "",
        "{cut",
        "[]",
        '{"session_id": "s-1"}',
        '{"session_id": "s-1", "rate_limits": null}',
        '{"session_id": "s-1", "rate_limits": {"five_hour": {"used_percentage": 3}}}',
        _given("34"),
        _given(-3),
        _given(True),
        _given(session="../s-1"),
        _given(session=None),
        _given(resets_in=1.8e12),
    ],
    ids=[
        "empty",
        "cut",
        "a list",
        "no figures",
        "null",
        "no reset",
        "share as text",
        "a share below 0",
        "true for a share",
        "a path for an id",
        "no id",
        "a reset in milliseconds",
    ],
)
def test_a_broken_or_poor_input_prints_nothing_and_ends_with_0(
    tmp_path: Path, given: str
) -> None:
    done = _run(tmp_path, given=given)
    assert (done.returncode, done.stdout) == (0, "")
    assert not (tmp_path / "config").exists()


def test_a_place_it_cannot_write_prints_nothing_and_ends_with_0(tmp_path: Path) -> None:
    (tmp_path / "config").write_text(
        "a file where the folder should be", encoding="utf-8"
    )
    done = _run(tmp_path, given=_given())
    assert (done.returncode, done.stdout) == (0, "")
    assert done.stderr.startswith("usage figures not saved: ")


def test_the_files_of_sessions_long_gone_are_removed_and_no_others(
    tmp_path: Path,
) -> None:
    _run(tmp_path, given=_given(session="gone"))
    _run(tmp_path, given=_given(session="recent"))
    gone = _saved(tmp_path, "gone")
    past = time.time() - 9 * 24 * _HOUR
    os.utime(gone, (past, past))
    _run(tmp_path, given=_given(session="new"))
    assert sorted(path.name for path in gone.parent.iterdir()) == [
        "new.json",
        "recent.json",
    ]


def test_without_a_named_configuration_folder_it_uses_the_one_in_the_home(
    tmp_path: Path,
) -> None:
    (tmp_path / "home").mkdir()
    _run(tmp_path, given=_given(), config=False)
    assert (tmp_path / "home" / ".claude" / "usage-figures" / "s-1.json").is_file()
    assert _run(tmp_path, "--read", config=False).returncode == 0


def _shell() -> str | None:
    """Git Bash on Windows, never the bash that starts a Linux there; else `sh`."""
    if os.name != "nt":
        return shutil.which("sh")
    git = shutil.which("git")
    for parent in Path(git).resolve().parents if git else ():
        if (parent / "bin" / "bash.exe").is_file():
            return str(parent / "bin" / "bash.exe")
    return None


def _entered(tmp_path: Path, own: str, given: str, *, copied: bool) -> tuple[int, str]:
    """The recipe's line with `own` in it, run by the shell in a home that holds the copied script,
    or none: the state in which the start of the script fails."""
    shell = _shell()
    if shell is None:
        pytest.skip("no sh (Git Bash on Windows) was found")
    fences = re.findall(
        r"^ *```sh\n(.*?)^ *```$", _RECIPE.read_text(encoding="utf-8"), re.S | re.M
    )
    commands = [textwrap.dedent(fence) for fence in fences if "OWN_LINE" in fence]
    assert len(commands) == 1 and commands[0].count("OWN_LINE") == 1, (
        "the recipe no longer prints one command with a place for the own one"
    )
    place = tmp_path / "home" / ".claude"
    place.mkdir(parents=True)
    if copied:
        shutil.copy(_SCRIPT, place)
    environment = _environment(tmp_path)
    # uv looks for both under the home, which is planted here.
    for name, ask in (("UV_CACHE_DIR", "cache"), ("UV_PYTHON_INSTALL_DIR", "python")):
        environment[name] = subprocess.run(
            ["uv", ask, "dir"], capture_output=True, text=True, check=True
        ).stdout.strip()
    done = subprocess.run(
        [shell, "-c", commands[0].strip().replace("OWN_LINE", own)],
        input=given.encode("utf-8"),
        capture_output=True,
        env=environment,
        timeout=120,
        check=False,
    )
    return done.returncode, done.stdout.decode("utf-8").replace("\r\n", "\n")


_OWN = (
    r"""tr -d '\n' | cut -c 1-14; printf '\033[32m%s\033[0m' "it's 5 \\ 6" """.strip()
)
_OWN_ROWS = '{"session_id":\n\x1b[32mit\'s 5 \\ 6\x1b[0m\n'


def test_the_recipes_line_shows_the_own_line_and_then_the_figures(
    tmp_path: Path,
) -> None:
    code, shown = _entered(tmp_path, _OWN, _given(), copied=True)
    assert code == 0 and shown.startswith(_OWN_ROWS + "usage 5h 34.5% until ")
    assert _saved(tmp_path).is_file()


@pytest.mark.parametrize("copied", [True, False], ids=["poor input", "no script"])
def test_the_recipes_line_shows_the_own_line_alone_after_a_fault(
    tmp_path: Path, copied: bool
) -> None:
    given = '{"session_id": "s-1"' if copied else _given()
    assert _entered(tmp_path, _OWN, given, copied=copied) == (0, _OWN_ROWS)


@pytest.mark.parametrize(
    "own",
    [
        "printf OWN;",
        "printf OWN # a note",
        "printf OWN &",
        "given=$(cat); printf OWN",
        "printf OWN; exit 3",
    ],
    ids=["semicolon", "comment", "background", "reads its input", "own exit code"],
)
def test_the_recipes_line_takes_an_ordinary_command_as_it_stands(
    tmp_path: Path, own: str
) -> None:
    """An own line that ends in `;` or `&`, or holds a comment, is no fault of the person's."""
    code, shown = _entered(tmp_path, own, _given(), copied=True)
    assert code == 0 and shown.startswith("OWN\nusage 5h 34.5% until "), shown


def test_the_recipes_line_without_an_own_one_shows_the_figures_alone(
    tmp_path: Path,
) -> None:
    code, shown = _entered(tmp_path, "true", _given(), copied=True)
    assert code == 0 and shown.startswith("usage 5h ") and shown.count("\n") == 1
