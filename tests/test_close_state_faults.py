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
from test_settings import CLOSE_STATE, commit, git, lines_into, seeded, write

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
    _plant(root, _SEARCHED, "Posted: <link to the list>", _ENDED[0], _OPEN)
    assert _close(root)[0] == faults
    assert last.startswith("Safe to close: yes - ")
    _plant(root, _SEARCHED, "Posted: https://git.example.invalid/pull/7", _OPEN)
    assert _close(root)[0] == "Faults: 1 open: a cancelled trip pays back too much"


def test_each_of_the_three_endings_ends_a_fault(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _plant(root, _SEARCHED, *_ENDED)
    assert _close(root)[0] == (
        "Faults: none open, 3 ended, 1 of them set aside as no fault"
    )
    _plant(root, _SEARCHED, _ENDED[0], _ENDED[2])
    assert _close(root)[0] == "Faults: none open, 2 ended"
    _plant(root, _SEARCHED, "Read by: 1a2b3c4 Ada, 5d6e7f8 only its author")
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


@pytest.mark.parametrize("rows", [(_OPEN,), _ENDED[:1], ()])
@pytest.mark.parametrize(
    "line",
    ["Read by: 1a2b3c4 Ada, 5d6e7f8 only its author", "Read by: no commit to merge"],
)
def test_who_read_the_commits_is_printed_as_the_list_says_it(
    tmp_path: Path, rows: tuple[str, ...], line: str
) -> None:
    root = _project(tmp_path)
    _plant(root, _SEARCHED, line, *rows)
    lines = _run(root, *_FLAGS)
    below = [each.startswith("Faults: ") for each in lines].index(True) + 1
    assert lines[below] == line
    assert len([each for each in lines if each.startswith("Read by: ")]) == 1


@pytest.mark.parametrize(
    "line", ["", "Read by:", "Read by: <each commit that will be merged, by its id>"]
)
def test_a_list_that_names_no_reader_says_so_and_holds_nothing(
    tmp_path: Path, line: str
) -> None:
    root = _project(tmp_path)
    write(root / "AGENTS.md", "Open faults: hold\n")
    commit(root)
    _plant(root, _SEARCHED, line, _ENDED[0])
    lines = _run(root, *_FLAGS)
    found = [each for each in lines if each.startswith("Read by: ")]
    assert len(found) == 1 and found[0].startswith("Read by: not on the list: "), lines
    assert lines[-1].startswith("Safe to close: yes - ")


def test_without_a_list_its_line_names_the_readers_and_no_other_line_does(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    lines = _run(root, *_FLAGS)
    assert "`Read by: " in next(each for each in lines if each.startswith("Faults: "))
    assert not [each for each in lines if each.startswith("Read by: ")]


def test_a_numbered_row_is_a_fault_like_any_other(tmp_path: Path) -> None:
    root = _project(tmp_path)
    numbered = [f"{n}. {row[2:]}" for n, row in enumerate([_OPEN, *_ENDED], 1)]
    _plant(root, _SEARCHED, "Posted: the tracker, item 12", *numbered)
    assert _close(root)[0] == "Faults: 1 open: a cancelled trip pays back too much"
    _plant(root, _SEARCHED, *numbered[1:])
    assert _close(root)[0].startswith("Faults: none open, 3 ended")


def test_a_list_kept_as_a_table_is_not_read_as_none_open(tmp_path: Path) -> None:
    root = _project(tmp_path)
    table = ("| State | Fault |", "|---|---|", "| open | a cancelled trip pays back |")
    _plant(root, _SEARCHED, *table)
    assert _close(root)[0].startswith(f"Faults: no list at {_LIST}: ")
    _plant(root, _SEARCHED, _ENDED[0], *table)
    assert _close(root)[0].startswith(f"Faults: no list at {_LIST}: ")


@pytest.mark.parametrize("before", ["  ", " ", "\t", "    "])
def test_a_row_below_another_or_away_from_the_margin_is_a_fault_too(
    tmp_path: Path, before: str
) -> None:
    root = _project(tmp_path)
    _plant(root, _SEARCHED, "Posted: the tracker, item 12", _ENDED[0], before + _OPEN)
    assert _close(root)[0] == "Faults: 1 open: a cancelled trip pays back too much"


_UNREADABLE = {
    "a table away from the margin": ("  | State | Fault |", "  | open | too much |"),
    "a table without outer marks": ("State | Fault", "---|---", "open | too much"),
    "no mark": ("open | too much",),
    "bold and no mark": ("**open** | too much",),
    "no blank after the mark": ("-open | too much",),
    "a round bullet": ("\u2022 open | too much",),
    "a long dash": ("\u2013 open | too much",),
    "a quotation": ("> - open | too much",),
    "a heading": ("### open: too much",),
    "a second line of a row": ("  open | too much",),
    "a code block": ("```", _OPEN, "```"),
    "a code block that never closes": ("```", _OPEN),
    "a comment": ("<!--", _OPEN, "-->"),
    "a comment that never closes": ("<!-- the rest", _OPEN),
    "a row behind a comment": (f"<!-- seen --> {_OPEN}",),
}


@pytest.mark.parametrize("rows", _UNREADABLE.values(), ids=_UNREADABLE.keys())
def test_a_line_that_is_no_row_makes_the_file_no_list(
    tmp_path: Path, rows: tuple[str, ...]
) -> None:
    root = _project(tmp_path)
    _plant(root, _SEARCHED, "Posted: the tracker, item 12", _ENDED[0], *rows)
    assert _close(root)[0].startswith(f"Faults: no list at {_LIST}: ")


def test_a_row_with_a_number_of_any_length_is_a_fault(tmp_path: Path) -> None:
    root = _project(tmp_path)
    _plant(root, _SEARCHED, f"1000. {_OPEN[2:]}")
    assert _close(root)[0].startswith("Faults: 1 open: ")


@pytest.mark.parametrize(
    ("rows", "reason"),
    [
        ((_ENDED[0], f"  {_OPEN}"), "1 open fault"),
        (_UNREADABLE["a table away from the margin"], "no list of open faults"),
        (_UNREADABLE["no mark"], "no list of open faults"),
    ],
)
def test_a_fault_in_another_form_holds_where_an_open_fault_does(
    tmp_path: Path, rows: tuple[str, ...], reason: str
) -> None:
    root = _project(tmp_path)
    write(root / "AGENTS.md", "Open faults: hold\n")
    commit(root)
    _plant(root, _SEARCHED, *rows)
    assert _close(root)[1].startswith(f"Safe to close: no - {reason}; ")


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


def test_the_line_of_a_second_repository_or_of_the_kit_project_holds_too(
    tmp_path: Path,
) -> None:
    root = _project(tmp_path)
    other = _project(tmp_path, "other")
    both = ("--repo", str(root), "--paths", "src", "--repo", str(other))
    flags = (*both, "--paths", "src", "--finished")
    assert _close(root, *flags)[1].startswith("Safe to close: yes - ")
    write(other / "AGENTS.md", "Open faults: hold\n")
    commit(other)
    held = "Safe to close: no - no list of open faults"
    assert _close(root, *flags)[1].startswith(held)
    # a repository without `.ai/` of its own, inside the folder of its kit project
    git(root, "rm", "-q", "-r", ".ai")
    commit(root)
    write(tmp_path / ".ai" / "README.md", "kit files\n")
    assert _close(root)[1].startswith("Safe to close: yes - ")
    write(tmp_path / "AGENTS.md", "Open faults: hold\n")
    assert _close(root)[1].startswith(held)
