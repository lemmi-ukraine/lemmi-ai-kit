"""The workspace a multi-service spec spans: its child repositories, its one team map, and the
guard every path a document cites passes before anything opens it.

A **service** is one repository directly inside the workspace, named by its folder,
and never the tracked location's specs repository. The **team map** is the one `team-map`
block of the tracked location's `AGENTS.md`: the workspace folder's own, or a child
repository's when the specs live in a repository of their own. This module finds it
and reports could-not-measure for none, two or a broken marker, naming every path, so no check
ever picks one copy silently. Reading the block's table is `spec_tables.read_team_map`'s.

It also writes the blocks, for `service-index`: `placed_blocks` returns the bytes a file would
hold with each block in place, replacing a block where it stands and keeping every byte outside
the blocks, line endings included, and `write_file` writes them through the guard. A broken or
repeated marker is could not measure, so nothing is written over a block it cannot find.

Nothing here follows a link out of the workspace. A child that is a symlink or a Windows
junction is never entered: one that leads out of the workspace or loops is could not measure,
since it may hold a service nothing else reaches, and one that stays inside, whose target the
scan reaches on its own, is listed as skipped; an `AGENTS.md` that resolves outside the
workspace is never opened; and `guard` checks a cited path lexically, then again after
resolving links, before a caller opens it. Standard library only.
"""

from __future__ import annotations

import itertools
import os
import re
import stat
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeAlias

from lemmi_ai_kit.checks import marks_a_project
from lemmi_ai_kit.spec_tables import (
    BYTE_ORDER_MARK,
    HEADING_RE,
    CouldNotMeasure,
    Document,
    SourceLine,
    read_document,
    shown,
)

TEAM_MAP = "team-map"
OVERVIEW = "workspace-overview"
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
    ]  # child links that stay inside the workspace, never entered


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


def is_link(path: Path) -> bool:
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


def _mode(path: Path, named: Path | None, kind: str) -> int | None:
    """The mode of what sits at `path`, links followed; None when nothing is there. Could not
    measure when the system refuses to say, a link loop included; the error says which `kind`
    of entry was asked for and names `named` when that is not `path` itself, where the entry
    sits.

    `Path.is_file` and `Path.is_dir` answer False for such an error in some Python versions
    and raise in others, so the answer here comes from `os.stat`, which always raises."""
    try:
        return os.stat(path).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return None
    except OSError as error:
        raise CouldNotMeasure(
            path if named is None else named,
            None,
            f"the {kind} could not be read ({type(error).__name__})",
        ) from None


def is_file(path: Path, named: Path | None = None) -> bool:
    """Whether `path` is a regular file, links followed; False when nothing is there or a
    folder is. Could not measure when the system refuses to say (`_mode`)."""
    mode = _mode(path, named, "file")
    return mode is not None and stat.S_ISREG(mode)


def is_folder(path: Path, named: Path | None = None) -> bool:
    """Whether `path` is a folder, links followed; False when nothing is there or a file is.
    Could not measure when the system refuses to say (`_mode`)."""
    mode = _mode(path, named, "folder")
    return mode is not None and stat.S_ISDIR(mode)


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
            if is_link(path):
                if guard(workspace, entry.name).path is None:
                    raise CouldNotMeasure(
                        path,
                        None,
                        "a link that leads out of the workspace or loops; it is not entered",
                    )
                links.append(entry.name)
            elif entry.is_dir(follow_symlinks=False) and _marks_a_repository(path):
                repositories.append(Repository(entry.name, path))
        except OSError as error:
            raise CouldNotMeasure(
                path, None, f"the folder could not be read ({type(error).__name__})"
            ) from None
    return repositories, links


def same_path(first: Path, second: Path) -> bool:
    """Whether two paths name one place, read lexically, case folded where the system folds it."""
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
            (repo for repo in repositories if same_path(repo.path, tracked_location)),
            None,
        )
    services = tuple(repo for repo in repositories if repo is not specs)
    return WorkspaceScan(workspace, services, specs, tuple(links))


def marked_blocks(workspace: Path, path: Path, block: str) -> list[MarkedBlock]:
    """Every `block` block of the file at `path`; none when the file is absent.

    A file that resolves outside the workspace or cannot be resolved is could not measure and
    never opened; the file read is the path the guard returned. The markers are read as
    `blocks_in` reads them.
    """
    if not present(path):
        return []
    guarded = guard(workspace, path).path
    if guarded is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    if not is_file(guarded, path):
        return []
    return blocks_in(read_document(path, guarded), block)


def blocks_in(document: Document, block: str) -> list[MarkedBlock]:
    """Every `block` block of `document`.

    Markers inside a code fence are examples, not blocks. A begin marker with no end, a second
    begin before the end and an end with no begin are each could not measure.
    """
    path = document.path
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


def _team_map_blocks(workspace: Path) -> tuple[list[Path], list[MarkedBlock]]:
    """Every `AGENTS.md` searched for the team map, in search order (the workspace's first,
    then each child repository's), and every `team-map` block they hold."""
    repositories, _ = _children(workspace)
    searched = [
        workspace / RULES_FILE,
        *(repo.path / RULES_FILE for repo in repositories),
    ]
    blocks = [
        block for path in searched for block in marked_blocks(workspace, path, TEAM_MAP)
    ]
    return searched, blocks


def find_team_map(workspace: Path) -> MarkedBlock:
    """The one `team-map` block, searched for in `<workspace>/AGENTS.md`, then in each child
    repository's `AGENTS.md`.

    None, two or more, or a broken marker is could not measure. "None" names every
    `AGENTS.md` path searched, in search order, the workspace's first; a block found
    with nothing between its markers is returned, so an empty result never stands for "none".
    """
    searched, blocks = _team_map_blocks(workspace)
    if not blocks:
        listed = ", ".join(shown(path, workspace) for path in searched)
        raise CouldNotMeasure(
            searched[0], None, f"no {TEAM_MAP} block in {listed}", searched
        )
    return _one(workspace, blocks)


def existing_team_map(workspace: Path) -> MarkedBlock | None:
    """The one `team-map` block, searched for as `find_team_map` searches, or None when no
    `AGENTS.md` searched holds one: the state before the first write. Two or more, or a
    broken marker, is could not measure, as it is for `find_team_map`."""
    _, blocks = _team_map_blocks(workspace)
    return _one(workspace, blocks) if blocks else None


def _one(workspace: Path, blocks: Sequence[MarkedBlock]) -> MarkedBlock:
    """The one block; could not measure naming every place when there are more."""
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


# --- writing the blocks -----------------------------------------------------------------------

LINE_END_RE = re.compile(r"\r\n|\r|\n")
# One line of a file being rewritten: its text and the ending it had. None takes the file's
# own ending: the line is new.
_Line: TypeAlias = tuple[str, str | None]


def _lines_with_ends(text: str) -> list[_Line]:
    """`text` cut where an editor numbers its lines (`spec_tables.split_lines`), each line with
    the ending it had; the last line's is "" when the file does not end with one."""
    lines: list[_Line] = []
    start = 0
    for end in LINE_END_RE.finditer(text):
        lines.append((text[start : end.start()], end.group()))
        start = end.end()
    if start < len(text):
        lines.append((text[start:], ""))
    return lines


def _new(texts: Sequence[str]) -> list[_Line]:
    return [(text, None) for text in texts]


def placed_blocks(
    workspace: Path,
    path: Path,
    blocks: Sequence[tuple[str, Sequence[str]]],
    header: Sequence[str],
) -> bytes:
    """The bytes the file at `path` would hold with each of `blocks` in place.

    `blocks` are ids with their lines, begin marker to end marker, in the order they go in the
    file. A block the file holds is replaced where it stands. A missing block goes after the
    nearest block before it in `blocks`, or else before the nearest one after it; with none of
    them in the file, they all go at the top, under the title when the first line is a `#`
    title. Every byte outside the blocks is kept, line endings and a byte order mark included,
    and the new lines take the file's first line ending. A file that does not exist yet is
    `header`, then the blocks.

    Could not measure, before anything is written: a block with broken markers, two of one
    block, two blocks that overlap, and a file that resolves outside the workspace, which is
    never opened.
    """
    if not present(path):
        created = [*header]
        for _, lines in blocks:
            created += ["", *lines]
        return ("\n".join(created) + "\n").encode("utf-8")
    opened = guard(workspace, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    if not is_file(opened, path):
        raise CouldNotMeasure(path, None, "it is not a file")
    document = read_document(path, opened)
    try:
        data = opened.read_bytes()
        text = data.removeprefix(BYTE_ORDER_MARK).decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be read again ({type(error).__name__})"
        ) from None
    lines = _lines_with_ends(text)
    if len(lines) != len(document.lines):
        raise CouldNotMeasure(path, None, "the file changed while it was read")
    located = _located(document, blocks)
    new = {block: list(block_lines) for block, block_lines in blocks}
    order = [block for block, _ in blocks]
    if located:
        placed = _replaced(lines, located, order, new)
    else:
        placed = _inserted(lines, document, order, new)
    ending = next((end for _, end in lines if end), "\n")
    pieces: list[str] = []
    for position, (line, end) in enumerate(placed):
        if end is None or (not end and position < len(placed) - 1):
            end = ending
        pieces.append(line + end)
    mark = BYTE_ORDER_MARK if data.startswith(BYTE_ORDER_MARK) else b""
    return mark + "".join(pieces).encode("utf-8")


def _located(
    document: Document, blocks: Sequence[tuple[str, Sequence[str]]]
) -> dict[str, MarkedBlock]:
    """Each of `blocks` the document holds, by id; could not measure for two of one block or
    for two blocks that overlap, since no rewrite could tell which lines are whose."""
    located: dict[str, MarkedBlock] = {}
    for block, _ in blocks:
        found = blocks_in(document, block)
        if len(found) > 1:
            raise CouldNotMeasure(
                document.path,
                found[1].begin_line,
                f"a second {block} block; the first begins at line {found[0].begin_line}",
            )
        if found:
            located[block] = found[0]
    spans = sorted((found.begin_line, found.end_line) for found in located.values())
    for (_, end), (begin, _) in itertools.pairwise(spans):
        if begin <= end:
            raise CouldNotMeasure(document.path, begin, "two marked blocks overlap")
    return located


def _replaced(
    lines: Sequence[_Line],
    located: dict[str, MarkedBlock],
    order: Sequence[str],
    new: dict[str, list[str]],
) -> list[_Line]:
    """`lines` with each located block replaced where it stands, and each missing block
    beside its nearest neighbour in `order`, a blank line between them."""
    before: dict[str, list[str]] = {}
    after: dict[str, list[str]] = {}
    for position, block in enumerate(order):
        if block in located:
            continue
        earlier = [other for other in order[:position] if other in located]
        if earlier:
            after.setdefault(earlier[-1], []).append(block)
        else:
            later = next(other for other in order[position + 1 :] if other in located)
            before.setdefault(later, []).append(block)
    starts = {found.begin_line - 1: block for block, found in located.items()}
    placed: list[_Line] = []
    index = 0
    while index < len(lines):
        block = starts.get(index)
        if block is None:
            placed.append(lines[index])
            index += 1
            continue
        if before.get(block) and placed and placed[-1][0].strip():
            placed += _new([""])
        for missing in before.get(block, []):
            placed += _new([*new[missing], ""])
        placed += _new(new[block])
        for missing in after.get(block, []):
            placed += _new(["", *new[missing]])
        index = located[block].end_line
        if after.get(block) and index < len(lines) and lines[index][0].strip():
            placed += _new([""])
    return placed


def _inserted(
    lines: Sequence[_Line],
    document: Document,
    order: Sequence[str],
    new: dict[str, list[str]],
) -> list[_Line]:
    """`lines` with every block at the top: under the `#` title when the first line is one,
    else before the first line, a blank line between the blocks and after them."""
    first = document.lines[0] if document.lines else None
    heading = (
        None if first is None or first.fenced else HEADING_RE.fullmatch(first.text)
    )
    titled = heading is not None and len(heading[1]) == 1
    at = 1 if titled else 0
    piece: list[str] = [""] if titled else []
    for position, block in enumerate(order):
        if position:
            piece.append("")
        piece += new[block]
    rest = list(lines[at:])
    if rest and rest[0][0].strip():
        piece.append("")
    return [*lines[:at], *_new(piece), *rest]


def write_file(workspace: Path, path: Path, data: bytes) -> int:
    """Write `data` to `path` through the guard and return the file's size on disk; a path
    that resolves outside the workspace is could not measure and never opened."""
    opened = guard(workspace, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    try:
        opened.write_bytes(data)
        return os.path.getsize(opened)
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be written ({type(error).__name__})"
        ) from None
