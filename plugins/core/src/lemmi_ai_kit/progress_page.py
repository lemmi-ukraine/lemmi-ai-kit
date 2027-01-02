"""`board --page`: one page, `PROGRESS.md`, that shows where every task of a team stands.

`task_files` reads the tasks; this module lays the page out. One build ends in one of three ways: the
page is printed, written (`--write`), or only its problems and counts are said (`--check`). With
`--compare` no page is built: `task_compare` lays out the tasks against their pull requests, and that
comparison is printed in place of the page. Four rules hold:

1. **A number is never wrong without a word.** A file that is not readable is named with what is wrong
   and how to fix it, is in no table and no total, and the total says that it is incomplete: exit 1.
   So is a task whose spec has a `tasks.md` that `board` cannot read, but that task counts. A file
   without a header is counted as such and is no error; one whose header is not at its top is named in
   a note. The files in folders below `tasks/` are not read, and are counted when there are any, on
   disk without those that git ignores. Such a folder that is not readable is named, and that count
   says that it is incomplete: exit 1. No team map, no `tasks/`, or no commit: nothing is built,
   exit 2.
2. **The page says what it was built from.** The commit, the day, and "plus uncommitted changes" when
   a file it was built from is another one in that commit, or is in none. With `--ref` it is built
   from a commit alone, whatever is on disk. The same files, commit and day give the same bytes, but
   in a clone whose history is cut. An open task has the day from which it has its status
   (`status_days`), as a fact: no colour, no order by age or by person.
3. **A text from a file stays text.** Titles, waits, owners, names of services and of files, and every
   message are shown as code. Only a slug, which holds nothing but letters, digits and hyphens, is
   the text and the target of a link.
4. **Only the kit's own page is replaced.** Its first line is `MARK`. A page without that line, a
   link, and a page that changed after the run looked at it, which it does last, are left as they are:
   exit 2. So is a page that would differ in its commit and its day alone, which is no error. A page is
   written whole or not at all.
"""

from __future__ import annotations

import os
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from lemmi_ai_kit import (
    spec_tables,
    status_days,
    task_compare,
    task_files,
    task_header,
    team_project,
    whole_file,
    workspace,
)
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.task_files import TASKS, Files, code, codes, placed
from lemmi_ai_kit.task_header import Finding, Status, TeamTask

PAGE = "PROGRESS.md"
# The first line of every page, by which a later run knows its own. A release that changes it leaves
# every team with a page that it refuses to replace.
MARK = "<!-- lemmi-ai-kit:progress-page -->"

# Starting values, uncalibrated: one table up to ONE_TABLE open tasks, one per status up to GROUPS, a
# section per service above that. A closed task is listed for CLOSED_DAYS days.
ONE_TABLE = 20
GROUPS = 100
CLOSED_DAYS = 14

_LABELS: Mapping[Status, str] = {
    "in-progress": "In progress",
    "blocked": "Blocked",
    "ready": "Ready",
    "idea": "Idea",
    "done": "Done",
    "dropped": "Dropped",
}
_OPEN_COLUMNS = (
    *("Task", "Title", "Status since", "Services", "Owner"),
    *("Waits for", "Spec tasks closed"),
)
_CLOSED_COLUMNS = (
    *("Task", "Title", "Status", "Closed"),
    *("Services", "Owner", "Spec tasks closed"),
)

# What may differ in a page that is not written again; it stands at the start of a line, where no
# text from a file does.
_BUILT_RE = re.compile(r"^Built for [0-9-]+ from commit `[0-9a-f]+`")


@dataclass(frozen=True)
class Outcome:
    # What goes to the standard output: the page, or the comparison. Empty when neither is printed.
    page: str
    lines: tuple[str, ...]  # what goes to the error output
    exit_code: int


@dataclass(frozen=True)
class _Row:
    file: str
    task: TeamTask
    figure: str
    since: str = ""  # the day of its status, for an open task (`status_days`)


def _files(count: int) -> str:
    return "1 file" if count == 1 else f"{count} files"


def _in_folders(files: Files) -> list[str]:
    """What is said about the files in folders below `tasks/`; nothing when there is none."""
    if not files.below and not files.unlisted:
        return []
    said = f"In folders below `{TASKS}/`, so not read: {_files(len(files.below))}"
    if bad := len(files.unlisted):
        folders = "1 folder" if bad == 1 else f"{bad} folders"
        said += f". This count is incomplete: {folders} not readable"
    return [said]


def _lines(found: Iterable[Finding]) -> list[str]:
    """What is said about files of `tasks/`, on the page and on the error output alike."""
    return [placed(f"{TASKS}/{each.file}", each.line, each.text) for each in found]


def _not_readable(files: Files) -> list[str]:
    """Each problem of a file directly in `tasks/`, then each folder below it that is not readable."""
    in_files = (each for found in files.unreadable.values() for each in found)
    folders = files.unlisted.items()
    named = (placed(f"{TASKS}/{name}", None, why) for name, why in folders)
    return [*_lines(in_files), *named]


def _is_listed(task: TeamTask, day: date) -> bool:
    return task.closed is None or (day - task.closed).days <= CLOSED_DAYS


# --- the page -------------------------------------------------------------------------------


def _line(cells: Iterable[str]) -> str:
    """One line of a table. A pipe ends a cell, also inside code, unless a backslash is before it."""
    return "| " + " | ".join(cell.replace("|", "\\|") for cell in cells) + " |"


def _table(columns: Sequence[str], lines: Iterable[Iterable[str]]) -> list[str]:
    return [_line(columns), _line("---" for _ in columns), *map(_line, lines), ""]


def _cells(row: _Row) -> dict[str, str]:
    task = row.task
    waits = (*task.depends_on, *task.waits) if task.status == "blocked" else ()
    return {
        "Task": f"[{task.slug}]({TASKS}/{row.file})",
        "Title": code(task.title),
        "Status": _LABELS[task.status],
        "Status since": row.since,
        "Closed": "" if task.closed is None else task.closed.isoformat(),
        "Services": codes(task.services) or "team project",
        "Owner": "" if task.owner is None else code(task.owner),
        "Waits for": codes(waits),
        "Spec tasks closed": row.figure,
    }


def _task_table(rows: Iterable[_Row], columns: Sequence[str]) -> list[str]:
    cells = (_cells(row) for row in rows)
    return _table(columns, ([each[name] or "-" for name in columns] for each in cells))


def _by_status(rows: Sequence[_Row], level: str) -> list[str]:
    """A table for each open status that a task of `rows` has, under a heading of `level`."""
    lines: list[str] = []
    for status in task_header.OPEN_STATUSES:
        if group := [row for row in rows if row.task.status == status]:
            lines += [f"{level} {_LABELS[status]}", ""]
            lines += _task_table(group, _OPEN_COLUMNS)
    return lines


def _by_service(rows: Sequence[_Row], services: Iterable[str]) -> list[str]:
    """The totals of each service that has an open task, each with a link to its section, then the
    sections. A link leads to an anchor of its own: hosts make the link of a heading from its letters
    and digits alone, so `api.v1` and `apiv1` would share one."""
    # A list: two names may print alike.
    groups = [
        (
            f"Service {code(name)}",
            code(name),
            [row for row in rows if name in row.task.services],
        )
        for name in sorted(services)
    ]
    no_service = [row for row in rows if not row.task.services]
    groups.append(("Team project", "Team project", no_service))
    totals: list[list[str]] = []
    sections: list[str] = []
    for number, (heading, name, own) in enumerate(groups, start=1):
        if own:
            count = Counter(row.task.status for row in own)
            each = (str(count[status]) for status in task_header.OPEN_STATUSES)
            totals.append([f"[{name}](#tasks-{number})", str(len(own)), *each])
            sections += [f'<a name="tasks-{number}"></a>', "", f"## {heading}", ""]
            sections += _by_status(own, "###")
    labels = (_LABELS[status] for status in task_header.OPEN_STATUSES)
    lines = _table(("Service", "Open", *labels), totals)
    if none := [name for _, name, own in groups if not own]:
        lines += [f"No open task: {', '.join(none)}.", ""]
    several = "A task of several services is in the line and the section of each."
    return [*lines, f"{several} The total counts it once.", "", *sections]


def _rows(files: Files, day: date, since: Mapping[str, str]) -> list[_Row]:
    """The tasks that the page lists, by status, first service and slug; those of no service last."""
    listed = (
        _Row(name, task, files.specs[task.slug].figure, since.get(name, ""))
        for name, task in files.tasks.items()
        if _is_listed(task, day)
    )

    def order(row: _Row) -> tuple[int, bool, tuple[str, ...], str]:
        task = row.task
        first = task.services[:1]
        status = task_header.STATUSES.index(task.status)
        return status, not first, first, task.slug

    return sorted(listed, key=order)


def _render(
    files: Files, commit: str, day: date, uncommitted: bool, since: Mapping[str, str]
) -> str:
    count = Counter(task.status for task in files.tasks.values())
    all_open = sum(count[status] for status in task_header.OPEN_STATUSES)
    rows = _rows(files, day, since)
    open_rows = [row for row in rows if row.task.closed is None]
    closed_rows = [row for row in rows if row.task.closed is not None]
    total = "1 task" if len(files.tasks) == 1 else f"{len(files.tasks)} tasks"
    total = f"**{total}**: {all_open} open, {len(files.tasks) - all_open} closed."
    if bad := len(files.unreadable):
        total += f" The total is incomplete: {_files(bad)} not readable, listed below."
    lines = [
        MARK,
        "# Progress",
        "",
        f"Nobody edits this page. `board --page --write` builds it from the headers of the files in "
        f"`{TASKS}/`: to change a line here, change the file of that task.",
        "",
        f"Built for {day.isoformat()} from commit `{commit}`"
        + (" plus uncommitted changes." if uncommitted else "."),
        "",
        total,
        "",
        *_table(
            [_LABELS[status] for status in task_header.STATUSES],
            [[str(count[status]) for status in task_header.STATUSES]],
        ),
        f"Without a header, so not counted: {_files(files.without_header)}.",
        "",
    ]
    for said in _in_folders(files):
        lines += [f"{said}.", ""]
    if len(open_rows) > GROUPS:
        lines += _by_service(open_rows, files.services)
    elif len(open_rows) > ONE_TABLE:
        lines += _by_status(open_rows, "##")
    elif open_rows:
        columns = (*_OPEN_COLUMNS[:2], "Status", *_OPEN_COLUMNS[2:])
        lines += ["## Open tasks", "", *_task_table(open_rows, columns)]
    if named := _not_readable(files):
        lines += ["## Not readable", "", *(f"- {line}" for line in named), ""]
    if closed_rows:
        summary = f"Closed in the last {CLOSED_DAYS} days: {len(closed_rows)}"
        lines += ["<details>", f"<summary>{summary}</summary>", ""]
        lines += [*_task_table(closed_rows, _CLOSED_COLUMNS), "</details>", ""]
    return "\n".join(lines)


# --- the command ----------------------------------------------------------------------------


def _said(files: Files, day: date, notes: Iterable[str] = ()) -> list[str]:
    """The problems, the notes with `notes` after them, and the counts of a run. A closing day to come
    is a slip, but not when it is the next day: it may be that day already where another member
    lives."""
    in_specs = [line for spec in files.specs.values() for line in spec.problems]
    to_come = [
        placed(
            f"{TASKS}/{name}",
            None,
            f"`closed` is {task.closed}, which is after {day}: no task is closed on a day "
            "to come; to fix, write the day it was closed",
        )
        for name, task in files.tasks.items()
        if task.closed is not None and (task.closed - day).days > 1
    ]
    return [
        *(f"problem: {line}" for line in [*_not_readable(files), *in_specs]),
        *(f"note: {line}" for line in [*_lines(files.notes), *to_come, *notes]),
        f"tasks read: {len(files.tasks)}, without a header: {files.without_header}, "
        f"not readable: {len(files.unreadable)}",
        *_in_folders(files),
    ]


def _without_the_build(lines: Iterable[str]) -> list[str]:
    """The lines of a page without the day and the commit it was built for."""
    return [_BUILT_RE.sub("", line) for line in lines]


def _write(project: Path, page: str) -> str:
    """Writes the page into the project, or leaves the one that is there; says which."""
    path = project / PAGE
    was: bytes | None = None
    try:
        if workspace.is_link(path):
            what = (
                f"{PAGE} is a link, which is never written through; take the link away"
            )
            raise CouldNotMeasure(project, None, what)
        if workspace.present(path):
            # A named pipe is not read: nobody may ever write to it.
            was = path.read_bytes() if path.is_file() else b""
            old = spec_tables.split_lines(was.decode("utf-8", "replace"))
            if old[:1] != [MARK]:
                what = (
                    f"{PAGE} was not written by this command, so it stays as it is; give it "
                    "another name, then run the command again"
                )
                raise CouldNotMeasure(project, None, what)
            new = spec_tables.split_lines(page)
            if _without_the_build(old) == _without_the_build(new):
                return f"{PAGE} not changed: nothing but the commit or the day would differ"
        whole_file.write_whole(path, page.encode("utf-8"), was)
    except whole_file.ChangedMeanwhile:
        what = f"{PAGE}: {whole_file.CHANGED}"
        raise CouldNotMeasure(project, None, what) from None
    except OSError as error:
        what = f"{PAGE} could not be written ({error.strerror or type(error).__name__})"
        raise CouldNotMeasure(project, None, f"{what}; it is as it was") from None
    return f"{PAGE} written"


def top_of(folder: Path) -> Path:
    """`folder`, links resolved, when it is the top of a repository, as a team project is. Its team map
    is looked for where the tasks are, so that a commit is asked for its own."""
    if not folder.is_absolute():
        what = f"--project {folder} is a relative path; every path argument is absolute"
        raise CouldNotMeasure(folder, None, what)
    if not workspace.is_folder(folder):
        raise CouldNotMeasure(folder, None, f"--project {folder} is not a folder")
    if not workspace.present(folder / workspace.GIT_ENTRY):
        what = f"the folder {folder} is not a git repository of its own with a team map"
        raise CouldNotMeasure(folder, None, what)
    return folder.resolve()


def _elsewhere(folder: Path, of_a_commit: bool) -> Path | None:
    """The team project, when `folder` is another folder of the team: the page would be written where
    nobody asked for it, as in the main checkout of a worktree. A worktree is no other folder for the
    page of a commit, which needs no team map there."""
    try:
        found = team_project.find_team_project(folder) if folder.is_absolute() else None
        if found is None or os.path.samefile(found.path, folder):
            return None
        if of_a_commit and task_files.same_repository(found.path, folder):
            return None
    except (CouldNotMeasure, OSError, RuntimeError):  # the last for a loop of links
        return None
    return found.path


def not_built(
    problem: CouldNotMeasure, folder: Path, of_a_commit: bool, said: Iterable[str]
) -> Outcome:
    """Of a wrong folder nothing else is said: a way out would be taken there."""
    what = task_files.reason(problem, folder)
    if right := _elsewhere(folder, of_a_commit):
        what = "--project must name the top folder of the team project, which holds the team map: "
        what += f"give --project {right}"
    lines = [*said, f"could not measure: {what}"]
    return Outcome("", tuple(map(task_files.plain, lines)), 2)


def run(folder: Path, ref: str | None, day: date, write: bool, check: bool) -> Outcome:
    """`board --page` on the team project `folder`: the page of the files on disk, or of the commit
    `ref`, for `day`. It is printed unless `write` or `check` is set."""

    def listed(task: TeamTask) -> bool:
        return _is_listed(task, day)

    said: list[str] = []
    try:
        folder = top_of(folder)
        commit = task_files.commit_of(folder, ref)
        if ref is None:
            files = task_files.read_on_disk(folder, listed)
            uncommitted = task_files.differs(folder, files)
        else:
            files = task_files.read_commit(folder, commit, listed)
            uncommitted = False
        said += _said(files, day)
        statuses = {
            name: task.status
            for name, task in files.tasks.items()
            if task.closed is None
        }
        since = status_days.days(folder, commit, TASKS, statuses)
        page = _render(files, commit, day, uncommitted, since)
        if write:
            said.append(_write(folder, page))
    except CouldNotMeasure as problem:
        return not_built(problem, folder, ref is not None, said)
    in_a_spec = any(spec.problems for spec in files.specs.values())
    faulty = files.unreadable or files.unlisted or in_a_spec
    return Outcome("" if write or check else page, tuple(said), 1 if faulty else 0)


def compare(folder: Path, states: Path) -> Outcome:
    """`board --page --compare` on the team project `folder`: the tasks of the default branch against
    the states of their pull requests in the file `states`. It writes nothing, and it is no fault
    when tasks differ. No spec is read, since the comparison says nothing about one."""
    try:
        folder = top_of(folder)
        given = task_compare.read_states(states, folder)
        commit = task_files.commit_of(folder, task_files.DEFAULT)
        files = task_files.read_commit(folder, commit, None)
    except CouldNotMeasure as problem:
        return not_built(problem, folder, True, ())
    text = task_compare.render(files, commit, given)
    # The day decides no verdict. It is today's for one note, on a closing day that is still to come.
    said = _said(files, date.today(), task_compare.not_used(files, given))
    return Outcome(text, tuple(said), 1 if files.unreadable else 0)
