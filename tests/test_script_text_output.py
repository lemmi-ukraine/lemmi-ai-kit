"""A printed skill script finishes when its output cannot hold the text it prints.

The kit prints its skill scripts as `uv tool run --python "~=3.11" python -B -E <script>`, and `-E`
makes Python ignore every `PYTHON*` variable, `PYTHONUTF8` among them. Someone whose console is
not UTF-8 and who relied on that variable would see a script stop with a UnicodeEncodeError where
it prints a name holding a character the console cannot show. A script that sets its own output to
UTF-8 does not stop, so each script that the test below shows stopping sets it.

script-interpreter-isolation#TC-37: each of the eight printed scripts that did not set its output
is started by this test's own Python with a Latin-1 output and made to print text outside Latin-1:
it must exit as the same call does with a UTF-8 output, with no UnicodeEncodeError. A console's
character set is set differently on each system, and the printed form ignores the variables that
could set it, so the script is started by a small launcher that sets its output first and then runs
it as `python <script>` does. Two of the eight print no text they are given, only counts and
reasons, and for them the test checks that what they print is ASCII. The control: a one-line script
that prints the same name stops under the same launcher.
"""

import os
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

import pytest

_PLUGINS = Path(__file__).resolve().parents[1] / "plugins"
# Outside Latin-1: Cyrillic letters and an arrow.
_NAME = "Записка-→"
_FILE = f"{_NAME}.md"
_CHECKER = "checker.py"
# Runs a script as `python <script> <args>` does, with its output first set to the encoding named:
# what a console of that character set gives it. argv: encoding, script, the script's arguments.
_LAUNCHER = (
    "import io, os, runpy, sys\n"
    "encoding, script = sys.argv[1], sys.argv[2]\n"
    "sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding=encoding)\n"
    "sys.argv = sys.argv[2:]\n"
    "sys.path[0] = os.path.dirname(script)\n"
    "try:\n"
    "    runpy.run_path(script, run_name='__main__')\n"
    "finally:\n"
    "    sys.stdout.flush()\n"
)


class _Call(NamedTuple):
    script: str  # under plugins/
    args: tuple[str, ...]
    prints_given_text: bool


# The shortest call of each that prints a name it was given; `--help` for the extractor, whose
# usage text holds characters outside Latin-1.
_CALLS = {
    "audit_cleanup_targets": _Call(
        "orchestration/skills/initiative-cleanup/scripts/audit_cleanup_targets.py",
        ("refs", "--target", _FILE),
        True,
    ),
    "session-retrospective check_report": _Call(
        "learning/skills/session-retrospective/scripts/check_report.py",
        ("--report", _FILE, "--date", "2026-08-29"),
        True,
    ),
    "close_state": _Call(
        "core/skills/post-task-review/scripts/close_state.py",
        ("--slug", _NAME, "--paths", _FILE),
        True,
    ),
    "context_meter": _Call(
        "orchestration/skills/orchestrate/scripts/context_meter.py", (_FILE,), False
    ),
    "extract_sessions": _Call(
        "core/skills/task-learnings/scripts/extract_sessions.py",
        ("--help",),
        True,
    ),
    "memory_routing_join": _Call(
        "learning/skills/session-retrospective/scripts/memory_routing_join.py",
        (
            "--since",
            "2026-01-01",
            "--hook-build",
            "20261201000000",
            "--intake-file",
            _FILE,
        ),
        False,
    ),
    "probe_checker": _Call(
        "core/skills/post-task-review/scripts/probe_checker.py",
        ("--script", _CHECKER, "--positive", _FILE, "--negative", _FILE),
        True,
    ),
    "sweep_user_corrections": _Call(
        "learning/skills/session-retrospective/scripts/sweep_user_corrections.py",
        (_NAME,),
        True,
    ),
}


def _environment(config: Path) -> dict[str, str]:
    """This process's environment with no Python variable; the host's configuration folder is
    the test's, so no script reads the person's sessions."""
    kept = {
        name: value
        for name, value in os.environ.items()
        if not name.upper().startswith(("PYTHON", "VIRTUAL_ENV"))
    }
    kept["CLAUDE_CONFIG_DIR"] = str(config)
    return kept


def _launch(
    script: Path, args: tuple[str, ...], folder: Path, encoding: str
) -> "subprocess.CompletedProcess[bytes]":
    return subprocess.run(
        [sys.executable, "-B", "-c", _LAUNCHER, encoding, str(script), *args],
        capture_output=True,
        cwd=folder,
        env=_environment(folder.parent / "config"),
        timeout=120,
        check=False,
    )


def _workspace(folder: Path) -> Path:
    """A git repository holding a file and a folder named outside Latin-1, a retrospective
    folder with no sessions, and a checker that finds nothing."""
    folder.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    (folder / _FILE).write_text("# x\n", encoding="utf-8")
    (folder / _NAME / "sessions").mkdir(parents=True)
    (folder / _CHECKER).write_text("print(0)\n", encoding="utf-8")
    return folder


def _run(
    call: _Call, folder: Path, encoding: str
) -> "subprocess.CompletedProcess[bytes]":
    return _launch(_PLUGINS / call.script, call.args, folder, encoding)


def _fits_latin_1(text: str) -> bool:
    try:
        text.encode("latin-1")
    except UnicodeEncodeError:
        return False
    return True


def test_the_eight_scripts_are_the_ones_named() -> None:
    assert len(_CALLS) == 8
    missing = [
        call.script
        for call in _CALLS.values()
        if not (_PLUGINS / call.script).is_file()
    ]
    assert not missing, missing


@pytest.mark.parametrize("label", sorted(_CALLS))
def test_a_printed_script_finishes_when_its_output_cannot_hold_what_it_prints(
    label: str, tmp_path: Path
) -> None:
    call = _CALLS[label]
    wide = _run(call, _workspace(tmp_path / "utf-8" / "work"), "utf-8")
    narrow = _run(call, _workspace(tmp_path / "latin-1" / "work"), "latin-1")
    shown = wide.stdout.decode("utf-8")
    if call.prints_given_text:
        assert not _fits_latin_1(shown), (
            f"cannot measure: {label} printed nothing outside Latin-1: {shown[-300:]!r}"
        )
    else:
        assert shown.isascii(), f"{label} printed text it was given: {shown[-300:]!r}"
    stderr = narrow.stderr.decode("utf-8", "replace")
    assert "UnicodeEncodeError" not in stderr, f"{label}: {stderr[-500:]}"
    assert narrow.returncode == wide.returncode, (
        f"{label}: exit {narrow.returncode} with a Latin-1 output, {wide.returncode} with "
        f"UTF-8: {stderr[-300:]}"
    )


def test_the_control_a_plain_print_of_the_name_stops_under_that_output(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "work"
    folder.mkdir()
    control = folder / "control.py"
    control.write_text(f"print({_NAME!r})\n", encoding="utf-8")
    wide = _launch(control, (), folder, "utf-8")
    assert (wide.returncode, wide.stdout.decode("utf-8").strip()) == (0, _NAME), (
        wide.stderr
    )
    done = _launch(control, (), folder, "latin-1")
    assert done.returncode != 0, done.stdout
    assert b"UnicodeEncodeError" in done.stderr, done.stderr
