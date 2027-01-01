"""`run_context`: the lines that a record of times needs beside its figures, and how the command ends."""

from __future__ import annotations

import getpass
import io
import platform
import re
import subprocess
import sys
from pathlib import Path

import pytest
import run_context

_SCRIPT = Path(run_context.__file__)
# A program that notes its start in a file and ends with 3 at its second one.
_SECOND_FAILS = (
    "import sys; notes = open(sys.argv[1], 'a+'); notes.write('x'); notes.seek(0); "
    "sys.exit(3 if notes.read() == 'xx' else 0)"
)


def _command(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )


def _line(lines: list[str], opening: str) -> str:
    found = [line for line in lines if line.startswith(opening)]
    assert len(found) == 1, (opening, lines)
    return found[0]


def test_the_figures_of_each_label_are_taken_from_its_good_runs(tmp_path: Path) -> None:
    taken = run_context.Measurement(tmp_path)
    for seconds in (0.5, 0.25, 4.0, 1.0):
        taken.add("old hook", seconds)
    # The fastest run of all ended early because it failed: it must not lower the figures.
    taken.add("new hook", 0.001, code=3)
    taken.add("new hook", 0.75)
    taken.add("new hook", 0.002, code=-9)

    lines = taken.lines()

    assert "old hook: 4 runs, median 0.750 s, least 0.250 s, most 4.000 s" in lines
    assert "new hook: 1 run, median 0.750 s, least 0.750 s, most 0.750 s" in lines
    failed = (
        "2 of 3 runs failed and are in no figure: run 1 with exit 3, run 3 with exit -9"
    )
    assert f"new hook: {failed}" in lines
    assert not any(line.startswith("old hook: ") and "failed" in line for line in lines)
    assert taken.failed


def test_this_system_tells_every_part(tmp_path: Path) -> None:
    """On each system that CI runs on, a part that is not read is a gap in the record."""
    lines = run_context.Measurement(tmp_path).lines()

    computer = _line(lines, "computer: ")
    assert re.search(r", \d+ processors?, \d+\.\d GB of memory", computer), computer
    assert re.search(r", files on \S+$", computer), computer
    assert platform.python_version() in _line(lines, "system: ")
    load = _line(lines, "load: ")
    assert len(re.findall(r"\d", load)) >= 2 and " before, " in load, load
    assert run_context.NOT_READ not in "\n".join(lines), lines


def test_a_part_that_the_system_does_not_tell_is_named(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def silent() -> str:
        raise OSError("planted")

    # Replaces a reader to simulate a system that does not tell this part.
    monkeypatch.setattr(run_context, "_processor", silent)

    computer = _line(run_context.Measurement(tmp_path).lines(), "computer: ")

    assert computer.startswith("computer: processor not read, "), computer
    assert " GB of memory" in computer, computer


def test_the_load_is_read_before_the_runs_and_once_more_after_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    readings = iter(["10 %", "90 %"])
    # Replaces the reader: two readings of a real system are equal too often to tell one from the other.
    monkeypatch.setattr(run_context, "_load", lambda: next(readings))

    taken = run_context.Measurement(tmp_path)

    assert "load: 10 % before, 90 % after (" in _line(taken.lines(), "load: ")


def test_a_label_that_the_output_cannot_write_loses_no_figure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written = io.BytesIO()
    # Process state: a pipe on Windows has the system's own encoding, which lacks most letters.
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(written, encoding="ascii"))
    program = ("--", sys.executable, "-c", "pass")

    code = run_context.main(["--runs", "1", "--name", "замір", *program])

    sys.stdout.flush()
    assert code == 0
    assert b": 1 run, median " in written.getvalue()


def test_the_command_prints_the_lines_of_its_runs(tmp_path: Path) -> None:
    done = _command(
        "--runs", "3", "--folder", str(tmp_path), "--", sys.executable, "-c", "pass"
    )

    lines = done.stdout.splitlines()
    assert (done.returncode, done.stderr) == (0, ""), done.stderr
    assert [line.partition(":")[0] for line in lines[:3]] == [
        "computer",
        "system",
        "load",
    ]
    assert re.fullmatch(
        rf"{re.escape(Path(sys.executable).stem)}: 3 runs, median \d+\.\d{{3}} s, "
        r"least \d+\.\d{3} s, most \d+\.\d{3} s",
        lines[3],
    ), lines
    assert len(lines) == 4


def test_a_run_that_fails_is_named_and_sets_the_exit_code(tmp_path: Path) -> None:
    program = (sys.executable, "-c", _SECOND_FAILS, str(tmp_path / "notes"))

    done = _command("--runs", "3", "--name", "planted", "--", *program)

    lines = done.stdout.splitlines()
    assert done.returncode == 1, done.stderr
    assert _line(lines, "planted: 2 runs, ")
    assert (
        lines[-1]
        == "planted: 1 of 3 runs failed and is in no figure: run 2 with exit 3"
    )


@pytest.mark.parametrize(
    ("arguments", "says"),
    [
        (("--runs", "0", "--", sys.executable, "-c", "pass"), "--runs"),
        (("--runs", "2"), "command"),
        (
            ("--runs", "2", "--", "no-such-program-for-this-test"),
            "could not be started",
        ),
    ],
    ids=["no run", "no program", "a program that is not there"],
)
def test_wrong_use_is_exit_two_and_prints_no_figure(
    arguments: tuple[str, ...], says: str
) -> None:
    done = _command(*arguments)

    assert (done.returncode, done.stdout) == (2, "")
    assert says in done.stderr


def test_the_lines_name_no_computer_no_user_and_no_path(tmp_path: Path) -> None:
    """A record is public."""
    done = _command(
        "--runs", "1", "--folder", str(tmp_path), "--", sys.executable, "-c", "pass"
    )

    assert done.returncode == 0, done.stderr
    for private in (str(tmp_path), str(Path(sys.executable).parent), str(Path.home())):
        assert private not in done.stdout
    for name in (platform.node(), getpass.getuser()):
        if len(name) >= 3:
            assert not re.search(rf"(?<!\w){re.escape(name)}(?!\w)", done.stdout), name
