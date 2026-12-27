"""A link of a repository that this checkout holds as a small text file.

Where `core.symlinks` is false, as in a clone made on Windows with its defaults, git writes a link
as a plain file that holds nothing but the link's text. A reader that opens it reads the name of
another file for the file itself. `to_open` gives the file such a one leads to, so a reader answers
as in a checkout with links, and `is_link` lets a reader that refuses a link refuse this one too.

Git's index says which file is a link, never the text alone. Git is asked only about a file that can
be one: short, and without a line end. So most checkouts start no git here. Where git does not
answer, the file is read as it is. Nothing outside the repository is opened because of such a text.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

from lemmi_ai_kit import workspace
from lemmi_ai_kit.git_objects import (
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.shared_branch import LINK
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.task_files import _way  # pyright: ignore[reportPrivateUsage]
from lemmi_ai_kit.team_project import (
    _index_entries,  # pyright: ignore[reportPrivateUsage]
)

NOT_FOLLOWED = "a link that leads to no file of its repository; not opened"

_LONGEST = 4096  # bytes: Linux holds no longer text of a link


@dataclass(frozen=True)
class _Held:
    """The links of the repository at `top`, by their paths in it, where the checkout holds them as
    text; `name` is the one that was asked for."""

    top: Path
    name: str
    links: frozenset[str]

    def text(self, name: str) -> str | None:
        """The text of the link `name`; None for what is no link, or is one on this disk."""
        if name not in self.links or workspace.is_link(self.top / name):
            return None
        inside = workspace.guard(self.top, name).path
        return None if inside is None else _text(inside)


def to_open(folder: Path, path: Path) -> Path | None:
    """The path to open for the file at `path`: the one that `workspace.guard` gives within `folder`,
    None when it gives none, and for a link held as text the file that it leads to, through other
    links too. None as well when such a text leads out of `folder`. Could not measure when it leads
    to another place outside the repository, to itself, or to the repository's top folder."""
    opened = workspace.guard(folder, path).path
    held = None if opened is None else _held(opened)
    if opened is None or held is None:
        return opened
    end = _way(held.name, held.text)[1]
    inside = workspace.guard(held.top, end).path if end else None
    if inside is not None:
        return workspace.guard(folder, inside).path
    if workspace.guard(folder, _text(opened) or "", base=opened.parent).path is None:
        return None
    raise CouldNotMeasure(path, None, NOT_FOLLOWED)


def is_link(path: Path) -> bool:
    """Whether the entry at `path` is a link, on this disk or for git alone."""
    return workspace.is_link(path) or is_text(path)


def is_text(path: Path) -> bool:
    """Whether the file at `path` is a link for git and holds its text here: a write into it changes
    where the link leads in every other checkout, or leaves a link that no system can make."""
    return _held(path) is not None


def _held(path: Path) -> _Held | None:
    """The links of the repository that holds `path`, when `path` is one of them and is held as text;
    None for any other file, and when git does not say."""
    if _text(path) is None:
        return None
    for top in path.parents:
        if workspace.present(top / workspace.GIT_ENTRY):
            break
    else:
        return None
    asked = ("--type=bool", "--default", "true", "--get", "core.symlinks")
    try:
        if _git(top, "config", *asked).strip() != b"false":
            return None
        links = {entry.path for entry in _index_entries(top) if entry.mode == LINK}
    except _GitFailed:
        return None
    name = path.relative_to(top).as_posix()
    return _Held(top, name, frozenset(links)) if name in links else None


def _text(path: Path) -> str | None:
    """What the file at `path` holds, when that can be the text of a link; else None."""
    try:
        status = os.stat(path)
        if not stat.S_ISREG(status.st_mode) or not 0 < status.st_size <= _LONGEST:
            return None
        data = path.read_bytes()
        return None if b"\n" in data or b"\0" in data else os.fsdecode(data)
    except (OSError, UnicodeError):
        return None
