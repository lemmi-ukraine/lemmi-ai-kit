"""The workspace a multi-service spec spans: its child repositories, its one team map, and the
guard every path a document cites passes before anything opens it.

A **service** is one repository directly inside the workspace, named by its folder,
and never the tracked location's specs repository. The **team map** is the one `team-map`
block of the tracked location's `AGENTS.md`: the workspace folder's own, or a child
repository's when the specs live in a repository of their own. This module finds it
and reports could-not-measure for none, two or a broken marker, naming every path, so no check
ever picks one copy silently. Reading the block's table is `spec_tables.read_team_map`'s.

Nothing here follows a link out of the workspace. A child that is a symlink or a Windows
junction is listed as skipped, never entered; an `AGENTS.md` that resolves outside the
workspace is never opened; and `guard` checks a cited path lexically, then again after
resolving links, before a caller opens it. Standard library only.
"""

from __future__ import annotations

import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

from lemmi_ai_kit.checks import marks_a_project
from lemmi_ai_kit.spec_tables import (
    CouldNotMeasure,
    SourceLine,
    read_document,
    shown,
)

TEAM_MAP = "team-map"
RULES_FILE = "AGENTS.md"
# kit-setup's marker syntax: `<!-- lemmi-ai-kit:begin <id> (<note>) -->` and
# `<!-- lemmi-ai-kit:end <id> -->`, each alone on its line.
MARKER_RE = re.compile(
    r"\s*<!--\s*lemmi-ai-kit:(?P<edge>begin|end)\s+(?P<id>[A-Za-z0-9_-]+)(?:\s.*?)?-->\s*"
)
# What a could-not-measure line says of a path the guard turned away. A link loop and a link
# to outside are one answer, because the guard cannot tell them apart.
NOT_OPENED = "it resolves outside the workspace or cannot be resolved; not opened"


@dataclass(frozen=True)
class Repository:
    name: str  # the folder name, which is the service's name everywhere
    path: Path


@dataclass(frozen=True)
class WorkspaceScan:
    workspace: Path
    repositories: tuple[Repository, ...]  # the services, sorted by name
    specs_repository: (
        Repository | None
    )  # the tracked location, when it is a child repository
    links_skipped: tuple[
        str, ...
    ]  # child entries that are symlinks or junctions, never entered


@dataclass(frozen=True)
class MarkedBlock:
    """One `<!-- lemmi-ai-kit:begin <id> -->` ... `end` block; `body` is the lines between."""

    path: Path
    begin_line: int
    end_line: int
    body: tuple[SourceLine, ...]

    @property
    def tracked_location(self) -> Path:
        """The folder whose `AGENTS.md` holds the block: the workspace or its specs repository."""
        return self.path.parent


@dataclass(frozen=True)
class GuardedPath:
    cited: str  # as the document wrote it
    path: (
        Path | None
    )  # the resolved path, safe to open; None when the cited path leaves
    left: (
        str | None
    )  # None when inside; "lexically" or "after resolving links" when it leaves


def _is_link(path: Path) -> bool:
    """A symlink, or on Windows a junction, which `Path.is_symlink` does not report."""
    if path.is_symlink():
        return True
    if sys.platform == "win32":
        try:
            return os.lstat(path).st_reparse_tag == stat.IO_REPARSE_TAG_MOUNT_POINT
        except OSError:
            return False
    return False


def present(path: Path) -> bool:
    """Whether anything sits at `path`. A link counts however it ends (dangling, looping or
    leading out of the workspace), so the reader reaches it and the guard turns it away by
    name. Could not measure when the system refuses to say: that is not "nothing there"."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"it could not be read ({type(error).__name__})"
        ) from None
    return True


def is_file(path: Path, named: Path | None = None) -> bool:
    """Whether `path` is a regular file, links followed; False when nothing is there or a
    folder is. Could not measure when the system refuses to say, a link loop included; the
    error names `named` when that is not `path` itself, where the file sits.

    `Path.is_file` answers False for such an error in some Python versions and raises in
    others, so the answer here comes from `os.stat`, which always raises."""
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        raise CouldNotMeasure(
            path if named is None else named,
            None,
            f"the file could not be read ({type(error).__name__})",
        ) from None


def _marks_a_repository(folder: Path) -> bool:
    """Whether `folder` holds a `.git` (a folder, or the file of a worktree or submodule).

    The entry is statted first, so an error other than absence raises, whatever the Python
    version does for `Path.is_dir`."""
    try:
        os.stat(folder / ".git")
    except (FileNotFoundError, NotADirectoryError):
        return False
    return marks_a_project(folder / ".git")


def _children(workspace: Path) -> tuple[list[Repository], list[str]]:
    """Every child repository (a folder holding `.git`), and every child link skipped.

    A child the run may not look into is could not measure, naming it: it could hold a
    repository, so neither direction of the scan can be trusted without it."""
    try:
        with os.scandir(workspace) as entries:
            children = sorted(entries, key=lambda entry: entry.name)
    except OSError as error:
        raise CouldNotMeasure(
            workspace,
            None,
            f"the workspace could not be listed ({type(error).__name__})",
        ) from None
    repositories: list[Repository] = []
    links: list[str] = []
    for entry in children:
        path = Path(entry.path)
        try:
            if _is_link(path):
                links.append(entry.name)
            elif entry.is_dir(follow_symlinks=False) and _marks_a_repository(path):
                repositories.append(Repository(entry.name, path))
        except OSError as error:
            raise CouldNotMeasure(
                path, None, f"the folder could not be read ({type(error).__name__})"
            ) from None
    return repositories, links


def _same(first: Path, second: Path) -> bool:
    return os.path.normcase(os.path.abspath(first)) == os.path.normcase(
        os.path.abspath(second)
    )


def scan_workspace(
    workspace: Path, tracked_location: Path | None = None
) -> WorkspaceScan:
    """The workspace's child repositories, with the tracked location's specs repository set
    apart when `tracked_location` is one of them (the checks never count it as a service)."""
    repositories, links = _children(workspace)
    specs = None
    if tracked_location is not None:
        specs = next(
            (repo for repo in repositories if _same(repo.path, tracked_location)), None
        )
    services = tuple(repo for repo in repositories if repo is not specs)
    return WorkspaceScan(workspace, services, specs, tuple(links))


def marked_blocks(workspace: Path, path: Path, block: str) -> list[MarkedBlock]:
    """Every `block` block of the file at `path`; none when the file is absent.

    Markers inside a code fence are examples, not blocks. A begin marker with no end, a second
    begin before the end and an end with no begin are each could not measure, as is a file
    that resolves outside the workspace or cannot be resolved, which is never opened; the file
    read is the path the guard returned.
    """
    if not present(path):
        return []
    guarded = guard(workspace, path).path
    if guarded is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    if not is_file(guarded, path):
        return []
    document = read_document(path, guarded)
    found: list[MarkedBlock] = []
    opened: SourceLine | None = None
    for line in document.lines:
        match = None if line.fenced else MARKER_RE.fullmatch(line.text)
        if match is None or match["id"] != block:
            continue
        if match["edge"] == "begin":
            if opened is not None:
                raise CouldNotMeasure(
                    path,
                    line.number,
                    f"a second begin marker of {block} before the end of the one at line {opened.number}",
                )
            opened = line
            continue
        if opened is None:
            raise CouldNotMeasure(
                path, line.number, f"an end marker of {block} with no begin marker"
            )
        body = document.lines[opened.number : line.number - 1]
        found.append(MarkedBlock(path, opened.number, line.number, body))
        opened = None
    if opened is not None:
        raise CouldNotMeasure(
            path, opened.number, f"a begin marker of {block} with no end marker"
        )
    return found


def find_team_map(workspace: Path) -> MarkedBlock:
    """The one `team-map` block, searched for in `<workspace>/AGENTS.md`, then in each child
    repository's `AGENTS.md`.

    None, two or more, or a broken marker is could not measure. "None" names every
    `AGENTS.md` path searched, in search order, the workspace's first; a block found
    with nothing between its markers is returned, so an empty result never stands for "none".
    """
    repositories, _ = _children(workspace)
    searched = [
        workspace / RULES_FILE,
        *(repo.path / RULES_FILE for repo in repositories),
    ]
    blocks = [
        block for path in searched for block in marked_blocks(workspace, path, TEAM_MAP)
    ]
    if not blocks:
        listed = ", ".join(shown(path, workspace) for path in searched)
        raise CouldNotMeasure(
            searched[0], None, f"no {TEAM_MAP} block in {listed}", searched
        )
    if len(blocks) > 1:
        places = ", ".join(
            f"{shown(block.path, workspace)}:{block.begin_line}" for block in blocks
        )
        paths = list(dict.fromkeys(block.path for block in blocks))
        raise CouldNotMeasure(
            blocks[0].path,
            blocks[0].begin_line,
            f"{len(blocks)} {TEAM_MAP} blocks, at {places}; no check picks one copy",
            paths,
        )
    return blocks[0]


def _within(path: str, root: str) -> bool:
    path, root = os.path.normcase(path), os.path.normcase(root)
    try:
        return os.path.commonpath([path, root]) == root
    except ValueError:  # another drive
        return False


def guard(workspace: Path, cited: str | Path, base: Path | None = None) -> GuardedPath:
    """Whether a path a document cites stays inside the workspace.

    `cited` is read relative to `base`, the workspace by default. It is normalised lexically
    first, and a path that leaves is never resolved; one that stays is then resolved, links
    and junctions included, and checked again. Only a path that passes both comes back with
    `path` set, and only that path may be opened.
    """
    as_cited = str(cited)
    root = os.path.normpath(os.path.abspath(workspace))
    lexical = os.path.normpath(os.path.join(os.path.abspath(base or workspace), cited))
    if not _within(lexical, root):
        return GuardedPath(as_cited, None, "lexically")
    try:
        resolved = Path(lexical).resolve()
        real_root = Path(root).resolve()
    except (
        OSError,
        RuntimeError,
        ValueError,
    ):  # a link loop or a name the system refuses
        return GuardedPath(as_cited, None, "after resolving links")
    if not _within(str(resolved), str(real_root)):
        return GuardedPath(as_cited, None, "after resolving links")
    return GuardedPath(as_cited, resolved, None)
