"""`board`: how far along a plan is, computed from its `tasks.md` files, read-only.

The board answers "how far along are we, and what is next" from the plan file itself. Three
promises carry it, and each case below is fired at the input that would break one:

- it never prints a progress figure from a file it could not read (exit 2, no `Progress:` line);
- it never calls a task ready while a dependency is open, names no task, or is an outside wait;
- it never prints a time estimate that is not from measured closing times.

WHAT KEEPS IT HONEST. Every case drives the real command (`main`, and once the module entry
point `python -B -m lemmi_ai_kit`) over plans written into `tmp_path`. Each task block is cut
from the kit's own tasks template at test time (`_TEMPLATE`), so a template change that the
board can no longer read turns these cases red rather than leaving a fixture of its own behind.
The per-file line is parsed into its parts (`_parsed`) and the parts are compared as sets, so a
case asserts which task is where, not how the line is spaced. The case ids are those of
`test-plan.md` in the spec (`plan-progress-board#TC-01` and on); the rows marked "build" are the
grammar choices the build made where the spec was silent or too narrow, each pinned here.
"""

import hashlib
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from lemmi_ai_kit.cli import main

_REPO = Path(__file__).resolve().parents[1]
_TEMPLATE = _REPO / ".ai" / "templates" / "tasks.md"
_SLUG = "alpha-plan"
_OPEN = "[ ] Not started"
_CLOSED = "[x] Done"
_HOUR = 3600


def _template_block() -> str:
    """The template's `### Task 1` block, up to the `### Task 2` heading."""
    text = _TEMPLATE.read_text(encoding="utf-8").replace("\r\n", "\n")
    return text[text.index("### Task 1:") : text.index("### Task 2:")]


def _swap(text: str, pattern: str, new: str | None) -> str:
    """`text` with the one line `pattern` matches replaced by `new`, or dropped for None."""
    replaced, count = re.subn(
        rf"^{pattern}\n", "" if new is None else f"{new}\n", text, flags=re.MULTILINE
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


def _plan(root: Path, blocks: list[str], slug: str = _SLUG) -> Path:
    """`.specs/<slug>/tasks.md` under `root`, holding `blocks` under `## Task List`."""
    folder = root / ".specs" / slug
    folder.mkdir(parents=True)
    path = folder / "tasks.md"
    body = "\n".join(blocks)
    path.write_text(
        f"# Tasks: {slug}\n\n## Task List\n\n{body}\n## Deviations Log\n\nNone.\n",
        encoding="utf-8",
    )
    return path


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


def _parsed(lines: list[str], where: str) -> dict[str, object]:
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


def _utc(seconds: float) -> str:
    return datetime.fromtimestamp(seconds, UTC).strftime("%Y-%m-%dT%H:%MZ")


# --- AC-01, AC-02: progress, the ready front and what blocks the rest ------------------------


def test_tc01_progress_of_one_plan_through_the_module_entry_point(
    tmp_path: Path,
) -> None:
    """TC-01 (AC-01, NFR-03): 5 tasks, 2 closed. Also TC-06's guard: no hand-off, no stale line."""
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
    parts = _parsed(lines, f".specs/{_SLUG}/tasks.md")
    assert parts == {
        "count": "2 of 5 closed",
        "closed": {"1", "2"},
        "ready": {"3", "5"},
        "blocked": {"4": "by 3"},
    }
    assert not [line for line in lines if "may be stale" in line]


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
    code, lines = _board(capsys, tmp_path, f".specs/{_SLUG}/tasks.md")
    assert code == 0, lines
    parts = _parsed(lines, f".specs/{_SLUG}/tasks.md")
    assert parts["ready"] == {"2", "4"}
    assert parts["blocked"] == {"3": "by 2"}


# --- AC-03: a broken dependency graph ---------------------------------------------------------


def test_tc03a_a_dependency_that_names_no_task_is_a_broken_graph(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-03a (AC-03, NFR-02): T2 depends on `Task 9`; T2 is not ready."""
    path = _plan(tmp_path, [_task("1"), _task("2", "Task 9")])
    code, lines = _board(capsys, tmp_path, str(path))
    where = f".specs/{_SLUG}/tasks.md"
    number = _line_of(path, "**Depends on**", after="### Task 2")
    assert code == 1, lines
    broken = [line for line in lines if "broken graph" in line]
    assert broken == [
        f"{where}:{number}: broken graph: task 2 depends on 9, which this plan does not have"
    ]
    assert _parsed(lines, where)["blocked"] == {"2": "by 9"}
    assert _progress(lines) == ["Progress: 0 of 2 plan tasks closed; ETA unknown"]


def test_tc03b_a_cycle_is_a_broken_graph(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-03b (AC-03): T1 -> T2 -> T1, beside a sound T3; a task that depends on itself too."""
    path = _plan(
        tmp_path, [_task("1", "Task 2"), _task("2", "T1"), _task("3"), _task("4", "4")]
    )
    code, lines = _board(capsys, tmp_path, str(path))
    broken = [line for line in lines if "broken graph" in line]
    assert code == 1, lines
    assert [line.split(": broken graph: ")[1] for line in broken] == [
        "a dependency cycle through tasks 1, 2",
        "a dependency cycle through tasks 4",
    ]
    assert _parsed(lines, f".specs/{_SLUG}/tasks.md")["ready"] == {"3"}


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
    ],
    ids=[
        "TC-04a no Status",
        "TC-04b Status done-ish",
        "TC-04c no Depends on",
        "AC-04 a second Status bullet",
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
    assert lines == [
        line for line in lines if line.startswith(f".specs/{_SLUG}/tasks.md:{number}: ")
    ], (case, lines)
    assert len(lines) == 1 and "could not measure: task 2" in lines[0], (case, lines)
    assert field in lines[0], (case, lines)


def test_tc04d_each_unreadable_depends_on_value_is_named(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-04d (AC-04): `Task two`, `Tasks 1 to` and an empty value, each named on its own line."""
    path = _plan(
        tmp_path,
        [_task("1"), _task("2", "Task two"), _task("3", "Tasks 1 to"), _task("4", "")],
    )
    code, lines = _board(capsys, tmp_path, str(path))
    expected = [
        f".specs/{_SLUG}/tasks.md:{_line_of(path, '**Depends on**', after=f'### Task {n}')}"
        f": could not measure: task {n}: the Depends on bullet"
        for n in ("2", "3", "4")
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
    and a task named twice: each is could not measure, with no Progress line."""
    _plan(tmp_path, ["### Notes\n\nprose\n", _task("1")], slug="notes")
    _plan(tmp_path, [_task("1"), _task("1")], slug="twice")
    listless = tmp_path / ".specs" / "listless"
    listless.mkdir()
    (listless / "tasks.md").write_text(
        "# Tasks\n\n## Tasks\n\n" + _task("1"), encoding="utf-8"
    )
    for slug in ("absent", "notes", "twice", "listless"):
        named = f".specs/{slug}/tasks.md"
        code, lines = _board(capsys, tmp_path, named)
        assert code == 2, (named, lines)
        assert _progress(lines) == [], (named, lines)
        assert lines and all(line.startswith(named) for line in lines), (named, lines)
        assert all("could not measure" in line for line in lines), (named, lines)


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
        ("none (build: any case)", None, None),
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
    parts = _parsed(lines, f".specs/{_SLUG}/tasks.md")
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
        ("Task 3, and the owner's word", "by 3; waits for: and the owner's word"),
        (
            "Task 3, the owner's word\n  > Changed after approval: CH-01, was Task two",
            "by 3; waits for: the owner's word",
        ),
        ("Task 1,\n  the owner's word", "waits for: the owner's word"),
    ],
    ids=[
        "TC-12 a reference and a wait",
        "TC-12 a wait alone",
        "build: a semicolon separates",
        "a wait that opens with and",
        "build: a quoted CH line is no part of the value",
        "a wrapped line is",
    ],
)
def test_tc12_an_outside_wait_keeps_a_task_blocked_and_is_printed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str, blocked: str
) -> None:
    """TC-12 (AC-02): Task 1 closed, Task 3 open; task 2's Depends on holds an outside wait.
    An indented line under the bullet continues its value, unless it is a quote, as a
    `> Changed after approval` note under a field is."""
    _plan(tmp_path, [_task("1", status=_CLOSED), _task("2", form), _task("3")])
    code, lines = _board(capsys, tmp_path, f".specs/{_SLUG}/tasks.md")
    parts = _parsed(lines, f".specs/{_SLUG}/tasks.md")
    assert code == 0, (form, lines)
    assert parts["blocked"] == {"2": blocked}, (form, lines)
    assert parts["ready"] == {"3"}, (form, lines)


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
    directory (set as process state to another folder), and a folder means its tasks.md."""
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
    assert len(lines) == 4, lines
    assert lines[-1] == "Progress: 4 of 8 plan tasks closed; ETA unknown"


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
    assert any("could not measure" in line for line in lines), lines


# --- AC-06: a Status that may be stale --------------------------------------------------------


def _aged(path: Path, seconds: float) -> None:
    os.utime(path, (seconds, seconds))


@pytest.mark.parametrize(
    ("note", "offset", "statuses", "stale"),
    [
        (f"2026-12-15-{_SLUG}.md", _HOUR, (_CLOSED, _OPEN), True),
        (f"2026-12-15-{_SLUG}--two.md", _HOUR, (_CLOSED, _OPEN), True),
        (f"2026-12-15-{_SLUG}-two.md", _HOUR, (_CLOSED, _OPEN), False),
        (f"2026-12-15-{_SLUG}.md", -_HOUR, (_CLOSED, _OPEN), False),
        (f"2026-12-15-{_SLUG}.md", _HOUR, (_CLOSED, _CLOSED), False),
        (f"2026-13-15-{_SLUG}.md", _HOUR, (_CLOSED, _OPEN), False),
    ],
)
def test_tc06_a_newer_handoff_of_the_slug_is_a_note_and_never_a_finding(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    note: str,
    offset: int,
    statuses: tuple[str, str],
    stale: bool,
) -> None:
    """TC-06 (AC-06, NFR-04): a note of the slug newer than the file, with open tasks, prints one
    `may be stale` line naming the note and the file's time; another slug's note (`-two`), an
    older note, a plan with no open task and a name with no calendar date print none. The exit
    code is 0 either way."""
    path = _plan(
        tmp_path, [_task("1", status=statuses[0]), _task("2", status=statuses[1])]
    )
    folder = tmp_path / ".ai" / "handoffs"
    folder.mkdir(parents=True)
    (folder / note).write_text("note\n", encoding="utf-8")
    changed = 1_800_000_000
    _aged(path, changed)
    _aged(folder / note, changed + offset)
    code, lines = _board(capsys, tmp_path, str(path))
    notes = [line for line in lines if "may be stale" in line]
    assert code == 0, lines
    assert notes == (
        [
            f"note: .specs/{_SLUG}/tasks.md may be stale: .ai/handoffs/{note} was written "
            f"after the file's last change at {_utc(changed)}"
        ]
        if stale
        else []
    ), (note, lines)


# --- AC-07: an estimate only from measured times ----------------------------------------------


@pytest.mark.parametrize(
    ("stamps", "expected"),
    [
        (
            ("2026-12-15T10:00Z", "2026-12-15T11:00Z"),
            "Progress: 2 of 5 plan tasks closed; about 3 h left (measured over 2 closed tasks)",
        ),
        (
            ("2026-12-15T10:00Z", None),
            "Progress: 2 of 5 plan tasks closed; ETA unknown",
        ),
        (
            ("2026-12-15T10:00Z", "2026-12-15T10:00Z"),
            "Progress: 2 of 5 plan tasks closed; ETA unknown",
        ),
        (
            ("2026-12-15T10:00", "2026-12-15T11:00"),
            "Progress: 2 of 5 plan tasks closed; ETA unknown",
        ),
    ],
    ids=[
        "TC-07a two stamps",
        "TC-07b one stamp",
        "build: one batch",
        "build: no Z, no UTC",
    ],
)
def test_tc07_an_estimate_only_from_two_or_more_measured_closing_times(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    stamps: tuple[str | None, str | None],
    expected: str,
) -> None:
    """TC-07a, TC-07b (AC-07, NFR-03): the median gap between closing times times the open tasks.
    Two closes at one time measure no gap (a batch close), and a time with no `Z` is no UTC stamp."""
    closed = [
        _task(str(n), status=f"{_CLOSED} {stamp or ''}".strip())
        for n, stamp in enumerate(stamps, 1)
    ]
    _plan(tmp_path, [*closed, _task("3"), _task("4"), _task("5")])
    code, lines = _board(capsys, tmp_path, f".specs/{_SLUG}")
    assert code == 0, lines
    assert _progress(lines) == [expected]


def test_tc07_the_median_gap_ignores_a_long_pause(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """AC-07: gaps of 1 h, 1 h and 15 h (a night between); the median, 1 h, times 2 open tasks."""
    times = (
        "2026-12-14T08:00Z",
        "2026-12-14T09:00Z",
        "2026-12-14T10:00Z",
        "2026-12-15T01:00Z",
    )
    closed = [_task(str(n), status=f"{_CLOSED} {t}") for n, t in enumerate(times, 1)]
    _plan(tmp_path, [*closed, _task("5"), _task("6")])
    code, lines = _board(capsys, tmp_path, f".specs/{_SLUG}")
    assert code == 0, lines
    assert _progress(lines) == [
        "Progress: 4 of 6 plan tasks closed; about 2 h left (measured over 4 closed tasks)"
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
    folder = tmp_path / ".specs" / _SLUG
    folder.mkdir(parents=True)
    (folder / "tasks.md").write_text(
        re.sub(r"\{[^{}\n]*\}", "filled", text), encoding="utf-8"
    )
    code, lines = _board(capsys, tmp_path, f".specs/{_SLUG}")
    assert code == 0, lines
    assert _parsed(lines, f".specs/{_SLUG}/tasks.md")["blocked"] == {"2": "by 1"}
    assert lines[-1] == "Progress: 0 of 2 plan tasks closed; ETA unknown"
