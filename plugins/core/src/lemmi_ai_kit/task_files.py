"""What the task files of a team project say, on disk or in one commit.

A task is a Markdown file directly in `tasks/`. `task_header` reads the header of one file; what needs
the other files is checked here: whether the team map has a service, whether one task that reads has
the slug another waits for, and blocked tasks that wait for each other. The files are read, never
changed, and never given up as a whole: a file that is not readable is named in `Files.unreadable`
with what is wrong and how to fix it, and is in no other part of the answer.

There is one reader. The files of a commit are copied into a temporary folder and read there, the team
map of that commit included, so nothing in the project changes and a commit gives what the same files
on disk give. No link is followed, neither `tasks/` and the files in it nor the way to a spec: a commit
holds only where a link leads, so the two could not agree.

Every text of a file is shown through `code`. Each function that cannot answer raises `CouldNotMeasure`,
whose text `reason` gives.
"""

from __future__ import annotations

import os
import re
import stat
import tempfile
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from lemmi_ai_kit import (
    plan_board,
    spec_tables,
    task_header,
    team_project,
    workspace,
)
from lemmi_ai_kit.git_objects import (
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
    _tree_entries,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.task_header import Finding, TeamTask, Unreadable

DEFAULT = "default"  # the `ref` that means the default branch of `origin`
TASKS = "tasks"

_SPECS = ".specs"
_PLAN = "tasks.md"
_NOT_READABLE = "spec not readable"

# What is taken out of a text from a file: control characters, the marks that turn the direction of
# the text after them, the two line ends of Unicode, and what is left of a name that is no UTF-8.
_HIDDEN_RE = re.compile(
    "[\\x00-\\x1f\\x7f-\\x9f\\u2028\\u2029\\u202a-\\u202e\\u2066-\\u2069\\ud800-\\udfff]"
)
# The files of a commit that are read, and what may stand in their way: a link has no files below it
# in a commit, so it is listed itself.
_NEEDED_RE = re.compile(
    rf"{re.escape(workspace.MAP_FILE)}|{re.escape(workspace.RULES_FILE)}|{TASKS}(?:/[^/]*)?"
    rf"|{re.escape(_SPECS)}(?:/[a-z0-9-]+(?:/{re.escape(_PLAN)})?)?"
)
_TASK_FILE_RE = re.compile(rf"{TASKS}/[^/]+\.md", re.IGNORECASE)
_LINK = "120000"
_GITLINK = "160000"


@dataclass(frozen=True)
class Spec:
    figure: str  # `<closed> of <all>`, `_NOT_READABLE`, or empty when there is no plan
    problems: tuple[str, ...] = ()


@dataclass(frozen=True)
class Files:
    """What the files of `tasks/` say. A file is in one of the three: a task, not readable, or
    without a header."""

    services: tuple[str, ...]  # the names the team map has
    tasks: Mapping[str, TeamTask]
    unreadable: Mapping[str, Sequence[Finding]]
    without_header: int
    notes: tuple[Finding, ...]
    specs: Mapping[str, Spec]  # for the slug of each task whose spec was asked for


# --- text of a file -------------------------------------------------------------------------


def plain(text: str) -> str:
    """`text` without the characters that hide or turn it."""
    return _HIDDEN_RE.sub("", text)


def code(text: str) -> str:
    """`text` as one code span, which adds no link, mention or markup: escaped text still became a
    link on a git host. Its fence is longer than each run of backticks inside it."""
    text = plain(text) or " "
    runs = [len(run) for run in re.findall("`+", text)]
    fence = "`" * (max(runs, default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def placed(file: str, line: int | None, text: str) -> str:
    """One message about a file."""
    where = code(file) if line is None else f"{code(file)}, line {line}"
    return f"{where}: {code(text)}"


def reason(problem: CouldNotMeasure, folder: Path) -> str:
    """A problem of `folder` itself in its own words, one of a file in it with the file's name."""
    if problem.path == folder:
        return problem.what
    return problem.render(folder)


# --- reading --------------------------------------------------------------------------------


def _content(path: Path) -> bytes | str | None:
    """The bytes of the file at `path`, or why they are not read; None for a folder."""
    if workspace.is_link(path):
        return "the file is a link, which is never followed; to fix, put the file itself here"
    try:
        mode = os.lstat(path).st_mode
        if stat.S_ISDIR(mode):
            return None
        if stat.S_ISREG(mode):
            return path.read_bytes()
    except OSError as error:
        what = f"the file could not be read ({type(error).__name__})"
        return f"{what}; to fix, make it readable"
    return "it is no regular file; to fix, put a text file here"


def _read_tasks(folder: Path) -> dict[str, TeamTask | Unreadable | None]:
    """What `read_task` says of each Markdown file directly in the `tasks/` of `folder`. A file whose
    bytes cannot be read is not readable."""
    tasks = folder / TASKS
    if workspace.is_link(tasks):
        what = (
            f"{TASKS}/ is a link, which is never followed; make it a folder of its own"
        )
        raise CouldNotMeasure(folder, None, what)
    if not workspace.is_folder(tasks):
        what = f"there is no folder {TASKS}/; make it, and keep one file per task in it"
        raise CouldNotMeasure(folder, None, what)
    try:
        names = sorted(os.listdir(tasks))
    except OSError as error:
        what = f"{TASKS}/ could not be listed ({type(error).__name__})"
        raise CouldNotMeasure(folder, None, what) from None
    read: dict[str, TeamTask | Unreadable | None] = {}
    for name in names:
        if not name.casefold().endswith(".md"):
            continue
        content = _content(tasks / name)
        if isinstance(content, bytes):
            read[name] = task_header.read_task(name, content)
        elif content is not None:
            slug = name.partition("-")[2].removesuffix(".md")
            read[name] = Unreadable(slug, (Finding(name, 1, content),), ())
    return read


def _circles(tasks: Mapping[str, TeamTask]) -> dict[str, str]:
    """For the slug of each blocked task that waits for itself through blocked tasks alone, the
    slugs of that circle. What a task in another status names is a record and no wait."""
    waiting = [
        plan_board.Task(task.slug, False, None, task.depends_on, 1, ())
        for task in tasks.values()
        if task.status == "blocked"
    ]
    return {
        task.id: ", ".join(f"`{other.id}`" for other in circle)
        for circle in plan_board.cycles(waiting)
        for task in circle
    }


def _across(
    read: Mapping[str, TeamTask | Unreadable | None], services: Collection[str]
) -> dict[str, list[Finding]]:
    """The problems of each task that only the team map and the other files show."""
    tasks = {name: task for name, task in read.items() if isinstance(task, TeamTask)}
    holders: dict[str, list[str]] = {}
    for name, found in read.items():
        if found is not None and found.slug is not None:
            holders.setdefault(found.slug, []).append(name)
    single = {
        name: task for name, task in tasks.items() if len(holders[task.slug]) == 1
    }
    circles = _circles(single)
    problems: dict[str, list[Finding]] = {}

    def refuse(name: str, line: int, text: str) -> None:
        found = problems.setdefault(name, [])
        problem = Finding(name, line, text)
        # A comma in a password cuts an address into two names, and each is not shown alike.
        if problem not in found:
            found.append(problem)

    for name, task in tasks.items():
        for service in task.services:
            if service not in services:
                shown = task_header.shown_value(", ".join(task.services), service)
                refuse(
                    name,
                    task.services_line,
                    f"`services` holds {shown}, which the team map does not have; to fix, write a "
                    f"name as the Service column of {workspace.MAP_FILE} has it",
                )
        for slug in task.depends_on:
            files = holders.get(slug, [])
            shown = ", ".join(f"`{file}`" for file in files)
            if not files:
                what = f"`{slug}`, and no task has this slug; to fix, write the slug of a task, or "
                what += "a wait in words between double quotes"
            elif len(files) > 1:
                what = f"`{slug}`, and {len(files)} files have this slug: {shown}; to fix, rename "
                what += "all but one of them"
            elif files[0] not in tasks:
                what = f"`{slug}`, whose file {shown} does not read; to fix, correct that file"
            else:
                continue
            refuse(name, task.depends_on_line, f"`depends-on` names {what}")
        if name in single and task.slug in circles:
            refuse(
                name,
                task.depends_on_line,
                f"blocked tasks wait for each other in a circle: {circles[task.slug]}; to fix, take "
                "a wait that is over out of `depends-on`, or change the status of one of them",
            )
    return problems


def _read_spec(folder: Path, slug: str) -> Spec:
    """How many tasks of the plan of `slug` are closed. No plan is no error: a spec may not have
    one yet."""
    path = folder
    try:
        for part in (_SPECS, slug, _PLAN):
            path = path / part
            if workspace.is_link(path):
                what = "it is a link, which is never followed; to fix, put the spec itself here"
                raise CouldNotMeasure(path, None, what)
            if not workspace.present(path):
                return Spec("")
    except CouldNotMeasure as problem:
        found: plan_board.Plan | list[CouldNotMeasure] = [problem]
    else:
        found = plan_board.read_plan(path)
    if isinstance(found, plan_board.Plan):
        closed = sum(task.closed for task in found.tasks)
        return Spec(f"{closed} of {len(found.tasks)}")
    problems = (
        placed(spec_tables.shown(each.path, folder), each.line, each.what)
        for each in found
    )
    return Spec(_NOT_READABLE, tuple(problems))


def read_folder(
    folder: Path, services: tuple[str, ...], with_spec: Callable[[TeamTask], bool]
) -> Files:
    """What the files below `folder`, the team project or the copy of a commit, say. `services` are the
    names of its team map; the spec of a task is read when `with_spec` says so."""
    read = _read_tasks(folder)
    unreadable: dict[str, Sequence[Finding]] = {
        name: found.problems
        for name, found in read.items()
        if isinstance(found, Unreadable)
    }
    unreadable |= _across(read, services)
    tasks = {
        name: found
        for name, found in read.items()
        if isinstance(found, TeamTask) and name not in unreadable
    }
    slugs = sorted({task.slug for task in tasks.values() if with_spec(task)})
    return Files(
        services=services,
        tasks=tasks,
        unreadable=dict(sorted(unreadable.items())),
        without_header=sum(found is None for found in read.values()),
        notes=tuple(
            note for found in read.values() if found is not None for note in found.notes
        ),
        specs={slug: _read_spec(folder, slug) for slug in slugs},
    )


# --- git ------------------------------------------------------------------------------------


def commit_of(project: Path, ref: str | None) -> str:
    """The id of the commit that `ref` names, of the current one without a `ref`."""
    name = "HEAD" if ref is None else ref
    if ref == DEFAULT:
        name = f"refs/remotes/origin/{team_project.project_branch(project)}"
    asked = ("rev-parse", "--verify", "--end-of-options", f"{name}^{{commit}}")
    try:
        return _git(project, *asked).decode("ascii", "replace").strip()
    except _GitFailed as failed:
        fix = (
            "make the first commit"
            if ref is None
            else f"give a branch or a commit that is there, or {DEFAULT} for the default branch"
        )
        what = f"{name} names no commit in the folder {project}; {fix} ({failed.line})"
        raise CouldNotMeasure(project, None, what) from None


def differs(project: Path, slugs: Iterable[str]) -> bool:
    """Whether a task file, the team map or the plan of a slug of `slugs` is another on disk than in
    the current commit, or is on one side only. git is asked, because it knows how it writes line ends
    and file names. A file it is told not to look at counts as different: nobody can say that it is
    the same."""
    has_file = workspace.present(workspace.map_path(project))
    team_map = workspace.MAP_FILE if has_file else workspace.RULES_FILE
    where = ("--", TASKS, _SPECS, team_map)
    status = ("--porcelain", "-z", "--no-renames", "--untracked-files=all")
    try:
        changed = _git(project, "status", *status, "--ignored=traditional", *where)
        held = _git(project, "ls-files", "-v", "-z", *where)
    except _GitFailed as failed:
        raise CouldNotMeasure(project, None, failed.line) from None
    names = [record[3:] for record in changed.split(b"\0")]
    names += [entry[2:] for entry in held.split(b"\0") if not entry.startswith(b"H")]
    used = {team_map, *(f"{_SPECS}/{slug}/{_PLAN}" for slug in slugs)}
    return any(
        name in used or _TASK_FILE_RE.fullmatch(name) is not None
        for name in map(os.fsdecode, names)
    )


def _not_copied(error: OSError) -> str:
    what = f"could not be copied into a temporary folder ({type(error).__name__})"
    return f"{what}; check that commit out and leave --ref out"


def _copy(project: Path, commit: str, folder: Path) -> None:
    """Puts the files of `commit` that are read into the empty `folder`. A link of the commit becomes
    one that leads to its own folder: it is only ever refused."""
    entries = _tree_entries(project, commit)
    needed = [
        entry
        for entry in entries
        if _NEEDED_RE.fullmatch(entry.path) and entry.mode != _GITLINK
    ]
    blobs = _blobs(project, sorted({entry.object_id for entry in needed}))
    if any(entry.path.startswith(f"{TASKS}/") for entry in entries):
        (folder / TASKS).mkdir()
    for entry in needed:
        path = workspace.guard(folder, entry.path).path
        try:
            if path is None:
                raise OSError("the name leads out of the folder")
            path.parent.mkdir(parents=True, exist_ok=True)
            if entry.mode == _LINK:
                path.symlink_to(".")
                continue
            with path.open("xb") as stream:  # never over a name this disk calls equal
                stream.write(blobs[entry.object_id])
        except OSError as error:
            what = f"{code(entry.path)} {_not_copied(error)}"
            raise CouldNotMeasure(folder, None, what) from None


def _services_of(folder: Path) -> tuple[str, ...]:
    """The services of the team map in the copy of a commit, found as it is found in a project."""
    block = team_project._team_map_of(folder)  # pyright: ignore[reportPrivateUsage]
    if block is None:
        raise CouldNotMeasure(folder, None, "it holds no team map")
    rows = spec_tables.read_team_map(block.path, block.body, block.begin_line)
    return tuple(dict.fromkeys(row.service for row in rows))


def read_commit(
    project: Path, commit: str, with_spec: Callable[[TeamTask], bool]
) -> Files:
    """What the files of `commit` say, as `read_folder` would of the same files on disk."""
    folder = project
    try:
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name).resolve()
            _copy(project, commit, folder)
            return read_folder(folder, _services_of(folder), with_spec)
    except CouldNotMeasure as problem:
        what = reason(problem, folder)
    except _GitFailed as failed:
        what = failed.line
    except OSError as error:
        what = f"the files {_not_copied(error)}"
    raise CouldNotMeasure(project, None, f"in the commit {commit}, {what}")
