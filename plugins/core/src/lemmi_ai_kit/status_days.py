"""The day on which each task of a team project got the status it has.

It is read from git and stands in no file. The branch is walked from the commit of the page back, along
its first parents, so a change that came by a merge has the day of the merge: from that day on
everybody had it. The day is that of the commit which gave a file the status it has now, whatever was
written into the file since and whatever name it had before. A file under a new name is the same task
when its slug or its title is the same: two files of one template look alike to git, so a commit that
deletes one task and adds another shows them as one file with a new name.

A day is given only where git holds the answer. A status that is on disk and in no commit is
`NOT_COMMITTED`. In a shallow clone the oldest commit seems to add every file, so a status that goes
back to it is `NOT_KNOWN`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from lemmi_ai_kit.git_objects import (
    _blobs,  # pyright: ignore[reportPrivateUsage]
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.task_files import GITLINK
from lemmi_ai_kit.task_header import slug_of

NOT_COMMITTED = "not committed"
NOT_KNOWN = "not known"

_STATUS_RE = re.compile(r"^[ \t]*status[ \t]*:[ \t]*(\S*)", re.MULTILINE)
_TITLE_RE = re.compile(r"^#+[ \t]+(\S.*?)\s*$", re.MULTILINE)
_END_RE = re.compile(r"^---[ \t]*\r?$", re.MULTILINE)
_NO_FILE = "0" * 7


@dataclass(frozen=True)
class _Commit:
    day: str
    first: bool  # it has no parent here
    changes: list[_Change]


@dataclass(frozen=True)
class _Change:
    """One file in one commit: its name and the id of its content after it, and before it. An id that
    begins with `_NO_FILE` is that of no file; a submodule, whose content is not here, gets it too."""

    name: str
    content: str
    name_before: str
    content_before: str


@dataclass(frozen=True)
class _Text:
    """What one version of a task file says of itself, None for what it does not say."""

    status: str | None = None
    title: str | None = None


def _read(content: bytes) -> _Text:
    """The status in the header at the top of a task file, also when another line of that header does
    not read, and the first heading below it; neither for a file without a header."""
    text = content.decode("utf-8", "replace").removeprefix("\ufeff")
    first, _, rest = text.partition("\n")
    end = _END_RE.search(rest)
    if first.strip() != "---" or end is None:
        return _Text()
    status = _STATUS_RE.search(rest, 0, end.start())
    title = _TITLE_RE.search(rest, end.end())
    return _Text(status and status[1], title and title[1])


def _same_task(change: _Change, now: _Text, before: _Text) -> bool:
    """Whether the file that git shows under a new name is still the same task (the module's text)."""
    if change.name == change.name_before:
        return True
    slug = slug_of(Path(change.name).name)
    if slug is not None and slug == slug_of(Path(change.name_before).name):
        return True
    return now.title is not None and now.title == before.title


def _walk(project: Path, commit: str, folder: str) -> list[_Commit]:
    """What each commit from `commit` back did to the files of `folder`, the newest first. A name that git
    puts into quotes is of no task."""
    log = _git(
        project,
        *("log", "--first-parent", "-m", "--raw", "--no-abbrev", "-M"),
        *("--no-show-signature", "--no-color", "--no-ext-diff"),
        *("--format=commit %cs %P", commit, "--", f":(top,literal){folder}"),
        # Else the first commit of the history seems to change nothing.
        settings=("-c", "log.showRoot=true"),
    )
    commits: list[_Commit] = []
    for line in log.decode("utf-8", "replace").split("\n"):
        if line.startswith("commit "):
            _, day, *parents = line.split()
            commits.append(_Commit(day, not parents, []))
        elif line.startswith(":"):
            facts, *names = line.split("\t")
            mode_before, mode, before, after = facts[1:].split(" ")[:4]
            commits[-1].changes.append(
                _Change(
                    names[-1],
                    _NO_FILE if mode == GITLINK else after,
                    names[0],
                    _NO_FILE if mode_before == GITLINK else before,
                )
            )
    return commits


def days(
    project: Path, commit: str, folder: str, statuses: Mapping[str, str]
) -> dict[str, str]:
    """For each file of `folder` in `statuses`, whose value is the status it has on the page, the day
    from which the branch of `commit` had it."""
    if not statuses:
        return {}
    try:
        commits = _walk(project, commit, folder)
        # Asked only where the answer counts: each start of git takes its time on Windows.
        shallow = any(each.first for each in commits) and (
            _git(project, "rev-parse", "--is-shallow-repository").strip() == b"true"
        )
        changes = [change for each in commits for change in each.changes]
        ids = {i for each in changes for i in (each.content, each.content_before)}
        contents = _blobs(project, sorted(i for i in ids if not i.startswith(_NO_FILE)))
    except (_GitFailed, CouldNotMeasure):
        return dict.fromkeys(statuses, NOT_KNOWN)
    texts = {i: _read(content) for i, content in contents.items()}
    found: dict[str, str] = {}
    # The name that each file had at this place of the walk; the first change met says what the
    # commit of the page holds.
    names = {f"{folder}/{name}": name for name in statuses}
    met: set[str] = set()
    for each in commits:
        for change in each.changes:
            name = names.pop(change.name, None)
            if name is None:
                continue
            now = texts.get(change.content, _Text())
            before = texts.get(change.content_before, _Text())
            if name not in met and now.status != statuses[name]:
                found[name] = NOT_COMMITTED
            elif before.status != statuses[name] or not _same_task(change, now, before):
                found[name] = NOT_KNOWN if each.first and shallow else each.day
            else:
                names[change.name_before] = name
            met.add(name)
    return {name: found.get(name, NOT_COMMITTED) for name in statuses}
