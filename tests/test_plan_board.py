"""`board`: how far along a plan is, computed from its `tasks.md` files, read-only.

The board answers "how far along are we, and what is next" from the plan file itself. Three
promises carry it, and each case below is fired at the input that would break one:

- it never prints a progress figure from a file it could not read (exit 2, no `Progress:` line),
  and each line that says why names the file, the line and how to fix it;
- it never calls a task ready while a dependency is open, names no task, is an outside wait, or
  sits where the board does not read it (a nested list, a note, a later section, a comment);
- it never prints a time estimate that is not from measured closing times, and the estimate
  names what it was computed from.

WHAT KEEPS IT HONEST. Every case drives the real command (`main`, and once the module entry
point `python -B -m lemmi_ai_kit`) over plans written into `tmp_path`. Each task block is cut
from the kit's own tasks template at test time (`_TEMPLATE`), so a template change that the
board can no longer read turns these cases red rather than leaving a fixture of its own behind.
The per-file line is parsed into its parts (`_parsed`) and the parts are compared as sets, so a
case asserts which task is where, not how the line is spaced. The case ids are those of
`test-plan.md` in the spec (`plan-progress-board#TC-01` and on); the rows marked "build" are the
grammar choices the build made where the spec was silent or too narrow, and the cases marked
"row <n>" answer the rows of the spec's patch review (`plan-progress-board`, 2026-12-16), each
fired at the input the review found.
"""

import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from lemmi_ai_kit.cli import main

_REPO = Path(__file__).resolve().parents[1]
_TEMPLATE = _REPO / ".ai" / "templates" / "tasks.md"
_SEEDED_TEMPLATE = (
    _REPO / "plugins" / "core" / "src" / "lemmi_ai_kit" / "assets" / "ai" / "templates"
) / "tasks.md"
_SLUG = "alpha-plan"
_WHERE = f".specs/{_SLUG}/tasks.md"
_OPEN = "[ ] Not started"
_CLOSED = "[x] Done"
_HOUR = 3600
_JOINS = (
    "or",
    "also",
    "plus",
    "with",
    "to",
    "after",
    "before",
    "until",
    "once",
    "&",
    "+",
)
_NO_FOLDER = "no stale check, its project has no .ai/handoffs/ folder"


def _template_block() -> str:
    """The template's `### Task 1` block, up to the `### Task 2` heading."""
    text = _TEMPLATE.read_text(encoding="utf-8").replace("\r\n", "\n")
    return text[text.index("### Task 1:") : text.index("### Task 2:")]


def _swap(text: str, pattern: str, new: str | None) -> str:
    """`text` with the one line `pattern` matches replaced by `new`, or dropped for None."""
    replaced, count = re.subn(
        rf"^{pattern}\n",
        "" if new is None else f"{new}\n".replace("\\", "\\\\"),
        text,
        flags=re.MULTILINE,
    )
    assert count == 1, f"{pattern!r} matched {count} lines of the template block"
    return replaced


def _task(
    task_id: str,
    depends: str | None = "None",
    status: str | None = _OPEN,
    heading: str | None = None,
) -> str:
    """One task block in the template's syntax; None drops that bullet."""
    block = _swap(
        _template_block(),
        r"### Task 1: \{Title\}",
        heading or f"### Task {task_id}: Title {task_id}",
    )
    block = _swap(
        block,
        r"- \*\*Depends on\*\*:.*",
        None if depends is None else f"- **Depends on**: {depends}".rstrip(),
    )
    return _swap(
        block,
        r"- \*\*Status\*\*:.*",
        None if status is None else f"- **Status**: {status}",
    )


def _write(root: Path, slug: str, text: str) -> Path:
    """`.specs/<slug>/tasks.md` under `root`, holding `text`."""
    folder = root / ".specs" / slug
    folder.mkdir(parents=True)
    path = folder / "tasks.md"
    path.write_text(text, encoding="utf-8")
    return path


def _plan(root: Path, blocks: list[str], slug: str = _SLUG, tail: str = "") -> Path:
    """`.specs/<slug>/tasks.md` under `root`, holding `blocks` under `## Task List`, and
    `tail` after the `## Deviations Log` section."""
    body = "\n".join(blocks)
    return _write(
        root,
        slug,
        f"# Tasks: {slug}\n\n## Task List\n\n{body}\n## Deviations Log\n\nNone.\n{tail}",
    )


def _board(
    capsys: pytest.CaptureFixture[str], root: Path, *plans: str
) -> tuple[int, list[str]]:
    code = main(["board", *plans, "--project", str(root)])
    return code, capsys.readouterr().out.splitlines()


def _line_of(path: Path, text: str, after: str = "") -> int:
    """The number of the first line holding `text` at or after the first holding `after`."""
    lines = path.read_text(encoding="utf-8").split("\n")
    start = next(n for n, line in enumerate(lines) if after in line)
    return next(n for n, line in enumerate(lines) if n >= start and text in line) + 1


def _progress(lines: list[str]) -> list[str]:
    return [line for line in lines if line.startswith("Progress:")]


def _refusals(lines: list[str]) -> list[str]:
    return [line for line in lines if ": could not measure: " in line]


def _parsed(lines: list[str], where: str = _WHERE) -> dict[str, object]:
    """The per-file line of `where`: its count, and the closed, ready and blocked tasks, each
    blocked one with what it waits on (`{id: "by 2; waits for: x"}`)."""
    own = [line for line in lines if line.startswith(f"{where}: ")]
    assert len(own) == 1, f"{len(own)} lines for {where}: {lines}"
    count, *parts = own[0].removeprefix(f"{where}: ").split(" | ")
    found: dict[str, object] = {"count": count}
    for part in parts:
        name, _, value = part.partition(": ")
        items = [] if value == "none" else re.split(r", (?![^()]*\))", value)
        if name == "blocked":
            found[name] = {
                item.split(" ", 1)[0]: item.split(" ", 1)[1]
                .removeprefix("(")
                .removesuffix(")")
                for item in items
            }
        else:
            found[name] = set(items)
    return found


def _from_progress(lines: list[str]) -> list[str]:
    """The lines from the Progress line on: it and the estimate's basis, when there is one."""
    return lines[
        next(n for n, line in enumerate(lines) if line.startswith("Progress:")) :
    ]


def _estimate_lines(count: str, expected: tuple[str, ...]) -> list[str]:
    """The Progress line NFR-03 fixes, with `expected`'s estimate, and the basis line after it."""
    estimate, *basis = expected
    return [
        f"Progress: {count} plan tasks closed; {estimate}",
        *(f"estimate basis: {line}" for line in basis),
    ]


def _utc(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%MZ")


def _aged(path: Path, seconds: float) -> None:
    os.utime(path, (seconds, seconds))


# --- AC-01, AC-02: progress, the ready front and what blocks the rest ------------------------


def test_tc01_progress_of_one_plan_through_the_module_entry_point(
    tmp_path: Path,
) -> None:
    """TC-01 (AC-01, NFR-03): 5 tasks, 2 closed. Also TC-06's guard: no hand-off, no stale line,
    and row 6: a note says no hand-off folder was read."""
    path = _plan(
        tmp_path,
        [
            _task("1", status=_CLOSED),
            _task("2", "Task 1", status=_CLOSED),
            _task("3", "Task 2"),
            _task("4", "Task 3"),
            _task("5"),
        ],
    )
    done = subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "lemmi_ai_kit",
            "board",
            str(path),
            "--project",
            str(tmp_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    lines = done.stdout.splitlines()
    assert done.returncode == 0, done.stdout + done.stderr
    assert lines[-1] == "Progress: 2 of 5 plan tasks closed; ETA unknown"
    assert _parsed(lines) == {
        "count": "2 of 5 closed",
        "closed": {"1", "2"},
        "ready": {"3", "5"},
        "blocked": {"4": "by 3"},
    }
    assert not [line for line in lines if "may be stale" in line]
    assert f"note: {_WHERE}: {_NO_FOLDER}" in lines


def test_tc02_the_ready_front_and_the_task_that_blocks_the_rest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-02 (AC-02): T3 depends on open T2, T4 on closed T1."""
    _plan(
        tmp_path,
        [
            _task("1", status=_CLOSED),
            _task("2"),
            _task("3", "Task 2"),
            _task("4", "Task 1"),
        ],
    )
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    parts = _parsed(lines)
    assert parts["ready"] == {"2", "4"}
    assert parts["blocked"] == {"3": "by 2"}


# --- AC-03: a broken dependency graph ---------------------------------------------------------


def test_tc03a_a_dependency_that_names_no_task_is_a_broken_graph(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-03a (AC-03, NFR-02): T2 depends on `Task 9`; T2 is not ready."""
    path = _plan(tmp_path, [_task("1"), _task("2", "Task 9")])
    code, lines = _board(capsys, tmp_path, str(path))
    number = _line_of(path, "**Depends on**", after="### Task 2")
    assert code == 1, lines
    broken = [line for line in lines if "broken graph" in line]
    assert broken == [
        f"{_WHERE}:{number}: broken graph: task 2 depends on 9, which this plan does not have"
    ]
    assert _parsed(lines)["blocked"] == {"2": "by 9"}
    assert _progress(lines) == ["Progress: 0 of 2 plan tasks closed; ETA unknown"]


def test_tc03b_a_cycle_is_a_broken_graph_named_at_its_first_task(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-03b (AC-03): T1 -> T2 -> T1, beside a sound T3; a task that depends on itself too.
    Row 11: each cycle's line is the Depends on line of its first task in the plan."""
    path = _plan(
        tmp_path, [_task("1", "Task 2"), _task("2", "T1"), _task("3"), _task("4", "4")]
    )
    code, lines = _board(capsys, tmp_path, str(path))
    broken = [line for line in lines if "broken graph" in line]
    first = _line_of(path, "**Depends on**", after="### Task 1")
    fourth = _line_of(path, "**Depends on**", after="### Task 4")
    assert code == 1, lines
    assert broken == [
        f"{_WHERE}:{first}: broken graph: a dependency cycle through tasks 1, 2",
        f"{_WHERE}:{fourth}: broken graph: a dependency cycle through tasks 4",
    ]
    assert _parsed(lines)["ready"] == {"3"}


def test_row12_a_long_chain_and_a_cycle_inside_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 12: a 600-task chain whose last task loops back into the middle names one cycle, of
    the 301 tasks in the loop, and the rest of the chain is no part of it."""
    blocks = [_task("1", status=_CLOSED)]
    blocks += [_task(str(n), f"Task {n - 1}") for n in range(2, 601)]
    blocks[299] = _task("300", "Task 299, Task 600")
    _plan(tmp_path, blocks)
    code, lines = _board(capsys, tmp_path, _WHERE)
    broken = [line.split(": broken graph: ")[1] for line in lines if "broken" in line]
    assert code == 1, lines[-3:]
    assert broken == [
        "a dependency cycle through tasks " + ", ".join(str(n) for n in range(300, 601))
    ]
    assert _parsed(lines)["ready"] == {"2"}


# --- AC-04: a row the board cannot read --------------------------------------------------------


@pytest.mark.parametrize(
    ("case", "task", "field", "line_text"),
    [
        ("TC-04a", _task("2", status=None), "Status", "### Task 2"),
        ("TC-04b", _task("2", status="done-ish"), "Status", "**Status**: done-ish"),
        ("TC-04c", _task("2", depends=None), "Depends on", "### Task 2"),
        (
            "AC-04, two values",
            _task("2", status=f"{_OPEN}\n- **Status**: {_CLOSED}"),
            "Status",
            f"**Status**: {_CLOSED}",
        ),
        ("row 11: [X]", _task("2", status="[X] Done"), "Status", "**Status**: [X]"),
        ("row 11: a box later", _task("2", status="Done [x]"), "Status", "Done [x]"),
    ],
    ids=[
        "TC-04a no Status",
        "TC-04b Status done-ish",
        "TC-04c no Depends on",
        "AC-04 a second Status bullet",
        "row 11 an upper-case X",
        "row 11 a box that is not first",
    ],
)
def test_tc04_a_missing_or_unreadable_field_gives_no_progress_line(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: str,
    task: str,
    field: str,
    line_text: str,
) -> None:
    """TC-04a to TC-04c (AC-04, NFR-02): the file, the line and the field; no Progress line."""
    path = _plan(tmp_path, [_task("1", status=_CLOSED), task])
    code, lines = _board(capsys, tmp_path, str(path))
    number = _line_of(path, line_text, after="### Task 2")
    assert code == 2, (case, lines)
    assert _progress(lines) == [], (case, lines)
    assert len(lines) == 1, (case, lines)
    assert lines[0].startswith(f"{_WHERE}:{number}: could not measure: task 2"), lines
    assert field in lines[0], (case, lines)


def test_tc04d_each_unreadable_depends_on_value_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-04d (AC-04): `Task two`, `Tasks 1 to` and an empty value, each named on its own line;
    row 11: a reversed range and an empty part after a comma too."""
    path = _plan(
        tmp_path,
        [
            _task("1"),
            _task("2", "Task two"),
            _task("3", "Tasks 1 to"),
            _task("4", ""),
            _task("5", "Tasks 4 to 1"),
            _task("6", "Task 1,"),
        ],
    )
    code, lines = _board(capsys, tmp_path, str(path))
    expected = [
        f"{_WHERE}:{_line_of(path, '**Depends on**', after=f'### Task {n}')}"
        f": could not measure: task {n}: the Depends on bullet"
        for n in ("2", "3", "4", "5", "6")
    ]
    assert code == 2, lines
    assert _progress(lines) == []
    assert [
        line[: len(want)] for line, want in zip(lines, expected, strict=True)
    ] == expected


def test_tc04_a_file_that_cannot_be_read_as_a_plan_gives_no_progress_line(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-04: an absent file, a plan with no `## Task List`, a level-3 heading that is no task,
    a task named twice and (row 11) a Task List with no task: each is could not measure, with
    no Progress line."""
    _plan(tmp_path, ["### Notes\n\nprose\n", _task("1")], slug="notes")
    _plan(tmp_path, [_task("1"), _task("1")], slug="twice")
    _plan(tmp_path, [], slug="empty")
    _write(tmp_path, "listless", "# Tasks\n\n## Tasks\n\n" + _task("1"))
    for slug in ("absent", "notes", "twice", "listless", "empty"):
        named = f".specs/{slug}/tasks.md"
        code, lines = _board(capsys, tmp_path, named)
        assert code == 2, (named, lines)
        assert _progress(lines) == [], (named, lines)
        assert lines and all(line.startswith(named) for line in lines), (named, lines)
        assert lines == _refusals(lines), (named, lines)


# --- AC-02, the grammar: every dependency form a plan uses ------------------------------------


@pytest.mark.parametrize(
    ("form", "heading", "blocked_by"),
    [
        ("T2", None, "by 2"),
        ("2", None, "by 2"),
        ("Tasks 2, 3", None, "by 2, 3"),
        ("Tasks 1 and 3", None, "by 1, 3"),
        ("Tasks 1 to 4", None, "by 1, 2, 3, 4"),
        ("Task 2 (a note, with a comma)", None, "by 2"),
        ("None — first", None, None),
        ("Task 2", "### T2: Title 2", "by 2"),
        ("T2", "### Task T2: Title 2", "by 2"),
        ("none (build: any case)", None, None),
        ("Task 2, T2, 2", None, "by 2"),
        ("Task 3, and T2", None, "by 3, 2"),
        ("Task 2, Task 3 (after Task 2)", None, "by 2, 3"),
        ("Task 2, None (after Task 2)", None, "by 2"),
        ("Task 2, Task 3 (after T-2)", None, "by 2, 3"),
        ("Tasks 1 to 3 (T2 first, then T1 and T3)", None, "by 1, 2, 3"),
        ("Tasks 1, 2, 3 (after Tasks 1, 2, and 3)", None, "by 1, 2, 3"),
        ("Tasks 1 to 3 (after Tasks 1-2, 2/3, 1 & 2 or 3)", None, "by 1, 2, 3"),
        ("Task 2, Task 3 (after task #2, Task3 and Task-2)", None, "by 2, 3"),
        (
            "Task 2 (wave 3, PRs #1 and 4; AC-03 and W5a of v1.3, 2026-12-10T14:00Z)",
            None,
            "by 2",
        ),
    ],
    ids=[
        "T2",
        "2",
        "Tasks 2, 3",
        "Tasks 1 and 3",
        "Tasks 1 to 4",
        "a note",
        "None and a dash note",
        "a T-heading",
        "a Task T-heading names the same task",
        "none in any case",
        "row 11: one task named three ways counts once",
        "row 5: a part that opens with and",
        "row 4: a note that names a task the field names",
        "fix2 C: a None part's note may name a task the field names",
        "fix3b A: T-2 in a note is one id",
        "row 4: a note that names tasks of the field's range",
        "row 43: a comma and and before the last task the field names",
        "fix5: every join the board knows",
        "fix5: every form of one id the board knows",
        "row 43: numbers in a note that name no task",
    ],
)
def test_tc11_each_dependency_form_resolves_to_the_tasks_it_names(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    form: str,
    heading: str | None,
    blocked_by: str | None,
) -> None:
    """TC-11 (AC-02): four open tasks, and task 5 depends on them in one form."""
    blocks = [
        _task(n, heading=heading if n == "2" else None) for n in ("1", "2", "3", "4")
    ]
    _plan(tmp_path, [*blocks, _task("5", form)])
    code, lines = _board(capsys, tmp_path, f".specs/{_SLUG}")
    parts = _parsed(lines)
    assert code == 0, (form, lines)
    assert not [line for line in lines if "broken graph" in line], (form, lines)
    assert parts["blocked"] == ({} if blocked_by is None else {"5": blocked_by}), (
        form,
        lines,
    )
    assert parts["ready"] == {"1", "2", "3", "4"} | (
        {"5"} if blocked_by is None else set()
    )


@pytest.mark.parametrize(
    ("form", "blocked"),
    [
        ("Task 1, the owner's word", "waits for: the owner's word"),
        ("after the review", "waits for: after the review"),
        (
            "T1; the owner's word (build: a semicolon separates)",
            "waits for: the owner's word (build: a semicolon separates)",
        ),
        ("Task 3, and the owner's word", "by 3; waits for: the owner's word"),
        (
            "Task 3, the owner's word\n  > Changed after approval: CH-01, was Task two",
            "by 3; waits for: the owner's word",
        ),
        (
            "Task 3, the owner's word\n> Changed after approval: CH-01, was Task two",
            "by 3; waits for: the owner's word",
        ),
        ("Task 1,\n  the owner's word", "waits for: the owner's word"),
        ("None / Task 3", "waits for: None / Task 3"),
        ("None until Task 3 is merged", "waits for: None until Task 3 is merged"),
        ("None; the owner's word", "waits for: the owner's word"),
        ("None (for now) and Task 3", "waits for: None (for now) and Task 3"),
        ("Task 3 landed", "by 3; waits for: Task 3 landed"),
        ("Task 1 landed", "waits for: Task 1 landed"),
        (
            "Task 3 until Task 3 has 2 readers",
            "by 3; waits for: Task 3 until Task 3 has 2 readers",
        ),
        (
            "T3: at least one half is still needed",
            "by 3; waits for: T3: at least one half is still needed",
        ),
        (
            "None yet, Task 3 later",
            "by 3; waits for: None yet; waits for: Task 3 later",
        ),
        ("Task 1 (landed) and 3 (soon)", "waits for: Task 1 (landed) and 3 (soon)"),
        ("Nonesuch review", "waits for: Nonesuch review"),
        ("None-blocking review", "waits for: None-blocking review"),
        ("task 1", "waits for: task 1"),
        ("the owner's word), Task 3", "by 3; waits for: the owner's word)"),
    ],
    ids=[
        "TC-12 a reference and a wait",
        "TC-12 a wait alone",
        "build: a semicolon separates",
        "row 5: and is dropped from a wait",
        "build: a quoted CH line is no part of the value",
        "a quote at the margin ends the value",
        "a wrapped line is",
        "row 2: the template's None / Task N, filled in",
        "row 2: None and a sentence that names a task",
        "row 2: None, then a wait",
        "row 2: a note in parentheses that does not end the value",
        "fix3 D: a reference with words is the task and a wait",
        "fix3 D: the wait stays when the task is closed",
        "B1: a number in words is printed, so it is no refusal",
        "fix3 D: words after a colon",
        "fix3 D: None yet, then a task with words",
        "fix3 D: a note in the middle is words",
        "row 11: a word that starts with None",
        "a hyphen with no space after None",
        "a lower-case task is a wait",
        "row 11: an unbalanced parenthesis splits as written",
    ],
)
def test_tc12_an_outside_wait_keeps_a_task_blocked_and_is_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str, blocked: str
) -> None:
    """TC-12 (AC-02): Task 1 closed, Task 3 open; task 2's Depends on holds an outside wait.
    An indented line under the bullet continues its value, unless it is a quote, as a
    `> Changed after approval` note under a field is. Row 2: after `None`, only a note in
    parentheses, after a dash or after a period; anything else is read as parts, so a task it
    names keeps the task blocked rather than ready."""
    _plan(tmp_path, [_task("1", status=_CLOSED), _task("2", form), _task("3")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    parts = _parsed(lines)
    assert code == 0, (form, lines)
    assert parts["blocked"] == {"2": blocked}, (form, lines)
    assert parts["ready"] == {"3"}, (form, lines)


@pytest.mark.parametrize(
    "form",
    [
        "None (Task 3 is another plan's)",
        "None — Task 3 may land first",
        "None - first",
        "None. One builder writes T2 and T3 together.",
        "None.",
        "N/A",
        "n/a (the first task)",
        "-",
    ],
    ids=[
        "a note in parentheses, holding a task",
        "a note after a dash",
        "a note after a spaced hyphen",
        "a note after a period, to the end of the value",
        "a period alone",
        "row 13: N/A",
        "row 13: n/a with a note",
        "row 13: a hyphen alone",
    ],
)
def test_row2_none_with_a_note_names_no_task(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str
) -> None:
    """Row 2, row 13: None, N/A or `-`, with at most a note in parentheses, after a dash or
    after a period, names no task, whatever the note says (the real plans write `None (...)`
    notes that name tasks of other plans): task 2 is ready while task 3 is open."""
    _plan(tmp_path, [_task("1", status=_CLOSED), _task("2", form), _task("3")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, (form, lines)
    assert _parsed(lines)["ready"] == {"2", "3"}, (form, lines)


@pytest.mark.parametrize(
    "form",
    [
        "None. Docs only; Task 1",
        "None - first, Task 1",
        "None \u2014 see below; T1",
        "N/A. Docs; Task 1",
        "None (first), Task 1",
    ],
    ids=[
        "a period note, then a semicolon",
        "a hyphen note, then a comma",
        "a dash note, then a semicolon",
        "N/A with a period note",
        "a note in parentheses, then a comma",
    ],
)
def test_fix2_a_none_note_ends_at_the_next_separator(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str
) -> None:
    """Fix round 2, A: the value is split at commas and semicolons before a part is judged, so
    a note after None, after a dash or a period, ends at the next separator and the task named
    after it is read: task 1 open, task 2 waits for it."""
    _plan(tmp_path, [_task("1"), _task("2", form)])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, (form, lines)
    assert _parsed(lines)["ready"] == {"1"}, (form, lines)
    assert _parsed(lines)["blocked"] == {"2": "by 1"}, (form, lines)


def test_row2_the_template_kept_whole_with_its_n_filled_keeps_task_2_blocked(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 2: the kit's own template, every placeholder filled and Task 2's `None / Task {N}`
    given its N only, as an adopter who keeps the line would: task 2 is never ready."""
    text = _TEMPLATE.read_text(encoding="utf-8").replace("Task {N}", "Task 1")
    _write(tmp_path, _SLUG, re.sub(r"\{[^{}\n]*\}", "filled", text))
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert _parsed(lines)["ready"] == {"1"}
    assert _parsed(lines)["blocked"] == {"2": "waits for: None / Task 1"}


# --- the rows of the patch review: what the board must refuse ---------------------------------


@pytest.mark.parametrize(
    ("depends", "line_text"),
    [
        ("Task 1\n  - Task 3", "  - Task 3"),
        ("Task 1\n\n  - Task 3", "  - Task 3"),
        ("Task 1\n  1. Task 3", "  1. Task 3"),
        ("Task 1\n\n  and Task 3 as well", "  and Task 3 as well"),
        ("Task 1\n  ```\n  Task 3\n  ```", "  ```"),
        ("Task 1\nand Task 3", "and Task 3"),
        ("Task 1,\nthe owner's word", "the owner's word"),
        ("Task 1 (and Task 3)", "Task 1 (and Task 3)"),
        ("Task 1 (T3 first)", "Task 1 (T3 first)"),
        ("Tasks 1 to 1001", "Tasks 1 to 1001"),
        ("Task 1 & Task 3", "Task 1 & Task 3"),
        ("Task 1 and", "Task 1 and"),
        ("Task 1 and Task", "Task 1 and Task"),
        ('Task 1 (Task 3 when Q-01 is "no" or still open)', "Task 1 (Task 3 when"),
        ("Task 1 (and through it T3), Task 4 (T1 first)", "Task 1 (and through it"),
        ("Task 1, Task 3 (once T1 to T3 are merged)", "Task 1, Task 3 (once"),
        ("None. Docs only; T3's tests come first", "None. Docs only"),
        ("Task 1, None (after Task 3)", "Task 1, None (after"),
        ("Task 1 (task #3 first)", "Task 1 (task #3"),
        ("Task 1\n| Task 3 |", "| Task 3 |"),
        ("Task 1\n<br>Task 3", "<br>Task 3"),
        ("Task 1 (after Task3)", "Task 1 (after Task3)"),
        ("Task 1 (after Task-3)", "Task 1 (after Task-3)"),
        ("Task 1 (after t3)", "Task 1 (after t3)"),
        ("Task 1 (after T 3)", "Task 1 (after T 3)"),
        ("Task 1; None - T3 first", "Task 1; None - T3 first"),
        ("Task 1 <!--, Task 3 -->", "Task 1 <!--"),
        ("Task 1 (after Tasks 1-3)", "Task 1 (after Tasks 1-3)"),
        ("Task 1 (after Tasks 1\u20133)", "Task 1 (after Tasks 1\u20133)"),
        ("Task 1 (after Task 1 or 3)", "Task 1 (after Task 1 or 3)"),
        ("Task 1 (after Tasks 1/3)", "Task 1 (after Tasks 1/3)"),
        ("Task 1 (after Tasks 1 & 3)", "Task 1 (after Tasks 1 & 3)"),
        ("Task 1, 3 reviewers approve", "Task 1, 3 reviewers approve"),
        ("Task 1, Task 3 (after Tasks 1-3)", "Task 1, Task 3 (after Tasks 1-3)"),
        ("Task 1, Task 3 (after Tasks 1 to T-3)", "Task 1, Task 3 (after Tasks 1 to"),
        ("Task 1 (after Tasks 1 through 3)", "Task 1 (after Tasks 1 through 3)"),
        ("Task 1 (after Tasks 1 thru 3)", "Task 1 (after Tasks 1 thru 3)"),
        ("Task 1 (after Tasks 1..3)", "Task 1 (after Tasks 1..3)"),
        ("Task 1 (after Tasks 1 and/or 3)", "Task 1 (after Tasks 1 and/or 3)"),
        ("Task 1 (after Tasks 1 + 3)", "Task 1 (after Tasks 1 + 3)"),
        ("Task 1 (after Tasks 1\u22123)", "Task 1 (after Tasks 1\u22123)"),
        ("Task 1 (after Tasks 1, and 3)", "Task 1 (after Tasks 1, and 3)"),
        ("Task 1, Task 3 (after Tasks 1 through 3)", "Task 1, Task 3 (after Tasks"),
        ("Task 1 (and 3)", "Task 1 (and 3)"),
        ("Task 1 (after Tasks 1 as well as 3)", "Task 1 (after Tasks 1 as well"),
        ("Task 1 (after Tasks: 1, 3)", "Task 1 (after Tasks: 1, 3)"),
        ("Task 1 (after TASK-3)", "Task 1 (after TASK-3)"),
        ("Task 1 (after Task_3)", "Task 1 (after Task_3)"),
        ("Task 1 (Task 1 in wave 2, 3)", "Task 1 (Task 1 in wave 2, 3)"),
        ("Task 1 (after wave Task 1 3)", "Task 1 (after wave Task 1 3)"),
        ("Task 1, None (Tasks 1 through 3)", "Task 1, None (Tasks 1 through"),
        ("Task 1 (2 and 5 hours after Task 1)", "Task 1 (2 and 5 hours"),
        ("Task 1 (tasks 1 through 3 days)", "Task 1 (tasks 1 through 3 days)"),
        ("Task 1 (Task 1; wave 2 hours 3)", "Task 1 (Task 1; wave 2 hours 3)"),
        ("Task 1 (Task 1: 1\u22123 hours)", "Task 1 (Task 1: 1\u22123 hours)"),
        ("Task 1 (Task 1 has 3 readers)", "Task 1 (Task 1 has 3 readers)"),
        ("Task 1 (tasks 2 through 5)", "Task 1 (tasks 2 through 5)"),
        ("Task 1 (and 3 when built)", "Task 1 (and 3 when built)"),
        ("Task 1 (T1 through 3)", "Task 1 (T1 through 3)"),
        *((f"Task 1 ({join} 3)", f"Task 1 ({join} 3)") for join in _JOINS),
        ("Task 1 (TASK-3 days ahead)", "Task 1 (TASK-3 days ahead)"),
    ],
    ids=[
        "row 1: a list nested under Depends on",
        "row 1: a nested list after a blank line",
        "row 1: a numbered nested list",
        "row 1: an indented paragraph after a blank line",
        "row 1: a code block under Depends on",
        "row 4: an unindented line under Depends on",
        "row 4: an unindented line after a comma",
        "row 4: a note that names a task",
        "row 4: a note that names a T-task",
        "row 12: a range of more than 1000 tasks",
        "fix3 D: words after a reference that name another task",
        "fix3 D: a list that stops at and",
        "fix3 D: a list that stops at a word with no id",
        "row 4: a note names a task, a condition, and no part names it",
        "row 4: a note names a task no part names, beside one that does",
        "row 4: a range in a note names every task in it",
        "fix2 A: the sentence after a None part's period is a part of its own",
        "fix2 C: a None part's note names a task the field does not",
        "fix2 F: task #3 in a note names task 3",
        "fix2 F: a table row at the margin joins the value",
        "fix2 F: inline HTML at the margin joins the value",
        "fix3 C: Task3 in a note",
        "fix3 C: Task-3 in a note",
        "fix3 C: t3 in a note",
        "fix3 C: T 3 in a note",
        "fix3 F: a dash note after None names a task the field does not",
        "fix3 D: an HTML comment inside the value is not words",
        "fix3b A: a hyphen range in a note",
        "fix3b A: an en dash range in a note",
        "fix3b A: or in a note",
        "fix3b A: a slash in a note",
        "fix3b A: an ampersand in a note",
        "fix3b F: a bare number followed by words",
        "fix3b A: a dash range names the task between its ends",
        "fix3b A: T-3 at the end of a range is one id",
        "row 43: through in a note",
        "row 43: thru in a note",
        "row 43: two periods in a note",
        "row 43: and/or in a note",
        "row 43: a plus sign in a note",
        "row 43: a minus sign in a note",
        "row 43: a comma and and in a note",
        "fix5: through hides a task between two the field names",
        "fix5: a note that is only a join and a number",
        "fix5: as well as in a note",
        "fix5: a colon after Tasks in a note",
        "fix5: TASK-3 in a note is no id of another kind",
        "fix5: Task_3 in a note",
        "fix5: a number after a wave's number",
        "fix5: a number after a task, not after the word before it",
        "fix5: through in a None part's note",
        "fix5: a number joined to an amount",
        "fix5: an amount right after a task may be joined to it",
        "fix5: a number after an amount, not after the word before it",
        "fix5: an amount glued to another number",
        "fix5: a number of things the board does not know, beside a task",
        "B1: through in a note, the first number named nowhere",
        "B1: a note that starts with and",
        "B1: through after a T-id",
        *(f"B1: a note that starts with {join}" for join in _JOINS),
        "fix5: a task's number before a unit is no amount",
    ],
)
def test_rows_1_4_12_a_dependency_the_board_might_drop_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], depends: str, line_text: str
) -> None:
    """Rows 1, 4 and 12: task 1 closed, task 3 open; task 2's Depends on names task 1 where the
    board reads it and task 3 where it might not (a nested list, a lazy line, a note), or a
    range too long to print. Each is refused at the line that holds it, with no Progress line,
    so task 2 is never shown ready while task 3 is open. A note that is not in parentheses is
    not called one that is. Row 43: a number in a note that the board reads neither as a task
    nor as something else is refused, whatever joins it, rather than dropped with the note."""
    path = _plan(
        tmp_path, [_task("1", status=_CLOSED), _task("2", depends), _task("3")]
    )
    code, lines = _board(capsys, tmp_path, _WHERE)
    number = _line_of(path, line_text, after="### Task 2")
    assert code == 2, lines
    assert _progress(lines) == []
    assert len(lines) == 1 and lines == _refusals(lines), lines
    assert lines[0].startswith(f"{_WHERE}:{number}: could not measure: task 2"), lines
    assert "Depends on" in lines[0], lines
    if "inside its note" in lines[0] and "(" not in depends:
        assert "parenthes" not in lines[0], lines


@pytest.mark.parametrize(
    "note",
    [
        *(
            "2-3 hours",
            "2 hrs",
            "30 mins",
            "2d",
            "~2h",
            "40%",
            "200 lines",
            "3 reviewers",
        ),
        *("by Dec 20", "due 12/20", "at 9:00", "2026-12-20", "Python 3.11", "HTTP 200"),
        *("section 4.2", "#123", "PRs 1, 2 and 3", "phase 2-3", "step 3.2", "AC-03"),
        *("decision 3 = in", "wave 2, 3", "wave 2 hours 3", "about 1\u22123 hours"),
        *("Task 1 in wave 3", "T1 is PR #3", "phase 3 of Task 1", "step 3 of Task 1"),
        *(
            "Task 1 at commit 3a1b",
            "Task 1 closes AC-03",
            "T1 needs W5a",
            "T1 and TC-3",
        ),
        *("Task 1 by 2026-12-03", "Task 1 closed 2026-12-03T14:00Z", "3h after T1"),
        *("1.5 h after T1", "3 min after T1", "1 hour after T1", "3 hours after T1"),
        *(
            "1 minute after T1",
            "3 minutes after T1",
            "1 day after T1",
            "3 days after T1",
        ),
        *(
            "1 week after T1",
            "3 weeks after T1",
            "1 month after T1",
            "3 months after T1",
        ),
        "Task 1, then 3 days",
    ],
)
def test_row43_a_number_in_a_note_that_is_no_task_is_read_past(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], note: str
) -> None:
    """Row 43's limit, B1: a note that names no task, and does not start by joining a number to
    the reference before it, may hold any number. In a note that names one, a number that numbers
    another thing (a wave, a pull request, an id of another kind), a date or an amount of time is
    no task. Task 2 waits for the closed task 1 alone, so it is ready while task 3 is open."""
    _plan(
        tmp_path,
        [_task("1", status=_CLOSED), _task("2", f"Task 1 ({note})"), _task("3")],
    )
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert _parsed(lines)["ready"] == {"2", "3"}


def test_row12_a_range_of_1000_tasks_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 12's boundary: `Tasks 1 to 1000` is read, and names 998 tasks the plan lacks."""
    _plan(tmp_path, [_task("1", status=_CLOSED), _task("2", "Tasks 1 to 1000")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    broken = [line for line in lines if "broken graph" in line]
    assert code == 1, lines[-2:]
    assert len(broken) == 2  # 3 to 1000 missing; 2 depends on itself
    assert broken[0].endswith(
        "task 2 depends on "
        + ", ".join(str(n) for n in range(3, 1001))
        + ", which this plan does not have"
    )


def test_row4_an_unindented_line_under_status_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 4: a line at the margin straight under a Status bullet continues it in Markdown, so
    the board cannot tell what the Status says."""
    path = _plan(tmp_path, [_task("1", status=f"{_CLOSED}\nreopened: [ ] Not started")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    number = _line_of(path, "reopened")
    assert code == 2, lines
    assert lines == [line for line in lines if line.startswith(f"{_WHERE}:{number}: ")]
    assert "Status" in lines[0]


def test_row1_a_list_nested_under_status_is_read_past(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 1's limit: a Status is read from its first characters, so the evidence notes a plan
    nests under a closed Status (as real plans do) are read past, and so is a quote."""
    status = (
        f"{_CLOSED} 2026-12-15T10:00Z\n  - the gates were green\n  - the commit is "
        "abc1234\n  > Changed after approval: CH-02"
    )
    _plan(tmp_path, [_task("1", status=status), _task("2", "Task 1")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert _parsed(lines)["closed"] == {"1"}
    assert _parsed(lines)["ready"] == {"2"}


def test_row3_a_task_outside_the_task_list_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 3: tasks 1 and 2 under `## Task List`, tasks 3 and 4 open under a later
    `## Follow-up tasks`, and a level-4 task heading inside task 1: each heading the board would
    not count is named, and there is no `1 of 2 closed`. Task 2's Status has no box, and the
    lines come top-down, as the file reads."""
    sub = "#### Task 5: a task inside a task\n\nprose\n"
    tail = "\n## Follow-up tasks\n\n" + _task("3", "Task 2") + _task("4", "Task 3")
    path = _plan(
        tmp_path,
        [_task("1", status=_CLOSED) + sub, _task("2", "Task 1", status="done")],
        tail=tail,
    )
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 2, lines
    assert _progress(lines) == []
    assert [line.split(": could not measure:")[0] for line in lines] == [
        f"{_WHERE}:{_line_of(path, text)}"
        for text in ("#### Task 5", "**Status**: done", "### Task 3", "### Task 4")
    ]


@pytest.mark.parametrize(
    ("block", "tail", "line_text"),
    [
        ("**Task 1: a**\n\n- **Status**: [ ] x\n- **Depends on**: None\n", "", "[ ] x"),
        ("", "\n## Later\n\n- **Status**: [ ] x\n", "[ ] x"),
        ("", "\n## Later\n\n- **Depends on**: Task 2\n", "Task 2"),
        ("", "\n## Later\n\n* **Status**: [x] y\n", "[x] y"),
    ],
    ids=[
        "under a bold line, first in the Task List",
        "a Status alone, under a later heading",
        "a Depends on alone, under a later heading",
        "a Status marked with a star",
    ],
)
def test_af1_a_field_bullet_under_no_task_heading_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    block: str,
    tail: str,
    line_text: str,
) -> None:
    """A-F1: a Status that holds a box, or a Depends on, belongs to a task. Under no task heading
    its task would be left out of the count without a word, so the bullet is refused."""
    path = _plan(tmp_path, [block, _task("2", status=_CLOSED)], tail=tail)
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 2, lines
    assert _progress(lines) == []
    number = _line_of(path, line_text, after="## Later" if tail else "**Task 1")
    assert lines[0].startswith(f"{_WHERE}:{number}: "), lines


def test_af1_a_plans_own_status_line_is_read_past(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A-F1's limit: a plan may hold a Status of its own, in words, outside every task, a box in
    another bullet, and an example in a code block."""
    tail = "\n- **Status**: draft\n- **Reviewed**: [x] yes\n\n```\n- **Status**: [ ] x\n```\n"
    _plan(tmp_path, [_task("1", status=_CLOSED)], tail=tail)
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines


@pytest.mark.parametrize(
    ("task_id", "note"), [("A", "and Task A"), ("2B", "and Task 2B"), ("3-1", "x")]
)
def test_af4_a_heading_id_no_reference_can_name_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], task_id: str, note: str
) -> None:
    """A-F4 and B2: a Depends on cannot name task A, so a note that waits for it would be dropped
    and the task called ready. The heading is refused."""
    blocks = [
        _task("1", status=_CLOSED),
        _task(task_id),
        _task("3", f"Task 1 ({note})"),
    ]
    path = _plan(tmp_path, blocks)
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 2, lines
    number = _line_of(path, f"### Task {task_id}:")
    assert lines[0].startswith(f"{_WHERE}:{number}: "), lines


@pytest.mark.parametrize("task_id", ["2b", "2.1"])
def test_af4_an_id_with_a_lower_case_letter_or_a_period_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], task_id: str
) -> None:
    """A-F4's limit: every id a reference can name is read in a heading too."""
    _plan(tmp_path, [_task(task_id), _task("3", f"Task {task_id}")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert _parsed(lines)["blocked"] == {"3": f"by {task_id}"}


def test_b3_a_star_bullet_is_refused_once_and_its_advice_works(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """B3: a task whose two field bullets are marked `* ` gives one line for each, which says
    how to mark it; a second line that asks to add the bullet led to two of them."""
    path = _plan(tmp_path, [_task("1").replace("- **", "* **")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 2, lines
    assert len(lines) == 2, lines
    path.write_text(path.read_text(encoding="utf-8").replace("* **", "- **"), "utf-8")
    assert _board(capsys, tmp_path, _WHERE)[0] == 0


_HIDDEN = "\n- **Depends on**: None\n- **Status**: [ ] Not started\n"


@pytest.mark.parametrize(
    ("blocks", "tail", "heading"),
    [
        (
            ["  ### Task 1: one\n" + _HIDDEN, _task("2", status=_CLOSED)],
            "",
            "  ### Task 1",
        ),
        (
            [_task("1", status=_CLOSED)],
            "\n## Later\n\n   ### Task 2: two\n" + _HIDDEN,
            "   ### Task 2",
        ),
        (
            [
                _task("1", status=_CLOSED),
                "> ### Task 2: two\n>\n> - **Status**: [ ] open\n",
            ],
            "",
            "> ### Task 2",
        ),
        (
            [_task("1", status=_CLOSED), " ### Task 2: two\n" + _HIDDEN],
            "",
            " ### Task 2",
        ),
        ([_task("1", status=_CLOSED), "- ### Task 2: two\n"], "", "- ### Task 2"),
        ([_task("1", status=_CLOSED), "1. ### Task 2: two\n"], "", "1. ### Task 2"),
        ([_task("1", status=_CLOSED), "> - ### Task 2: two\n"], "", "> - ### Task 2"),
        (
            [_task("1", status=f"{_CLOSED}\n    ### Task 2: two")],
            "",
            "    ### Task 2",
        ),
        ([_task("1", status=_CLOSED), "Task 2: two\n---\n"], "", "Task 2: two"),
        ([_task("1", status=_CLOSED)], "\n## Later\n\nT2: two\n===\n", "T2: two"),
        ([_task("1", status=_CLOSED), "Task 2:\ntwo\n---\n"], "", "Task 2:"),
        ([_task("1", status=_CLOSED)], "\n## Later\n\nTask 2:\ntwo\n===\n", "Task 2:"),
    ],
    ids=[
        "indented two spaces, first under the Task List",
        "indented three spaces, under a later heading",
        "inside a block quote",
        "fix3 F: indented one space",
        "fix3 A: inside a list item",
        "fix3 A: inside a numbered list item",
        "fix3 A: inside a list item inside a quote",
        "fix3 A: indented four spaces inside a bullet",
        "fix3 A: a setext heading over dashes",
        "fix3 A: a setext heading over equals, under a later heading",
        "fix3b B: a setext heading on two lines over dashes",
        "fix3b B: a setext heading on two lines over equals",
    ],
)
def test_fix2_b_an_indented_or_quoted_task_heading_is_refused(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    blocks: list[str],
    tail: str,
    heading: str,
) -> None:
    """Fix round 2, B: Markdown reads a heading indented one to three spaces, or inside a block
    quote, as a heading. The board reads neither as a task, so it refuses each rather than
    print a count that leaves the task out."""
    path = _plan(tmp_path, blocks, tail=tail)
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 2, lines
    assert _progress(lines) == []
    assert lines == _refusals(lines), lines
    assert any(
        line.startswith(f"{_WHERE}:{_line_of(path, heading)}: ") for line in lines
    ), lines


@pytest.mark.parametrize(
    ("shape", "heading"),
    [
        ("***\nTask 2: two\n---\n", "Task 2: two"),
        ("***\nTask 2:\ntwo\n---\n", "Task 2:"),
        ("- - -\nTask 2: two\n---\n", "Task 2: two"),
        ("___\nTask 2: two\n---\n", "Task 2: two"),
        ("***\nTask 7: seven\n===\n", "Task 7: seven"),
        ("Intro\n===\nTask 2: two\n---\n", "Task 2: two"),
        ("<!-- moved -->\nTask 2: two\n---\n", "Task 2: two"),
        ("<!--\nmoved\n-->\nTask 2: two\n---\n", "Task 2: two"),
        ("    code\nTask 2: two\n---\n", "Task 2: two"),
        ("Task 2: two\n---\n", "Task 2: two"),
        ("Task 2:\nmore\nwords\n===\n", "Task 2:"),
        ("> Task 2:\n> two\n> ---\n", "> Task 2:"),
        ("Intro\nTask 2: two\n---\n", "Task 2: two"),
        ("Task 2\n: two\n---\n", "Task 2"),
        ("T2\n: two\n---\n", "T2"),
        ("Task 2: from v1 --> v2\nand drop v1\n===\n", "Task 2: from"),
        ("Task 2: two\n        and\nmore\n===\n", "Task 2: two"),
        ("Task 2: two <!-- a\nb --> c\n===\n", "Task 2: two"),
        ("Task 2: two\n    ### and\nmore\n===\n", "Task 2: two"),
        ("- a list\n- Task 2: v1 --> v2\n  and more\n  ---\n", "- Task 2: v1"),
        ("Task 2: two\n    - T3: more\n===\n", "Task 2: two"),
        ("- T3: three\n***\nTask 2: two\n---\n", "Task 2: two"),
        ("Task 2: two\n\u00a0\n===\n", "Task 2: two"),
        ("Task 2:\n***\nwords\n---\n", "Task 2:"),
        ("<!--\nTask 2:\n-->\nwords\n---\n", "Task 2:"),
        ("    Task 2:\nwords\n---\n", "    Task 2:"),
    ],
    ids=[
        "one line under a star break",
        "two lines under a star break",
        "one line under a spaced dash break",
        "one line under an underscore break",
        "one line over equals under a star break",
        "one line under another setext heading",
        "one line under a one-line HTML comment",
        "one line under the end of an HTML comment",
        "one line under indented code",
        "one line under a blank line",
        "three lines over equals",
        "two quoted lines",
        "a task heading from the second line of a paragraph",
        "a colon on the line after the id",
        "B6: a colon on the line after a T-id",
        "row 47: an arrow in the first line",
        "row 47: a second line indented eight spaces",
        "fix5: a comment inside the text",
        "fix5: a second line that looks like a heading",
        "fix5: an arrow in a list item",
        "fix5: a second line that looks like a list item",
        "fix5: below a list item and a thematic break",
        "fix5: a line of one no-break space is not blank",
        "fix5: a thematic break between, refused to be safe",
        "fix5: the end of a comment between, refused to be safe",
        "fix5: indented code above, refused to be safe",
    ],
)
def test_fix3c_a_setext_task_heading_under_a_block_that_ends_a_paragraph_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], shape: str, heading: str
) -> None:
    """Fix rounds 3c and 5 (rows 41 and 47): a line that starts as a task heading, with no
    blank line, heading or code block between it and a setext underline, is refused, whatever
    the lines between them hold. Markdown reads no task heading in the last three shapes; the
    board does not work out where a paragraph starts, so it refuses them too."""
    path = _plan(tmp_path, [_task("1", status=_CLOSED)], tail="\n## Notes\n\n" + shape)
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 2, lines
    assert _progress(lines) == []
    assert any(
        line.startswith(f"{_WHERE}:{_line_of(path, heading)}: ") for line in lines
    ), lines


@pytest.mark.parametrize(
    "shape",
    [
        "Task 2:\n\nwords\n---\n",
        "- T3: renamed the flag\n\n---\n",
        "- T3: renamed the flag\n---\n",
        "- T3: renamed the flag\n ---\n",
        "T3: renamed the flag\n\n---\n",
        "T3 is closed by the owner.\n---\n",
        "Task 2:\n### A heading\n---\n",
    ],
    ids=[
        "a blank line, then a heading of its own",
        "row 48: a list item, a blank line and a thematic break",
        "fix5: a list item right over a thematic break",
        "B6: a list item over a thematic break one space in",
        "fix5: a paragraph, a blank line and a thematic break",
        "fix5: prose that names a task and is no task heading",
        "fix5: a heading between",
    ],
)
def test_row48_a_thematic_break_below_a_task_line_is_no_setext_task(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], shape: str
) -> None:
    """Row 48, and fix round 3c's limit: a blank line over `---` makes it a thematic break, and so
    does a list item over one at the margin; a heading or a blank line ends the paragraph above
    it. No task heading is there, so the plan reads."""
    _plan(tmp_path, [_task("1", status=_CLOSED)], tail="\n## Notes\n\n" + shape)
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert _parsed(lines)["count"] == "1 of 1 closed"


@pytest.mark.parametrize(
    "block",
    [
        "===\n" * 4000,
        "words\n" * 20000 + "===\n",
        "<p>\n" * 20000 + "```\n```\n",
        "- " + " " * 40000 + "x\n",
    ],
    ids=[
        "many underlines",
        "a long paragraph",
        "a fence under a long run of HTML",
        "A-F2: 40,000 spaces after a list marker",
    ],
)
def test_fix3c_a_long_run_of_lines_is_read_quickly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], block: str
) -> None:
    """Fix rounds 3c and 5: a long run of lines is read in linear time; a walk up the paragraph
    that crossed every underline took seconds."""
    _plan(tmp_path, [_task("1")], tail="\n## Notes\n\n" + block)
    start = time.perf_counter()
    code, lines = _board(capsys, tmp_path, _WHERE)
    elapsed = time.perf_counter() - start
    assert code == (2 if "<p>" in block else 0), lines[:3]
    assert elapsed < 0.5, elapsed


def test_row3_a_task_heading_in_a_code_block_is_an_example(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 3's limit and row 11: a task heading and field bullets inside a code block, under the
    Task List or below it, are an example: not a task, not a field."""
    example = (
        "```markdown\n### Task 9: an example\n\n- **Depends on**: Task 8\n"
        "- **Status**: [x] Done\n```\n"
    )
    inside = _task("2", "Task 1") + example
    _plan(tmp_path, [_task("1", status=_CLOSED), inside], tail="\n" + example)
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert _parsed(lines) == {
        "count": "1 of 2 closed",
        "closed": {"1"},
        "ready": {"2"},
        "blocked": {},
    }


def test_row12_a_task_inside_an_html_comment_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 12: a task commented out across lines is not counted as a task, nor dropped
    silently: its heading is named. A one-line comment (the template's own) is read past."""
    path = _plan(
        tmp_path,
        [_task("1", status=_CLOSED), "<!--\n" + _task("2") + "-->\n", _task("3")],
    )
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 2, lines
    assert _progress(lines) == []
    assert lines[0].startswith(f"{_WHERE}:{_line_of(path, '### Task 2')}: "), lines


def test_row12_a_comment_mark_in_inline_code_opens_no_comment(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 12's limit: `<!--` written as inline code is text, so the tasks below it are read."""
    prose = "A note on the plan: `<!--` opens a comment in Markdown.\n"
    _plan(tmp_path, [prose, _task("1", status=_CLOSED), _task("2", "Task 1")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert _parsed(lines)["ready"] == {"2"}


@pytest.mark.parametrize(
    "build",
    [
        "absent",
        "not UTF-8",
        "a code block never closed",
        "two Task Lists",
        "no Task List",
        "an empty Task List",
        "a heading that is no task",
        "a task named twice",
        "a task outside the Task List",
        "a task in a comment",
        "no Status",
        "no Depends on",
        "two Depends on bullets",
        "a Status with no box",
        "an empty Depends on",
        "an empty part",
        "a reference that does not read in full",
        "a reversed range",
        "a range too long",
        "a note naming a task",
        "a nested list",
        "an unindented line",
        "a code block under Depends on",
        "a number in a note",
        "an id no reference can name",
        "a Status under no task",
        "a task line over an underline",
        "a code block with a line left of it",
    ],
)
def test_row13_every_refusal_says_how_to_fix_the_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], build: str
) -> None:
    """Row 13: whatever the board cannot read, each line names the file and says what to change,
    and no Progress line is printed."""
    good = _task("1", status=_CLOSED)
    texts = {
        "two Task Lists": f"## Task List\n\n{good}\n## Task List\n\n{_task('2')}",
        "no Task List": f"## Tasks\n\n{good}",
        "an empty Task List": "## Task List\n\nNothing yet.\n",
        "a heading that is no task": f"## Task List\n\n### Notes\n\n{good}",
        "a task named twice": f"## Task List\n\n{good}{good}",
        "a task outside the Task List": f"## Task List\n\n{good}\n## Later\n\n{_task('2')}",
        "a task in a comment": f"## Task List\n\n{good}<!--\n{_task('2')}-->\n",
        "a code block never closed": f"## Task List\n\n{good}```\n",
        "an id no reference can name": f"## Task List\n\n{good}{_task('A')}",
        "a Status under no task": f"- **Status**: [ ] x\n\n## Task List\n\n{good}",
        "a task line over an underline": f"## Task List\n\n{good}Task 2: two\n---\n",
        "a code block with a line left of it": f"## Task List\n\n{good}  ```\na\n  ```\n",
    }
    depends = {
        "no Depends on": None,
        "an empty Depends on": "",
        "an empty part": "Task 1,",
        "a reference that does not read in full": "Tasks 1-3",
        "a reversed range": "Tasks 2 to 1",
        "a range too long": "Tasks 1 to 5000",
        "a note naming a task": "Task 1 (and Task 3)",
        "a number in a note": "Task 1 (and 3)",
        "a nested list": "Task 1\n  - Task 3",
        "an unindented line": "Task 1\nand Task 3",
        "a code block under Depends on": "Task 1\n  ```\n  Task 3\n  ```",
    }
    statuses = {
        "no Status": None,
        "two Depends on bullets": f"{_OPEN}\n- **Depends on**: Task 1",
        "a Status with no box": "Done",
    }
    if build == "absent":
        pass
    elif build == "not UTF-8":
        _write(tmp_path, _SLUG, "x").write_bytes(b"## Task List\n\n\xff\n")
    elif build in texts:
        _write(tmp_path, _SLUG, texts[build])
    else:
        second = _task("2", depends.get(build, "None"), statuses.get(build, _OPEN))
        _plan(tmp_path, [good, second, _task("3")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 2, (build, lines)
    assert _progress(lines) == [], (build, lines)
    assert lines and lines == _refusals(lines), (build, lines)
    assert all(line.startswith(_WHERE) for line in lines), (build, lines)
    assert all(re.search(r"; to fix, \S", line) for line in lines), (build, lines)


@pytest.mark.parametrize(
    "status",
    [
        f"{_CLOSED} started 2026-12-15T10:30Z, closed 2026-12-15T11:00Z",
        f"{_CLOSED} 2026-12-15T12:00Z (was due 2026-12-01T09:00Z)",
    ],
    ids=["a start and a close", "a close and a due date"],
)
def test_fix3_b_a_closed_status_with_two_times_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: str
) -> None:
    """Fix round 3, B: no rule that picks one of two times in a closed Status is right both
    ways (a start before the close, a due date after it), so the board refuses it at the
    Status line and asks for the closing time alone."""
    path = _plan(
        tmp_path,
        [
            _task("1", status=f"{_CLOSED} 2026-12-15T10:00Z"),
            _task("2", status=status),
            _task("3"),
        ],
    )
    code, lines = _board(capsys, tmp_path, _WHERE)
    number = _line_of(path, "**Status**", after="### Task 2")
    assert code == 2, lines
    assert _progress(lines) == []
    assert len(lines) == 1 and lines[0].startswith(
        f"{_WHERE}:{number}: could not measure: task 2"
    ), lines
    assert "Status" in lines[0] and "; to fix, " in lines[0], lines


@pytest.mark.parametrize(
    ("block", "line_text"),
    [
        (
            _task("2", status=f"{_OPEN}\n  - **Status**: {_CLOSED}"),
            f"  - **Status**: {_CLOSED}",
        ),
        (
            _swap(
                _task("2"),
                r"  - \[ \] \{Verifiable criterion 1\}",
                "  - **Depends on**: Task 3",
            ),
            "  - **Depends on**: Task 3",
        ),
        (_task("2") + "> - **Status**: [x] Done\n", "> - **Status**: [x] Done"),
        (
            _swap(_task("2"), r"- \*\*Size\*\*:.*", "* **Depends on**: Task 3"),
            "* **Depends on**: Task 3",
        ),
        (
            _swap(_task("2"), r"- \*\*Size\*\*:.*", "+ **Status**: [x] Done"),
            "+ **Status**: [x] Done",
        ),
        (
            _swap(_task("2"), r"- \*\*Size\*\*:.*", "-  **Depends on**: Task 3"),
            "-  **Depends on**: Task 3",
        ),
        (
            _swap(_task("2"), r"- \*\*Size\*\*:.*", "-\t**Depends on**: Task 3"),
            "-\t**Depends on**: Task 3",
        ),
    ],
    ids=[
        "a second Status bullet nested under the first",
        "a Depends on bullet nested in another bullet",
        "a Status bullet inside a quote",
        "fix3b D: a Depends on bullet marked with a star",
        "fix3b D: a Status bullet marked with a plus",
        "row 44: a Depends on bullet with two spaces after its dash",
        "row 44: a Depends on bullet with a tab after its dash",
    ],
)
def test_fix3_f_an_indented_or_quoted_field_bullet_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], block: str, line_text: str
) -> None:
    """Fix round 3, F: a Status or Depends on bullet that is indented or quoted is a field the
    board would read past, so it is refused at its line, whatever the bullet at the margin
    says."""
    path = _plan(tmp_path, [_task("1", status=_CLOSED), block, _task("3")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    number = _line_of(path, line_text, after="### Task 2")
    assert code == 2, lines
    assert _progress(lines) == []
    assert any(line.startswith(f"{_WHERE}:{number}: ") for line in lines), lines


@pytest.mark.parametrize(
    ("nested_notes", "root_note", "named"),
    [
        (True, False, "nested/.ai/handoffs"),
        (False, True, ".ai/handoffs"),
    ],
    ids=["the nested project's own hand-offs", "the root's when the nested has none"],
)
def test_fix3_e_handoffs_of_the_project_that_holds_the_specs_come_first(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    nested_notes: bool,
    root_note: bool,
    named: str,
) -> None:
    """Fix round 3, E: a plan in a repository nested under the project root is checked against
    the hand-offs of the project that holds its `.specs/` folder, and against the root's only
    when that project has no hand-off folder."""
    nested = tmp_path / "nested"
    path = _plan(nested, [_task("1", status=_CLOSED), _task("2")])
    changed = 1_800_000_000
    _aged(path, changed)
    (tmp_path / ".ai" / "handoffs").mkdir(parents=True)
    for project, wanted in ((nested, nested_notes), (tmp_path, root_note)):
        if wanted:
            folder = project / ".ai" / "handoffs"
            folder.mkdir(parents=True, exist_ok=True)
            note = folder / f"2026-12-15-{_SLUG}.md"
            note.write_text("note\n", encoding="utf-8")
            _aged(note, changed + _HOUR)
    code, lines = _board(capsys, tmp_path, str(path))
    where = f"nested/{_WHERE}"
    assert code == 0, lines
    assert [line for line in lines if line.startswith("note: ")] == [
        f"note: {where} may be stale: {named}/2026-12-15-{_SLUG}.md was written after the "
        f"file's last change at {_utc(changed)}"
    ]


_INDENTED_FENCE = (
    "Notes follow.\n\n    ```\n\n### Task 2: two\n\n- **Depends on**: None\n"
    "- **Status**: [ ] Not started\n\n    ```\n"
)


def test_fix3b_c_a_fence_indented_four_spaces_that_would_hide_a_task_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fix round 3b, C: a fence indented four spaces at the top level is indented code in
    Markdown, so the task heading after it is a heading; the shared reader takes it for a
    fence and would hide the task. The board refuses the fence at its line."""
    path = _plan(tmp_path, [_task("1", status=_CLOSED), _INDENTED_FENCE])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 2, lines
    assert _progress(lines) == []
    assert lines == [line for line in lines if line.startswith(f"{_WHERE}:")], lines
    assert lines[0].startswith(f"{_WHERE}:{_line_of(path, '    ```')}: "), lines


_TWO = "### Task 2: two\n\n- **Depends on**: None\n- **Status**: [ ] Not started\n\n"
_TWO_INDENTED = "".join(f"  {line}" for line in _TWO.splitlines(keepends=True))


@pytest.mark.parametrize(
    ("shape", "fence"),
    [
        (f"Some text.\n\n    ```\n{_TWO_INDENTED}    ```\n", "    ```"),
        (f"- item\n\n  ```\n{_TWO}  ```\n", "  ```"),
        (f"1. item\n\n   ~~~\n{_TWO_INDENTED}   ~~~\n", "   ~~~"),
        (f"- ```\n  a\n  ```\n\n{_TWO}- ```\n  b\n  ```\n", "- ```"),
        (f"<!--\n```\n-->\n\n{_TWO}```\n", "```"),
        (f"<details>\n```\n\n{_TWO}```\n", "```"),
        (f"</details>\n```\n\n{_TWO}```\n", "```"),
        (f"- <p>\n  ```\n\n{_TWO_INDENTED}  ```\n", "  ```"),
        (f"- - ```\n    a\n    ```\n\n{_TWO}- - ```\n    b\n    ```\n", "- - ```"),
        # CommonMark reads ```a``` as inline code, so task 2 is read; the fence below it opens a
        # block that never closes, and that is what is refused.
        (f"```a``` is inline code.\n\n{_TWO}```text\n", "```text"),
        (f"- item\n\n  ```\n  a\n```\n\n{_TWO}```\nb\n```\n", "  ```"),
        (f"```\na\n```\u00a0\n\n{_TWO}```\nb\n```\n", "```"),
        (f"- item\n\n  ```\n  a\n\u00a0\n{_TWO_INDENTED}  ```\n", "  ```"),
        (f"\u00a0```\n\n{_TWO}```\n", "\u00a0```"),
        (f"```\na\n    ```\n\n{_TWO}```\nb\n```\n", "```"),
        (f"  ```\n  a\n    ```\n\n{_TWO}```\nb\n```\n", "  ```"),
    ],
    ids=[
        "row 42: four spaces, its lines at two",
        "row 42: in a list item, its lines at the margin",
        "fix5: in a numbered item, its lines at two spaces",
        "fix5: opened on a list marker's own line",
        "fix5: opened inside an HTML comment that ends in it",
        "fix5: right under an HTML tag",
        "B6: right under a closing HTML tag",
        "B6: right under an HTML tag in a list item",
        "B6: opened after two list markers",
        "fix5: inline code that looks like a fence",
        "fix5: in a list item, closed at the margin",
        "fix5: closed by a fence and a no-break space",
        "fix5: in a list item, with a line of one no-break space",
        "fix5: opened after a no-break space",
        "row 45: closed four spaces deeper",
        "row 45: closed deeper than it opened, past three spaces",
    ],
)
def test_rows_42_45_a_fence_markdown_may_read_otherwise_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], shape: str, fence: str
) -> None:
    """Rows 42 and 45, fix round 5: task 2 stands where Markdown and the board's fence reader
    may disagree whether a code block hides it. The board does not choose: it refuses the fence
    at its opening line, with no Progress line."""
    path = _plan(tmp_path, [_task("1", status=_CLOSED), shape])
    code, lines = _board(capsys, tmp_path, _WHERE)
    number = _line_of(path, fence, after=shape.split("\n", maxsplit=1)[0])
    assert code == 2, lines
    assert _progress(lines) == []
    assert lines == _refusals(lines), lines
    assert any(line.startswith(f"{_WHERE}:{number}: ") for line in lines), lines


@pytest.mark.parametrize(
    "example",
    [
        "```\n### Task 9: x\n  ```\n",
        "<!-- an example -->\n```\n### Task 9: x\n```\n",
        "1. item\n\n   ~~~text\n   ### Task 9: x\n\n     more\n   ~~~\n",
        "- item\n  ```\n  ### Task 9: x\n   ```\n",
        "<https://example.com> shows:\n```\n### Task 9: x\n```\n",
        "<details>\n\n```\n### Task 9: x\n```\n\n</details>\n",
        "```\n<p>\n```\n```\n### Task 9: x\n```\n",
        "- ```a``` is inline code.\n",
    ],
    ids=[
        "closed at two spaces",
        "right under a one-line comment",
        "in a numbered item, every line indented as its fence",
        "in a list item, closed one space deeper",
        "right under a line that starts with a link",
        "under an HTML tag and a blank line",
        "B6: right under a block that holds an HTML tag",
        "inline code on a list marker's line",
    ],
)
def test_row42_a_fence_every_reading_agrees_on_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], example: str
) -> None:
    """Row 42's limit: where every Markdown reading of a fence hides the same lines, the board
    reads past it, and the example task in it is no task."""
    _plan(tmp_path, [_task("1", status=_CLOSED), example, _task("2", "Task 1")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert _parsed(lines)["count"] == "1 of 2 closed"


def test_fix3b_c_a_fence_inside_a_list_item_is_read(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Fix round 3b, C's limit: a fence indented four spaces inside a nested list item, every
    line of its block indented too, is a code block in Markdown as well (real plans write their
    examples so): the board reads past it."""
    example = (
        "  - [x] An example entry:\n\n    ```markdown\n    ### Task 9: an example\n"
        "    - **Status**: [ ] open\n    ```\n"
    )
    _plan(tmp_path, [_task("1", status=_CLOSED) + example, _task("2", "Task 1")])
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert _parsed(lines)["ready"] == {"2"}


def test_fix3b_e_a_long_line_of_list_markers_is_read_quickly(tmp_path: Path) -> None:
    """Fix round 3b, E: the hidden-heading pattern reads a line of 200 list markers, `-   -
    ... x`, in linear time; a pattern that backtracks took seconds on 16 of them and grows
    ninefold with every two more. The board runs in a child process that measures its own call
    and is stopped after 10 s, so a pattern that backtracks fails here rather than hangs."""
    _plan(tmp_path, [_task("1"), "-   " * 200 + "x\n"])
    probe = (
        "import sys, time\n"
        "from lemmi_ai_kit.cli import main\n"
        "start = time.perf_counter()\n"
        f"code = main(['board', {str(tmp_path / _WHERE)!r}, '--project', {str(tmp_path)!r}])\n"
        "print(code, f'{time.perf_counter() - start:.3f}', file=sys.stderr)\n"
    )
    try:
        done = subprocess.run(
            [sys.executable, "-B", "-c", probe],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except subprocess.TimeoutExpired:
        pytest.fail("the board took more than 10 s on a line of 200 list markers")
    code, elapsed = done.stderr.split()[-2:]
    assert code == "0", done.stdout + done.stderr
    assert float(elapsed) < 0.5, elapsed


# --- AC-05, NFR-01: several plans at once, and nothing written -------------------------------


def _three_plans(root: Path) -> list[str]:
    """Three plans of one initiative, 1 of 2, 0 of 3 and 3 of 3 closed."""
    _plan(root, [_task("1", status=_CLOSED), _task("2", "Task 1")], slug="one")
    _plan(root, [_task("1"), _task("2"), _task("3")], slug="two")
    _plan(root, [_task(n, status=_CLOSED) for n in ("1", "2", "3")], slug="three")
    return [
        ".specs/one/tasks.md",
        ".specs/two",
        str(root / ".specs" / "three" / "tasks.md"),
    ]


def test_tc05_one_line_per_file_and_one_total(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-05 (AC-05, NFR-03): a relative path reads against the project root, not the working
    directory (set as process state to another folder), and a folder means its tasks.md. Row 6:
    the project has no hand-off folder, so each plan with an open task says no stale check ran."""
    root = tmp_path / "project"
    named = _three_plans(root)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    code, lines = _board(capsys, root, *named)
    assert code == 0, lines
    assert [
        _parsed(lines, f".specs/{slug}/tasks.md")["count"]
        for slug in ("one", "two", "three")
    ] == [
        "1 of 2 closed",
        "0 of 3 closed",
        "3 of 3 closed",
    ]
    assert [line for line in lines if line.startswith("note: ")] == [
        f"note: .specs/{slug}/tasks.md: {_NO_FOLDER}" for slug in ("one", "two")
    ]
    assert len(lines) == 6, lines
    assert lines[-1] == "Progress: 4 of 8 plan tasks closed; ETA unknown"


def test_row11_row12_a_plan_named_twice_or_through_a_link_counts_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rows 11 and 12: one plan named as its folder, as its file, by its full path and through a
    linked folder gives one line and is counted once."""
    path = _plan(tmp_path, [_task("1", status=_CLOSED), _task("2")])
    named = [f".specs/{_SLUG}", _WHERE, str(path)]
    try:
        (tmp_path / ".specs" / "link").symlink_to(path.parent, target_is_directory=True)
        named.append(".specs/link")
    except OSError as error:
        pytest.skip(
            f"no folder links here ({type(error).__name__}): counted, never a pass"
        )
    code, lines = _board(capsys, tmp_path, *named)
    assert code == 0, lines
    assert _parsed(lines)["count"] == "1 of 2 closed"
    assert not [line for line in lines if line.startswith(".specs/link")], lines
    assert lines[-1] == "Progress: 1 of 2 plan tasks closed; ETA unknown"


def _snapshot(root: Path) -> dict[str, tuple[str, int]]:
    """Every path under `root`, each file with its digest and modification time."""
    return {
        path.relative_to(root).as_posix(): (
            hashlib.sha256(path.read_bytes()).hexdigest()
            if path.is_file()
            else "folder",
            path.stat().st_mtime_ns,
        )
        for path in sorted(root.rglob("*"))
    }


def test_tc08_the_board_writes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-08 (NFR-01): TC-05's files, a hand-off folder beside them; the tree is unchanged."""
    named = _three_plans(tmp_path)
    (tmp_path / ".ai" / "handoffs").mkdir(parents=True)
    (tmp_path / ".ai" / "handoffs" / "2026-12-01-two.md").write_text(
        "note\n", encoding="utf-8"
    )
    before = _snapshot(tmp_path)
    code, lines = _board(capsys, tmp_path, *named)
    assert code == 0, lines
    assert len(before) == 10
    assert _snapshot(tmp_path) == before


def test_tc09_could_not_read_wins_over_a_broken_graph(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-09 (NFR-02): a dangling id in one file and a missing Status in another: exit 2."""
    _plan(tmp_path, [_task("1", "Task 9")], slug="dangling")
    _plan(tmp_path, [_task("1", status=None)], slug="missing")
    code, lines = _board(capsys, tmp_path, ".specs/dangling", ".specs/missing")
    assert code == 2, lines
    assert _progress(lines) == []
    assert any("broken graph" in line for line in lines), lines
    assert _refusals(lines), lines


# --- AC-06: a Status that may be stale --------------------------------------------------------


@pytest.mark.parametrize(
    ("notes", "statuses", "stale"),
    [
        ({f"2026-12-15-{_SLUG}.md": _HOUR}, (_CLOSED, _OPEN), 0),
        ({f"2026-12-15-{_SLUG}--two.md": _HOUR}, (_CLOSED, _OPEN), 0),
        ({f"2026-12-15-{_SLUG}-two.md": _HOUR}, (_CLOSED, _OPEN), None),
        ({f"2026-12-15-{_SLUG}.md": -_HOUR}, (_CLOSED, _OPEN), None),
        ({f"2026-12-15-{_SLUG}.md": _HOUR}, (_CLOSED, _CLOSED), None),
        ({f"2026-13-15-{_SLUG}.md": _HOUR}, (_CLOSED, _OPEN), None),
        ({f"2026-12-15-{_SLUG}.md": 0}, (_CLOSED, _OPEN), None),
        ({f"2026-12-15-{_SLUG}--thirteenchars.md": _HOUR}, (_CLOSED, _OPEN), None),
        ({f"2026-12-15-{_SLUG}--Two.md": _HOUR}, (_CLOSED, _OPEN), None),
        (
            {
                f"2026-12-14-{_SLUG}.md": -_HOUR,
                f"2026-12-15-{_SLUG}--a.md": 2 * _HOUR,
                f"2026-12-15-{_SLUG}--b.md": _HOUR,
            },
            (_CLOSED, _OPEN),
            1,
        ),
    ],
    ids=[
        "a note of the slug",
        "a second note of the slug's day",
        "another slug",
        "an older note",
        "no open task",
        "no calendar date",
        "row 11: a note written in the same second",
        "row 11: a part of 13 characters",
        "row 11: a part in capitals",
        "row 11: the newest of three names it",
    ],
)
def test_tc06_a_newer_handoff_of_the_slug_is_a_note_and_never_a_finding(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    notes: dict[str, int],
    statuses: tuple[str, str],
    stale: int | None,
) -> None:
    """TC-06 (AC-06, NFR-04): a note of the slug newer than the file, with open tasks, prints one
    `may be stale` line naming the newest such note and the file's time; another slug's note
    (`-two`), an older note, a note of the same second, a plan with no open task and a name the
    hand-off rule does not allow print none. The exit code is 0 either way."""
    path = _plan(
        tmp_path, [_task("1", status=statuses[0]), _task("2", status=statuses[1])]
    )
    folder = tmp_path / ".ai" / "handoffs"
    folder.mkdir(parents=True)
    changed = 1_800_000_000
    _aged(path, changed)
    for name, offset in notes.items():
        (folder / name).write_text("note\n", encoding="utf-8")
        _aged(folder / name, changed + offset)
    code, lines = _board(capsys, tmp_path, str(path))
    found = [line for line in lines if line.startswith("note: ")]
    named = None if stale is None else list(notes)[stale]
    assert code == 0, lines
    assert found == (
        [
            f"note: {_WHERE} may be stale: .ai/handoffs/{named} was written "
            f"after the file's last change at {_utc(changed)}"
        ]
        if named
        else []
    ), (notes, lines)


def _main_and_worktree(root: Path) -> tuple[Path, Path, float]:
    """A main checkout whose `.specs/` holds the plan and whose hand-off of the plan's slug is
    newer than it, and a worktree beside it with no plan and no hand-off folder."""
    main_root = root / "main"
    path = _plan(main_root, [_task("1", status=_CLOSED), _task("2")])
    folder = main_root / ".ai" / "handoffs"
    folder.mkdir(parents=True)
    note = folder / f"2026-12-15-{_SLUG}.md"
    note.write_text("note\n", encoding="utf-8")
    changed = 1_800_000_000
    _aged(path, changed)
    _aged(note, changed + _HOUR)
    worktree = root / "worktree"
    (worktree / ".ai").mkdir(parents=True)
    return path, worktree, changed


def test_row6_a_plan_outside_the_project_reads_its_own_projects_handoffs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 6: run from a worktree on the main checkout's plan, the board names the plan from its
    `.specs/` folder (two plans no longer both print as `tasks.md`) and reads the hand-offs of
    the project that holds it."""
    path, worktree, changed = _main_and_worktree(tmp_path)
    other = _plan(tmp_path / "main", [_task("1")], slug="beta")
    code, lines = _board(capsys, worktree, str(path), str(other))
    assert code == 0, lines
    assert _parsed(lines)["closed"] == {"1"}
    assert _parsed(lines, ".specs/beta/tasks.md")["ready"] == {"1"}
    assert [line for line in lines if line.startswith("note: ")] == [
        f"note: {_WHERE} may be stale: .ai/handoffs/2026-12-15-{_SLUG}.md was written "
        f"after the file's last change at {_utc(changed)}"
    ]


def test_row6_a_plan_in_no_spec_folder_is_named_in_full_and_says_no_stale_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 6: a plan outside the project and outside any `.specs/` folder is named by its full
    path; its hand-offs are the project root's (fix round 3, E), and here there are none."""
    project = tmp_path / "project"
    project.mkdir()
    loose = tmp_path / "loose"
    loose.mkdir()
    path = loose / "tasks.md"
    path.write_text(f"## Task List\n\n{_task('1')}", encoding="utf-8")
    code, lines = _board(capsys, project, str(path))
    where = Path(os.path.abspath(path)).as_posix()
    assert code == 0, lines
    assert _parsed(lines, where)["ready"] == {"1"}
    assert f"note: {where}: {_NO_FOLDER}" in lines


def test_row6_a_handoff_folder_that_cannot_be_listed_is_said(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 6 and row 11: a hand-off folder the board cannot list gives a note per plan with an
    open task, not silence; the exit code is unchanged."""
    _plan(tmp_path, [_task("1")])
    folder = tmp_path / ".ai" / "handoffs"
    folder.mkdir(parents=True)
    folder.chmod(0)
    try:
        try:
            os.listdir(folder)
        except PermissionError:
            pass
        else:
            pytest.skip("this user can list a folder of mode 0: counted, never a pass")
        code, lines = _board(capsys, tmp_path, _WHERE)
    finally:
        folder.chmod(0o755)
    assert code == 0, lines
    assert [line for line in lines if line.startswith("note: ")] == [
        f"note: {_WHERE}: no stale check, .ai/handoffs/ could not be listed "
        "(PermissionError)"
    ]


# --- AC-07: an estimate only from measured times ----------------------------------------------


@pytest.mark.parametrize(
    ("stamps", "expected"),
    [
        (
            ("2026-12-15T10:00Z", "2026-12-15T11:00Z"),
            (
                "about 3 h left (measured over 2 closed tasks)",
                "median gap 1 h times 3 open tasks",
            ),
        ),
        (("2026-12-15T10:00Z", None), ("ETA unknown",)),
        (("2026-12-15T10:00Z", "2026-12-15T10:00Z"), ("ETA unknown",)),
        (("2026-12-15T10:00", "2026-12-15T11:00"), ("ETA unknown",)),
        (
            ("2026-12-15T10:00Z", "2026-12-15T10:01Z"),
            (
                "about 0.1 h left (measured over 2 closed tasks)",
                "median gap 1 min times 3 open tasks, raised to the 0.1 h floor",
            ),
        ),
        (
            ("2026-12-15T10:00:00Z", "2026-12-15T10:00:30Z"),
            (
                "about 0.1 h left (measured over 2 closed tasks)",
                "median gap 30 s times 3 open tasks, raised to the 0.1 h floor",
            ),
        ),
        (
            ("2026-12-15T10:00Z", "2026-12-15T10:30Z"),
            (
                "about 1.5 h left (measured over 2 closed tasks)",
                "median gap 30 min times 3 open tasks",
            ),
        ),
        (
            ("2026-12-15T10:00Z", "2026-12-15T11:00Z, logged 2026-12-15T11:00Z"),
            (
                "about 3 h left (measured over 2 closed tasks)",
                "median gap 1 h times 3 open tasks",
            ),
        ),
        (
            ("2026-12-01T10:00Z", "2026-12-15T10:00Z"),
            (
                "about 1008 h left (measured over 2 closed tasks)",
                "median gap 336 h times 3 open tasks",
            ),
        ),
    ],
    ids=[
        "TC-07a two stamps",
        "TC-07b one stamp",
        "build: one batch",
        "build: no Z, no UTC",
        "row 7: never 0 h while a task is open",
        "row 11: a stamp with seconds",
        "row 11: a fraction of an hour",
        "fix3 B: one time written twice is one closing time",
        "row 7: idle days are named in the basis",
    ],
)
def test_tc07_an_estimate_only_from_two_or_more_measured_closing_times(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    stamps: tuple[str | None, str | None],
    expected: tuple[str, ...],
) -> None:
    """TC-07a, TC-07b (AC-07, NFR-03): the median gap between closing times times the open
    tasks, the Progress line exactly as NFR-03 writes it, and (row 7) a line of its own after it
    that names both, and the 0.1 h floor when it applies. Two closes at one time measure no
    gap (a batch close), a time with no `Z` is no UTC stamp, and a Status with two stamps
    closed at its latest."""
    closed = [
        _task(str(n), status=f"{_CLOSED} {stamp or ''}".strip())
        for n, stamp in enumerate(stamps, 1)
    ]
    _plan(tmp_path, [*closed, _task("3"), _task("4"), _task("5")])
    code, lines = _board(capsys, tmp_path, f".specs/{_SLUG}")
    assert code == 0, lines
    assert _from_progress(lines) == _estimate_lines("2 of 5", expected)


@pytest.mark.parametrize(
    ("times", "open_tasks", "expected"),
    [
        (
            (
                "2026-12-14T08:00Z",
                "2026-12-14T09:00Z",
                "2026-12-14T10:00Z",
                "2026-12-15T01:00Z",
            ),
            2,
            (
                "about 2 h left (measured over 4 closed tasks)",
                "median gap 1 h times 2 open tasks",
            ),
        ),
        (
            (
                "2026-12-15T10:00Z",
                "2026-12-15T13:00Z",
                "2026-12-15T11:00Z",
                "2026-12-15T12:00Z",
            ),
            1,
            (
                "about 1 h left (measured over 4 closed tasks)",
                "median gap 1 h times 1 open task",
            ),
        ),
        (
            ("2026-12-15T10:00Z", "2026-12-15T12:00Z", "2026-12-15T11:00Z"),
            1,
            (
                "about 1 h left (measured over 3 closed tasks)",
                "median gap 1 h times 1 open task",
            ),
        ),
        (
            ("2026-12-15T10:00Z", "2026-12-15T10:00Z", "2026-12-15T11:00Z"),
            1,
            (
                "about 1 h left (measured over 3 closed tasks)",
                "median gap 1 h times 1 open task",
            ),
        ),
        (
            ("2026-12-15T10:00Z", "2026-12-15T11:00Z"),
            0,
            (
                "about 0 h left (measured over 2 closed tasks)",
                "median gap 1 h times 0 open tasks",
            ),
        ),
        (
            (
                "2026-12-15T10:00Z",
                "2026-12-15T12:00Z",
                "2026-12-15T12:00Z",
                "2026-12-15T12:00Z",
            ),
            1,
            (
                "about 0.7 h left (measured over 4 closed tasks)",
                "median gap 40 min times 1 open task",
            ),
        ),
        (
            (
                "2026-12-15T10:00Z",
                "2026-12-15T11:00Z",
                "2026-12-15T11:30Z",
                "2026-12-15T11:30Z",
                "2026-12-15T11:30Z",
            ),
            2,
            (
                "about 0.3 h left (measured over 5 closed tasks)",
                "median gap 10 min times 2 open tasks",
            ),
        ),
    ],
    ids=[
        "AC-07: the median ignores a long pause",
        "row 11: stamps out of the plan's order",
        "fix2: stamps out of order give no negative gap",
        "row 11: k counts every stamp, a batch too",
        "row 7: nothing open, nothing left",
        "fix2 E: a batch closed after a gap shares it",
        "fix2 E: the batch's share of its gap enters the median once per task",
    ],
)
def test_tc07_the_median_gap_over_the_closing_times_in_time_order(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    times: tuple[str, ...],
    open_tasks: int,
    expected: tuple[str, ...],
) -> None:
    """AC-07: the gaps are taken between closing times sorted in time, not in the plan's order.
    Fix round 2, E: tasks that close at one time share the gap before it, each counted in the
    median; a zero gap is no gap, and the first time's batch gives none."""
    closed = [_task(str(n), status=f"{_CLOSED} {t}") for n, t in enumerate(times, 1)]
    opened = [_task(str(n)) for n in range(len(times) + 1, len(times) + 1 + open_tasks)]
    _plan(tmp_path, [*closed, *opened])
    code, lines = _board(capsys, tmp_path, f".specs/{_SLUG}")
    assert code == 0, lines
    total = len(times) + open_tasks
    assert _from_progress(lines) == _estimate_lines(
        f"{len(times)} of {total}", expected
    )


def test_row11_the_estimate_counts_every_open_task_of_every_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 11: the stamps of all plans and every open task, ready or blocked, of all plans:
    plan one closes at 10:00 and 11:00 and has a blocked task; plan two closes at 12:00 and has
    a ready and a blocked task."""
    _plan(
        tmp_path,
        [
            _task("1", status=f"{_CLOSED} 2026-12-15T10:00Z"),
            _task("2", status=f"{_CLOSED} 2026-12-15T11:00Z"),
            _task("3", "the owner's word"),
        ],
        slug="one",
    )
    _plan(
        tmp_path,
        [
            _task("1", status=f"{_CLOSED} 2026-12-15T12:00Z"),
            _task("2"),
            _task("3", "Task 2"),
        ],
        slug="two",
    )
    code, lines = _board(capsys, tmp_path, ".specs/one", ".specs/two")
    assert code == 0, lines
    assert lines[-2:] == [
        "Progress: 3 of 6 plan tasks closed; about 3 h left (measured over 3 closed tasks)",
        "estimate basis: median gap 1 h times 3 open tasks",
    ]


# --- the template's own syntax ----------------------------------------------------------------


def test_tc10_the_kit_template_with_its_placeholders_filled_reads(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-10: the kit's tasks template, Task 2's Depends on set to `Task 1`, every other
    `{placeholder}` filled."""
    text = _TEMPLATE.read_text(encoding="utf-8")
    text = _swap(
        text, r"- \*\*Depends on\*\*: None / Task \{N\}", "- **Depends on**: Task 1"
    )
    _write(tmp_path, _SLUG, re.sub(r"\{[^{}\n]*\}", "filled", text))
    code, lines = _board(capsys, tmp_path, f".specs/{_SLUG}")
    assert code == 0, lines
    assert _parsed(lines)["blocked"] == {"2": "by 1"}
    assert lines[-1] == "Progress: 0 of 2 plan tasks closed; ETA unknown"


def test_row8_the_templates_closing_command_prints_a_stamp_the_board_reads(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Row 8: both copies of the tasks template are one text, and the `date -u` command the
    template's Status comment names prints a closing time the board's estimate reads."""
    seeded = _SEEDED_TEMPLATE.read_bytes().replace(b"\r\n", b"\n")
    assert seeded == _TEMPLATE.read_bytes().replace(b"\r\n", b"\n")
    named = re.findall(r"`(date -u[^`]*)`", _TEMPLATE.read_text(encoding="utf-8"))
    assert len(named) == 1, named
    program = shutil.which("date")
    if program is None:
        pytest.skip("no date program here: counted, never a pass")
    done = subprocess.run(
        [program, *shlex.split(named[0])[1:]],
        capture_output=True,
        text=True,
        check=True,
    )
    later = done.stdout.strip()
    earlier = datetime.strptime(later, "%Y-%m-%dT%H:%MZ") - timedelta(hours=1)
    _plan(
        tmp_path,
        [
            _task("1", status=f"{_CLOSED} {earlier:%Y-%m-%dT%H:%MZ}"),
            _task("2", status=f"{_CLOSED} {later}"),
            _task("3"),
        ],
    )
    code, lines = _board(capsys, tmp_path, _WHERE)
    assert code == 0, lines
    assert lines[-2:] == [
        "Progress: 2 of 3 plan tasks closed; about 1 h left (measured over 2 closed tasks)",
        "estimate basis: median gap 1 h times 1 open task",
    ]


@pytest.mark.parametrize(
    ("name", "exit_code"),
    [("sound", 0), ("broken", 1), ("unreadable", 2), ("letters", 0)],
)
@pytest.mark.parametrize("options_first", [False, True])
def test_a_plan_is_printed_as_before_the_page_mode(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
    exit_code: int,
    options_first: bool,
) -> None:
    """team-progress-and-docs#TC-134: `board PLAN` prints the bytes it printed before `board` had a
    second mode. Each `printed.txt` is the standard output of that older code, for its `tasks.md`
    copied to `.specs/<name>/` of an empty folder: `python -B -m lemmi_ai_kit board
    .specs/<name>/tasks.md --project <folder>`. Never write one again from newer code."""
    before = Path(__file__).parent / "fixtures" / "board-before-page" / name
    where = f".specs/{name}/tasks.md"
    (tmp_path / where).parent.mkdir(parents=True)
    shutil.copyfile(before / "tasks.md", tmp_path / where)
    options = ["--project", str(tmp_path)]
    words = [*options, where] if options_first else [where, *options]
    assert main(["board", *words]) == exit_code
    printed = capsys.readouterr()
    assert printed.out.encode("utf-8") == (before / "printed.txt").read_bytes()
    assert printed.err == ""
