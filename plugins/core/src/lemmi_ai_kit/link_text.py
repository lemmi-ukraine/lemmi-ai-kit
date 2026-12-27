"""A link of a repository that this checkout holds as a small text file.

Where `core.symlinks` is false, as in a clone made on Windows with its defaults, git writes a link
as a plain file that holds nothing but the link's text. A reader that opens it reads the name of
another file for the file itself. `to_open` gives the file such a one leads to, so a reader answers
as in a checkout with links, and `is_link` lets a reader that refuses a link refuse this one too.

Git's index says which file is a link, never the text alone. A reader asks git only about a file that
can be one: short, and without a line end. So most checkouts start no git to read. A writer asks about
every file it is to write (`takes_no_write`), since `git add` keeps the kind that the index has,
whatever the file holds by then. Within `one_run` each repository is asked once. Where git does not
answer, the file is read, and written, as it is. Nothing outside the repository is opened because of
such a text.
"""

from __future__ import annotations

import contextlib
import os
import stat
from collections.abc import Generator
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

from lemmi_ai_kit import workspace
from lemmi_ai_kit.git_objects import (
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.shared_branch import LINK
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.task_files import (
    _way,  # pyright: ignore[reportPrivateUsage]
    one_form,
)
from lemmi_ai_kit.team_project import (
    _index_entries,  # pyright: ignore[reportPrivateUsage]
)

NOT_FOLLOWED = "a link that leads to no file of its repository; not opened"

# What every refusal to write into such a text says, after the file's name or "it". A new file in the
# place of the text is not enough: `git add` keeps the kind that the index has for the name. Nor is it
# enough to take the link out of the index alone: `git commit <file>`, `git reset` and GitHub Desktop,
# which starts each commit with a reset, take the kind from the last commit again.
AS_TEXT = (
    "is a link that git wrote as a text file: git still keeps it as a link, so first delete it "
    "and commit that, then write it as a file of its own and commit again"
)

_LONGEST = 4096  # bytes: Linux holds no longer text of a link

# What git said in the run that goes on: by a repository's top folder, `_links_of` it.
_said: ContextVar[dict[Path, frozenset[str]] | None] = ContextVar("said", default=None)


@contextlib.contextmanager
def one_run() -> Generator[None]:
    """Until the block ends, git's answer about a repository is kept and not asked for again. For a
    run that changes no index and no setting of git; a block inside another one adds nothing."""
    token = _said.set({}) if _said.get() is None else None
    try:
        yield
    finally:
        if token is not None:
            _said.reset(token)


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
    return workspace.is_link(path) or _held(path) is not None


def is_text(path: Path) -> bool:
    """Whether the file at `path` is a link for git and holds its text here: a write into it changes
    where the link leads in every other checkout, or leaves a link that no system can make. A link that
    somebody made here is none."""
    return not workspace.is_link(path) and _held(path) is not None


def takes_no_write(path: Path) -> bool:
    """Whether git keeps the file at `path` as a link that this checkout holds as text, whatever stands
    there now: the link's text, that text with a line end which an editor added, a text of somebody's
    own, or nothing. The next commit makes what a write puts there the place the link leads to, and a
    colleague's clone cannot make such a link. A link on this disk is none, as in `is_text`.
    Git may have the link under a name in other letters: another case, or an accent written apart,
    where the disk takes the two for one file."""
    if workspace.is_link(path):
        return False
    here = _repository_of(path)
    if here is None or here.name in here.links:
        return here is not None
    wanted = one_form(here.name).casefold()
    return any(
        one_form(name).casefold() == wanted and not _is_another(here.top / name, path)
        for name in here.links
    )


def _held(path: Path) -> _Held | None:
    """The links of the repository that holds `path`, when `path` is one of them and is held as text;
    None for any other file, and when git does not say."""
    held = None if _text(path) is None else _repository_of(path)
    return held if held is not None and held.name in held.links else None


def _is_another(first: Path, second: Path) -> bool:
    """Whether something is at `first` that is not the file at `second`."""
    try:
        return not os.path.samefile(first, second)
    except OSError:
        return os.path.lexists(first)


def _repository_of(path: Path) -> _Held | None:
    """The links of the repository that holds `path`, whether or not `path` is one of them; None
    outside of any. A folder on the way that the system cannot look into, such as a link that loops,
    holds no repository here: whoever writes names it."""
    for top in path.parents:
        if os.path.lexists(top / workspace.GIT_ENTRY):
            break
    else:
        return None
    said = _said.get()
    links = None if said is None else said.get(top)
    if links is None:
        links = _links_of(top)
        if said is not None:
            said[top] = links
    return _Held(top, path.relative_to(top).as_posix(), links)


def _links_of(top: Path) -> frozenset[str]:
    """The links of the repository at `top`, when its checkout holds them as text; none in any other
    one, and when git does not say."""
    asked = ("--type=bool", "--default", "true", "--get", "core.symlinks")
    try:
        if _git(top, "config", *asked).strip() != b"false":
            return frozenset()
        entries = _index_entries(top)
    except _GitFailed:
        return frozenset()
    return frozenset(entry.path for entry in entries if entry.mode == LINK)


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
