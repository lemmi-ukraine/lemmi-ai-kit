"""`team-docs`: which docs of a team may be out of date (`stale`), and what changed in them (`changes`).

A team doc is a Markdown file in the docs home with header lines, which `doc_header` reads. `doc_paths`
compares the code that a doc covers with the default branch of each service. This module finds the files,
on disk or in one commit, and lays out the two reports. Nothing is fetched and nothing is written. Four
rules hold:

1. **Each team doc has one verdict.** One changed service is enough for "may be out of date", also when
   another service or path of the doc could not be checked, which is then named too. Without a
   change one entry that could not be checked makes the doc "not checked", and never "unchanged".
2. **The reader sees how old the answer is.** For each service that a doc names, the report says which
   branch was compared and on which day the clone last fetched it, or that the day is not known, and when
   the clone's `origin` is not the Clone URL in the team map or could not be read.
3. **No file is passed over without a word.** A file that cannot be read is named, and so is one with a code
   block or a comment that does not end. One without header lines is an older one and is counted. One with
   header lines in another place has no verdict; it is counted by itself, and a note names it. A link is
   not followed, and a repository inside the docs home is not entered, because no commit of the team
   project holds what is there; a note names both.
4. **A text from a file stays text**: it is shown as code. No path of this machine is in a report, but in
   a command to run, which needs the folder, and in the name of a file to correct.

Exit 0 when each doc reads, also when a service could not be checked, 1 when lines of a doc, or a file, do
not read, 2 when nothing could be done.
"""

from __future__ import annotations

import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath

from lemmi_ai_kit import (
    doc_header,
    doc_paths,
    progress_page,
    spec_tables,
    task_files,
    task_header,
    team_project,
    workspace,
)
from lemmi_ai_kit.doc_header import Covered, OtherFile, TeamDoc
from lemmi_ai_kit.doc_paths import Clone
from lemmi_ai_kit.git_objects import (
    _Entry,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.progress_page import Outcome
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.task_files import code, codes, placed
from lemmi_ai_kit.team_project import TeamProject

OUTDATED = "May be out of date"
NOT_CHECKED = "Not checked"
NO_CODE = "Describes no code"
UNCHANGED = "Unchanged"

_LINK = "120000"  # how git marks a link in a commit


@dataclass(frozen=True)
class _Docs:
    """What a run read, whichever command it is."""

    project: TeamProject
    services: Mapping[str, str | None]  # each with its Clone URL
    docs: tuple[TeamDoc, ...]  # in the order of their names
    without_header: int
    elsewhere: int  # files with header lines where they do not count
    unread: Mapping[str, str]  # each file that could not be read, with the reason
    notes: tuple[str, ...]


# --- the files of the docs home -------------------------------------------------------------


def _is_markdown(path: str) -> bool:
    return path.casefold().endswith(".md")


def _contents(top: Path, home: str, notes: list[str]) -> dict[str, bytes | str]:
    """Each Markdown file below the folder `home` of `top` with its bytes, or with a text that says why
    they are not read."""
    root = (top / home).resolve()
    if not workspace.is_folder(root):
        what = f"there is no docs home, the folder {home}/; to fix, make it, or name the folder of "
        what += f"the team docs in {team_project.TEAM_KIT_FILE} as {team_project.DOCS_HOME_KEY}"
        raise CouldNotMeasure(top, None, what)
    found: dict[str, bytes | str] = {}

    def named(path: str | Path) -> str:
        return (
            PurePosixPath(home) / Path(path).relative_to(root).as_posix()
        ).as_posix()

    def refused(error: OSError) -> None:
        what = f"the folder could not be read ({type(error).__name__}); to fix, make it readable"
        found[named(str(error.filename))] = what

    for place, folders, files in os.walk(root, onerror=refused):
        folders.sort()
        for name in sorted((*folders, *files)):
            path = Path(place, name)
            link = workspace.is_link(path)
            if _is_markdown(name) and (link or name in files):
                found[named(path)] = task_files.content_of(path) or b""
            elif link:
                what = "it is a link, which is never followed"
                notes.append(placed(named(path), None, what))
            elif name in folders and os.path.lexists(path / workspace.GIT_ENTRY):
                folders.remove(name)
                what = (
                    "it is a repository of its own, so its files are no team docs here"
                )
                notes.append(placed(named(path), None, what))
    return found


def _services_of(folder: Path) -> Mapping[str, str | None]:
    """The services that the team map of `folder` has, each with its Clone URL."""
    names = task_files.services_of(folder)  # says it when there is no map
    block = team_project.own_team_map(folder)
    urls = {} if block is None else team_project.clone_urls(block)
    return {name: urls.get(name) for name in names}


def _of_a_commit(
    project: Path, commit: str, notes: list[str]
) -> tuple[Mapping[str, str | None], str, dict[str, bytes | str]]:
    """The services, the docs home and its Markdown files as `commit` has them."""
    kit_file = team_project.TEAM_KIT_FILE

    def settings(copy: Path) -> tuple[Mapping[str, str | None], str]:
        kit = team_project.read_team_kit(copy)
        if kit.docs_home is None:
            raise CouldNotMeasure(copy, None, kit.docs_home_problem)
        return _services_of(copy), kit.docs_home

    services, home = task_files.in_a_copy(
        project,
        commit,
        workspace.KIT_FOLDER,
        lambda entry: entry.path == kit_file,
        settings,
    )

    def wanted(entry: _Entry) -> bool:
        link = entry.mode == _LINK
        if f"{home}/".startswith(f"{entry.path}/"):
            return link
        below = entry.path.startswith(f"{home}/")
        module = entry.mode == task_files.GITLINK
        return below and (link or module or _is_markdown(entry.path))

    def files(copy: Path) -> dict[str, bytes | str]:
        way = PurePosixPath(home)
        for part in (way, *way.parents):
            if workspace.is_link(copy / part):
                what = f"{code(part.as_posix())} is a link, and a commit holds only where it leads; "
                what += f"to fix, name the folder itself in {kit_file} as "
                raise CouldNotMeasure(copy, None, what + team_project.DOCS_HOME_KEY)
        return _contents(copy, home, notes)

    return services, home, task_files.in_a_copy(project, commit, home, wanted, files)


def _name_of(project: Path, home: str, doc: str) -> str:
    """The file `doc` as the report names it, from the top of the team project. Empty when it lies
    outside the docs home, both as it is written and by where its folder leads to."""
    given = project / doc
    # Unlike `Path.resolve`, this gives an answer for links that lead in a circle too.
    folder = Path(os.path.realpath(given.parent))
    asked = (Path(os.path.normpath(given)), folder / given.name)
    for path in asked:
        for root in (project / home, (project / home).resolve()):
            if path.is_relative_to(root):
                return (
                    PurePosixPath(home) / path.relative_to(root).as_posix()
                ).as_posix()
    return ""


def _read(folder: Path, ref: str | None, doc: str | None) -> _Docs:
    """The team docs of the team project whose top folder is `folder`, on disk or in the commit `ref`;
    only the file `doc` when one is given."""
    top = progress_page.top_of(folder)
    found = team_project.find_team_project(top)
    if found is None or not workspace.same_path(found.path, top):
        what = f"the folder {folder} is not the top folder of a team project"
        raise CouldNotMeasure(folder, None, what)
    notes: list[str] = []
    services = found.clone_urls
    home = found.docs_home
    if ref is None:
        contents = _contents(top, home, notes)
    else:
        commit = task_files.commit_of(top, ref)
        services, home, contents = _of_a_commit(top, commit, notes)
    if doc is not None:
        name = _name_of(top, home, doc)
        if name not in contents:
            one_form = task_files.one_form
            alike = (each for each in contents if one_form(each) == one_form(name))
            name = next(alike, name)
        if name not in contents:
            what = f"--doc {doc} names no Markdown file of the docs home; to fix, give its path from "
            what += f"the top of the team project, such as {home}/flows/payment.md"
            raise CouldNotMeasure(folder, None, what)
        contents, notes = {name: contents[name]}, []
    docs: list[TeamDoc] = []
    unread: dict[str, str] = {}
    others: list[OtherFile] = []
    for name, content in sorted(contents.items()):
        if isinstance(content, str):
            unread[name] = code(content)
            continue
        body = content.removeprefix(spec_tables.BYTE_ORDER_MARK)
        if (fault := task_header.not_text(body)) is not None:
            line, what, fix = fault
            unread[name] = f"line {line}: {code(f'{what}; to fix, {fix}')}"
            continue
        try:
            read = doc_header.read_doc(name, body.decode("utf-8"), doc is not None)
        except CouldNotMeasure as problem:
            what = (
                f"{problem.what}; to fix, close it, because it hides the lines below it"
            )
            unread[name] = f"line {problem.line}: {code(what)}"
            continue
        if isinstance(read, TeamDoc):
            docs.append(read)
        else:
            others.append(read)
            notes += read.notes
    elsewhere = sum(other.elsewhere for other in others)
    without_header = len(others) - elsewhere
    counts = (without_header, elsewhere)
    return _Docs(found, services, tuple(docs), *counts, unread, tuple(notes))


# --- the reports ----------------------------------------------------------------------------


def _section(title: str, lines: Iterable[str]) -> list[str]:
    listed = [f"- {line}" for line in lines]
    return [f"## {title}", "", *listed, ""] if listed else []


def _report(
    read: _Docs,
    title: str,
    body: Iterable[str],
    faults: Mapping[str, Sequence[str]],
    counts: str,
    notes: Iterable[str] = (),
) -> Outcome:
    """The report: `body`, then what does not read, then the counts. `faults` has those of each doc,
    none for a doc that reads, and decides the exit code with the files that could not be read."""
    unread = {name: (why,) for name, why in read.unread.items()}
    lines = (
        f"{code(name)}: {'; '.join(why)}"
        for name, why in sorted({**unread, **faults}.items())
        if why
    )
    end = (
        f"Docs read: {len(read.docs)}. {counts}",
        f"Files without header lines: {read.without_header}. "
        f"Files with header lines in another place: {read.elsewhere}. "
        f"Files that could not be read: {len(read.unread)}.",
    )
    section = _section("Not readable", lines)
    page = "\n".join((f"# {title}", "", *body, *section, *end, ""))
    said = tuple(f"note: {note}" for note in (*read.notes, *notes))
    return Outcome(page, said, 1 if section else 0)


def _judged(doc: TeamDoc, clones: Mapping[str, Clone]) -> tuple[str, date, str]:
    """The verdict on `doc`, the day of its `As of`, the oldest of several, and its line, with one
    indented line below it for each service that changed, then for each that was not checked."""
    owner = f"owner {code(doc.owner)}" if doc.owner else "owner not named"
    if isinstance(doc.as_of, str):
        what = (
            f"{code(doc.name)} ({owner}): no readable {doc_header.AS_OF}: {doc.as_of}"
        )
        return NOT_CHECKED, date.max, what
    if isinstance(doc.as_of, date):
        return NO_CODE, doc.as_of, f"{code(doc.name)} ({owner}): as of {doc.as_of}"
    changed: list[str] = []
    not_checked: list[str] = []
    days: list[date] = []
    for entry in doc.as_of:
        service, clone = code(entry.service), clones[entry.service]
        if entry.commit in clone.days:
            days.append(clone.days[entry.commit])
        if not entry.commit or clone.refused:
            why = clone.refused if entry.commit else "the doc says so"
            not_checked.append(f"{service} was not checked: {why}")
            continue
        answer = clone.answers[entry]
        if answer.changed:
            line = (
                f"{service} changed in {codes(path or '.' for path in answer.changed)}"
            )
            if answer.not_checked:
                line += f"; it was not checked in part: {answer.not_checked}"
            changed.append(line)
        elif answer.not_checked:
            not_checked.append(f"{service} was not checked: {answer.not_checked}")
    when = f", as of {min(days)}" if days else ""
    line = f"{code(doc.name)} ({owner}{when})"
    if said := (*changed, *not_checked):
        line = "\n  - ".join((f"{line}:", *said))
    verdict = OUTDATED if changed else NOT_CHECKED if not_checked else UNCHANGED
    return verdict, min(days, default=date.max), line


def _compared(service: str, clone: Clone) -> str:
    if clone.refused:
        return f"{code(service)}: not compared"
    day = "last fetch not known"
    if clone.fetched is not None:
        day = f"last fetched on {clone.fetched}"
    line = f"{code(service)}: compared with {code(clone.branch)}, {day}"
    if clone.elsewhere:
        line += f"; {clone.elsewhere}"
    return line


def stale(folder: Path, ref: str | None, doc: str | None) -> Outcome:
    """`team-docs stale` on the team project `folder`: a verdict on each team doc, on disk or in the
    commit `ref`, or on the file `doc` alone."""
    try:
        read = _read(folder, ref, doc)
    except CouldNotMeasure as problem:
        return progress_page.not_built(problem, folder, False, ())
    entries: dict[str, set[Covered]] = {}
    for each in read.docs:
        for entry in each.as_of if isinstance(each.as_of, tuple) else ():
            asked = entries.setdefault(entry.service, set())
            if entry.commit:
                asked.add(entry)
    clones = {
        service: doc_paths.ask(read.project, read.services, service, asked)
        if asked
        else Clone(refused="no doc names a commit of it")
        for service, asked in sorted(entries.items())
    }
    # A stable sort: docs of one day stay in the order of their names.
    judged = sorted(
        (_judged(each, clones) for each in read.docs), key=lambda one: one[1]
    )
    verdicts = {
        verdict: [line for found, _, line in judged if found == verdict]
        for verdict in (OUTDATED, NOT_CHECKED, NO_CODE, UNCHANGED)
    }
    shown = {**verdicts, UNCHANGED: verdicts[UNCHANGED] if doc else []}
    body = [line for name, lines in shown.items() for line in _section(name, lines)]
    compared = (_compared(service, clone) for service, clone in clones.items())
    outcome = _report(
        read,
        "Team docs and the code they describe",
        [*body, *_section("Services", compared)],
        {each.name: each.faults for each in read.docs},
        " ".join(f"{name}: {len(lines)}." for name, lines in verdicts.items()),
        (clone.note for clone in clones.values() if clone.note),
    )
    if any(isinstance(each.as_of, str) for each in read.docs):
        return Outcome(outcome.page, outcome.lines, 1)
    return outcome


def changes(folder: Path, ref: str | None, since: date) -> Outcome:
    """`team-docs changes` on the team project `folder`: the change lines of all team docs, on disk or
    in the commit `ref`, from the day `since` on."""
    try:
        read = _read(folder, ref, None)
    except CouldNotMeasure as problem:
        return progress_page.not_built(problem, folder, False, ())
    # A stable sort: docs of one day stay in the order of their names, lines of one doc in theirs.
    found = sorted(
        ((day, each.name, text) for each in read.docs for day, text in each.changes),
        key=lambda change: change[0],
        reverse=True,
    )
    listed = [
        f"- {day}, {code(name)}: {code(text)}"
        for day, name, text in found
        if day >= since
    ]
    return _report(
        read,
        f"Changes in the team docs since {since}",
        [*(listed or ["None."]), ""],
        {each.name: each.change_faults for each in read.docs},
        f"Changes listed: {len(listed)}.",
    )
