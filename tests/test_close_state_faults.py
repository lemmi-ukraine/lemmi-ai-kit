"""The `Faults:` line of `close_state.py --finished`: whether a finished change has its list of open faults.

A fault that a review writes down gets lost again when nothing asks for it at the close, so the
script reads `.ai/tmp/faults/<slug>.md` and says what stands there: no list, open faults, or none.
Each case runs the script as a session does. The planted list holds an open fault beside an ended
one of the same kind, so a reader that counted all rows, or none, fails.
"""

import subprocess
import sys
from pathlib import Path

import pytest
from test_settings import CLOSE_STATE, commit, lines_into, seeded, write

_SLUG = "open-faults-check"
_LIST = f".ai/tmp/faults/{_SLUG}.md"
_FLAGS = ("--paths", "src", "--no-fetch", "--finished")
_OPEN = "- open | a cancelled trip pays back too much | money"
_ENDED = (
    "- fixed 1a2b3c4 | the mail names the wrong day",
    "- no fault: test_rounding shows the cent | the sum is a cent short",
    '- left: "that can wait for spring" (2031-02-03) | the icon is pale',
)
_SEARCHED = "Searched: the first review, the walk of 3 March"


@pytest.fixture(autouse=True)
def _empty_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No contributor's own settings reach a case."""
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))


def _project(tmp_path: Path, name: str = "repo") -> Path:
    root = seeded(tmp_path, name)
    lines_into(root, "src/a.py", 3)
    commit(root)
    return root


def _plant(root: Path, *lines: str) -> None:
    write(root / _LIST, "\n".join(lines) + "\n")


def _run(root: Path, *flags: str) -> list[str]:
    done = subprocess.run(
        [sys.executable, "-B", str(CLOSE_STATE), "--slug", _SLUG, *flags],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert done.returncode == 0, (done.stdout, done.stderr)
    return done.stdout.splitlines()


def _close(root: Path, *flags: str) -> tuple[str, str]:
    """The `Faults:` line and the last line of a finished close."""
    lines = _run(root, *(flags or _FLAGS))
    found = [line for line in lines if line.startswith("Faults: ")]
    assert len(found) == 1, lines
    return found[0], lines[-1]


def test_without_a_list_the_line_says_so_and_the_last_line_keeps_its_word(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    faults, last = _close(root)
    assert faults.startswith(f"Faults: no list at {_LIST}: ")
    assert last.startswith("Safe to close: yes - ")


def test_an_open_fault_is_named_and_an_ended_one_is_not(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _plant(root, _SEARCHED, "", _ENDED[0], _OPEN)
    faults, last = _close(root)
    assert faults == (
        "Faults: 1 open: a cancelled trip pays back too much "
        "(no `Posted:` line: only this computer has the list)"
    )
    assert last.startswith("Safe to close: yes - ")
    _plant(root, _SEARCHED, "Posted: https://git.example.invalid/pull/7", _OPEN)
    assert _close(root)[0] == "Faults: 1 open: a cancelled trip pays back too much"


def test_each_of_the_three_endings_ends_a_fault(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _plant(root, _SEARCHED, *_ENDED)
    assert _close(root)[0] == "Faults: none open, 3 ended"
    _plant(root, _SEARCHED)
    assert _close(root)[0] == "Faults: none open, 0 ended"


@pytest.mark.parametrize(
    "row",
    [
        "- fixed | the mail names the wrong day",
        "- fixed in the next change | the mail names the wrong day",
        "- no fault: | the mail names the wrong day",
        "- no fault: <proof> | the mail names the wrong day",
        '- left: "<the person\'s words>" (2031-02-03) | the mail names the wrong day',
        '- left: "later" (2031-02-31) | the mail names the wrong day',
        "- left: small | the mail names the wrong day",
        "- could not reproduce | the mail names the wrong day",
        "- [x] the mail names the wrong day",
    ],
)
def test_a_row_without_one_of_the_three_endings_is_open(
    tmp_path: Path, row: str
) -> None:
    root = _project(tmp_path)
    _plant(root, _SEARCHED, "Posted: the tracker, item 12", row, _ENDED[1])
    faults, _ = _close(root)
    assert faults.startswith("Faults: 1 open: ")
    assert "the mail names the wrong day" in faults


@pytest.mark.parametrize(
    "first", [_OPEN, "Searched:", "Searched: <the texts>", "# Faults", ""]
)
def test_a_list_that_does_not_say_what_was_searched_is_no_list(
    tmp_path: Path, first: str
) -> None:
    root = _project(tmp_path)
    _plant(root, first, _ENDED[0])
    faults, _ = _close(root)
    assert faults.startswith(f"Faults: no list at {_LIST}: ")
    assert "Searched: " in faults


def test_a_row_in_a_code_block_is_an_example_and_no_fault(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _plant(root, _SEARCHED, "```", _OPEN, "```", _ENDED[0])
    assert _close(root)[0] == "Faults: none open, 1 ended"


def test_a_task_with_a_spec_gets_the_line_too(tmp_path: Path) -> None:
    root = _project(tmp_path)
    lines_into(root, f".specs/{_SLUG}/spec.md", 1)
    commit(root)
    assert _close(root)[0].startswith("Faults: no list at ")
    _plant(root, _SEARCHED, _OPEN)
    assert _close(root)[0].startswith("Faults: 1 open: ")


def test_several_repositories_share_the_list_of_the_first(tmp_path: Path) -> None:
    root = _project(tmp_path)
    other = _project(tmp_path, "other")
    _plant(root, _SEARCHED, _OPEN)
    faults, _ = _close(
        root,
        *("--repo", str(root), "--paths", "src", "--repo", str(other)),
        *("--paths", "src", "--finished"),
    )
    assert faults.startswith("Faults: 1 open: ")


def test_a_stop_before_the_finish_asks_for_no_list(tmp_path: Path) -> None:
    root = _project(tmp_path)
    lines = _run(root, "--paths", "src", "--no-fetch")
    assert not [line for line in lines if line.startswith("Faults: ")]


@pytest.mark.parametrize(
    "line",
    [
        "Open faults: hold",
        "- **Open faults:** hold",
        "- `Open faults: hold` (Ada, 3 May)",
    ],
)
def test_a_project_can_let_an_open_fault_or_a_missing_list_hold(
    tmp_path: Path, line: str
) -> None:
    root = _project(tmp_path)
    write(root / "AGENTS.md", f"# Rules\n\n{line}\n")
    commit(root)
    assert _close(root)[1].startswith("Safe to close: no - no list of open faults")
    _plant(root, _SEARCHED, _OPEN)
    assert _close(root)[1].startswith("Safe to close: no - 1 open fault")
    _plant(root, _SEARCHED, *_ENDED)
    assert _close(root)[1].startswith("Safe to close: yes - ")


@pytest.mark.parametrize(
    "text",
    [
        "Open faults: report\n",
        "```\nOpen faults: hold\n```\n",
        "Open faults: hold nothing\n",
    ],
)
def test_any_other_word_or_an_example_of_the_line_holds_nothing(
    tmp_path: Path, text: str
) -> None:
    root = _project(tmp_path)
    write(root / "AGENTS.md", text)
    _plant(root, _SEARCHED, _OPEN)
    assert _close(root)[1].startswith("Safe to close: yes - ")
