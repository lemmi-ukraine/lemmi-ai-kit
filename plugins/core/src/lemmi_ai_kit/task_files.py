"""What the task files of a team project say, on disk or in one commit.

A task is a Markdown file directly in `tasks/`; one in a folder below it is only counted
(`Files.below`). `task_header` reads the header of one file; what needs the other files is checked
here: whether the team map has a service, whether one file has the slug that a task waits for, and
blocked tasks that wait for each other. The files are read, never
changed, and never given up as a whole: a file that is not readable is named in `Files.unreadable`
with what is wrong and how to fix it, and is in no other part of the answer. A folder below `tasks/`
that is not readable is named in `Files.unlisted` in the same way.

There is one reader. The files of a commit that it may read, and no others, are copied into a temporary
folder and read there, the team map of that commit included, so nothing in the project changes and a
commit gives what the same files on disk give. No link is followed, neither `tasks/` and the files in
it nor the way to a spec: a commit holds only where a link leads, so the two could not agree. A team
map that is reached through a link, or lies in a submodule, is read on disk where `team-project` reads it
too, and refused in a commit.

Every text of a file is shown through `code`. Each function that cannot answer raises `CouldNotMeasure`,
whose text `reason` gives.
"""

from __future__ import annotations

import os
import re
import stat
import tempfile
import unicodedata
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath
from typing import TypeVar

from lemmi_ai_kit import (
    plan_board,
    spec_tables,
    task_header,
    team_project,
    workspace,
)
from lemmi_ai_kit.git_objects import (
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _Entry,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
    _tree_entries,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.task_header import Finding, TeamTask, Unreadable

DEFAULT = "default"  # the `ref` that means the default branch of `origin`
TASKS = "tasks"

_Answer = TypeVar("_Answer")

_SPECS = ".specs"
_PLAN = "tasks.md"
_NOT_READABLE = "spec not readable"

# The way to a plan. In a commit nothing is below a link, so the link itself is listed.
_SPEC_RE = re.compile(rf"{re.escape(_SPECS)}(?:/[a-z0-9-]+(?:/{re.escape(_PLAN)})?)?")
_LINK = "120000"
GITLINK = "160000"
_MOST_LINKS = 40  # on the way to one file, as Linux has it; more are a loop


@dataclass(frozen=True)
class Spec:
    figure: str  # `<closed> of <all>`, `_NOT_READABLE`, or empty when there is no plan
    problems: tuple[str, ...] = ()
    source: str = ""  # the file, or the link on the way to it, that says so


@dataclass(frozen=True)
class Files:
    """What the files of `tasks/` say. A file is in one of the three: a task, not readable, or
    without a header."""

    services: tuple[str, ...]  # the names the team map has
    names: tuple[str, ...]  # of every Markdown file in `tasks/`
    tasks: Mapping[str, TeamTask]
    unreadable: Mapping[str, Sequence[Finding]]
    without_header: int
    below: tuple[str, ...]  # the Markdown files in folders below `tasks/`, not read
    unlisted: Mapping[str, str]  # folders below `tasks/` that are not readable, and why
    notes: tuple[Finding, ...]
    specs: Mapping[str, Spec]  # for the slug of each task whose spec was asked for


# --- text of a file -------------------------------------------------------------------------


def plain(text: str) -> str:
    """`text` without the characters that do not print, some of which hide or turn the text after
    them."""
    return team_project.printed(text, "")


def code(text: str) -> str:
    """`text` as one code span, which adds no link, mention or markup: escaped text still became a
    link on a git host. Its fence is longer than each run of backticks inside it."""
    text = plain(text) or " "
    runs = [len(run) for run in re.findall("`+", text)]
    fence = "`" * (max(runs, default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def codes(texts: Iterable[str]) -> str:
    return ", ".join(code(text) for text in texts)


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


def _is_task_file(path: str) -> bool:
    """Whether `path` is a Markdown file directly in `tasks/`."""
    folder, _, name = path.partition("/")
    return folder == TASKS and "/" not in name and name.casefold().endswith(".md")


def _is_below(path: str) -> bool:
    """Whether `path` is a Markdown file in a folder below `tasks/`."""
    folder, _, name = path.partition("/")
    return folder == TASKS and "/" in name and name.casefold().endswith(".md")


def _names_below(folder: Path) -> tuple[tuple[str, ...], dict[str, str]]:
    """The Markdown files in the folders below the `tasks/` of `folder`, and those of the folders that
    are not readable, with the reason; each from `tasks/` on. Nothing is looked for behind a link or in
    a repository of its own, since a commit does not hold it."""
    names: list[str] = []
    unlisted: dict[str, str] = {}
    tasks = folder / TASKS
    ahead = [tasks]
    while ahead:
        within = ahead.pop()
        try:
            entries = os.listdir(within)
            if within != tasks and workspace.GIT_ENTRY in entries:
                continue
            # Refused when only the names may be read: a file and a folder then look alike.
            os.lstat(os.path.join(within, "."))
            for path in (within / name for name in entries):
                shown = path.relative_to(folder).as_posix()
                if not workspace.is_link(path) and workspace.is_folder(path):
                    ahead.append(path)
                elif _is_below(shown):
                    names.append(shown.removeprefix(f"{TASKS}/"))
        except OSError as error:
            why = f"the folder could not be read ({type(error).__name__}), so the files in it are "
            why += "not counted; to fix, make it readable"
            unlisted[within.relative_to(tasks).as_posix()] = why
    return tuple(sorted(names)), dict(sorted(unlisted.items()))


def content_of(path: Path) -> bytes | str | None:
    """The bytes of the file at `path`, or why they are not read; None for a folder."""
    try:
        if workspace.is_link(path):
            return "the file is a link, which is never followed; to fix, put the file itself here"
        mode = os.lstat(path).st_mode
        if stat.S_ISDIR(mode):
            return None
        if stat.S_ISREG(mode):
            return path.read_bytes()
    except OSError as error:
        what = f"the file could not be read ({type(error).__name__})"
        return f"{what}; to fix, make it readable"
    return "it is no regular file; to fix, put a text file here"


def _read_tasks(
    folder: Path,
) -> tuple[dict[str, TeamTask | Unreadable | None], list[Finding]]:
    """What `read_task` says of each Markdown file directly in the `tasks/` of `folder`, and a note for
    each file without a header that has one further down. A file whose bytes cannot be read is not
    readable."""
    tasks = folder / TASKS
    try:
        if workspace.is_link(tasks):
            what = f"{TASKS}/ is a link, which is never followed; make it a folder of its own"
            raise CouldNotMeasure(folder, None, what)
        if not workspace.is_folder(tasks):
            what = f"there is no folder {TASKS}/; make it, and keep one file per task in it"
            raise CouldNotMeasure(folder, None, what)
        names = sorted(os.listdir(tasks))
        os.lstat(os.path.join(tasks, "."))  # refused when no file in it may be read
    except OSError as error:
        what = f"{TASKS}/ could not be read ({type(error).__name__}); to fix, make it readable"
        raise CouldNotMeasure(folder, None, what) from None
    read: dict[str, TeamTask | Unreadable | None] = {}
    lower_down: list[Finding] = []
    for name in names:
        if not _is_task_file(f"{TASKS}/{name}"):
            continue
        content = content_of(tasks / name)
        if isinstance(content, bytes):
            read[name] = task_header.read_task(name, content)
            line = None if read[name] else task_header.header_below(content)
            if line is not None:
                what = "a header starts here, below the first line of the file, so it is not read "
                what += "and the file counts as one without a header; to fix, put it "
                what += "above everything else in the file"
                lower_down.append(Finding(name, line, what))
        elif content is not None:
            refused = Finding(name, 1, content)
            read[name] = Unreadable(task_header.slug_of(name), (refused,), ())
    return read, lower_down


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
    """The problems of each task that only the team map and the other files show. A task may wait for
    one whose own file does not read: that file is named, and is in no circle, since nobody knows
    what it waits for. A file without a header is no task, so nothing can wait for it."""
    tasks = {name: task for name, task in read.items() if isinstance(task, TeamTask)}
    holders: dict[str, list[str]] = {}
    no_task: dict[str, list[str]] = {}  # for each slug the files that have no header
    for name, found in read.items():
        slug = task_header.slug_of(name) if found is None else found.slug
        if slug is not None:
            (no_task if found is None else holders).setdefault(slug, []).append(name)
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
            shown = ", ".join(f"`{file}`" for file in files or no_task.get(slug, []))
            if not files and shown:
                what = f"`{slug}`, and no file with this slug has a header: {shown}; to fix, give it "
                what += "a header, or write the wait in words between double quotes"
            elif not files:
                what = f"`{slug}`, and no task has this slug; to fix, write the slug of a task, or "
                what += "a wait in words between double quotes"
            elif len(files) > 1:
                what = f"`{slug}`, and {len(files)} files have this slug: {shown}; to fix, rename "
                what += "all but one of them"
            else:
                continue
            refuse(name, task.depends_on_line, f"`depends-on` names {what}")
        if task.slug in circles:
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
    fix = "make it readable"
    try:
        for part in (_SPECS, slug, _PLAN):
            path = path / part
            if not workspace.present(path):
                return Spec("")
            if workspace.is_link(path):
                fix = "put the spec itself here"
                raise CouldNotMeasure(
                    path, None, "it is a link, which is never followed"
                )
    except CouldNotMeasure as problem:
        what = f"{problem.what}; to fix, {fix}"
        found: plan_board.Plan | list[CouldNotMeasure] = [
            CouldNotMeasure(path, None, what)
        ]
    else:
        found = plan_board.read_plan(path)
    source = path.relative_to(folder).as_posix()
    if isinstance(found, plan_board.Plan):
        closed = sum(task.closed for task in found.tasks)
        return Spec(f"{closed} of {len(found.tasks)}", source=source)
    problems = (
        placed(spec_tables.shown(each.path, folder), each.line, each.what)
        for each in found
    )
    return Spec(_NOT_READABLE, tuple(problems), source)


def services_of(folder: Path) -> tuple[str, ...]:
    """The names that the team map of `folder` has."""
    block = team_project.own_team_map(folder)
    if block is None:
        what = "there is no team map: neither "
        what += f"{workspace.MAP_FILE} nor {workspace.RULES_FILE} holds one"
        raise CouldNotMeasure(folder, None, what)
    return team_project.map_services(block)


def read_folder(folder: Path, with_spec: Callable[[TeamTask], bool] | None) -> Files:
    """What the files below `folder`, the team project or the copy of a commit, say. The spec of a task
    is read when `with_spec` says so, and none without a `with_spec`."""
    services = services_of(folder)
    read, lower_down = _read_tasks(folder)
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
    slugs = sorted(
        {task.slug for task in tasks.values() if with_spec and with_spec(task)}
    )
    below, unlisted = _names_below(folder)
    return Files(
        services=services,
        names=tuple(read),
        tasks=tasks,
        unreadable=dict(sorted(unreadable.items())),
        without_header=sum(found is None for found in read.values()),
        below=below,
        unlisted=unlisted,
        notes=(
            *(note for found in read.values() if found for note in found.notes),
            *lower_down,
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


def same_repository(first: Path, second: Path) -> bool:
    """Whether two folders are checkouts of one repository, as its worktrees are."""
    try:
        stores = [
            folder
            / os.fsdecode(_git(folder, "rev-parse", "--git-common-dir")).rstrip("\n")
            for folder in (first, second)
        ]
    except _GitFailed:
        return False
    return os.path.samefile(*stores)


def _way(path: str, leads_to: Callable[[str], str | None]) -> tuple[set[str], str]:
    """The links on the way to `path`, and the file it ends at, all from the top of the project.
    `leads_to` gives the text of a link, None for what is none. The end is empty after a loop, and
    after a link that leaves the project, by `..` or by a path from the root: whatever is there, no
    commit holds it."""
    links: set[str] = set()
    followed = 0
    ahead = path.split("/")[::-1]
    place: list[str] = []
    while ahead:
        part = ahead.pop()
        if part in ("", "."):
            continue
        if part == "..":
            if not place:
                return links, ""
            place.pop()
            continue
        here = "/".join((*place, part))
        target = leads_to(here)
        if target is None:
            place.append(part)
            continue
        links.add(here)
        followed += 1
        if target.startswith("/") or followed > _MOST_LINKS:
            return links, ""
        ahead += target.split("/")[::-1]
    return links, "/".join(place)


def one_form(name: str) -> str:
    """`name` with each accent joined to its letter: a Mac may keep the two apart where git joins
    them."""
    return unicodedata.normalize("NFC", name)


def _is_ignored(project: Path, path: str) -> bool:
    """Whether git ignores `path` and tracks nothing in it. False when git does not say so."""
    try:
        _git(project, "check-ignore", "-q", "--", path)
    except _GitFailed:
        return False
    return True


def read_on_disk(project: Path, with_spec: Callable[[TeamTask], bool] | None) -> Files:
    """`read_folder` of the team project itself. A file in a folder below `tasks/` that git ignores is
    left out, since nobody else has it; one that is tracked all the same is not. The same goes for a
    folder that is not readable: git, asked for the files that it ignores, names none in there."""
    files = read_folder(project, with_spec)
    unlisted = {
        name: why
        for name, why in files.unlisted.items()
        if not _is_ignored(project, f"{TASKS}/{name}")
    }
    files = replace(files, unlisted=unlisted)
    if not files.below:
        return files
    asked = ("--others", "--ignored", "--exclude-standard", "-z", "--", TASKS)
    try:
        listed = os.fsdecode(_git(project, "ls-files", *asked))
    except _GitFailed as failed:
        raise CouldNotMeasure(project, None, failed.line) from None
    ignored = {one_form(name) for name in listed.split("\0")}
    below = (name for name in files.below if one_form(f"{TASKS}/{name}") not in ignored)
    return replace(files, below=tuple(below))


def differs(project: Path, files: Files) -> bool:
    """Whether a file that `files` was read from, on disk, is another one than in the current commit,
    or is on one side only. git is asked, because it knows how it writes line ends. Its list of names
    is compared too: it says nothing of a file inside a repository of its own, nor of a name that this
    disk calls equal to another. A file it is told not to look at counts as different, and so does a
    folder that is not readable: nobody can say that it is the same."""
    if files.unlisted:
        return True

    def leads_to(path: str) -> str | None:
        link = project / path
        return Path(os.readlink(link)).as_posix() if workspace.is_link(link) else None

    in_map_file = workspace.present(workspace.map_path(project))
    team_map = workspace.MAP_FILE if in_map_file else workspace.RULES_FILE
    links, followed = _way(team_map, leads_to)
    if not followed:
        return True
    maps = {*links, followed}
    # The map file is asked for in any case: when only the commit has it, its map is another one.
    where = ("--", TASKS, _SPECS, *sorted({*maps, workspace.MAP_FILE}))
    status = ("--porcelain", "-z", "--no-renames", "--untracked-files=no")
    try:
        changed = _git(project, "status", *status, *where)
        listed = _git(project, "ls-files", "-v", "--stage", "-z", *where)
    except _GitFailed as failed:
        raise CouldNotMeasure(project, None, failed.line) from None
    records = os.fsdecode(changed).split("\0")
    names = [record[3:] for record in records]
    # Of a file in a folder below `tasks/` only the name counts, so an edit (`M`) of it is no change.
    if any(record[:2].strip(" M") and _is_below(record[3:]) for record in records):
        return True
    held: list[str] = []
    for record in os.fsdecode(listed).split("\0")[:-1]:
        entry, _, name = record.partition("\t")
        tag, mode = entry.split(" ")[:2]
        if tag != "H":
            names.append(name)
        if mode != GITLINK:
            held.append(one_form(name))
    tasks = sorted(one_form(f"{TASKS}/{name}") for name in (*files.names, *files.below))
    if tasks != sorted(name for name in held if _is_task_file(name) or _is_below(name)):
        return True
    sources = {spec.source for spec in files.specs.values() if spec.source}
    if not (maps | sources).issubset(held):
        return True
    plans = {f"{_SPECS}/{slug}/{_PLAN}" for slug in files.specs}
    used = {workspace.MAP_FILE, *maps, *sources, *plans}
    return any(name in used or _is_task_file(name) for name in names)


def _map_of(project: Path, entries: Collection[_Entry], folder: Path) -> str:
    """The file of a commit that holds its team map, as `own_team_map` finds it on disk. Could not
    measure when it is a link, or lies behind one, or when a submodule is where it would be: no
    commit of the project holds what is in there. A link out of the project is not followed."""
    held = {entry.path: entry.mode for entry in entries}
    links = {entry.path: entry.object_id for entry in entries if entry.mode == _LINK}
    in_map_file = workspace.MAP_FILE in held
    team_map = workspace.MAP_FILE if in_map_file else workspace.RULES_FILE
    link = team_map
    end = workspace.MAP_FILE
    if workspace.MAP_FOLDER in links:
        texts = _blobs(project, sorted({*links.values()}))
        to = {path: os.fsdecode(texts[object_id]) for path, object_id in links.items()}
        end = _way(end, to.get)[1]
        if end in held or workspace.RULES_FILE not in held:
            link = workspace.MAP_FOLDER
    for around in PurePosixPath(end).parents:
        if held.get(str(around)) == GITLINK:
            what = f"{code(str(around))} is a submodule, and no commit of the project holds what is "
            what += f"in there, a team map or none; to fix, make {code(workspace.MAP_FOLDER)} a "
            what += "folder of the project's own, then commit the team map in it as "
            raise CouldNotMeasure(folder, None, f"{what}{workspace.MAP_FILE}")
    if link in links:
        what = f"{code(link)} is a link, and a commit holds only where it leads; to fix, commit "
        what += f"the team map itself as {workspace.MAP_FILE}"
        raise CouldNotMeasure(folder, None, what)
    return team_map


def _copy(
    project: Path,
    commit: str,
    folder: Path,
    kept: str,
    wanted: Callable[[_Entry], bool],
) -> None:
    """Puts the files of `commit` that are read into the empty `folder`: its team map, those that
    `wanted` names, and the folder `kept`, also when none of its files is wanted. A link of the commit
    becomes one that leads to its own folder: it is only ever refused. A submodule becomes a folder with
    git's entry alone, because no commit holds what is in it."""
    entries = _tree_entries(project, commit)
    team_map = _map_of(project, entries, folder)
    needed = [entry for entry in entries if entry.path == team_map or wanted(entry)]
    blobs = _blobs(
        project,
        sorted({entry.object_id for entry in needed if entry.mode != GITLINK}),
    )
    if any(entry.path.startswith(f"{kept}/") for entry in entries):
        (folder / kept).mkdir(parents=True)
    for entry in needed:
        path = workspace.guard(folder, entry.path).path
        try:
            if path is None:
                raise OSError("the name leads out of the folder")
            path.parent.mkdir(parents=True, exist_ok=True)
            if entry.mode == _LINK:
                path.symlink_to(".")
                continue
            if entry.mode == GITLINK:
                (path / workspace.GIT_ENTRY).mkdir(parents=True)
                continue
            with path.open("xb") as stream:  # never over a name this disk calls equal
                stream.write(blobs[entry.object_id])
        except FileExistsError:
            what = f"{code(entry.path)} and another file have names that this disk cannot tell "
            what += "apart; to fix, rename one of the two in git"
            raise CouldNotMeasure(folder, None, what) from None
        except OSError as error:
            what = f"{code(entry.path)} {_not_copied(error)}"
            raise CouldNotMeasure(folder, None, what) from None


def _not_copied(error: OSError) -> str:
    why = error.strerror or str(error)
    what = f"could not be copied into a temporary folder ({why}); to fix, make room there, or "
    return f"{what}rename the file in git when this disk refuses its name"


def in_a_copy(
    project: Path,
    commit: str,
    kept: str,
    wanted: Callable[[_Entry], bool],
    read: Callable[[Path], _Answer],
) -> _Answer:
    """What `read` says of a temporary folder that holds the files of `commit` as `_copy` puts them
    there. A problem it raises names the commit, and no longer that folder."""
    folder = project
    in_part = (
        "; to fix, when this is a partial clone, run git fetch --refetch --no-filter origin in the "
        f"folder {project}"
    )
    try:
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name).resolve()
            _copy(project, commit, folder, kept, wanted)
            return read(folder)
    except CouldNotMeasure as problem:
        # Only of an object that git does not hold here is the project itself named.
        missing = problem.path == project
        what = f"{problem.what}{in_part}" if missing else reason(problem, folder)
    except _GitFailed as failed:
        what = f"{failed.line}{in_part}"
    except OSError as error:
        what = f"the files {_not_copied(error)}"
    raise CouldNotMeasure(project, None, f"in the commit {commit}, {what}")


def read_commit(
    project: Path, commit: str, with_spec: Callable[[TeamTask], bool] | None
) -> Files:
    """What the files of `commit` say, as `read_folder` would of the same files on disk."""

    def wanted(entry: _Entry) -> bool:
        path = entry.path
        in_a_spec = with_spec is not None and _SPEC_RE.fullmatch(path) is not None
        read = path == TASKS or _is_task_file(path) or in_a_spec
        return read and entry.mode != GITLINK

    def read(folder: Path) -> Files:
        """The copy has no file below a folder of `tasks/`, so the commit is asked for their names."""
        files = read_folder(folder, with_spec)
        below = (
            entry.path.removeprefix(f"{TASKS}/")
            for entry in _tree_entries(project, commit)
            if _is_below(entry.path) and entry.mode != GITLINK
        )
        return replace(files, below=tuple(sorted(below)))

    return in_a_copy(project, commit, TASKS, wanted, read)
