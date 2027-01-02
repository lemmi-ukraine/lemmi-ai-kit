"""`board --page`: one page that shows where every task of a team stands, and with `--compare` the
tasks against their pull requests (team-progress-and-docs, design 3).

Every case drives the real CLI over a real repository in the test's own folder. The page is read back
here by a reader of its own (`rows`, `text_of`), which splits a table as GitHub documents it: a pipe
ends a cell unless a backslash stands before it, and a code span closes at the next run of as many
backticks. An expected count comes from what the case planted, never from the page.

An autouse fixture points git at a global configuration of the test's own that allows no web address
and starts no maintenance, whose lock file could appear between two readings of a repository.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Generator, Iterable, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pytest
from spellings import other_names
from test_git_objects import NO_MAINTENANCE
from test_team_project import NO_NETWORK, Run, git, map_text, repository, snapshot, url
from test_team_project import write as write_text
from test_team_project_where import (
    LAYOUTS,
    MAP,
    SET_HEAD,
    Team,
    clone,
    fetch_and_set_head,
    fetched_by_a_git_that_does_not_set_it,
    first_push,
    made,
    renamed_on_the_host,
)

from lemmi_ai_kit.cli import main

SERVICES = ("api", "web", "billing")
IGNORE = "/*/\n!/.specs/\n!/.ai/\n!/tasks/\n"
PAGE = "PROGRESS.md"
DAY = "2026-12-24"
OPEN = ("in-progress", "blocked", "ready", "idea")  # in the order of the page
LABELS = {
    "in-progress": "In progress",
    "blocked": "Blocked",
    "ready": "Ready",
    "idea": "Idea",
    "done": "Done",
    "dropped": "Dropped",
}
CLOSED = "Closed"  # the place `rows` gives the folded section
TEMPLATE = Path(__file__).resolve().parents[1] / ".ai" / "templates" / "tasks.md"
POSIX_ONLY = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows has no such permission or limit"
)

NOT_FOR_ROOT = pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="this user reads every file"
)


@pytest.fixture(autouse=True)
def own_git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK + NO_MAINTENANCE, encoding="utf-8")
    # Process state: git reads these two variables, so the developer's own git settings stay out
    # of every case.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    # The day of every commit of a case, which the page shows beside each status.
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{DAY}T12:00:00 +0000")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """The folder of every case: links resolved, with a space and letters outside ASCII."""
    folder = tmp_path.resolve() / "\u00c9quipe \u043e\u043f\u043b\u0430\u0442\u0430"
    folder.mkdir()
    return folder


# --- a team project with tasks --------------------------------------------------------------


def ago(days: int) -> str:
    return (date.fromisoformat(DAY) - timedelta(days=days)).isoformat()


NEEDS: Mapping[str, Mapping[str, str]] = {
    "in-progress": {"owner": "octocat"},
    "blocked": {"depends-on": '"the client\'s answer"'},
    "done": {"owner": "octocat", "closed": ago(3)},
    "dropped": {"closed": ago(3)},
}


def task(status: str = "ready", title: str = "A title", **fields: str | None) -> str:
    """A task file with the fields its status needs and `fields`; None takes a field out."""
    named = {name.replace("_", "-"): value for name, value in fields.items()}
    header = {"status": status, "services": "[api]", **NEEDS.get(status, {}), **named}
    lines = "".join(f"{k}: {v}\n" for k, v in header.items() if v is not None)
    return f"---\n{lines}---\n\n# {title}\n"


def file(slug: str) -> str:
    return f"tasks/FEATURE-{slug}.md"


GOOD = {file(slug): task() for slug in ("online-payment", "refund-table", "gift-cards")}


def many(count: int, services: Iterable[str] = SERVICES) -> dict[str, str]:
    """`count` open tasks, the statuses and the services taken in turn."""
    names = tuple(services)
    return {
        file(f"task-{at:03}"): task(
            OPEN[at % 4], f"Task {at}", services=f"[{names[at % len(names)]}]"
        )
        for at in range(count)
    }


def commit(project: Path) -> str:
    git(project, "add", "-A")
    git(project, "commit", "-q", "--allow-empty", "-m", "a change")
    return git(project, "rev-parse", "HEAD").strip()


def team(
    root: Path, files: Mapping[str, str], services: Iterable[str] = SERVICES
) -> Path:
    """A committed team project that holds `files`, and `tasks/` as a new one has it."""
    project = repository(root / "team")
    write_text(project / MAP, map_text([(name, url(name)) for name in services]))
    write_text(project / ".gitignore", IGNORE)
    write_text(project / "tasks" / ".gitkeep", "")
    for path, text in files.items():
        write_text(project / path, text)
    commit(project)
    return project


def published(project: Path, folder: Path) -> Path:
    """A clone of `project` in `folder`, whose `origin` is a bare repository beside it."""
    host = folder.parent / f"{folder.name}.git"
    git(project, "clone", "-q", "--bare", "--no-local", str(project), str(host))
    return clone(host, folder)


def plan(closed: int, total: int) -> str:
    """A `tasks.md` of `total` tasks, `closed` of them closed, in the kit's own template form."""
    text = TEMPLATE.read_text(encoding="utf-8").replace("\r\n", "\n")
    block = text[text.index("### Task 1:") : text.index("### Task 2:")]
    blocks = [
        block.replace("Task 1: {Title}", f"Task {at}: Title").replace(
            "**Status**: [ ] Not started",
            "**Status**: [x] Done" if at <= closed else "**Status**: [ ] Not started",
        )
        for at in range(1, total + 1)
    ]
    assert block.count("**Status**: [ ] Not started") == 1  # positive precondition
    return "# Tasks\n\n## Task List\n\n" + "".join(blocks)


# --- the command, and the page as a person reads it -----------------------------------------


def board(
    capsys: pytest.CaptureFixture[str], project: Path, *options: str, day: str = DAY
) -> Run:
    code = main(["board", "--page", "--project", str(project), "--date", day, *options])
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def in_a_process(
    project: Path, *options: str, driver: str = "", **settings: str
) -> subprocess.CompletedProcess[bytes]:
    """The command as its own process; `driver` is run in place of the module."""
    start = ["-c", driver] if driver else ["-m", "lemmi_ai_kit"]
    asked = ["board", "--page", "--project", str(project), "--date", DAY, *options]
    return subprocess.run(
        [sys.executable, "-B", *start, *asked],
        capture_output=True,
        env={**os.environ, **settings},
        timeout=120,
        check=False,
    )


@dataclass(frozen=True)
class Row:
    place: tuple[str, ...]  # the headings above it, `CLOSED` for the folded section
    slug: str
    cells: Mapping[str, str]


def cells_of(line: str) -> list[str]:
    parts = re.split(r"(?<!\\)\|", line)
    assert (parts[0], parts[-1]) == ("", ""), line
    return [part.strip() for part in parts[1:-1]]


def rows(page: str) -> list[Row]:
    """Every row of the tables of tasks, each with as many cells as its head."""
    found: list[Row] = []
    place: list[str] = []
    head: list[str] = []
    for line in page.splitlines():
        if line == "<details>":
            place = [CLOSED]
        if heading := re.fullmatch(r"(#{2,3}) (.*)", line):
            place = [*place[: len(heading[1]) - 2], heading[2]]
        if not line.startswith("|"):
            head = []
        elif not head:
            head = cells_of(line)
        elif head[0] == "Task" and not line.startswith("| ---"):
            cells = cells_of(line)
            assert len(cells) == len(head), line
            named = re.fullmatch(r"\[(.+)\]\(tasks/[A-Z]+-(.+)\.md\)", cells[0])
            assert named is not None and named[1] == named[2], cells[0]
            pairs = dict(zip(head, cells, strict=True))
            found.append(Row(tuple(place), named[1], pairs))
    return found


def open_rows(page: str) -> list[Row]:
    return [row for row in rows(page) if row.place != (CLOSED,)]


def closed_slugs(page: str) -> list[str]:
    return [row.slug for row in rows(page) if row.place == (CLOSED,)]


def places(page: str) -> list[tuple[str, ...]]:
    return list(dict.fromkeys(row.place for row in open_rows(page)))


def text_of(cell: str) -> str:
    """The text of a table cell that is one code span from end to end."""
    cell = cell.replace("\\|", "|")
    opening = re.match("`+", cell)
    assert opening is not None, cell
    inside = cell[opening.end() :]
    closing = next(
        run for run in re.finditer("`+", inside) if len(run[0]) == len(opening[0])
    )
    assert closing.end() == len(inside), f"the code span ends early: {cell}"
    text = inside[: closing.start()]
    if text.strip(" ") and text[0] == text[-1] == " ":
        text = text[1:-1]
    return text


@dataclass(frozen=True)
class Total:
    tasks: int
    incomplete: bool


def total(page: str) -> Total:
    (line,) = (line for line in page.splitlines() if line.startswith("**"))
    count = re.match(r"\*\*(\d+) (tasks?)\*\*", line)
    assert count is not None and (count[1] == "1") == (count[2] == "task"), line
    return Total(int(count[1]), "incomplete" in line)


def counts(run: Run) -> tuple[int, int, int]:
    """Tasks read, files without a header, files not readable, as the run says them."""
    (line,) = (line for line in run.err.splitlines() if line.startswith("tasks read:"))
    numbers = re.fullmatch(
        r"tasks read: (\d+), without a header: (\d+), not readable: (\d+)", line
    )
    assert numbers is not None, line
    return int(numbers[1]), int(numbers[2]), int(numbers[3])


def problems(run: Run) -> list[str]:
    return [line for line in run.err.splitlines() if line.startswith("problem: ")]


def unreadable(page: str) -> list[str]:
    """The lines of the page's list of files that are not readable."""
    _, _, after = page.partition("\n## Not readable\n")
    return [line for line in after.splitlines() if line.startswith("- ")]


def assert_named(run: Run, name: str, *said: str) -> None:
    """The file `name` is named with `said` on the page and on the error output, is in no table,
    and the total says that it is incomplete."""
    assert run.code == 1, run.err
    for lines in (unreadable(run.out), problems(run)):
        (line,) = (line for line in lines if f"`tasks/{name}`, line " in line)
        for words in said:
            assert words in line, line
    slug = name.partition("-")[2].removesuffix(".md")
    assert slug not in [row.slug for row in rows(run.out)]
    assert total(run.out).incomplete


def assert_not_built(run: Run, *said: str) -> None:
    assert (run.code, run.out) == (2, ""), run.err
    for words in said:
        assert words in run.err, run.err


def write_page(capsys: pytest.CaptureFixture[str], project: Path) -> bytes:
    run = board(capsys, project, "--write")
    assert run.code == 0, run.err
    return (project / PAGE).read_bytes()


# --- the header, and what needs the other files ---------------------------------------------

LIMITS = file("card-limits")


def without_its_last_rule(text: str) -> str:
    return text.replace("---\n\n", "\n")


BROKEN: Mapping[str, tuple[str, int, str]] = {
    "an unknown status": (task("doing"), 2, "`status` is `doing`"),
    "no status": (task().replace("status: ready\n", ""), 1, "no `status`"),
    "no services": (task(services=None), 1, "no `services`"),
    "in progress, no owner": (task("in-progress", owner=None), 2, "`owner`"),
    "done, no owner": (task("done", owner=""), 4, "`owner`"),
    "done, no day": (task("done", closed=None), 2, "`closed`"),
    "dropped, no day": (task("dropped", closed=""), 4, "`closed`"),
    "blocked by nothing": (task("blocked", depends_on=None), 2, "`depends-on`"),
    "open with a day": (task("in-progress", closed=DAY), 5, "`closed`"),
    "a service of no map": (task(services="[api, search]"), 3, "`search`"),
    "a quoted service": (task(services='["api"]'), 3, '`"api"`'),
    "a slug of no task": (task("blocked", depends_on="card-shop"), 4, "`card-shop`"),
    "a record of no task": (task(depends_on="card-shop"), 4, "`card-shop`"),
    "no login": (task("in-progress", owner="octo cat"), 4, "`octo cat`"),
    "no pull request": (
        task(pull_requests="https://example.test/a"),
        4,
        "example.test/a",
    ),
    "a field given twice": (task(owner="hubot\nowner: octocat"), 5, "`owner`"),
    "no closing line": (without_its_last_rule(task()), 1, "`---`"),
}


@pytest.mark.parametrize("broken", BROKEN)
def test_a_header_that_does_not_read_is_named_and_in_no_total(
    root: Path, capsys: pytest.CaptureFixture[str], broken: str
) -> None:
    """team-progress-and-docs#TC-16; the three good tasks stay three."""
    text, line, said = BROKEN[broken]
    run = board(capsys, team(root, {**GOOD, LIMITS: text}))
    assert_named(run, "FEATURE-card-limits.md", f"`, line {line}: ", said)
    assert total(run.out).tasks == len(rows(run.out)) == 3
    assert counts(run) == (3, 0, 1)


def test_a_service_name_that_may_hold_a_password_is_not_shown(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "made" + "up"
    services = f"[api, https://octocat:{secret},x@example.test]"
    run = board(capsys, team(root, {**GOOD, LIMITS: task(services=services)}))
    assert_named(run, "FEATURE-card-limits.md", "`services`", "not shown")
    assert secret not in run.out + run.err


@pytest.mark.parametrize(
    "waits",
    [
        {"card-limits": "card-limits"},
        {"card-limits": "card-shop", "card-shop": "card-limits"},
        {
            "card-limits": "card-shop",
            "card-shop": "[gift-cards, card-table]",
            "card-table": "card-limits",
        },
    ],
)
def test_blocked_tasks_that_wait_for_each_other_are_each_named(
    root: Path, capsys: pytest.CaptureFixture[str], waits: dict[str, str]
) -> None:
    """team-progress-and-docs#TC-20. The control: the same lines with one task in progress, whose
    `depends-on` is then a record and no wait."""
    files = {file(slug): task("blocked", depends_on=by) for slug, by in waits.items()}
    project = team(root, {**GOOD, **files})
    run = board(capsys, project)
    for slug in waits:
        assert_named(run, f"FEATURE-{slug}.md", *(f"`{other}`" for other in waits))
    assert (total(run.out).tasks, len(problems(run))) == (3, len(waits))
    record = task("in-progress", depends_on=waits["card-limits"])
    write_text(project / LIMITS, record)
    control = board(capsys, project)
    assert (control.code, problems(control)) == (0, []), control.err
    cells = {row.slug: row.cells["Waits for"] for row in rows(control.out)}
    assert cells["card-limits"] == "-"
    assert total(control.out) == Total(3 + len(waits), False)


def test_a_wait_for_a_slug_that_two_files_have_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-21; the two files themselves are tasks like any other."""
    both = ("TECH-refund-table.md", "BUG-refund-table.md")
    files = {f"tasks/{name}": task() for name in both}
    waiting = {file("gift-cards"): task("blocked", depends_on="refund-table")}
    project = team(root, {**files, **waiting})
    run = board(capsys, project)
    assert_named(run, "FEATURE-gift-cards.md", *(f"`{name}`" for name in both))
    assert total(run.out).tasks == 2
    # Nor is a circle claimed through one of the two, since nobody knows which one is meant.
    for name in both:
        write_text(project / "tasks" / name, task("blocked", depends_on="gift-cards"))
    run = board(capsys, project)
    assert (len(problems(run)), counts(run)) == (1, (2, 0, 1)), run.err


def test_a_wait_for_a_file_without_a_header_names_that_file(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The slug is right and the other file lacks its header, so the words for a wrong slug stay out. Both
    ways out work."""
    older = {"tasks/BUG-card-shop.md": "# The shop\n\nStatus: mostly done\n"}
    waiting = {LIMITS: task("blocked", depends_on="card-shop")}
    project = team(root, {**GOOD, **older, **waiting})
    run = board(capsys, project)
    said = ("`card-shop`", "`BUG-card-shop.md`", "has a header", "to fix, ")
    assert_named(run, "FEATURE-card-limits.md", *said)
    assert "no task has this slug" not in run.err
    assert counts(run) == (3, 1, 1)
    write_text(project / LIMITS, task("blocked", depends_on='"the card shop"'))
    assert board(capsys, project).code == 0
    write_text(project / LIMITS, waiting[LIMITS])
    write_text(project / "tasks" / "BUG-card-shop.md", task())
    run = board(capsys, project)
    assert (run.code, counts(run)) == (0, (5, 0, 0)), run.err


@pytest.mark.parametrize("options", [(), ("--ref", "HEAD")])
def test_a_task_that_waits_for_a_file_that_does_not_read_stays_on_the_page(
    root: Path, capsys: pytest.CaptureFixture[str], options: tuple[str, ...]
) -> None:
    """The file is there, so its slug is a task's. Only the broken file is a problem, and no circle is
    claimed over it, though its own line waits for one of the two."""
    waits = "[card-limits, card-table]"
    files = {
        **GOOD,
        LIMITS: task("blocked", services=None, depends_on="card-shop"),
        file("card-shop"): task("blocked", depends_on="card-limits"),
        file("card-table"): task("blocked", depends_on="card-shop"),
        file("card-colour"): task("blocked", depends_on=waits),
    }
    project = team(root, files)
    run = board(capsys, project, *options)
    assert_named(run, "FEATURE-card-limits.md", "no `services`")
    assert (run.code, len(problems(run)), counts(run)) == (1, 1, (6, 0, 1)), run.err
    assert total(run.out) == Total(6, True)
    cells = {row.slug: row.cells["Waits for"] for row in rows(run.out)}
    assert (cells["card-shop"], cells["card-colour"]) == (
        "`card-limits`",
        "`card-limits`, `card-table`",
    )
    # The control: once the file reads, the circle is there for everyone to see.
    write_text(project / LIMITS, task("blocked", depends_on="card-shop"))
    commit(project)
    run = board(capsys, project, *options)
    assert (run.code, counts(run)) == (1, (5, 0, 2)), run.err
    assert_named(run, "FEATURE-card-limits.md", "`card-shop`", "circle")


# --- files that cannot be read, and files that are no task ----------------------------------


def not_utf_8(path: Path) -> None:
    path.write_bytes(task(title="caf\u00e9").encode("latin-1"))


def no_read_right(path: Path) -> None:
    path.chmod(0)


def broken_link(path: Path) -> None:
    path.unlink()
    path.symlink_to("nowhere.md")


def link_to_a_good_task(path: Path) -> None:
    path.rename(path.with_name("kept.txt"))
    path.symlink_to("kept.txt")


@pytest.mark.parametrize(
    ("damage", "said"),
    [
        (not_utf_8, "UTF-8"),
        pytest.param(
            no_read_right,
            "PermissionError",
            marks=NOT_FOR_ROOT,
        ),
        (broken_link, "is a link"),
        (link_to_a_good_task, "is a link"),
    ],
)
def test_a_file_that_cannot_be_read_is_never_without_a_header(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[Path], None],
    said: str,
) -> None:
    """team-progress-and-docs#TC-22; a link is never followed, wherever it leads."""
    project = team(root, {**GOOD, LIMITS: task()})
    assert counts(board(capsys, project)) == (4, 0, 0)  # the control
    damage(project / LIMITS)
    waiting = task("blocked", depends_on="card-limits")
    write_text(project / file("card-shop"), waiting)
    run = board(capsys, project)
    assert_named(run, "FEATURE-card-limits.md", said, "to fix")
    assert "card-shop" in [row.slug for row in rows(run.out)]
    assert (counts(run), len(problems(run))) == ((4, 0, 1), 1), run.err


def test_files_without_a_header_are_counted_and_no_error(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-24, and a folder named like a Markdown file."""
    project = team(
        root,
        {
            file("online-payment"): task(),
            file("refund-table"): task(),
            "tasks/brief.md": "# A brief\n",
            "tasks/review.md": "---\ntitle: A review\n---\n\n# A review\n",
            "tasks/archive/FEATURE-gift-cards.md": task(),
            "tasks/FEATURE-card-shop.md/FEATURE-card-table.md": task(),
            "tasks/notes.txt": "status: doing\n",
        },
    )
    run = board(capsys, project)
    assert (run.code, counts(run)) == (0, (2, 2, 0)), run.err
    assert total(run.out) == Total(2, False)
    assert [row.slug for row in rows(run.out)] == ["online-payment", "refund-table"]
    assert "gift-cards" not in run.out and "card-" not in run.out


@pytest.mark.parametrize("options", [(), ("--check",), ("--ref", "HEAD")])
def test_a_header_below_the_first_line_is_named_in_a_note(
    root: Path, capsys: pytest.CaptureFixture[str], options: tuple[str, ...]
) -> None:
    """The file stays one without a header, and no other file gets the note."""
    lower = {LIMITS: "\n" + task("blocked", depends_on='"the bank"')}
    project = team(
        root, {**GOOD, **lower, "tasks/brief.md": "# A brief\n\n---\n\nText.\n"}
    )
    run = board(capsys, project, *options)
    assert (run.code, counts(run)) == (0, (3, 2, 0)), run.err
    (note,) = (line for line in run.err.splitlines() if line.startswith("note: "))
    assert note.startswith(f"note: `{LIMITS}`, line 2: "), note
    assert "below the first line" in note and "to fix, " in note, note
    # The way out works.
    write_text(project / LIMITS, lower[LIMITS].lstrip("\n"))
    commit(project)
    run = board(capsys, project, *options)
    assert (run.code, counts(run), "note: " in run.err) == (0, (4, 1, 0), False), (
        run.err
    )


def not_read_below(text: str) -> list[int]:
    """The number in each line that says how many files are in folders below `tasks/`."""
    form = r"In folders below `tasks/`, so not read: (\d+) files?\.?"
    found = (re.fullmatch(form, line) for line in text.splitlines())
    return [int(each[1]) for each in found if each]


def test_files_in_folders_below_tasks_are_counted_and_not_read(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """On the page and in the last line of the run, from a commit as on disk. A page without such a file
    says nothing about them."""
    project = team(root, {**GOOD, "tasks/pictures/one.png": "no text\n"})
    run = board(capsys, project)
    assert not_read_below(run.out) == not_read_below(run.err) == []
    for path in ("tasks/api/FEATURE-card-limits.md", "tasks/api/old/notes.MD"):
        write_text(project / path, task("blocked", depends_on='"the bank"'))
    commit(project)
    run = board(capsys, project)
    assert (run.code, counts(run)) == (0, (3, 0, 0)), run.err
    assert total(run.out) == Total(3, False)
    assert "card-limits" not in run.out + run.err
    assert not_read_below(run.out) == not_read_below(run.err) == [2]
    assert not_read_below(run.err.splitlines()[-1]) == [2]
    assert board(capsys, project, "--ref", "HEAD") == run
    assert not_read_below(board(capsys, project, "--check").err) == [2]
    # A repository of its own is no part of the project's commits, and a link is not followed.
    git(project, "init", "-q", "tasks/other")
    write_text(project / "tasks" / "other" / "one.md", "one\n")
    assert board(capsys, project) == run


@pytest.mark.skipif(os.name == "nt", reason="a link needs a right of its own there")
def test_a_link_below_tasks_is_counted_by_its_name_and_never_followed(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, {**GOOD, "tasks/api/one.md": "one\n", "docs/a.md": "a\n"})
    (project / "tasks" / "api" / "again").symlink_to("..", target_is_directory=True)
    (project / "tasks" / "api" / "docs.md").symlink_to("../../docs")
    (project / "tasks" / "api" / "loop.md").symlink_to("loop.md")
    commit(project)
    run = board(capsys, project)
    assert not_read_below(run.out) == [3]
    assert board(capsys, project, "--ref", "HEAD") == run


def test_a_header_typed_with_capitals_is_named_with_the_spelling_to_write(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-155, where the author meets it: on the page and on the error output,
    each time beside the line to change."""
    typed = "---\nStatus: ready\nServices: [api]\n---\n\n# A title\n"
    project = team(root, {**GOOD, LIMITS: typed})
    run = board(capsys, project)
    assert (run.code, counts(run)) == (1, (3, 0, 1)), run.err
    assert total(run.out) == Total(3, True)
    for lines in (unreadable(run.out), problems(run)):
        status, services = lines
        for line, name, at in ((status, "Status", 2), (services, "Services", 3)):
            assert f"`{LIMITS}`, line {at}" in line, line
            assert f"`{name}`" in line and f"write `{name.lower()}`" in line, line


def test_a_misspelt_field_is_a_note_and_the_task_counts(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, {**GOOD, LIMITS: task(ownr="octocat")})
    page, checked = board(capsys, project), board(capsys, project, "--check")
    assert (page.code, total(page.out)) == (0, Total(4, False)), page.err
    (note,) = (line for line in page.err.splitlines() if line.startswith("note: "))
    assert "`tasks/FEATURE-card-limits.md`" in note and "`ownr`" in note, note
    assert (checked.code, checked.err) == (0, page.err)


# --- the shape and the order ----------------------------------------------------------------


@pytest.mark.parametrize("count", [1, 10, 20, 21, 50, 100, 101, 200])
def test_the_shape_follows_the_number_of_open_tasks(
    root: Path, capsys: pytest.CaptureFixture[str], count: int
) -> None:
    """team-progress-and-docs#TC-25; the five closed tasks do not count."""
    closed = {file(f"old-{at}"): task("done") for at in range(5)}
    run = board(capsys, team(root, {**many(count), **closed}))
    groups = [LABELS[status] for status in OPEN]
    expected = [(group,) for group in groups]
    if count <= 20:
        expected = [("Open tasks",)]
    elif count > 100:
        names = sorted(SERVICES)
        expected = [(f"Service `{name}`", group) for name in names for group in groups]
    assert (run.code, places(run.out)) == (0, expected), run.err
    assert total(run.out) == Total(count + 5, False)
    assert len(open_rows(run.out)) == count
    assert len(closed_slugs(run.out)) == 5


@pytest.mark.parametrize("filling", [0, 21, 101])
def test_the_order_is_status_then_first_service_then_slug(
    root: Path, capsys: pytest.CaptureFixture[str], filling: int
) -> None:
    """team-progress-and-docs#TC-26, in each shape; the file names sort another way."""
    planted = [
        ("TECH", "b-one", "in-progress", "[api]"),
        ("FEATURE", "b-two", "in-progress", "[api, web]"),  # ordered by its first alone
        ("BUG", "c-two", "in-progress", "[api]"),
        ("FEATURE", "a-three", "in-progress", "[web, api]"),
        ("TECH", "a-four", "blocked", "[api]"),
        ("BUG", "z-five", "ready", "[api]"),
        ("FEATURE", "a-six", "ready", "[web]"),
        ("FEATURE", "a-seven", "ready", "[]"),
        ("BUG", "a-eight", "idea", "[api]"),
    ]
    files = {
        f"tasks/{prefix}-{slug}.md": task(status, services=services)
        for prefix, slug, status, services in reversed(planted)
    }
    more = {file(f"x-{at:03}"): task("idea", services="[web]") for at in range(filling)}
    run = board(capsys, team(root, {**files, **more}))
    own = [row for row in open_rows(run.out) if not row.slug.startswith("x-")]
    if filling < 100:
        assert [row.slug for row in own] == [slug for _, slug, _, _ in planted]
        return
    api = [row.slug for row in own if row.place[0] == "Service `api`"]
    assert api == ["b-one", "b-two", "c-two", "a-three", "a-four", "z-five", "a-eight"]


def test_a_new_team_project_has_a_page_with_no_task(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-27, from the files and from the commit."""
    project = team(root, {})
    for options in ((), ("--ref", "HEAD")):
        run = board(capsys, project, *options)
        assert (run.code, counts(run)) == (0, (0, 0, 0)), run.err
        assert (total(run.out), rows(run.out)) == (Total(0, False), [])


@pytest.mark.parametrize("filling", [0, 21, 101])
def test_a_closed_task_leaves_the_page_after_14_days_and_stays_in_the_total(
    root: Path, capsys: pytest.CaptureFixture[str], filling: int
) -> None:
    """team-progress-and-docs#TC-28; a task closed after the day asked for is listed too."""
    closed = {
        file("day-3"): task("done", closed=ago(3)),
        file("day-14"): task("dropped", closed=ago(14)),
        file("day-15"): task("done", closed=ago(15)),
        file("day-15-too"): task("dropped", closed=ago(15)),
        file("day-after"): task("done", closed=ago(-1)),
    }
    run = board(capsys, team(root, {**many(filling), **closed}))
    assert run.code == 0, run.err
    assert sorted(closed_slugs(run.out)) == ["day-14", "day-3", "day-after"]
    assert total(run.out) == Total(filling + 5, False)
    assert run.out.count("<details>") == run.out.count("</details>") == 1
    assert run.out.endswith("</details>\n")
    assert "day-15" not in run.out


# --- the progress of a spec -----------------------------------------------------------------


def spec_cells(page: str) -> dict[str, str]:
    return {row.slug: row.cells["Spec tasks closed"] for row in rows(page)}


def test_a_task_with_a_spec_shows_how_many_of_its_tasks_are_closed(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-29; a spec that has no `tasks.md` yet is no error."""
    files = {
        **GOOD,
        ".specs/online-payment/tasks.md": plan(4, 9),
        ".specs/refund-table/requirements.md": "# Requirements\n",
    }
    run = board(capsys, team(root, files))
    assert run.code == 0, run.err
    cells = spec_cells(run.out)
    assert cells.pop("online-payment") == "4 of 9"
    assert set(cells.values()) == {"-"}


def two_statuses_the_board_does_not_read(path: Path) -> None:
    write_text(path, plan(4, 9).replace(": [x] Done", ": Done", 2))


def link_to_a_good_plan(path: Path) -> None:
    write_text(path.with_name("kept.md"), plan(4, 9))
    path.unlink()
    path.symlink_to("kept.md")


def folder_that_is_a_link(path: Path) -> None:
    path.parent.rename(path.parent.with_name("kept"))
    path.parent.symlink_to("kept", target_is_directory=True)


@pytest.mark.parametrize(
    ("damage", "problems_said"),
    [
        (two_statuses_the_board_does_not_read, 2),
        (link_to_a_good_plan, 1),
        (folder_that_is_a_link, 1),
    ],
)
def test_a_spec_that_does_not_read_is_said_and_gives_no_number(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[Path], None],
    problems_said: int,
) -> None:
    """team-progress-and-docs#TC-30; the task itself counts, and the commit says the same."""
    path = ".specs/online-payment/tasks.md"
    project = team(root, {**GOOD, path: plan(4, 9)})
    assert spec_cells(board(capsys, project).out)["online-payment"] == "4 of 9"
    damage(project / path)
    commit(project)
    run = board(capsys, project)
    assert run.code == 1, run.err
    assert spec_cells(run.out)["online-payment"] == "spec not readable"
    assert total(run.out) == Total(3, False)
    assert len(problems(run)) == problems_said
    assert all(".specs/online-payment" in line for line in problems(run))
    linked = damage is not two_statuses_the_board_does_not_read
    assert ("put the spec itself here" in run.err) is linked
    assert board(capsys, project, "--ref", "HEAD") == run


def test_the_spec_of_a_task_that_left_the_page_is_not_read(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = {
        file("online-payment"): task("done", closed=ago(14)),
        ".specs/online-payment/tasks.md": "no plan\n",
    }
    project = team(root, files)
    assert board(capsys, project).code == 1
    run = board(capsys, project, day=ago(-1))
    assert (run.code, problems(run), rows(run.out)) == (0, [], []), run.err


# --- the numbers and the cells ----------------------------------------------------------------

# A task in each status, and a file of each other kind. What the page must say of them is written out
# below by hand: it is never worked out from the page or from the code.
PLANTED = {
    "tasks/TECH-online-payment.md": task(
        "in-progress", "Online payment", services="[web, api]", owner="octocat"
    ),
    "tasks/BUG-refund-table.md": task(
        "blocked",
        "Refund table",
        services="[web]",
        owner="hubot",
        depends_on='[online-payment, "the client\'s answer"]',
    ),
    file("gift-cards"): task("ready", "Gift cards", services="[billing]"),
    file("card-limits"): task("idea", "Card limits", services="[]"),
    "tasks/BUG-card-colour.md": task(
        "done", "Card colour", services="[api, web]", owner="hubot", closed="2026-12-21"
    ),
    file("new-form"): task(
        "dropped", "New form", services="[billing]", closed="2026-12-23"
    ),
    "tasks/TECH-old-form.md": task("dropped", "Old form", closed="2026-12-04"),
    file("card-shop"): task("doing", owner="octo cat"),
    "tasks/brief.md": "# A brief\n",
    "tasks/NOTES.MD": "# Notes\n",
    ".specs/online-payment/tasks.md": plan(1, 2),
    ".specs/card-colour/tasks.md": plan(2, 2),
}
ONLINE = ("[online-payment](tasks/TECH-online-payment.md)", "`Online payment`")
REFUND = ("[refund-table](tasks/BUG-refund-table.md)", "`Refund table`")
GIFTS = ("[gift-cards](tasks/FEATURE-gift-cards.md)", "`Gift cards`")
LIMITED_CARDS = ("[card-limits](tasks/FEATURE-card-limits.md)", "`Card limits`")
OPEN_ROWS = {
    "In progress": (*ONLINE, DAY, "`web`, `api`", "`octocat`", "-", "1 of 2"),
    "Blocked": (
        *(*REFUND, DAY, "`web`", "`hubot`"),
        *("`online-payment`, `the client's answer`", "-"),
    ),
    "Ready": (*GIFTS, DAY, "`billing`", "-", "-", "-"),
    "Idea": (*LIMITED_CARDS, DAY, "team project", "-", "-", "-"),
}
CLOSED_ROWS = [
    "| [card-colour](tasks/BUG-card-colour.md) | `Card colour` | Done | 2026-12-21 "
    "| `api`, `web` | `hubot` | 2 of 2 |",
    "| [new-form](tasks/FEATURE-new-form.md) | `New form` | Dropped | 2026-12-23 "
    "| `billing` | - | - |",
]


def linked_lines(page: str) -> dict[str, list[str]]:
    """The lines of tables that begin with a link, below the headings they stand under."""
    found: dict[str, list[str]] = {}
    place = ["", ""]
    for line in page.splitlines():
        if line == "<details>":
            place = [CLOSED, ""]
        if heading := re.fullmatch(r"(#{2,3}) (.*)", line):
            level = len(heading[1]) - 2
            place = [*place[:level], heading[2], ""][:2]
        if line.startswith("| ["):
            found.setdefault("/".join(filter(None, place)), []).append(line)
    return found


@pytest.mark.parametrize("filling", [0, 30, 110])
def test_the_page_says_the_numbers_and_the_cells_of_the_files(
    root: Path, capsys: pytest.CaptureFixture[str], filling: int
) -> None:
    """In each of the three shapes; the filling is ready tasks of one service."""
    named = [f"task-{at:03}" for at in range(filling)]
    more = {file(slug): task(title="More", services="[billing]") for slug in named}
    project = team(root, {**PLANTED, **more}, (*SERVICES, "idle"))
    run = board(capsys, project)
    assert (run.code, counts(run)) == (1, (7 + filling, 2, 1)), run.err
    lines = run.out.splitlines()
    (said,) = (line for line in lines if line.startswith("**"))
    assert said == (
        f"**{7 + filling} tasks**: {4 + filling} open, 3 closed. The total is incomplete: 1 file "
        "not readable, listed below."
    )
    head = lines.index("| In progress | Blocked | Ready | Idea | Done | Dropped |")
    assert lines[head + 2] == f"| 1 | 1 | {1 + filling} | 1 | 1 | 2 |"
    assert "Without a header, so not counted: 2 files." in lines
    assert "<summary>Closed in the last 14 days: 2</summary>" in lines
    bad = [line.partition(": ") for line in unreadable(run.out)]
    at = "- `tasks/FEATURE-card-shop.md`, line"
    assert [(where, text_of(text)[:8]) for where, _, text in bad] == [
        (f"{at} 2", "`status`"),
        (f"{at} 4", "`owner` "),
    ]

    def row(status: str) -> str:
        return "| " + " | ".join(OPEN_ROWS[status]) + " |"

    fill = [
        f"| [{slug}](tasks/FEATURE-{slug}.md) | `More` | {DAY} | `billing` | - | - | - |"
        for slug in named
    ]
    ready = [row("Ready"), *fill]
    if filling == 0:
        expected = {
            "Open tasks": [
                "| " + " | ".join([*cells[:2], status, *cells[2:]]) + " |"
                for status, cells in OPEN_ROWS.items()
            ]
        }
    elif filling == 30:
        expected = {status: [row(status)] for status in OPEN_ROWS} | {"Ready": ready}
    else:
        expected = {
            "": [
                "| [`api`](#tasks-1) | 1 | 1 | 0 | 0 | 0 |",
                "| [`billing`](#tasks-2) | 111 | 0 | 0 | 111 | 0 |",
                "| [`web`](#tasks-4) | 2 | 1 | 1 | 0 | 0 |",
                "| [Team project](#tasks-5) | 1 | 0 | 0 | 0 | 1 |",
            ],
            "Service `api`/In progress": [row("In progress")],
            "Service `billing`/Ready": ready,
            "Service `web`/In progress": [row("In progress")],
            "Service `web`/Blocked": [row("Blocked")],
            "Team project/Idea": [row("Idea")],
        }
        assert "No open task: `idle`." in lines
    assert linked_lines(run.out) == {**expected, CLOSED: CLOSED_ROWS}
    assert board(capsys, project, "--ref", "HEAD") == run


def test_two_services_whose_names_print_alike_each_keep_their_tasks(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    services = ("api", "api\u200b", "web")
    run = board(capsys, team(root, many(120, services), services))
    assert run.code == 0, run.err
    assert sorted(row.slug for row in open_rows(run.out)) == [
        f"task-{at:03}" for at in range(120)
    ]


@pytest.mark.parametrize(
    ("closed", "noted"), [(ago(-1), False), (ago(-2), True), ("2062-12-24", True)]
)
def test_a_closing_day_to_come_is_listed_and_noted_after_one_day(
    root: Path, capsys: pytest.CaptureFixture[str], closed: str, noted: bool
) -> None:
    """One day is let pass: it may be tomorrow already where another member lives."""
    project = team(root, {**GOOD, LIMITS: task("done", closed=closed)})
    for options in ((), ("--check",)):
        run = board(capsys, project, *options)
        notes = [line for line in run.err.splitlines() if line.startswith("note: ")]
        assert (run.code, counts(run), len(notes)) == (0, (4, 0, 0), noted), run.err
        assert all(LIMITS in note and closed in note for note in notes), notes
    assert closed_slugs(board(capsys, project).out) == ["card-limits"]


# --- a section per service ------------------------------------------------------------------


def linked(page: str) -> dict[str, str]:
    """Each heading that a link of the page leads to, with the text of that link."""
    links = re.findall(r"\| \[([^\n]*?)\]\(#([a-z0-9-]+)\) \|", page)
    anchors = re.findall(r'<a name="([a-z0-9-]+)"></a>\n\n## (.*)\n', page)
    targets = dict(anchors)
    assert len(targets) == len(anchors) == page.count("<a name="), "an anchor twice"
    assert set(targets) == {anchor for _, anchor in links}
    return {targets[anchor]: text for text, anchor in links}


def test_a_task_of_several_services_or_of_none_is_counted_once(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-31"""
    files = many(99, ("api", "web"))
    files[file("both")] = task(services="[api, web]")
    files[file("none")] = task(services="[]")
    run = board(capsys, team(root, files))
    assert (run.code, total(run.out)) == (0, Total(101, False)), run.err
    where = {
        slug: [row.place[0] for row in open_rows(run.out) if row.slug == slug]
        for slug in ("both", "none")
    }
    assert where == {
        "both": ["Service `api`", "Service `web`"],
        "none": ["Team project"],
    }
    assert len(open_rows(run.out)) == 102
    assert set(linked(run.out)) == {"Service `api`", "Service `web`", "Team project"}


def test_the_first_40_lines_hold_all_totals_and_the_way_to_each_service(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-133"""
    services = ("api", "web", "billing", "search", "mail")
    files = many(200, services)
    run = board(capsys, team(root, files, services))
    first = "\n".join(run.out.splitlines()[:40])
    assert (run.code, total(first)) == (0, Total(200, False)), run.err
    tables = [cells_of(line) for line in first.splitlines() if line.startswith("|")]
    assert ["50", "50", "50", "50", "0", "0"] in tables, first
    for name in services:
        (line,) = (cells for cells in tables if cells[0].startswith(f"[`{name}`]"))
        assert line[1:] == ["40", "10", "10", "10", "10"], first
    assert set(linked(run.out)) == {f"Service `{name}`" for name in services}
    assert first.count("](#") == len(services)
    slugs = {path.removeprefix("tasks/FEATURE-").removesuffix(".md") for path in files}
    assert {row.slug for row in open_rows(run.out)} == slugs and len(slugs) == 200


def test_services_whose_headings_would_get_one_link_each_get_their_own(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A host makes one link of `api.v1` and `apiv1`, and one of `Api` and `api`."""
    services = ("api.v1", "apiv1", "Api", "api", "in-progress", "tasks-1", "idle")
    files = many(120, services[:-1])
    run = board(capsys, team(root, files, services))
    assert run.code == 0, run.err
    found = linked(run.out)
    assert found == {f"Service `{name}`": f"`{name}`" for name in services[:-1]}
    # A service with no open task has no section, and the page says that it has none.
    (idle,) = (line for line in run.out.splitlines() if "`idle`" in line)
    assert not idle.startswith("|"), idle


# --- text from a file stays text ------------------------------------------------------------

HOSTILE = (
    "a pipe | in it",
    "an escaped \\| pipe",
    "one ` backtick",
    "two `` backticks",
    "one ` and two `` backticks",
    "`code` at the start",
    "at the end `code`",
    "`all code`",
    "three ``` backticks",
    "<img src=x>",
    "[a](https://example.test)",
    "@octocat",
    "https://example.test",
    "<!-- a comment",
    "</details>",
    "a backslash at the end \\",
)


@pytest.mark.parametrize("filling", [0, 21, 101])
def test_a_title_or_a_wait_adds_no_cell_link_or_markup(
    root: Path, capsys: pytest.CaptureFixture[str], filling: int
) -> None:
    """team-progress-and-docs#TC-32, in each shape: `text_of` reads each as one code span."""
    waits = '[title-00, "yes | no, from the client"]'
    files = {
        file(f"title-{at:02}"): task(title=title) for at, title in enumerate(HOSTILE)
    }
    files[file("refund-table")] = task("blocked", depends_on=waits)
    more = {file(f"x-{at:03}"): task("idea") for at in range(filling)}
    run = board(capsys, team(root, {**files, **more}))
    assert run.code == 0, run.err
    cells = {row.slug: row.cells for row in open_rows(run.out)}
    assert len(open_rows(run.out)) == len(files) + filling
    for at, title in enumerate(HOSTILE):
        assert text_of(cells[f"title-{at:02}"]["Title"]) == title
    shown = cells["refund-table"]["Waits for"]
    assert shown == "`title-00`, `yes \\| no, from the client`"
    assert text_of("`` a`b ``") == "a`b"  # the reader itself


@pytest.mark.parametrize("written", [False, True])
def test_letters_outside_ascii_stay_and_control_characters_go(
    root: Path, written: bool
) -> None:
    """team-progress-and-docs#TC-33, as its own process under an ASCII locale."""
    titles = {
        "one": "\u041e\u043f\u043b\u0430\u0442\u0430 \u043a\u0430\u0440\u0442\u043a\u043e\u044e",
        "two": "\u30aa\u30f3\u30e9\u30a4\u30f3\u3000\u6c7a\u6e08",
        "three": "red \x1b[31malert\u202e\u2066\u2028\x85\x9b",
        "four": "pay\u200b\u200e\u200f\u2060\ufeff\u00adment",
        "six": "\u200b",
        "five": "\u0915\u094d\u200d\u0937 \u0646\u0627\u0645\u0647\u200c\u0627\u06cc",
    }
    project = team(root, {file(slug): task(title=t) for slug, t in titles.items()})
    settings = {"LC_ALL": "C", "PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0"}
    done = in_a_process(project, *(["--write"] if written else []), **settings)
    assert done.returncode == 0, done.stderr
    content = (project / PAGE).read_bytes() if written else done.stdout
    cells = {
        row.slug: text_of(row.cells["Title"]) for row in rows(content.decode("utf-8"))
    }
    cleaned = {"three": "red [31malert", "four": "payment", "six": " "}
    assert cells == {**titles, **cleaned}


@pytest.mark.skipif(
    sys.platform == "win32", reason="Windows allows no file of this name"
)
def test_a_hostile_file_name_is_code_on_the_page_and_in_the_messages(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One that git quotes, with a line break, a backtick, a link, markup and a direction mark."""
    name = "\u041d\u043e\u0442\u0430\n`[a](b) <b> | \u202e.md"
    files = {
        **GOOD,
        f"tasks/{name}": task(ownr="x"),
        'tasks/a "quoted" name.md': "text\n",
    }
    project = team(root, files)
    for options in ((), ("--ref", "HEAD")):
        run = board(capsys, project, *options)
        assert (run.code, counts(run)) == (1, (3, 1, 1)), run.err
        shown = "``tasks/\u041d\u043e\u0442\u0430`[a](b) <b> | .md``"
        (line,) = unreadable(run.out)
        assert line.startswith(f"- {shown}, line 1: "), line
        assert "\u202e" not in run.out + run.err
        notes = [line for line in run.err.splitlines() if line.startswith("note: ")]
        assert len(notes) == 1 and "\u041d\u043e\u0442\u0430`[a]" in notes[0], notes


def test_a_task_without_a_heading_shows_its_slug_as_its_title(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-34"""
    text = task().replace("# A title\n", "Only text.\n")
    run = board(capsys, team(root, {file("online-payment"): text}))
    ((_, _, cells),) = ((row.place, row.slug, row.cells) for row in rows(run.out))
    assert (run.code, cells["Title"]) == (0, "`online-payment`"), run.err


# --- the default branch, a commit, and the files on disk ------------------------------------


@pytest.mark.parametrize(
    "state", [first_push, fetched_by_a_git_that_does_not_set_it, renamed_on_the_host]
)
def test_a_default_branch_that_is_not_known_prints_no_page_and_its_way_out_works(
    root: Path, capsys: pytest.CaptureFixture[str], state: Callable[[Path], Team]
) -> None:
    """team-progress-and-docs#TC-10"""
    known = state(root)
    write_text(known.project / ".gitignore", IGNORE)
    write_text(known.project / file("online-payment"), task())
    commit(known.project)
    branch = git(known.host, "symbolic-ref", "--short", "HEAD").strip()
    host = git(known.project, "remote", "get-url", "origin").strip()
    if state is not renamed_on_the_host:
        branch = "main"
    git(known.project, "push", "-q", host, f"HEAD:{branch}")
    run = board(capsys, known.project, "--ref", "default")
    assert_not_built(run, SET_HEAD, str(known.project))
    fetch_and_set_head(known.project)
    run = board(capsys, known.project, "--ref", "default")
    assert (run.code, total(run.out)) == (0, Total(1, False)), run.err


def test_printing_the_default_branch_ignores_the_checkout_and_changes_nothing(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-35"""
    first = team(root, {LIMITS: task("in-progress")})
    project = published(first, root / "member")
    git(project, "switch", "-q", "-c", "other")
    write_text(project / LIMITS, task("idea"))
    commit(project)
    write_text(project / LIMITS, task("done"))
    before = snapshot(project)
    run = board(capsys, project, "--ref", "default")
    assert snapshot(project) == before
    assert run.code == 0, run.err
    assert [row.cells["Status"] for row in rows(run.out)] == ["In progress"]
    assert git(project, "rev-parse", "origin/main").strip() in run.out
    assert "uncommitted" not in run.out
    assert closed_slugs(board(capsys, project).out) == ["card-limits"]  # the control
    assert snapshot(project) == before


def test_a_commit_gives_the_bytes_that_its_files_on_disk_give(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One reader: links, folders, broken files and specs read the same from a commit."""
    files = {
        **many(101),
        LIMITS: task("doing"),
        file("card-shop"): task(services="[search]"),
        file("day-3"): task("done"),
        "tasks/FEATURE-folder.md/note.md": task(),
        "tasks/brief.md": "# A brief\n",
        ".specs/task-000/tasks.md": plan(4, 9),
        ".specs/task-001/tasks.md": "no plan\n",
        ".specs/task-002/design.md": "# Design\n",
    }
    project = team(root, files)
    (project / file("linked")).symlink_to("brief.md")
    held = commit(project)
    run = board(capsys, project)
    assert (run.code, counts(run), len(problems(run))) == (1, (102, 1, 3), 4), run.err
    for ref in ("HEAD", "main", held, held[:12]):
        assert board(capsys, project, "--ref", ref) == run
    write_text(project / file("task-000"), task("done"))
    commit(project)
    assert board(capsys, project, "--ref", "HEAD~1") == run
    assert board(capsys, project, "--ref", "HEAD").out != run.out  # the control


def staged_entry(project: Path, mode: str, held: str, path: str) -> None:
    """Puts `path` into the index alone, so a disk that cannot hold it is not asked."""
    git(project, "update-index", "--add", "--cacheinfo", f"{mode},{held},{path}")


def test_a_repository_inside_a_commit_is_no_file_and_no_spec(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, GOOD)
    held = git(project, "rev-parse", "HEAD").strip()
    for path in ("tasks/FEATURE-folder.md", ".specs/gift-cards"):
        staged_entry(project, "160000", held, path)
    git(project, "commit", "-q", "-m", "two repositories inside this one")
    run = board(capsys, project, "--ref", "HEAD")
    assert (run.code, counts(run)) == (0, (3, 0, 0)), run.err
    for path in ("tasks/FEATURE-folder.md", ".specs/gift-cards"):
        (project / path).mkdir(parents=True)  # as a clone without them has it
    assert board(capsys, project) == run


def test_two_files_of_a_commit_that_this_disk_holds_as_one_are_never_one_task_less(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, GOOD)
    held = git(project, "rev-parse", f"HEAD:{file('gift-cards')}").strip()
    staged_entry(project, "100644", held, "tasks/feature-gift-cards.md")
    git(project, "commit", "-q", "-m", "a name in small letters")
    run = board(capsys, project, "--ref", "HEAD")
    if (project / "TASKS").exists():
        assert_not_built(run, "gift-cards.md", "rename one of the two")
    else:
        assert (run.code, counts(run)) == (1, (3, 0, 1)), run.err


def test_a_commit_with_only_a_folder_in_tasks_has_no_task_as_on_disk(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, {"tasks/archive/FEATURE-gift-cards.md": task()})
    (project / "tasks" / ".gitkeep").unlink()
    commit(project)
    run = board(capsys, project, "--ref", "HEAD")
    assert (run.code, counts(run)) == (0, (0, 0, 0)), run.err
    assert run == board(capsys, project)


def test_a_commit_is_checked_against_its_own_team_map(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, {file("find"): task(services="[search]")}, ("api", "search"))
    write_text(project / MAP, map_text([("api", url("api"))]))
    assert board(capsys, project).code == 1  # the control
    run = board(capsys, project, "--ref", "HEAD")
    assert (run.code, total(run.out)) == (0, Total(1, False)), run.err


API_MAP = map_text([("api", url("api"))])
BAD_MAPS: Mapping[str, str] = {
    **{
        name: map_text([("api", url("api")), (name, url("web"))])
        for name in ("..", ".", "../api", "/srv/api", "api/../../web")
    },
    "no Spec location line": map_text([("api", url("api"))], location=""),
    "two maps": f"{API_MAP}\n{API_MAP}",
}


@pytest.mark.parametrize("bad", BAD_MAPS)
def test_a_map_that_is_refused_on_disk_is_refused_in_a_commit_in_the_same_words(
    root: Path, capsys: pytest.CaptureFixture[str], bad: str
) -> None:
    project = team(root, GOOD)
    write_text(project / MAP, BAD_MAPS[bad])
    held = commit(project)
    on_disk = board(capsys, project)
    assert_not_built(on_disk, ".ai/team-map.md:")
    write_text(project / MAP, API_MAP)
    assert board(capsys, project).code == 0  # the control
    in_commit = board(capsys, project, "--ref", "HEAD")
    assert_not_built(in_commit)
    said = "could not measure: "
    named = f"{said}in the commit {held}, "
    assert in_commit.err == on_disk.err.replace(said, named, 1)


def test_a_commit_that_keeps_its_map_in_the_rules_file_is_read(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The old layout, with the map file on disk only."""
    project = team(root, GOOD)
    (project / MAP).unlink()
    write_text(project / "AGENTS.md", f"# Rules\n\n{map_text([('api', url('api'))])}")
    commit(project)
    on_disk = board(capsys, project)
    write_text(project / MAP, API_MAP)
    run = board(capsys, project, "--ref", "HEAD")
    assert (run.code, counts(run)) == (0, (3, 0, 0)), run.err
    assert run == on_disk


@pytest.mark.parametrize(
    "ref", ["nowhere", "", "--all", "--since=yesterday", "HEAD:tasks", "f" * 40]
)
def test_a_ref_that_names_no_commit_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], ref: str
) -> None:
    run = board(capsys, team(root, GOOD), f"--ref={ref}")
    assert_not_built(run, "names no commit")


def test_a_message_that_no_page_was_built_holds_no_character_that_turns_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = board(capsys, team(root, GOOD), "--ref", "no\u202ewhere")
    assert_not_built(run, "nowhere names no commit")


def edited(project: Path) -> None:
    write_text(project / LIMITS, task("idea"))


def never_added(project: Path) -> None:
    write_text(project / file("new"), task())


def ignored(project: Path) -> None:
    write_text(project / ".gitignore", IGNORE + "/tasks/FEATURE-new.md\n")
    commit(project)
    never_added(project)


def in_an_ignored_folder(project: Path) -> None:
    write_text(project / ".gitignore", IGNORE.replace("!/tasks/\n", ""))
    commit(project)
    never_added(project)


def staged(project: Path) -> None:
    edited(project)
    git(project, "add", "-A")


def deleted(project: Path) -> None:
    (project / LIMITS).unlink()


def hidden_from_git(project: Path) -> None:
    git(project, "update-index", "--assume-unchanged", LIMITS)
    edited(project)


def spec_edited(project: Path) -> None:
    write_text(project / ".specs" / "card-limits" / "tasks.md", plan(5, 9))


def map_edited(project: Path) -> None:
    rows = [(name, url(name)) for name in (*SERVICES, "search")]
    write_text(project / MAP, map_text(rows))


@pytest.mark.parametrize(
    "change",
    [
        edited,
        never_added,
        ignored,
        in_an_ignored_folder,
        staged,
        deleted,
        hidden_from_git,
        spec_edited,
        map_edited,
    ],
)
def test_the_page_says_what_it_was_built_from(
    root: Path, capsys: pytest.CaptureFixture[str], change: Callable[[Path], None]
) -> None:
    """team-progress-and-docs#TC-37: (b), (c) and (d), each beside (a), all committed. A change of
    a file that the page does not read is no change of the page."""
    unread = ("README.md", "tasks/notes.txt", ".specs/other/tasks.md")
    files = {**GOOD, LIMITS: task(), ".specs/card-limits/tasks.md": plan(4, 9)}
    project = team(root, {**files, **dict.fromkeys(unread, "old\n")})
    for path in unread:
        write_text(project / path, "changed\n")
    write_text(project / "tasks" / "more.txt", "new\n")
    (project / LIMITS).touch()
    run = board(capsys, project)
    held = git(project, "rev-parse", "HEAD").strip()
    assert held in run.out and DAY in run.out and "Nobody edits" in run.out
    assert "plus uncommitted changes" not in run.out
    change(project)
    run = board(capsys, project)
    held = git(project, "rev-parse", "HEAD").strip()
    assert held in run.out and DAY in run.out and "Nobody edits" in run.out
    assert "plus uncommitted changes" in run.out
    assert "uncommitted" not in board(capsys, project, "--ref", "HEAD").out


@contextmanager
def not_readable(*folders: Path, mode: int = 0) -> Generator[None]:
    """Nobody may read `folders` until the end, when each has its rights back and can be removed."""
    try:
        for folder in folders:
            folder.chmod(mode)
        yield
    finally:
        for folder in folders:
            folder.chmod(0o755)


def assert_folders_named(run: Run, files: str, bad: str, *folders: str) -> None:
    """Each of `folders`, and no other, is named with its fix on the page and on the error output, and
    each place that says how many files are in folders below `tasks/` says that `files` is not all."""
    assert run.code == 1, run.err
    for lines in (unreadable(run.out), problems(run)):
        for line, folder in zip(lines, folders, strict=True):
            assert f"`tasks/{folder}`: `the folder could not be read (" in line, line
            assert "PermissionError" in line and "to fix, " in line, line
    count = f"In folders below `tasks/`, so not read: {files}. "
    count += f"This count is incomplete: {bad} not readable"
    assert f"{count}." in run.out.splitlines(), run.out
    assert run.err.splitlines()[-1] == count, run.err


@NOT_FOR_ROOT
@pytest.mark.parametrize("mode", [0o000, 0o444, 0o333])
def test_a_folder_below_tasks_that_is_not_readable_is_named_and_the_count_says_so(
    root: Path, capsys: pytest.CaptureFixture[str], mode: int
) -> None:
    """How many files are in there is not known, and a smaller number without a word would be a wrong
    one. The total is whole, since no task is in such a folder. Nobody can say that the folder is as
    the commit has it."""
    files = {"tasks/api/one.md": "one\n", "tasks/web/two.md": "two\n"}
    project = team(root, {**GOOD, **files})
    whole = board(capsys, project)
    assert (whole.code, not_read_below(whole.out)) == (0, [2]), whole.err
    with not_readable(project / "tasks" / "api", mode=mode):
        run = board(capsys, project)
        checked = board(capsys, project, "--check")
        of_the_commit = board(capsys, project, "--ref", "HEAD")
    assert_folders_named(run, "1 file", "1 folder", "api")
    assert (counts(run), total(run.out)) == ((3, 0, 0), Total(3, False))
    assert "plus uncommitted changes" in run.out
    assert checked == Run(1, "", run.err)
    assert board(capsys, project) == of_the_commit == whole


@NOT_FOR_ROOT
def test_a_folder_below_tasks_that_git_ignores_need_not_be_readable(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody else has it, so the page is the same with and without it. The controls: one that git
    ignores and that holds a tracked file all the same, and two new ones that git does not ignore."""
    ignored = {".gitignore": "tasks/.obsidian/\ntasks/drafts/\n"}
    project = team(root, {**GOOD, **ignored, "tasks/api/one.md": "one\n"})
    clean = board(capsys, project)
    assert (clean.code, not_read_below(clean.out)) == (0, [1]), clean.err
    tasks = project / "tasks"
    write_text(tasks / ".obsidian" / "mine.md", "mine\n")
    write_text(tasks / "drafts" / "inner" / "idea.md", "mine\n")
    closed = (tasks / ".obsidian", tasks / "drafts" / "inner")
    with not_readable(*closed):
        assert board(capsys, project) == clean
    git(project, "add", "-f", "tasks/drafts/inner/idea.md")
    git(project, "commit", "-q", "-m", "kept all the same")
    with not_readable(*closed):
        run = board(capsys, project)
    assert_folders_named(run, "1 file", "1 folder", "drafts/inner")
    git(project, "rm", "-q", "-r", "tasks/drafts")
    git(project, "commit", "-q", "-m", "gone")
    new = (tasks / "new", tasks / "newer")
    for folder in new:
        folder.mkdir()
    with not_readable(tasks / ".obsidian", *new):
        run = board(capsys, project)
    assert_folders_named(run, "1 file", "2 folders", "new", "newer")
    assert "plus uncommitted changes" in run.out


def test_the_count_of_files_below_tasks_is_one_of_the_commit_or_says_so(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Of such a file only the name is counted, so an edit of it is no change of the page."""
    old = "tasks/api/FEATURE-old.md"
    project = team(root, {**GOOD, old: task()})
    write_text(project / old, "edited\n")
    run = board(capsys, project)
    assert not_read_below(run.out) == [1] and "uncommitted" not in run.out
    for number, change in enumerate(
        (
            lambda: write_text(project / "tasks" / "api" / "new.md", "new\n"),
            lambda: git(project, "add", "-A"),
            lambda: git(project, "rm", "-q", "-r", "-f", "tasks/api"),
        )
    ):
        change()
        run = board(capsys, project)
        assert "plus uncommitted changes" in run.out, number
        assert not_read_below(run.out) == [[2], [2], []][number]


def test_a_file_below_tasks_that_git_ignores_is_not_counted(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Nobody else has it. The controls: one that is tracked all the same, and one that git shows."""
    ignored = {".gitignore": "tasks/.obsidian/\ntasks/drafts/\n"}
    project = team(root, {**GOOD, **ignored})
    clean = board(capsys, project)
    write_text(project / "tasks" / ".obsidian" / "\u00e9tat.md", "mine\n")
    write_text(project / "tasks" / "drafts" / "inner" / "idea.md", "mine\n")
    assert git(project, "status", "--porcelain") == ""  # positive precondition
    run = board(capsys, project)
    assert (run.out, run.err) == (clean.out, clean.err)
    git(project, "add", "-f", "tasks/drafts/inner/idea.md")
    git(project, "commit", "-q", "-m", "kept all the same")
    run = board(capsys, project)
    assert not_read_below(run.out) == [1] and "uncommitted" not in run.out, run.out
    write_text(project / "tasks" / "api" / "new.md", "new\n")
    run = board(capsys, project)
    assert not_read_below(run.out) == [2] and "uncommitted" in run.out, run.out


def test_two_clones_give_the_same_bytes(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-38"""
    first = team(root, {**many(30), ".specs/task-000/tasks.md": plan(4, 9)})
    one = published(first, root / "one")
    two = clone(root / "one.git", root / "another name")
    for path in (two / "tasks").iterdir():
        os.utime(path, (1, 1))
    pages = [write_page(capsys, project) for project in (one, two)]
    assert pages[0] == pages[1]
    assert total(pages[0].decode("utf-8")) == Total(30, False)


# --- printing, writing and checking ---------------------------------------------------------


def test_a_printed_page_is_alone_on_the_standard_output(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-151"""
    files = {
        file("online-payment"): task(),
        file("refund-table"): task(),
        "tasks/brief.md": "# A brief\n",
        LIMITS: task("doing"),
    }
    project = team(root, files)
    printed = in_a_process(project)
    written = in_a_process(project, "--write")
    assert (printed.returncode, written.returncode) == (1, 1), printed.stderr
    assert written.stdout == b""
    assert (project / PAGE).read_bytes() == printed.stdout
    assert total(printed.stdout.decode("utf-8")) == Total(2, True)
    for done in (printed, written):
        run = Run(done.returncode, "", done.stderr.decode("utf-8"))
        assert (counts(run), len(problems(run))) == ((2, 1, 1), 1)


def test_the_check_of_one_edit_prints_the_problems_and_the_counts_only(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-44, from the files and from a commit."""
    files = {
        file("online-payment"): task(),
        file("refund-table"): task(),
        "tasks/brief.md": "# A brief\n",
        "tasks/review.md": "# A review\n",
        LIMITS: task("doing"),
    }
    project = team(root, files)
    before = snapshot(project)
    for options in (("--check",), ("--check", "--ref", "HEAD")):
        run = board(capsys, project, *options)
        assert (run.code, run.out, counts(run)) == (1, "", (2, 2, 1)), run.err
        (line,) = problems(run)
        assert "`tasks/FEATURE-card-limits.md`" in line and "`doing`" in line, line
        assert len(run.err.splitlines()) == 2, run.err
    assert snapshot(project) == before
    write_text(project / LIMITS, task())
    run = board(capsys, project, "--check")
    assert (run.code, run.out, counts(run)) == (0, "", (3, 2, 0)), run.err
    assert len(run.err.splitlines()) == 1 and not (project / PAGE).exists()


def a_persons_page(project: Path) -> Path:
    write_text(project / PAGE, "# Our progress\n")
    return project / PAGE


def a_page_with_a_line_above(project: Path) -> Path:
    page = project / PAGE
    page.write_bytes(b"Read me first\n" + page.read_bytes())
    return page


def a_page_of_another_command(project: Path) -> Path:
    write_text(project / PAGE, "<!-- lemmi-ai-kit:another-page -->\n# Progress\n")
    return project / PAGE


def an_empty_page(project: Path) -> Path:
    write_text(project / PAGE, "")
    return project / PAGE


def a_link_to_a_page_of_the_kit(project: Path) -> Path:
    kept = project / "kept.md"
    (project / PAGE).rename(kept)
    (project / PAGE).symlink_to("kept.md")
    return kept


def a_link_to_nowhere(project: Path) -> Path:
    (project / PAGE).unlink()
    (project / PAGE).symlink_to("nowhere.md")
    return project / MAP


@pytest.mark.parametrize(
    "other",
    [
        a_persons_page,
        a_page_with_a_line_above,
        a_page_of_another_command,
        an_empty_page,
        a_link_to_a_page_of_the_kit,
        a_link_to_nowhere,
    ],
)
def test_a_page_that_the_kit_did_not_write_is_left_as_it_is(
    root: Path, capsys: pytest.CaptureFixture[str], other: Callable[[Path], Path]
) -> None:
    """team-progress-and-docs#TC-39; the control is the same change over the kit's own page."""
    project = team(root, GOOD)
    old = write_page(capsys, project)
    write_text(project / file("gift-cards"), task("idea"))
    assert write_page(capsys, project) != old
    kept = other(project)
    before = (snapshot(project), kept.read_bytes(), (project / PAGE).is_symlink())
    run = board(capsys, project, "--write", "--ref", "HEAD")
    assert_not_built(run, PAGE)
    assert counts(run) == (3, 0, 0)  # what was read is said all the same
    after = (snapshot(project), kept.read_bytes(), (project / PAGE).is_symlink())
    assert after == before


def test_a_page_that_differs_only_in_commit_and_day_is_not_written_again(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-40 and #TC-41"""
    project = team(
        root, {**GOOD, file("day-13"): task("done", closed=ago(13), title="Last")}
    )
    old = write_page(capsys, project)
    assert closed_slugs(old.decode("utf-8")) == ["day-13"]
    write_text(project / "README.md", "another commit\n")
    assert commit(project).encode() not in old
    run = board(capsys, project, "--write", day=ago(-1))
    assert run.code == 0 and "not changed" in run.err, run.err
    assert (project / PAGE).read_bytes() == old
    run = board(capsys, project, "--write", day=ago(-2))
    assert run.code == 0 and "not changed" not in run.err, run.err
    new = (project / PAGE).read_text(encoding="utf-8")
    assert (closed_slugs(new), total(new)) == ([], Total(4, False))
    # Once its files are committed, a page that says "plus uncommitted changes" is no longer true.
    never_added(project)
    board(capsys, project, "--write")
    assert "plus uncommitted" in (project / PAGE).read_text(encoding="utf-8")
    commit(project)
    board(capsys, project, "--write")
    assert "uncommitted" not in (project / PAGE).read_text(encoding="utf-8")


def test_a_title_that_looks_like_the_line_of_the_build_is_still_a_change(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    titles = [f"Built for {day} from commit `abc`" for day in (ago(2), ago(1))]
    project = team(root, {LIMITS: task(title=titles[0])})
    write_page(capsys, project)
    write_text(project / LIMITS, task(title=titles[1]))
    commit(project)
    page = write_page(capsys, project).decode("utf-8")
    assert [text_of(row.cells["Title"]) for row in rows(page)] == titles[1:]


def test_a_page_with_the_line_ends_of_windows_is_still_the_kits(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, GOOD)
    old = write_page(capsys, project).replace(b"\n", b"\r\n")
    (project / PAGE).write_bytes(old)
    run = board(capsys, project, "--write")
    assert run.code == 0 and "not changed" in run.err, run.err
    assert (project / PAGE).read_bytes() == old


def no_tasks_folder(project: Path) -> None:
    (project / "tasks").rename(project / "kept")


def tasks_leads_out(project: Path) -> None:
    outside = project.parent / "outside"
    (project / "tasks").rename(outside)
    (project / "tasks").symlink_to(outside, target_is_directory=True)


def tasks_is_a_file(project: Path) -> None:
    no_tasks_folder(project)
    write_text(project / "tasks", "text\n")


def no_team_map(project: Path) -> None:
    (project / MAP).unlink()


def a_broken_team_map(project: Path) -> None:
    write_text(project / MAP, map_text([]).replace("| Service |", "| Name |"))


def no_commit(project: Path) -> None:
    (project / ".git").rename(project.parent / "git")
    git(project, "init", "-q", "-b", "main")


def no_repository(project: Path) -> None:
    (project / ".git").rename(project.parent / "git")


@pytest.mark.parametrize(
    ("damage", "said"),
    [
        (no_tasks_folder, "tasks/"),
        (tasks_leads_out, "tasks/ is a link"),
        (tasks_is_a_file, "tasks/"),
        (no_team_map, "team map"),
        (a_broken_team_map, MAP),
        (no_commit, "names no commit"),
        (no_repository, "not a git repository"),
    ],
)
def test_nothing_is_written_when_the_page_cannot_be_built(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[Path], None],
    said: str,
) -> None:
    """team-progress-and-docs#TC-42"""
    project = team(root, GOOD)
    old = write_page(capsys, project)
    write_text(project / file("gift-cards"), task("idea"))  # so a page would be written
    damage(project)
    assert_not_built(board(capsys, project, "--write"), said)
    assert (project / PAGE).read_bytes() == old


@pytest.mark.parametrize(
    ("damage", "said"),
    [
        (no_tasks_folder, "no folder tasks/"),
        (tasks_leads_out, "tasks/ is a link"),
        (tasks_is_a_file, "no folder tasks/"),
        (no_team_map, "no team map"),
        (a_broken_team_map, MAP),
    ],
)
def test_a_commit_the_page_cannot_be_built_from_is_refused_and_named(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    damage: Callable[[Path], None],
    said: str,
) -> None:
    project = team(root, GOOD)
    good = git(project, "rev-parse", "HEAD").strip()
    damage(project)
    held = commit(project)
    git(project, "checkout", "-q", good, "--", ".")
    assert_not_built(board(capsys, project, "--ref", "HEAD"), held[:12], said)
    assert board(capsys, project, "--ref", good).code == 0  # the control


LIMITED = """\
import resource, signal, sys
from lemmi_ai_kit.cli import main
# Process state: no file of this process may grow past the size given, and growing past it is an
# error of the write, not a signal that ends the process.
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]
resource.setrlimit(resource.RLIMIT_FSIZE, ({limit}, hard))
sys.exit(main(sys.argv[1:]))
"""


@POSIX_ONLY
def test_a_write_that_stops_half_way_keeps_the_old_page(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-43; the control is the same process with room for the page."""
    project = team(root, GOOD)
    old = write_page(capsys, project)
    write_text(project / file("gift-cards"), task("idea"))
    before = snapshot(project)
    driver = LIMITED.format(limit=len(old) // 2)
    done = in_a_process(project, "--write", driver=driver)
    said = done.stderr.decode("utf-8")
    assert_not_built(Run(done.returncode, done.stdout.decode("utf-8"), said), PAGE)
    assert snapshot(project) == before
    done = in_a_process(project, "--write", driver=LIMITED.format(limit=len(old) * 4))
    assert done.returncode == 0, done.stderr
    assert (project / PAGE).read_bytes() != old


def written_in_time(project: Path, driver: str = "") -> str:
    """The page that a process of its own writes, at most 5 seconds from its start to its end. The time
    is checked first."""
    started = time.perf_counter()
    done = in_a_process(project, "--write", driver=driver)
    took = time.perf_counter() - started
    print(f"the page took {took:.2f} s")
    assert took <= 5, f"the page took {took:.2f} s"
    assert done.returncode == 0, done.stderr
    return (project / PAGE).read_text(encoding="utf-8")


def test_the_page_of_200_files_takes_at_most_5_seconds(root: Path) -> None:
    """team-progress-and-docs#TC-132"""
    specs = {f".specs/task-{at:03}/tasks.md": plan(4, 9) for at in range(20)}
    project = team(root, {**many(200), **specs})
    page = written_in_time(project)
    assert total(page) == Total(200, False)
    assert list(spec_cells(page).values()).count("4 of 9") == 20


DELAYED = """\
import sys, time
from lemmi_ai_kit.cli import main
time.sleep({seconds})
sys.exit(main(sys.argv[1:]))
"""


def test_a_page_with_a_delay_of_6_seconds_is_not_in_time(root: Path) -> None:
    """team-progress-and-docs#TC-132, its control: the delayed process writes the right page, so the time
    alone fails it. The control itself takes the delay and two small pages."""
    project = team(root, GOOD)
    page = written_in_time(project, DELAYED.format(seconds=0))
    assert total(page) == Total(len(GOOD), False)
    (project / PAGE).unlink()
    with pytest.raises(AssertionError, match=r"^the page took [0-9.]+ s"):
        written_in_time(project, DELAYED.format(seconds=6))
    assert (project / PAGE).read_text(encoding="utf-8") == page


# --- which project, and wrong use -----------------------------------------------------------


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_page_is_built_in_every_layout_and_in_a_worktree(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The pair the skills use, `--ref default --write`, writes in the worktree alone."""
    built = made(root, layout)
    write_text(built.project / ".gitignore", IGNORE.replace("/*/\n", ""))
    write_text(built.project / file("online-payment"), task(services="[api, web]"))
    git(built.project, "add", "-f", ".gitignore", "tasks")
    git(built.project, "commit", "-q", "-m", "a task")
    git(built.project, "push", "-q", "origin", "main")
    run = board(capsys, built.project)
    assert (run.code, total(run.out)) == (0, Total(1, False)), run.err
    change = built.project / ".ai" / "tmp" / "changes" / "progress"
    git(
        built.project, "worktree", "add", "-q", "--detach", str(change), "origin/main~1"
    )
    assert_not_built(board(capsys, change, "--write"), "tasks/")
    assert board(capsys, change, "--ref", "default", "--write").code == 0
    assert (change / PAGE).read_text(encoding="utf-8") == run.out
    assert not (built.project / PAGE).exists()


def test_a_path_that_leads_to_the_team_project_under_another_name_is_the_same(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, GOOD)
    plain = board(capsys, project)
    for kind, other_name in other_names(project, root / "names").items():
        assert board(capsys, other_name) == plain, kind


FORMS = [
    *((), ("--write",), ("--check",), ("--ref", "HEAD"), ("--ref", "nowhere")),
    *(("--ref", "default"), ("--ref", "default", "--write")),
]


def assert_only_named(run: Run, project: Path, root: Path) -> None:
    """The run is refused with the folder to give, `project`, and no other below `root`, and with
    nothing to type for another one."""
    assert_not_built(run, "team map", f"give --project {project}")
    assert run.err.count(str(project)) == run.err.count(str(root)) == 1, run.err
    assert " git " not in run.err, run.err


def test_a_folder_that_is_not_the_team_project_itself_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    built = made(root, "specs")
    given = states(root)
    before = snapshot(root)
    wrong = (built.services, built.services / "api", built.project / ".ai")
    for folder in wrong:
        for options in FORMS:
            assert_only_named(board(capsys, folder, *options), built.project, root)
        assert_only_named(compare(capsys, folder, given), built.project, root)
    # Nor the way out of a default branch that is not known, which is of the wrong folder.
    git(built.services / "api", "remote", "set-head", "origin", "--delete")
    before = snapshot(root)
    run = board(capsys, built.services / "api", "--ref", "default")
    assert_only_named(run, built.project, root)
    assert_not_built(board(capsys, root, "--write"), "team map")
    assert_not_built(board(capsys, root / "nowhere", "--write"), "not a folder")
    # Process state: a relative path is never looked up from here, where it would be a service.
    monkeypatch.chdir(built.services)
    run = board(capsys, Path("api"), "--write")
    assert_not_built(run, "relative")
    assert str(built.project) not in run.err
    assert snapshot(root) == before


@pytest.mark.parametrize(
    ("words", "said"),
    [
        (["PLAN", "--page", "--project", "DIR"], "leave out"),
        (["--page", "--project", "DIR", "--check", "--write"], "--check"),
        (["--page"], "--project"),
        (["PLAN", "--ref", "main"], "--page"),
        (["PLAN", "--date", DAY], "--page"),
        (["PLAN", "--write"], "--page"),
        (["PLAN", "--check"], "--page"),
        (["PLAN", "--compare", "FILE"], "--page"),
        (["--page", "--compare", "FILE"], "--project"),
        (["PLAN", "--page", "--project", "DIR", "--compare", "FILE"], "leave out"),
        *(
            (["--page", "--project", "DIR", "--compare", "FILE", *more], more[0])
            for more in (["--ref", "main"], ["--date", DAY], ["--write"], ["--check"])
        ),
        (["--write", "--project", "DIR"], "--page"),
        (["--project", "DIR"], "PLAN"),
    ],
)
def test_wrong_use_is_refused_with_what_to_type(
    root: Path, capsys: pytest.CaptureFixture[str], words: list[str], said: str
) -> None:
    project = team(root, {**GOOD, "tasks.md": plan(4, 9)})
    before = snapshot(project)
    given = {
        "PLAN": str(project / "tasks.md"),
        "DIR": str(project),
        "FILE": str(states(root)),
    }
    code = main(["board", *(given.get(word, word) for word in words)])
    captured = capsys.readouterr()
    assert code == 2 and captured.out.startswith("error: "), captured.out
    assert said in captured.out and len(captured.out.splitlines()) == 1, captured.out
    assert snapshot(project) == before


@pytest.mark.parametrize("day", ["2026-02-30", "tomorrow", "20261224", "2026-W52-4"])
def test_a_day_that_no_calendar_has_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], day: str
) -> None:
    project = team(root, GOOD)
    with pytest.raises(SystemExit) as stopped:
        board(capsys, project, day=day)
    captured = capsys.readouterr()
    assert (stopped.value.code, captured.out) == (2, "")
    assert "--date" in captured.err and "YYYY-MM-DD" in captured.err


def test_without_a_day_the_page_is_built_for_today(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = team(root, GOOD)
    before = date.today()
    code = main(["board", "--page", "--project", str(project)])
    page = capsys.readouterr().out
    after = date.today()
    assert code == 0
    assert before.isoformat() in page or after.isoformat() in page


# --- the tasks against their pull requests ---------------------------------------------------

PULL = "https://github.com/example/api/pull/"
ELSEWHERE = "https://git.example.test/example/api/pull/3"


def with_pulls(status: str, *addresses: str, title: str = "A title") -> str:
    return task(status, title, pull_requests=f"[{', '.join(addresses)}]")


def states(root: Path, *entries: tuple[str, str]) -> Path:
    """A states file as an agent writes it: what `gh pr view <address> --json url,state` prints, in
    one list."""
    path = root / "states.json"
    held = [{"state": state, "url": address} for address, state in entries]
    path.write_text(json.dumps(held), encoding="utf-8")
    return path


def shared(root: Path, files: Mapping[str, str]) -> Path:
    """A member's clone of a team project whose default branch holds `files`."""
    return published(team(root, files), root / "member")


def compare(capsys: pytest.CaptureFixture[str], project: Path, file: Path) -> Run:
    code = main(["board", "--page", "--project", str(project), "--compare", str(file)])
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


@dataclass(frozen=True)
class Verdicts:
    # Each task by the name of its file, as `names` gives it.
    differs: Mapping[str, str]  # with the line of each
    not_checked: list[str]
    to_read: list[str]
    not_compared: Mapping[str, str]  # the line of each address that is not to be read
    not_done: int
    merged: int
    without: int
    agrees: list[str]


def verdicts(run: Run) -> Verdicts:
    """The comparison as a person and an agent read it, from its headings and its lists. The number
    in a heading is the number of tasks below it, and those that agree stand on one line, beside their number."""
    parts = re.split(r"^### (.+)\n", run.out, flags=re.MULTILINE)
    named = dict(zip(parts[1::2], parts[2::2], strict=True))
    heads = [re.sub(r": \d+$", "", head) for head in named]
    assert heads == ["Differs", "Not checked", "In numbers"], run.out
    differs, unknown, numbers = named.values()
    first, _, addresses = unknown.partition("Addresses to read")
    read, _, others = addresses.partition("Not compared")
    if not addresses:
        first, _, others = unknown.partition("Not compared")
    (agree,) = (line for line in listed(numbers) if "that agree" in line)
    (all_merged,) = (line for line in listed(numbers) if "are all merged" in line)
    of = re.fullmatch(
        r"- (\d+) of (\d+) (tasks? whose pull requests are all merged (?:is|are) not marked done)",
        all_merged,
    )
    assert of is not None, all_merged
    one = "task whose pull requests are all merged is not marked done"
    assert (of[2] == "1") == (of[3] == one), all_merged
    found = Verdicts(
        differs={line.split("`")[1]: line for line in listed(differs)},
        not_checked=re.findall("`([^`]+)`", first),
        to_read=[line.removeprefix("- `").removesuffix("`") for line in listed(read)],
        not_compared={line.split("`")[1]: line for line in listed(others)},
        not_done=int(of[1]),
        merged=int(of[2]),
        without=number(numbers, r"without a linked pull request, .*: (\d+)"),
        agrees=re.findall("`([^`]+)`", agree),
    )
    assert number(agree, r"pull requests: (\d+)") == len(found.agrees), agree
    assert found.agrees or agree.endswith(": 0"), agree
    tasks = [int(head.rpartition(": ")[2]) for head in list(named)[:2]]
    assert tasks == [len(found.differs), len(found.not_checked)], run.out
    return found


def names(*slugs: str) -> list[str]:
    return [Path(file(slug)).name for slug in slugs]


def listed(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("- ")]


def number(text: str, form: str) -> int:
    (found,) = re.findall(form, text)
    return int(found)


def test_each_task_gets_the_verdict_of_its_status_and_its_pull_requests(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-45"""
    planted = {
        "one": ("in-progress", ["MERGED", "MERGED"]),
        "two": ("done", ["MERGED", "MERGED"]),
        "three": ("done", ["MERGED", "OPEN"]),
        "four": ("idea", ["OPEN"]),
        "five": ("ready", ["OPEN"]),
        "six": ("in-progress", ["OPEN"]),
        "seven": ("blocked", ["OPEN"]),
        "eight": ("in-progress", ["MERGED", "OPEN"]),
        "nine": ("in-progress", ["MERGED", "CLOSED"]),
    }
    held: dict[str, dict[str, str]] = {
        slug: {f"{PULL}{at}{place}": state for place, state in enumerate(each, 1)}
        for at, (slug, (_, each)) in enumerate(planted.items(), 1)
    }
    files = {
        file(slug): with_pulls(status, *held[slug])
        for slug, (status, _) in planted.items()
    }
    project = shared(root, files)
    given = states(root, *(pair for each in held.values() for pair in each.items()))
    before = snapshot(root)
    run = compare(capsys, project, given)
    assert snapshot(root) == before
    assert run.code == 0, run.err
    found = verdicts(run)
    assert list(found.differs) == names("five", "four", "one", "three")
    assert found.agrees == names("eight", "nine", "seven", "six", "two")
    assert found.not_checked == []
    assert (found.not_done, found.merged, found.without) == (1, 2, 0)
    for name, line in found.differs.items():
        slug = name.removeprefix("FEATURE-").removesuffix(".md")
        status, each = planted[slug]
        # What a person must look at: every merged one, or the ones that are open and no other.
        looked_at = "OPEN" if "OPEN" in each else "MERGED"
        shown = [address for address, state in held[slug].items() if state == looked_at]
        assert re.findall("`([^`]+)`", line) == [name, status, *shown]
    assert counts(run) == (9, 0, 0)
    assert git(project, "rev-parse", "origin/main").strip() in run.out


def test_a_done_task_of_which_nothing_was_merged_differs(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With one that is merged it agrees, and so does a dropped task. One that is not known is no verdict."""
    planted = {
        "one": ("done", ["CLOSED"]),
        "two": ("done", ["CLOSED", "CLOSED"]),
        "three": ("done", ["CLOSED", "MERGED"]),
        "four": ("dropped", ["CLOSED"]),
        "five": ("in-progress", ["CLOSED"]),
        "six": ("done", ["CLOSED", None]),
    }
    held = {
        slug: {f"{PULL}{at}{place}": state for place, state in enumerate(each, 1)}
        for at, (slug, (_, each)) in enumerate(planted.items(), 1)
    }
    files = {
        file(slug): with_pulls(status, *held[slug])
        for slug, (status, _) in planted.items()
    }
    pairs = (pair for each in held.values() for pair in each.items())
    given = states(root, *((address, state) for address, state in pairs if state))
    run = compare(capsys, shared(root, files), given)
    found = verdicts(run)
    assert (run.code, list(found.differs)) == (0, names("one", "two")), run.out
    assert found.agrees == names("five", "four", "three")
    assert found.not_checked == names("six")
    assert (found.not_done, found.merged) == (0, 0)
    for name, line in found.differs.items():
        slug = name.removeprefix("FEATURE-").removesuffix(".md")
        assert re.findall("`([^`]+)`", line) == [name, "done", *held[slug]]
        assert "none of its pull requests is merged" in line


def test_the_two_figures_count_what_was_checked_and_what_has_no_pull_request(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-46"""
    files = {
        file("merged-1"): with_pulls("done", f"{PULL}1"),
        file("merged-2"): with_pulls("done", f"{PULL}2"),
        file("merged-3"): with_pulls("in-progress", f"{PULL}3"),
        file("merged-4"): with_pulls("blocked", f"{PULL}4"),
        file("no-state"): with_pulls("in-progress", f"{PULL}5"),
        file("no-link-1"): task("in-progress"),
        file("no-link-2"): task("blocked"),
        file("no-link-3"): task("done"),
        file("no-link-4"): task("idea"),
        file("no-link-5"): task("ready"),
        file("no-link-6"): task("dropped"),
    }
    given = states(root, *((f"{PULL}{at}", "MERGED") for at in range(1, 5)))
    run = compare(capsys, shared(root, files), given)
    found = verdicts(run)
    assert (run.code, found.not_done, found.merged, found.without) == (0, 2, 4, 3)
    assert list(found.differs) == names("merged-3", "merged-4")
    assert found.agrees == names("merged-1", "merged-2")
    assert (found.not_checked, found.to_read) == (names("no-state"), [f"{PULL}5"])


def test_files_with_one_slug_are_told_apart_by_their_names(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """One slug under each verdict, and twice under one: a person sees which file to change."""
    files = {
        "tasks/BUG-card-limits.md": with_pulls("ready", f"{PULL}1"),
        "tasks/FEATURE-card-limits.md": with_pulls("done", f"{PULL}1"),
        "tasks/PROD-card-limits.md": with_pulls("ready", f"{PULL}2"),
        "tasks/STRUCT-card-limits.md": with_pulls("idea", f"{PULL}1"),
        "tasks/TECH-card-limits.md": with_pulls("done", f"{PULL}1"),
    }
    given = states(root, (f"{PULL}1", "MERGED"))
    run = compare(capsys, shared(root, files), given)
    found = verdicts(run)
    assert (run.code, found.not_done, found.merged) == (0, 2, 4), run.err
    assert list(found.differs) == ["BUG-card-limits.md", "STRUCT-card-limits.md"]
    assert found.not_checked == ["PROD-card-limits.md"]
    assert found.agrees == ["FEATURE-card-limits.md", "TECH-card-limits.md"]


def test_the_default_branch_is_compared_and_not_the_checkout(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-47"""
    project = shared(root, {LIMITS: with_pulls("in-progress", f"{PULL}1")})
    published_commit = git(project, "rev-parse", "HEAD").strip()
    write_text(project / LIMITS, with_pulls("done", f"{PULL}1"))
    changed = commit(project)
    run = compare(capsys, project, states(root, (f"{PULL}1", "MERGED")))
    assert (run.code, list(verdicts(run).differs)) == (0, names("card-limits")), run.err
    assert published_commit in run.out and changed not in run.out
    # The control: once the change is on the default branch, the same task agrees.
    git(project, "push", "-q", "origin", "HEAD:main")
    run = compare(capsys, project, states(root, (f"{PULL}1", "MERGED")))
    assert (verdicts(run).differs, verdicts(run).agrees) == ({}, names("card-limits"))


def test_a_dropped_task_whose_work_went_in_differs(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-48"""
    files = {
        file("went-in"): with_pulls("dropped", f"{PULL}1", f"{PULL}2"),
        file("still-open"): with_pulls("dropped", f"{PULL}3"),
    }
    given = states(
        root, (f"{PULL}1", "MERGED"), (f"{PULL}2", "MERGED"), (f"{PULL}3", "OPEN")
    )
    run = compare(capsys, shared(root, files), given)
    found = verdicts(run)
    assert (run.code, list(found.differs)) == (0, names("went-in"))
    assert found.agrees == names("still-open")
    assert (found.not_done, found.merged) == (1, 1)


def test_an_empty_list_of_states_names_every_address_to_read_once(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """team-progress-and-docs#TC-49. One address is in two tasks, in two letter cases."""
    files = {
        file("online-payment"): with_pulls("done", f"{PULL}12", f"{PULL}7"),
        file("refund-table"): with_pulls("idea", f"{PULL}7", f"{PULL}30"),
        file("gift-cards"): with_pulls(
            "in-progress", f"{PULL}8", f"{PULL.replace('example', 'Example')}12"
        ),
    }
    run = compare(capsys, shared(root, files), states(root))
    found = verdicts(run)
    assert run.code == 0, run.err
    assert found.not_checked == names("gift-cards", "online-payment", "refund-table")
    assert sorted(address.lower() for address in found.to_read) == sorted(
        f"{PULL}{at}" for at in (12, 7, 30, 8)
    )
    for at in (12, 7, 30, 8):
        assert len(re.findall(rf"(?i){re.escape(PULL)}{at}\b", run.out)) == 1, run.out
    assert (found.differs, found.agrees, found.not_compared) == ({}, [], {})
    assert (found.not_done, found.merged, found.without) == (0, 0, 0)
    # What an agent does next: it reads these addresses, and the host answers in small letters.
    given = states(root, *((each.lower(), "MERGED") for each in found.to_read))
    found = verdicts(compare(capsys, root / "member", given))
    assert list(found.differs) == names("gift-cards", "refund-table")
    assert (found.not_checked, found.to_read) == ([], [])
    assert found.agrees == names("online-payment")


@pytest.mark.parametrize(
    ("addresses", "entries", "to_read", "said"),
    [
        ([f"{PULL}1", f"{PULL}2"], [(f"{PULL}1", "MERGED")], [f"{PULL}2"], {}),
        ([f"{PULL}1", f"{PULL}2"], [(f"{PULL}1", "OPEN")], [f"{PULL}2"], {}),
        (
            ["https://git.example.test/team/api/-/merge_requests/7"],
            [("https://git.example.test/team/api/-/merge_requests/7", "MERGED")],
            [],
            {"https://git.example.test/team/api/-/merge_requests/7": "github.com"},
        ),
        ([f"{PULL}1"], [(f"{PULL}1", "HELD")], [], {f"{PULL}1": "`HELD`"}),
        ([f"{PULL}1"], [(f"{PULL}1", "merged")], [], {f"{PULL}1": "`merged`"}),
        ([f"{PULL}1"], [(f"{PULL}1", "")], [], {f"{PULL}1": "`OPEN`"}),
        (
            [f"{PULL}1"],
            [(f"{PULL}1", "OPEN"), (f"{PULL}1", "MERGED")],
            [],
            {f"{PULL}1": "`MERGED`, `OPEN`"},
        ),
        (
            [f"{PULL}1"],
            [(f"{PULL}1", "MERGED"), (PULL.replace("api", "API") + "1", "OPEN")],
            [],
            {f"{PULL}1": "`MERGED`, `OPEN`"},
        ),
        ([f"{PULL}012"], [(f"{PULL}12", "MERGED")], [f"{PULL}012"], {}),
        ([f"{PULL}12"], [(f"{PULL}12/files", "MERGED")], [f"{PULL}12"], {}),
        # The Kelvin sign is no k, though its small letter is one.
        (
            ["https://github.com/example/kit/pull/1"],
            [("https://github.com/example/\u212ait/pull/1", "MERGED")],
            ["https://github.com/example/kit/pull/1"],
            {},
        ),
        ([ELSEWHERE], [], [], {ELSEWHERE: "github.com"}),
        (
            [ELSEWHERE, ELSEWHERE.replace("example/", "Example/")],
            [],
            [],
            {
                ELSEWHERE.replace("example/", "Example/"): "github.com",
                ELSEWHERE: "/pull/",
            },
        ),
    ],
    ids=[
        "one of two missing",
        "one open, one missing",
        "another host with a state",
        "an unknown state",
        "small letters",
        "an empty state",
        "two states",
        "two states in two letter cases",
        "a zero in front",
        "a page of the pull request",
        "a letter that only looks equal",
        "another host in GitHub's form",
        "two letter cases on another host",
    ],
)
def test_a_state_that_is_not_known_is_never_a_verdict(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    addresses: list[str],
    entries: list[tuple[str, str]],
    to_read: list[str],
    said: dict[str, str],
) -> None:
    """team-progress-and-docs#TC-50 and #TC-51. The task is done: with a state that is left out, or
    guessed, it would agree or differ. The second task shows that the run does compare."""
    files = {
        file("online-payment"): with_pulls("done", *addresses),
        file("refund-table"): with_pulls("ready", f"{PULL}99"),
    }
    given = states(root, *entries, (f"{PULL}99", "MERGED"))
    run = compare(capsys, shared(root, files), given)
    found = verdicts(run)
    assert (run.code, found.not_checked) == (0, names("online-payment")), run.err
    assert (found.to_read, list(found.not_compared)) == (to_read, list(said))
    for address, words in said.items():
        assert words in found.not_compared[address].removeprefix(f"- `{address}`")
    assert (list(found.differs), found.agrees) == (names("refund-table"), [])
    assert (found.not_done, found.merged, found.without) == (1, 1, 0)


@pytest.mark.parametrize(
    "addresses",
    [
        [f"{PULL}1", f"{PULL}1"],
        [f"{PULL}1", PULL.replace("example", "EXAMPLE") + "1"],
        [f"{PULL}1"],
    ],
)
def test_one_address_twice_is_one_pull_request(
    root: Path, capsys: pytest.CaptureFixture[str], addresses: list[str]
) -> None:
    """Twice in a task, and twice in the states file with one state. A task that differs shows its
    addresses as its file has them, so a person finds them there."""
    project = shared(root, {LIMITS: with_pulls("ready", *addresses)})
    found = verdicts(compare(capsys, project, states(root)))
    assert (found.not_checked, len(found.to_read)) == (names("card-limits"), 1)
    given = states(root, (f"{PULL}1", "OPEN"), (f"{PULL}1", "OPEN"))
    found = verdicts(compare(capsys, project, given))
    assert (list(found.differs), found.not_checked) == (names("card-limits"), [])
    shown = re.findall("`(https[^`]+)`", found.differs[Path(LIMITS).name])
    assert shown == list(dict.fromkeys(addresses))


GOOD_ENTRY = f'{{"url": "{PULL}1", "state": "MERGED"}}'


NOT_READ: Mapping[str, tuple[bytes, str]] = {
    "empty": (b"", "no JSON"),
    "words": (b"not JSON", "no JSON"),
    "two objects": (f"{GOOD_ENTRY}\n{GOOD_ENTRY}".encode(), "no JSON"),
    "UTF-16": (f"[{GOOD_ENTRY}]".encode("utf-16"), "utf-8"),
    "a byte that is no UTF-8": (f"[{GOOD_ENTRY}]".encode() + b"\xff", "utf-8"),
    "nested too deeply": (b"[" * 200_000, "no JSON"),
    "a number too long": (b"[" + b"9" * 5_000 + b"]", "no JSON"),
    "one object": (GOOD_ENTRY.encode(), "no list"),
    "null": (b"null", "no list"),
    "a text": (f'[{GOOD_ENTRY}, "{PULL}2"]'.encode(), "entry 2 is no object"),
    "a list": (f"[{GOOD_ENTRY}, [{GOOD_ENTRY}]]".encode(), "entry 2 is no object"),
    "no state": (f'[{GOOD_ENTRY}, {{"url": "x"}}]'.encode(), "entry 2 has no `state`"),
    "no address": (b'[{"state": "MERGED"}]', "entry 1 has no `url`"),
    "an address that is a number": (
        b'[{"url": 1, "state": "MERGED"}]',
        "entry 1 has no `url`",
    ),
    "a state that is null": (
        f'[{{"url": "{PULL}1", "state": null}}]'.encode(),
        "entry 1 has no `state`",
    ),
    "two states in one entry": (
        f'[{{"url": "{PULL}1", "state": "OPEN", "state": "MERGED"}}]'.encode(),
        "entry 1 has more than one `state`",
    ),
}


@pytest.mark.parametrize("form", NOT_READ)
def test_a_states_file_that_does_not_read_gives_no_verdict(
    root: Path, capsys: pytest.CaptureFixture[str], form: str
) -> None:
    """team-progress-and-docs#TC-52"""
    held, said = NOT_READ[form]
    project = shared(root, {LIMITS: with_pulls("in-progress", f"{PULL}1")})
    path = root / "states.json"
    path.write_bytes(held)
    run = compare(capsys, project, path)
    assert_not_built(run, str(path), said)
    assert len(run.err.splitlines()) == 1, run.err
    path.write_bytes(b"\xef\xbb\xbf" + f"[{GOOD_ENTRY}]\r\n".encode())  # the control
    found = verdicts(compare(capsys, project, path))
    assert list(found.differs) == names("card-limits")


def test_a_states_file_that_is_not_there_gives_no_verdict(
    root: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """team-progress-and-docs#TC-52. A relative path is refused also where it leads to the file: a
    skill runs the command from the folder of the plugin."""
    project = shared(root, {LIMITS: with_pulls("in-progress", f"{PULL}1")})
    assert_not_built(compare(capsys, project, root / "none.json"), "none.json", "[]")
    assert_not_built(compare(capsys, project, root), str(root))
    given = states(root)
    monkeypatch.chdir(root)  # process state: the folder the command is started in
    assert_not_built(compare(capsys, project, Path(given.name)), "relative")


@pytest.mark.parametrize(
    "state", [first_push, fetched_by_a_git_that_does_not_set_it, renamed_on_the_host]
)
def test_a_default_branch_that_is_not_known_gives_no_verdict_and_its_way_out_works(
    root: Path, capsys: pytest.CaptureFixture[str], state: Callable[[Path], Team]
) -> None:
    """team-progress-and-docs#TC-150"""
    known = state(root)
    write_text(known.project / ".gitignore", IGNORE)
    write_text(known.project / LIMITS, with_pulls("in-progress", f"{PULL}1"))
    commit(known.project)
    branch = git(known.host, "symbolic-ref", "--short", "HEAD").strip()
    host = git(known.project, "remote", "get-url", "origin").strip()
    if state is not renamed_on_the_host:
        branch = "main"
    git(known.project, "push", "-q", host, f"HEAD:{branch}")
    given = states(root, (f"{PULL}1", "MERGED"))
    run = compare(capsys, known.project, given)
    assert_not_built(run, SET_HEAD, str(known.project))
    fetch_and_set_head(known.project)
    run = compare(capsys, known.project, given)
    assert (run.code, list(verdicts(run).differs)) == (0, names("card-limits")), run.err


def test_a_default_branch_without_tasks_gives_no_verdict(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The checkout has the folder, the default branch does not. An empty one is an answer."""
    first = team(root, {})
    git(first, "rm", "-q", "-r", "tasks")
    commit(first)
    project = published(first, root / "member")
    write_text(project / LIMITS, with_pulls("in-progress", f"{PULL}1"))
    head = git(project, "rev-parse", "HEAD").strip()
    assert_not_built(compare(capsys, project, states(root)), head, "tasks/")
    commit(project)
    git(project, "rm", "-q", LIMITS)
    write_text(project / "tasks" / ".gitkeep", "")
    commit(project)
    git(project, "push", "-q", "origin", "HEAD:main")
    run = compare(capsys, project, states(root))
    assert (run.code, counts(run)) == (0, (0, 0, 0)), run.err
    assert verdicts(run) == Verdicts({}, [], [], {}, 0, 0, 0, [])


def a_refused_docs_home(project: Path) -> None:
    write_text(project / ".ai" / "team-kit.toml", 'docs-home = "../elsewhere"\n')


@pytest.mark.parametrize(
    "damage", [no_team_map, a_broken_team_map, no_tasks_folder, a_refused_docs_home]
)
def test_what_is_wrong_on_disk_stops_no_comparison(
    root: Path, capsys: pytest.CaptureFixture[str], damage: Callable[[Path], None]
) -> None:
    """All that is compared comes from the default branch, its team map included. The same damage on
    that branch is seen, but for the docs home, of which the comparison says nothing."""
    project = shared(root, {LIMITS: with_pulls("in-progress", f"{PULL}1")})
    given = states(root, (f"{PULL}1", "MERGED"))
    sound = compare(capsys, project, given)
    assert (sound.code, list(verdicts(sound).differs)) == (0, names("card-limits"))
    damage(project)
    assert compare(capsys, project, given) == sound
    commit(project)
    assert compare(capsys, project, given) == sound
    git(project, "push", "-q", "origin", "HEAD:main")
    head = git(project, "rev-parse", "HEAD").strip()
    run = compare(capsys, project, given)
    if damage is a_refused_docs_home:
        assert (run.code, list(verdicts(run).differs)) == (0, names("card-limits"))
    else:
        assert_not_built(run, head)


def test_a_folder_that_is_not_the_team_project_gives_no_verdict(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    given = states(root)
    (root / "loop").symlink_to("loop")
    before = snapshot(root)
    assert_not_built(compare(capsys, root, given), "team map")
    assert_not_built(compare(capsys, root / "nowhere", given), "not a folder")
    assert_not_built(compare(capsys, root / "loop", given), "could not be read")
    assert_not_built(compare(capsys, Path("team"), given), "relative")
    assert snapshot(root) == before


@pytest.mark.parametrize(("days", "noted"), [(0, False), (30, True)])
def test_a_closing_day_to_come_is_noted_and_changes_no_verdict(
    root: Path, capsys: pytest.CaptureFixture[str], days: int, noted: bool
) -> None:
    """`--compare` takes no day, so the day to come is one after today."""
    closed = (date.today() + timedelta(days=days)).isoformat()
    text = with_pulls("done", f"{PULL}1").replace(
        f"closed: {ago(3)}", f"closed: {closed}"
    )
    assert closed in text  # positive precondition
    run = compare(
        capsys, shared(root, {LIMITS: text}), states(root, (f"{PULL}1", "MERGED"))
    )
    assert (run.code, verdicts(run).agrees) == (0, names("card-limits")), run.err
    notes = [line for line in run.err.splitlines() if line.startswith("note: ")]
    assert len(notes) == noted and all(closed in note for note in notes), run.err


def test_a_task_file_that_does_not_read_makes_the_comparison_incomplete(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A broken spec is not looked at: the comparison says nothing about specs."""
    files = {
        file("online-payment"): with_pulls("in-progress", f"{PULL}1"),
        LIMITS: with_pulls("doing", f"{PULL}2"),
        file("gift-cards"): with_pulls("going", f"{PULL}2"),
        "tasks/notes.md": "# Notes\n",
        ".specs/online-payment/tasks.md": "# Tasks\n\nno list\n",
    }
    project = shared(root, files)
    given = states(root, (f"{PULL}1", "MERGED"))
    run = compare(capsys, project, given)
    found = verdicts(run)
    assert (run.code, list(found.differs)) == (1, names("online-payment"))
    assert (found.not_checked, found.to_read, found.agrees) == ([], [], [])
    (said,) = (line for line in run.out.splitlines() if "incomplete" in line)
    assert said.endswith(": 2 (`FEATURE-card-limits.md`, `FEATURE-gift-cards.md`).")
    assert counts(run) == (1, 1, 2) and "doing" not in run.out
    first, second = problems(run)
    assert f"`{LIMITS}`, line 2" in first and "`status` is `doing`" in first
    assert "`tasks/FEATURE-gift-cards.md`, line 2" in second
    for path in (LIMITS, file("gift-cards")):
        write_text(project / path, task())  # the control
    commit(project)
    git(project, "push", "-q", "origin", "HEAD:main")
    run = compare(capsys, project, given)
    assert (run.code, problems(run)) == (0, []) and "incomplete" not in run.out


def test_a_state_for_an_address_that_no_task_names_is_said(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """After a repository is renamed the host answers with its new address, and the old one, which
    the task has, would be asked for again at every run. The address is shown as the file has it."""
    other = f"{PULL.replace('api', 'Web')}2"
    pulls = with_pulls("in-progress", f"{PULL}1", ELSEWHERE, other)
    project = shared(root, {LIMITS: pulls})
    renamed = [PULL.replace("api", name) + "1" for name in ("New-Api", "new-web")]
    named = [
        (f"{PULL.replace('example', 'EXAMPLE')}1", "MERGED"),
        (ELSEWHERE, "OPEN"),
        (other.lower(), "OPEN"),
    ]

    def notes(*entries: tuple[str, str]) -> list[str]:
        run = compare(capsys, project, states(root, *entries))
        assert (run.code, verdicts(run).not_checked) == (0, names("card-limits"))
        return [line for line in run.err.splitlines() if line.startswith("note: ")]

    (note,) = notes(*named, *((address, "MERGED") for address in renamed))
    assert re.findall("`([^`]+)`", note) == renamed
    assert notes(*named) == []  # the control
    # One of another form may hold a password: it is counted, and not shown.
    secret = "https://octocat:hunter2@git.example.test/a/b/pull/1?token=abc"
    (note,) = notes(*named, (renamed[0], "OPEN"), (secret, "OPEN"))
    form = "https://github.com/<owner>/<repository>/pull/<number>"
    assert re.findall("`([^`]+)`", note) == [renamed[0], form]
    assert "1 not shown" in note and "hunter2" not in note and "abc" not in note


def test_nothing_in_the_comparison_becomes_a_link_a_mention_or_html(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The text goes into a pull request. Outside code spans it holds no sign that Markdown, or the
    host, makes more than text of."""
    hostile = "`<b>@octocat</b> #1 [x](https://example.test)\u202e\n## Differs\ud800"
    files = {
        file("differs"): with_pulls(
            "done", f"{PULL}1", title="[x](https://example.test)"
        ),
        file("not-read"): with_pulls("ready", f"{PULL}2"),
        file("other-host"): with_pulls("ready", ELSEWHERE),
        file("odd-state"): with_pulls("ready", f"{PULL}3"),
        LIMITS: with_pulls("doing", f"{PULL}4"),
    }
    given = states(
        root, (f"{PULL}1", "OPEN"), (f"{PULL}3", hostile), (hostile, "MERGED")
    )
    run = compare(capsys, shared(root, files), given)
    assert run.code == 1, run.err
    kinds = [line.partition(": ")[0] for line in run.err.splitlines()]
    assert kinds == ["problem", "note", "tasks read"] and "\u202e" not in run.err
    plain = re.sub(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", "", run.out)
    assert re.search(r"[<>@\[\]`]|#\d|https?:|www\.", plain) is None, plain
    # A state is shown as one word or not at all: another text may hold an address with a password.
    assert "another text" in run.out and "octocat" not in run.out
    assert re.findall(r"^#+ \w+", run.out, re.MULTILINE).count("## Differs") == 0
