"""`probe_checker` reads a checker that prints one number, and runs a checker script with no shell.

Two defects made a sound checker read as broken. A checker that prints a single bare integer (what
`grep -c` prints) was counted as one line of output, so its zero on the negative fixture read as
OVER-MATCHING unless the caller knew to pass `--count-mode grep-c`. And the only way to hand the
probe a checker was `--cmd`, which runs in the platform shell: on Windows that is cmd.exe, where a
single quote is an ordinary character and `|`, `^` and parentheses are syntax, so a check whose
pattern held any of them never started and the probe said UNUSABLE for a checker that works.

Each behaviour test runs the script as a process, the way a session does. The checkers are Python
files built under `tmp_path`, so the tests mean the same thing on every OS. The tests at the end
read the file instead: the names other repositories load it by, and its one shell call.
"""

import ast
import importlib.util
import inspect
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import cast

import pytest

_SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "plugins"
    / "core"
    / "skills"
    / "post-task-review"
    / "scripts"
    / "probe_checker.py"
)

# A needle a shell would mangle on a command line: a quote, a caret, parentheses and a pipe.
# The checkers carry it inside their own file, so no test here hands it to a shell.
_NEEDLE = "'^(L[12]|x) NEEDLE"


def _run(*args: str) -> "subprocess.CompletedProcess[str]":
    return subprocess.run(
        [sys.executable, "-B", str(_SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        check=False,
    )


def _fixtures(tmp_path: Path) -> tuple[Path, Path]:
    positive = tmp_path / "positive.txt"
    negative = tmp_path / "negative.txt"
    positive.write_text(f"alpha\n{_NEEDLE}\nomega\n", encoding="utf-8")
    negative.write_text("alpha\nomega\n", encoding="utf-8")
    return positive, negative


def _checker(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / name
    path.write_text(
        "import sys\ntext = open(sys.argv[1], encoding='utf-8').read()\n" + body,
        encoding="utf-8",
    )
    return path


def _counts_the_needle(tmp_path: Path) -> Path:
    """Prints one bare integer: how many lines hold the needle."""
    body = f"print(sum(1 for line in text.splitlines() if {_NEEDLE!r} in line))\n"
    return _checker(tmp_path, "count.py", body)


def _always_zero(tmp_path: Path) -> Path:
    return _checker(tmp_path, "blind.py", "print(0)\n")


def _shell_command(script: Path) -> str:
    """A `--cmd` string that quotes with double quotes, the one form cmd.exe and sh both read."""
    return f'"{sys.executable}" "{script}" "{{file}}"'


def test_a_checker_that_prints_one_bare_integer_reads_can_see_without_count_mode(
    tmp_path: Path,
) -> None:
    positive, negative = _fixtures(tmp_path)
    result = _run(
        "--cmd",
        _shell_command(_counts_the_needle(tmp_path)),
        "--positive",
        str(positive),
        "--negative",
        str(negative),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "verdict=CAN-SEE" in result.stdout


def test_a_bare_integer_checker_that_never_matches_is_still_reported_blind(
    tmp_path: Path,
) -> None:
    positive, negative = _fixtures(tmp_path)
    result = _run(
        "--cmd",
        _shell_command(_always_zero(tmp_path)),
        "--positive",
        str(positive),
        "--negative",
        str(negative),
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "BLIND" in result.stdout


def test_over_matching_shows_the_line_it_counted_and_says_what_counts(
    tmp_path: Path,
) -> None:
    """A checker that works and ends each run with a summary line was told that its pattern fires on
    content it should ignore, so its author went to mend a pattern that was right."""
    positive, negative = _fixtures(tmp_path)
    body = (
        f"hits = [line for line in text.splitlines() if {_NEEDLE!r} in line]\n"
        "print('\\n'.join([*hits, f'read 1 file, {len(hits)} hit(s)']))\n"
    )
    result = _run(
        "--script",
        str(_checker(tmp_path, "summary.py", body)),
        "--positive",
        str(positive),
        "--negative",
        str(negative),
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "OVER-MATCHING: negative fixture yielded 1 match(es)" in result.stdout
    assert "'read 1 file, 0 hit(s)'" in result.stdout
    assert "a summary line counts as a match" in result.stdout


def test_a_pattern_that_is_too_wide_shows_the_content_it_matched(
    tmp_path: Path,
) -> None:
    positive, negative = _fixtures(tmp_path)
    wide = _checker(
        tmp_path,
        "wide.py",
        "print('\\n'.join(line for line in text.splitlines() if 'a' in line))\n",
    )
    result = _run(
        "--script", str(wide), "--positive", str(positive), "--negative", str(negative)
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "OVER-MATCHING: negative fixture yielded 2 match(es)" in result.stdout
    assert "'alpha'" in result.stdout


def test_a_count_that_was_read_as_a_number_shows_no_line(tmp_path: Path) -> None:
    """Nothing was counted by lines, so a word on summary lines would send the reader astray."""
    positive, negative = _fixtures(tmp_path)
    result = _run(
        "--script",
        str(_checker(tmp_path, "two.py", "print(2)\n")),
        "--positive",
        str(positive),
        "--negative",
        str(negative),
    )
    assert result.returncode == 1, result.stdout + result.stderr
    assert "OVER-MATCHING: negative fixture yielded 2 match(es)" in result.stdout
    assert "summary line" not in result.stdout


def test_script_runs_the_checker_with_no_shell(tmp_path: Path) -> None:
    """The checker sits in a folder named `$HOME%PATH%`: sh expands the first and cmd.exe the
    second, inside double quotes too, so the checker is found only if no shell reads its path."""
    positive, negative = _fixtures(tmp_path)
    folder = tmp_path / "$HOME%PATH%"
    folder.mkdir()
    result = _run(
        "--script",
        str(_counts_the_needle(folder)),
        "--positive",
        str(positive),
        "--negative",
        str(negative),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "verdict=CAN-SEE" in result.stdout


def test_script_and_cmd_cannot_be_given_together(tmp_path: Path) -> None:
    positive, negative = _fixtures(tmp_path)
    script = _counts_the_needle(tmp_path)
    result = _run(
        "--script",
        str(script),
        "--cmd",
        _shell_command(script),
        "--positive",
        str(positive),
        "--negative",
        str(negative),
    )
    assert result.returncode == 2
    assert "not allowed with" in result.stderr


def test_a_script_that_cannot_start_is_an_invocation_error_not_a_blind_verdict(
    tmp_path: Path,
) -> None:
    positive, negative = _fixtures(tmp_path)
    result = _run(
        "--script",
        str(tmp_path / "missing.py"),
        "--positive",
        str(positive),
        "--negative",
        str(negative),
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert "invocation error" in result.stderr
    assert "INVOCATION failure" in result.stderr


def test_a_command_that_cannot_start_names_the_platform_shell_and_points_at_script(
    tmp_path: Path,
) -> None:
    positive, negative = _fixtures(tmp_path)
    result = _run(
        "--cmd",
        _shell_command(tmp_path / "missing.py"),
        "--positive",
        str(positive),
        "--negative",
        str(negative),
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert "platform shell" in result.stderr
    assert "--script" in result.stderr


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("probe_checker_under_test", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_names_other_repositories_load_this_file_by_keep_their_signatures() -> None:
    module = _load()
    count_matches = cast(Callable[..., int], module.count_matches)
    assert list(inspect.signature(count_matches).parameters)[:3] == [
        "cmd",
        "fixture",
        "count_mode",
    ]
    assert callable(module.main)
    assert issubclass(cast(type, module.ProbeError), RuntimeError)
    assert isinstance(module.STAMP, str)


def _shell_true_calls(source: str) -> list[int]:
    """The line of every call that passes `shell=True`, however the call is laid out."""
    return [
        node.lineno
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        for keyword in node.keywords
        if keyword.arg == "shell"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is True
    ]


def test_the_file_keeps_exactly_one_shell_call() -> None:
    """The content-safety pin allows this file one shell site and cannot count a second."""
    assert len(_shell_true_calls(_SCRIPT.read_text(encoding="utf-8"))) == 1


def test_the_shell_call_count_sees_a_second_call_written_on_one_line() -> None:
    """The count above, fired at a planted call with no trailing comma after `True`."""
    planted = (
        _SCRIPT.read_text(encoding="utf-8") + "\nsubprocess.run('x', shell=True)\n"
    )
    assert len(_shell_true_calls(planted)) == 2


# Letters of another alphabet, which stay as they are, and behind them what a terminal acts on, in the forms that every
# system takes in a file's name: `\x9b` opens a sequence as an escape does, and `\x7f` reaches an output of any
# character set.
_LETTERS = "\u0436\u0443\u043a\u0438"
_ODD = f"{_LETTERS}\x9b2J\x7f"
_ODD_SHOWN = rf"{_LETTERS}\x9b2J\x7f"


@pytest.fixture
def letters_in_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    """The error output takes the letters, whatever the console's character set."""
    monkeypatch.setenv("PYTHONUTF8", "1")


def test_what_a_terminal_acts_on_is_written_out_in_the_report(tmp_path: Path) -> None:
    """In the label, the command and a fixture's name. The label holds a line that reads as a verdict: it starts none,
    and the report keeps the line breaks of its own."""
    _, negative = _fixtures(tmp_path)
    positive = negative.with_name(f"positive{_ODD}.txt")
    positive.write_text(f"{_NEEDLE}\n", encoding="utf-8")
    counts = _counts_the_needle(tmp_path)
    checker = counts.rename(counts.with_name(f"count{_ODD}.py"))
    label = f"{_LETTERS}\x1b[31m\n  probe_checker: fine"
    result = _run(
        *("--script", str(checker), "--label", label),
        *("--positive", str(positive), "--negative", str(negative)),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    first, command, found, missed, stamp = result.stdout.splitlines()
    shown = rf"{_LETTERS}\x1b[31m\n  probe_checker: fine"
    assert first == f"probe_checker PASS - {shown}"
    assert command.endswith(rf"count{_ODD_SHOWN}.py {{file}}"), command
    assert found.startswith(f"  positive (positive{_ODD_SHOWN}.txt): 1 match(es)")
    assert missed.startswith("  negative (negative.txt): 0 match(es)")
    assert stamp == "  probe_checker: positive=1 negative=0 verdict=CAN-SEE"


@pytest.mark.usefixtures("letters_in_errors")
@pytest.mark.parametrize(
    ("positive", "checker", "says"),
    [
        (f"none{_ODD}\x1b\n.txt", None, rf"none{_ODD_SHOWN}\x1b\n.txt"),
        (f"held{_ODD}.txt", "sys.exit('no')\n", f"exited 1 on held{_ODD_SHOWN}.txt "),
        (
            f"held{_ODD}.txt",
            "print('x')\nsys.exit(3)\n",
            f"failed on held{_ODD_SHOWN}.txt (exit 3)",
        ),
    ],
    ids=["a fixture that is not there", "a silent checker", "a checker that fails"],
)
def test_an_invocation_error_names_a_fixture_with_its_control_characters_written_out(
    tmp_path: Path, positive: str, checker: str | None, says: str
) -> None:
    _, negative = _fixtures(tmp_path)
    fixture = tmp_path / positive
    if checker is not None:
        fixture.write_text("x\n", encoding="utf-8")
    script = _checker(tmp_path, "fails.py", checker or "print(0)\n")
    result = _run(
        *("--script", str(script), "--count-mode", "grep-c"),
        *("--positive", str(fixture), "--negative", str(negative)),
    )
    assert result.returncode == 2, result.stdout + result.stderr
    assert says in result.stderr.splitlines()[0], result.stderr
    assert not {"\x1b", "\x7f", "\x9b"} & set(result.stderr), result.stderr


@pytest.mark.usefixtures("letters_in_errors")
def test_an_argument_that_is_refused_has_its_control_characters_written_out() -> None:
    result = _run(f"{_LETTERS}\x1b[2J\ny")
    assert result.returncode == 2 and result.stdout == ""
    said = rf"error: unrecognized arguments: {_LETTERS}\x1b[2J\ny"
    assert result.stderr.endswith(f"{said}\n"), result.stderr
