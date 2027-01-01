"""The workspace a multi-service spec spans: its child repositories, its one team map, and the
guard every path a document cites passes before anything opens it.

A **service** is one repository directly inside the workspace, named by its folder,
and never the tracked location's specs repository; in a monorepo, a service folder of the one
repository, named by its path. The **team map** is the one `team-map`
block of the tracked location's map file, `.ai/team-map.md`: the workspace folder's own, or a
child repository's when the specs live in a repository of their own. The `AGENTS.md` beside
it, which sessions load, holds the **pointer**: a `team-map` block with no table, naming the
map file. A workspace written before the map file existed keeps the table in that `AGENTS.md`
instead, the old layout, which every reader still reads.

`search_team_map` looks in the workspace folder, then in each child repository by name, at the
map file and then at `AGENTS.md`. A block in a map file is the map. A block in `AGENTS.md`
holding a line with a pipe outside a code fence is a table, read with every refusal of a
table; one without is a pointer, which counts only beside a map file in its own folder. Two
map files, two blocks among the `AGENTS.md` files, a pointer with no map file beside it, a
broken marker and no block at all are each could not measure, naming every path, so no check
ever picks one copy silently. One pair is one copy: a map file and a table in the `AGENTS.md`
of the same folder, one of which holds every row of the other with every non-empty cell
unchanged, are a move or a way back that stopped halfway; readers take the fuller, the map
file's when they hold the same, and any other such pair is could not measure. Reading the
block's table is `spec_tables.read_team_map`'s.

`team_map_at` says which map counts at a folder, the folder being its workspace, and
`listing_tracked_location` whether the map that counts at a repository's parent lists that
repository as a service: the share's rules, which `usage_team` keeps, taking a map they cannot
read as no map. `kit_project` is the folder whose `.ai/` a session's lessons and usage belong
in: the nearest folder holding `.ai/` from a folder up to its git top, else the tracked location
(the team project) of the one map at the git top's parent that counts there and lists the
repository (`listing_team_project`, which judges every map that counts there, its services
sitting in that folder, stops on such a map the kit refuses, and stops on an entry it cannot
read when that folder shows a team), a linked worktree no map lists by its own folder looked up as
its main folder (`main_worktree`), else `checks.find_project_root`.

It also writes the blocks, for `service-index`, and finds them for every reader: the team map and
the overview, and in the map file alone the provenance block below them (`PROVENANCE`), which
records what service-index read of each service and which `provenance` composes and parses, and the
clones block (`CLONES`);
`MarkedBlock.in_map_file` says whether a block stands in a map file. `placed_blocks` returns the
bytes a file would hold with each block in place, replacing a block where it stands, taking out
the blocks it is told to remove, and keeping every other byte, line endings included;
`write_file` writes them through the guard, `make_folder` makes the map file's folder through
it, and `remove_file` removes the map file through it on the way back to the old layout, after
which `remove_empty_folder` removes the folder when the map file was all it held. A file that changed
since its caller read it is neither written nor removed. A broken or
repeated marker is could not measure, so nothing is written over a block it cannot find, and so
is a git merge conflict (`merge_conflict`): any in a map file, which only the kit writes, with
the recovery that takes the file from one side; and in a file the team also writes by hand, one
over the block, with a recovery by hand. A conflict elsewhere in such a file stops nothing.

A monorepo's service folders are a service-index matter (`service_index.service_scan`); this
module gives it what touches the file system: whether a repository names its service folders
(`declares_service_folders`), and each declared pattern checked before any folder is listed
(`pattern_refusal`) and expanded inside the repository one segment at a time
(`expand_pattern`), never entering a link, within a bound on the folders listed.

Nothing here follows a link out of the workspace. A child that is a symlink or a Windows
junction is never entered, wherever it leads, and is listed as skipped for the callers to name;
it stops no run, since a team-map service behind one is a row without a folder, which spec-check
reports. A map file or an `AGENTS.md` that resolves outside the workspace is never opened; and
`guard` checks a cited path lexically, then again after resolving links, before a caller opens
it. Standard library only.
"""

from __future__ import annotations

import fnmatch
import itertools
import json
import os
import re
import stat
import sys
import tomllib
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TypeAlias, cast

from lemmi_ai_kit.checks import find_project_root, marks_a_project
from lemmi_ai_kit.git_objects import (
    _git,  # pyright: ignore[reportPrivateUsage]
    _GitFailed,  # pyright: ignore[reportPrivateUsage]
    a_shell_reads_the_default_branch,
)

# `_is_row` is the line test `read_table` applies, so a block in `AGENTS.md` is a table exactly
# when the table reader would read one there; `spec_tables.py` keeps the predicate private.
# `_cells` is its cell splitter, which rule 2 of the kit project uses to read a map's service
# names before the reader's refusals apply.
from lemmi_ai_kit.spec_tables import (
    BYTE_ORDER_MARK,
    DELIMITER_ROW_RE,
    HEADING_RE,
    TEAM_MAP_COLUMNS,
    CouldNotMeasure,
    Document,
    SourceLine,
    TeamMapRow,
    _cells,  # pyright: ignore[reportPrivateUsage]
    _is_row,  # pyright: ignore[reportPrivateUsage]
    # The refusal of a code block that never closes, which `read_document` makes; a kit
    # block's reader makes it after looking for a merge conflict (`read_kit_document`).
    _refuse_open_fences,  # pyright: ignore[reportPrivateUsage]
    fences,
    read_document,
    read_team_map_table,
    shown,
    split_values,
)
from lemmi_ai_kit.whole_file import (
    CHANGED,
    ChangedMeanwhile,
    stop_if_changed,
    write_whole,
)

TEAM_MAP = "team-map"
OVERVIEW = "workspace-overview"
PROVENANCE = "workspace-provenance"
CLONES = "workspace-clones"  # `clone_facts` composes and parses it
RULES_FILE = "AGENTS.md"
# The team map's file, under its tracked location: the table and the overview, which no
# instruction file loads. `AGENTS.md` beside it holds the pointer.
MAP_FOLDER = ".ai"
MAP_NAME = "team-map.md"
MAP_FILE = f"{MAP_FOLDER}/{MAP_NAME}"
# The two list columns, which the interrupted pair's comparison reads as the merge normalises
# them, and the team map's empty token.
PRODUCES, CONSUMES = TEAM_MAP_COLUMNS[-2:]
SERVICE = TEAM_MAP_COLUMNS[0]
EMPTY = "-"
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
    """A service: a repository directly inside the workspace, named by its folder, or a service
    folder of a monorepo, named by its path from the repository's top folder (`apps/web`).
    A monorepo's service folder carries the folders of the other services inside it (`inner`),
    which its walk skips, and the repository's top folder (`top`) with the names of the lock files
    git tracks there (`top_locks`), which its test command may read; a repository carries none of
    them."""

    name: str  # the folder name, or a monorepo folder's path, the service's name everywhere
    path: Path
    inner: tuple[Path, ...] = ()
    top: Path | None = None
    top_locks: tuple[str, ...] = ()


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
    # In a monorepo, what the discovery of its service folders says: each folder with how it
    # was found, then its notes. None outside a monorepo.
    service_folders: tuple[str, ...] | None = None


@dataclass(frozen=True)
class MarkedBlock:
    """One `<!-- lemmi-ai-kit:begin <id> -->` ... `end` block; `body` is the lines between."""

    path: Path
    begin_line: int
    end_line: int
    body: tuple[SourceLine, ...]

    @property
    def in_map_file(self) -> bool:
        """Whether the block stands in a map file, `<folder>/.ai/team-map.md`, rather than in
        an `AGENTS.md`."""
        return self.path.name == MAP_NAME and self.path.parent.name == MAP_FOLDER

    @property
    def tracked_location(self) -> Path:
        """The workspace or its specs repository: two levels up from a map file
        (`<folder>/.ai/team-map.md`), else the folder whose `AGENTS.md` holds the block."""
        if self.in_map_file:
            return self.path.parent.parent
        return self.path.parent


@dataclass(frozen=True)
class TeamMapSearch:
    """What `search_team_map` found. `block` is the copy every reader reads: the map file's, an
    old layout's table, or the fuller of an interrupted pair; None when no file searched holds
    a `team-map` block. The other three say which kinds sit in the map's folder, so
    service-index can tell an interrupted pair (`map_file` and `old_table`) from a map it only
    rewrites."""

    # Every file looked at, in search order, the workspace's first.
    searched: tuple[Path, ...]
    block: MarkedBlock | None
    # The map file's block.
    map_file: MarkedBlock | None
    # A block in `AGENTS.md` that holds a table: the old layout, or half of a pair.
    old_table: MarkedBlock | None
    # A block in `AGENTS.md` that holds no table, beside `map_file`.
    pointer: MarkedBlock | None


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


def _children(
    workspace: Path, only: Collection[str] | None = None
) -> tuple[list[Repository], list[str]]:
    """Every child repository (a folder holding `.git`), and every child link skipped.

    A child the run may not look into is could not measure, naming it: it could hold a
    repository, so neither direction of the scan can be trusted without it. With `only`, the children
    of these folder names alone are looked into."""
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
        if only is not None and entry.name not in only:
            continue
        path = Path(entry.path)
        try:
            if is_link(path):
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
    workspace: Path,
    tracked_location: Path | None = None,
    only: Collection[str] | None = None,
) -> WorkspaceScan:
    """The workspace's child repositories, with the tracked location's specs repository set
    apart when `tracked_location` is one of them (the checks never count it as a service).
    `only` as in `_children`: for a caller that asks about these folder names and no other."""
    repositories, links = _children(workspace, only)
    specs = None
    if tracked_location is not None:
        specs = next(
            (repo for repo in repositories if same_path(repo.path, tracked_location)),
            None,
        )
    services = tuple(repo for repo in repositories if repo is not specs)
    return WorkspaceScan(workspace, services, specs, tuple(links))


# --- a monorepo's service folders ------------------------------------------------------------

# The lead's list of a monorepo's service folders, in the team project beside the map file: one
# relative POSIX path or pattern per line, `#` comments and `!` exclusions. When it is there it is
# the only source.
SERVICE_FOLDERS_FILE = f"{MAP_FOLDER}/service-folders.txt"
# The files at a repository's top folder that may declare its service folders, and the keys
# that make one of the four structured ones a declaration: `package.json` `workspaces`,
# `lerna.json` `packages`, uv's `[tool.uv.workspace]` and Cargo's `[workspace]`. The other two,
# `pnpm-workspace.yaml` and `go.work`, declare by being there.
PACKAGE_JSON, PNPM_WORKSPACE, LERNA_JSON = (
    "package.json",
    "pnpm-workspace.yaml",
    "lerna.json",
)
PYPROJECT_TOML, CARGO_TOML, GO_WORK = "pyproject.toml", "Cargo.toml", "go.work"
DECLARATION_KEYS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (PACKAGE_JSON, ("workspaces",)),
    (LERNA_JSON, ("packages",)),
    (PYPROJECT_TOML, ("tool", "uv", "workspace")),
    (CARGO_TOML, ("workspace",)),
)
DECLARATION_FILES = (
    PACKAGE_JSON,
    PNPM_WORKSPACE,
    LERNA_JSON,
    PYPROJECT_TOML,
    CARGO_TOML,
    GO_WORK,
)
# The bounds of one discovery: the folders one pattern's expansion lists, and the folders found.
# Past either the run stops: a list cut short would drop services silently.
MAX_LISTED = 20_000
MAX_FOUND = 200
_PATTERN_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]")
_PATTERN_DRIVE_RE = re.compile(r"[A-Za-z]:")
GLOB = "**"


class ListingBound(Exception):
    """A pattern's expansion listed more than `MAX_LISTED` folders: nothing it found is used."""


@dataclass(frozen=True)
class Expansion:
    """The folders a pattern names, walking from the repository's top folder, and the links it
    met there, by their path from that folder; a link is named, never entered."""

    folders: tuple[Path, ...]
    links: tuple[str, ...]


def pattern_refusal(pattern: str) -> str | None:
    """Why a declared pattern may not be expanded, checked before any folder is listed; None
    when it may. Refused: an empty pattern, a control character, an absolute path or a drive, a
    backslash, braces, a character class and a `..` segment, any of which could name a folder
    outside the repository or one this reader cannot match as the tool would."""
    if not pattern or _PATTERN_CONTROL_RE.search(pattern):
        return "it is empty or holds a control character"
    if pattern.startswith("/") or _PATTERN_DRIVE_RE.match(pattern):
        return "an absolute path"
    if "\\" in pattern:
        return "a backslash"
    if "{" in pattern or "}" in pattern:
        return "braces, which this reader does not expand"
    if "[" in pattern or "]" in pattern:
        return "a character class, which this reader does not read"
    if ".." in pattern.split("/"):
        return "a .. segment, which can leave the repository"
    return None


def pattern_parts(pattern: str) -> tuple[str, ...]:
    """The segments of a pattern `pattern_refusal` passed, `.` and empty ones dropped: none for
    the repository's top folder itself."""
    return tuple(part for part in pattern.split("/") if part not in ("", "."))


def path_matches(parts: Sequence[str], path: Sequence[str]) -> bool:
    """Whether the folder whose path segments are `path` matches the pattern `parts`: `*` and
    `?` within a segment, `**` across any number of them, compared as text."""
    if not parts:
        return not path
    if parts[0] == GLOB:
        return any(path_matches(parts[1:], path[at:]) for at in range(len(path) + 1))
    return (
        bool(path)
        and fnmatch.fnmatchcase(path[0], parts[0])
        and path_matches(parts[1:], path[1:])
    )


class _Expanding:
    """One pattern's walk from the repository's top folder `root`: `listed` counts each folder
    or link any of its listings saw, `links` names each link met, and `skipped` holds the folder
    names a wildcard never enters besides the dot-folders."""

    def __init__(self, root: Path, skipped: frozenset[str]) -> None:
        self.root = root
        self.skipped = skipped
        self.listed = 0
        self.links: list[str] = []

    def entries(self, folder: Path) -> list[os.DirEntry[str]]:
        try:
            with os.scandir(folder) as found:
                entries = sorted(found, key=lambda entry: entry.name)
        except OSError as error:
            raise CouldNotMeasure(
                folder,
                None,
                f"the folder could not be listed ({type(error).__name__})",
            ) from None
        self.listed += sum(
            entry.is_symlink() or entry.is_dir(follow_symlinks=False)
            for entry in entries
        )
        if self.listed > MAX_LISTED:
            raise ListingBound
        return entries

    def folder(self, path: Path) -> bool:
        """Whether `path` is a folder to go on from; a link is named and never entered."""
        if is_link(path):
            self.links.append(path.relative_to(self.root).as_posix())
            return False
        try:
            return stat.S_ISDIR(os.lstat(path).st_mode)
        except (FileNotFoundError, NotADirectoryError):
            return False
        except OSError as error:
            raise CouldNotMeasure(
                path, None, f"the folder could not be read ({type(error).__name__})"
            ) from None

    def spelled(self, folder: Path, part: str) -> bool:
        """Whether `folder` holds an entry spelled exactly `part`, case included, so a literal
        segment names the same folder on a system that folds case as on one that does not; a
        listing for this is not counted toward the bound."""
        try:
            return part in os.listdir(folder)
        except OSError as error:
            raise CouldNotMeasure(
                folder,
                None,
                f"the folder could not be listed ({type(error).__name__})",
            ) from None

    def wildcard(self, folder: Path, part: str) -> list[Path]:
        return [
            Path(entry.path)
            for entry in self.entries(folder)
            if fnmatch.fnmatchcase(entry.name, part)
            and (part.startswith(".") or not entry.name.startswith("."))
            and entry.name not in self.skipped
            and self.folder(Path(entry.path))
        ]

    def below(self, folder: Path) -> list[Path]:
        """`folder` and every folder below it, no link, dot-folder or skipped folder entered."""
        found = [folder]
        for entry in self.entries(folder):
            if entry.name.startswith(".") or entry.name in self.skipped:
                continue
            if self.folder(Path(entry.path)):
                found += self.below(Path(entry.path))
        return found


def expand_pattern(
    root: Path, parts: Sequence[str], skipped: frozenset[str]
) -> Expansion:
    """The folders the pattern `parts` names under the repository's top folder `root`, walked
    one segment at a time with `os.scandir`: `*` and `?` within a segment, `**` across segments,
    a literal segment as it is spelled. No link or junction is entered and each one met is
    named; a wildcard enters no dot-folder (unless the segment starts with `.`) and no folder of
    `skipped`. `ListingBound` when the walk lists more than `MAX_LISTED` folders; could not
    measure for a folder it cannot list."""
    walk = _Expanding(root, skipped)
    frontier = [root]
    for part in parts:
        reached: list[Path] = []
        for folder in frontier:
            if part == GLOB:
                reached += walk.below(folder)
            elif "*" in part or "?" in part:
                reached += walk.wildcard(folder, part)
            elif walk.spelled(folder, part) and walk.folder(folder / part):
                reached.append(folder / part)
        frontier = list(dict.fromkeys(reached))
    return Expansion(tuple(frontier), tuple(dict.fromkeys(walk.links)))


def _declaration_data(folder: Path, path: Path) -> dict[str, object] | None:
    """The JSON or TOML file at `path` as a table, read through the guard; None when it is a
    link, no regular file, outside `folder`, or does not parse."""
    opened = guard(folder, path).path
    if is_link(path) or opened is None or not is_file(opened, path):
        return None
    try:
        data = opened.read_bytes()
        parsed: object = (
            json.loads(data)
            if path.suffix == ".json"
            else tomllib.loads(data.decode("utf-8"))
        )
    except (OSError, ValueError, RecursionError):
        return None
    return _mapping(parsed)


def _holds_keys(table: dict[str, object], keys: Sequence[str]) -> bool:
    value: object = table
    for key in keys:
        found = _mapping(value)
        if found is None or key not in found:
            return False
        value = found[key]
    return True


def _mapping(value: object) -> dict[str, object] | None:
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


def declaring_files(
    folder: Path, tracked: Collection[str] | None = None
) -> Iterator[str]:
    """The files of the repository whose top folder is `folder` that name its service folders:
    the lead's list (`SERVICE_FOLDERS_FILE`), a `pnpm-workspace.yaml` or a `go.work`, and each of
    the other declarations that holds its key (`DECLARATION_KEYS`). A declaration that is there
    and cannot be read counts, so the discovery names why. With `tracked`, the paths git tracks
    under `folder`, a file git does not track counts for nothing: a member's local file never
    makes a monorepo. Could not measure when the system will not say what is there."""
    for name in (SERVICE_FOLDERS_FILE, PNPM_WORKSPACE, GO_WORK):
        if present(folder / name) and (tracked is None or name in tracked):
            yield name
    for name, keys in DECLARATION_KEYS:
        path = folder / name
        if not present(path) or (tracked is not None and name not in tracked):
            continue
        table = _declaration_data(folder, path)
        if table is None or _holds_keys(table, keys):
            yield name


def declares_service_folders(
    folder: Path, tracked: Collection[str] | None = None
) -> bool:
    """Whether the repository whose top folder is `folder` names its service folders, as a
    monorepo does: one of its files does (`declaring_files`). A folder of the parent layout holds
    none of them, with one known limit: its root may commit a declaration of its own, and then
    reads as a monorepo while no service repository is cloned beside it."""
    return next(declaring_files(folder, tracked), None) is not None


def case_spelling(root: Path, parts: Sequence[str]) -> str | None:
    """The on-disk spelling of the literal path `parts` under `root` when a folder there
    matches it only with its case folded, segment by segment; None when the pattern holds a
    wildcard, no folder matches, a segment is a link, or the spelling is the pattern's own. It
    lists folders and opens no file."""
    if any("*" in part or "?" in part for part in parts):
        return None
    folder, spelled = root, list[str]()
    for part in parts:
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return None
        match = (
            part
            if part in names
            else next(
                (name for name in names if name.casefold() == part.casefold()), None
            )
        )
        if match is None or is_link(folder / match) or not (folder / match).is_dir():
            return None
        folder = folder / match
        spelled.append(match)
    return None if spelled == list(parts) else "/".join(spelled)


def marked_blocks(workspace: Path, path: Path, block: str) -> list[MarkedBlock]:
    """Every `block` block of the file at `path`; none when the file is absent.

    A file that resolves outside the workspace or cannot be resolved is could not measure and
    never opened; the file read is the path the guard returned, through `read_kit_document`,
    so a merge conflict is named before a code block it leaves open. The markers are read as
    `blocks_in` reads them.
    """
    if not present(path):
        return []
    guarded = guard(workspace, path).path
    if guarded is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    if not is_file(guarded, path):
        return []
    return blocks_in(read_kit_document(path, guarded, block), block)


def blocks_in(document: Document, block: str) -> list[MarkedBlock]:
    """Every `block` block of `document`.

    Markers inside a code fence are examples, not blocks. A git merge conflict that stops a
    reader of `block` (`merge_conflict`: any conflict in a map file, one over the block in any
    other file) is could not measure, before any marker is read, so the lookup, the write and
    spec-check all name it. A begin marker with no end, a second begin before the end and an end
    with no begin are each could not measure.
    """
    path = document.path
    conflict = merge_conflict(document, block)
    if conflict is not None:
        raise conflict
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


# The lines git writes around the two sides of a conflict it could not merge.
CONFLICT_OPEN = "<<<<<<<"
CONFLICT_CLOSE = ">>>>>>>"


def _in_closed_fences(document: Document) -> set[int]:
    """The numbers of the lines inside a code block that closes, its fence lines included: an
    example there is text. A block that never closes is left out, since one side of a conflict
    may open it and hide the rest of the conflict behind it."""
    return {
        number
        for fence in fences(document)
        if fence.close_line is not None
        for number in range(fence.open_line, fence.close_line + 1)
    }


def conflict_hunks(document: Document) -> list[tuple[int, int]]:
    """Each git merge conflict of `document` as the numbers of its first and last lines: a line
    that opens with `CONFLICT_OPEN` outside every code block that closes, and the next line
    after it that opens with `CONFLICT_CLOSE`, found on the raw lines, so a side that opens a
    code fence it never closes still ends at its marker. A lone `=======` is text."""
    examples = _in_closed_fences(document)
    hunks: list[tuple[int, int]] = []
    after = 0
    for line in document.lines:
        if line.number <= after or line.number in examples:
            continue
        if not line.text.startswith(CONFLICT_OPEN):
            continue
        end = next(
            (
                later.number
                for later in document.lines[line.number :]
                if later.text.startswith(CONFLICT_CLOSE)
            ),
            None,
        )
        if end is None:
            break
        hunks.append((line.number, end))
        after = end
    return hunks


def _marker_lines(document: Document, block: str) -> list[tuple[int, str]]:
    """The `block` marker lines of `document` outside every code block that closes, each with
    its edge, `begin` or `end`, read on the raw lines as `conflict_hunks` reads them."""
    examples = _in_closed_fences(document)
    found: list[tuple[int, str]] = []
    for line in document.lines:
        match = None if line.number in examples else MARKER_RE.fullmatch(line.text)
        if match is not None and match["id"] == block:
            found.append((line.number, match["edge"]))
    return found


def _overlaps_block(hunk: tuple[int, int], markers: Sequence[tuple[int, str]]) -> bool:
    """Whether the conflict `hunk` touches a `block` block: a marker line inside it, or the
    hunk inside a block's begin and end markers."""
    first, last = hunk
    if any(first <= number <= last for number, _ in markers):
        return True
    begin: int | None = None
    for number, edge in markers:
        if edge == "begin":
            begin = number
        elif begin is not None:
            if begin < first and last < number:
                return True
            begin = None
    return False


def _map_file_conflict(path: Path, first: int, last: int) -> CouldNotMeasure:
    """The stop on a conflict in a map file, which only the kit writes: take the whole file as
    the team pushed it and write again. The version is named by its ref, since which side of a
    conflict it stands on differs between a pull, a merge of a branch of one's own, a rebase and
    a `git stash pop`. The reader fills in the branch, unless its name is one for no command. There
    `origin/HEAD` stands for it, and the host is asked first, because a clone does not note a rename
    of that branch. The two commands stand apart: Windows PowerShell 5 knows no `&&`, and a `what`
    with a line break is not printed."""
    name = f"{MAP_FOLDER}/{path.name}"
    first_run, branch, why = "", "<default branch>", ""
    if a_shell_reads_the_default_branch(path.parent.parent):
        first_run = (
            "first run `git remote set-head origin --auto`, which asks the host for its default "
            "branch, and then, as a command of its own, "
        )
        branch = "HEAD"
        why = (
            " (HEAD stands for that branch, because a shell can read its name as more)"
        )
    return CouldNotMeasure(
        path,
        first,
        f"a git merge conflict, lines {first} to {last}; nothing is read from this file "
        "until it is resolved. Keep the version the team pushed: "
        f'{first_run}`git checkout "origin/{branch}" -- {name}`{why}; '
        "then run the team-map write again, read its dry run, redo any cell you had edited "
        f"by hand, `git add {name}` and finish the merge or rebase",
    )


def _hand_written_conflict(
    path: Path, block: str, first: int, last: int
) -> CouldNotMeasure:
    """The stop on a conflict over a kit block of a file the team also writes by hand: taking
    the whole file from one side would drop the member's own edits, so it is resolved there by
    hand."""
    return CouldNotMeasure(
        path,
        first,
        f"a git merge conflict, lines {first} to {last}, over its {block} block; nothing is "
        f"read from this file until it is resolved. Resolve this conflict in {path.name} by "
        "hand, keeping your own edits to the file; then run the team-map write again, read "
        f"its dry run, `git add {path.name}` and finish the merge or rebase",
    )


def merge_conflict(document: Document, block: str) -> CouldNotMeasure | None:
    """The git merge conflict of `document` that stops a reader of its `block` block, named at
    its first line with its line range and the recovery; None when there is none.

    Conflicts are found on the raw lines (`conflict_hunks`), so an example inside a code block
    that closes is text and a side that opens a fence it never closes is still a conflict. Only
    a file that holds a `block` marker is this reader's, so a service's own `AGENTS.md` in the
    middle of a merge stops no lookup. In a map file, which only the kit writes, any conflict
    stops the reader, from its first line to the last conflict's end, and the recovery takes the
    whole file as the team pushed it. In any other file (the tracked `AGENTS.md`, a `CLAUDE.md` holding
    the team block), which the team also writes by hand, a conflict stops the reader only when
    it overlaps a `block` block (`_overlaps_block`), and the recovery is by hand; a conflict
    outside every kit block stops nothing. The text quotes nothing of the file's lines."""
    markers = _marker_lines(document, block)
    if not markers:
        return None
    hunks = conflict_hunks(document)
    if not hunks:
        return None
    path = document.path
    if path.name == MAP_NAME and path.parent.name == MAP_FOLDER:
        return _map_file_conflict(path, hunks[0][0], hunks[-1][1])
    for first, last in hunks:
        if _overlaps_block((first, last), markers):
            return _hand_written_conflict(path, block, first, last)
    return None


def read_kit_document(path: Path, opened: Path, block: str) -> Document:
    """The Markdown document at `path`, read at `opened`, for a reader of its `block` block: a
    git merge conflict that stops that reader (`merge_conflict`) is could not measure first,
    then a code block that never closes, as `read_document` refuses it. So a conflict whose
    one side opens a fence it never closes is named as the conflict it is."""
    document = read_document(path, opened, markdown=False)
    conflict = merge_conflict(document, block)
    if conflict is not None:
        raise conflict
    _refuse_open_fences(document)
    return document


def map_path(folder: Path) -> Path:
    """The map file of the tracked location `folder`."""
    return folder / MAP_FOLDER / MAP_NAME


def search_team_map(workspace: Path) -> TeamMapSearch:
    """The team map, searched for in the workspace folder and then in each child repository by
    name, in each at the map file and then at `AGENTS.md`, every file through the guard.

    Could not measure, before any table is read: a broken marker; two or more blocks among the
    map files, or among the `AGENTS.md` files, pointers included, naming every block found; a
    pointer with no map file in its own folder. A map file and a table in the `AGENTS.md` of
    its folder are one copy when one holds every row of the other with every non-empty cell
    unchanged (`_fuller`); a map file and a table in two folders are two copies. No block at
    all is no error here: `block` is None, and `searched` names every file looked at.
    """
    repositories, _ = _children(workspace)
    searched: list[Path] = []
    found: list[MarkedBlock] = []
    maps: list[MarkedBlock] = []
    rules: list[MarkedBlock] = []
    for folder in (workspace, *(repo.path for repo in repositories)):
        here_in_map = marked_blocks(workspace, map_path(folder), TEAM_MAP)
        here_in_rules = marked_blocks(workspace, folder / RULES_FILE, TEAM_MAP)
        searched += [map_path(folder), folder / RULES_FILE]
        found += [*here_in_map, *here_in_rules]
        maps += here_in_map
        rules += here_in_rules
    if not found:
        return TeamMapSearch(tuple(searched), None, None, None, None)
    if len(maps) > 1 or len(rules) > 1:
        raise _copies(workspace, found)
    map_file = maps[0] if maps else None
    in_rules = rules[0] if rules else None
    if in_rules is None:
        return TeamMapSearch(tuple(searched), map_file, map_file, None, None)
    if not _holds_a_table(in_rules):
        if map_file is None or not _beside(in_rules, map_file):
            raise _pointer_alone(workspace, in_rules, map_file)
        return TeamMapSearch(tuple(searched), map_file, map_file, None, in_rules)
    if map_file is None:
        return TeamMapSearch(tuple(searched), in_rules, None, in_rules, None)
    if not _beside(in_rules, map_file):
        raise _copies(workspace, found)
    fuller = _fuller(workspace, map_file, in_rules)
    return TeamMapSearch(tuple(searched), fuller, map_file, in_rules, None)


def find_team_map(workspace: Path) -> MarkedBlock:
    """The block every reader reads, as `search_team_map` finds it.

    No block is could not measure naming every file searched, in search order, the workspace's
    first. A block found with nothing between its markers is a block too: in a map file it is
    the map, whose table reader then refuses it; in `AGENTS.md` it is a pointer.
    """
    found = search_team_map(workspace)
    if found.block is None:
        listed = ", ".join(shown(path, workspace) for path in found.searched)
        raise CouldNotMeasure(
            found.searched[0], None, f"no {TEAM_MAP} block in {listed}", found.searched
        )
    return found.block


def _holds_a_table(block: MarkedBlock) -> bool:
    """Whether the body holds, outside a code fence, a line the table reader reads as part of a
    table. Such a block in `AGENTS.md` is a table and meets every refusal of `read_table`,
    never a pointer: a table that lost its delimiter row must not pass for one."""
    return any(_is_row(line) for line in block.body)


def _beside(block: MarkedBlock, map_file: MarkedBlock) -> bool:
    """Whether a block of an `AGENTS.md` sits in the map file's tracked location."""
    return same_path(block.path.parent, map_file.tracked_location)


def _copies(workspace: Path, blocks: Sequence[MarkedBlock]) -> CouldNotMeasure:
    """Could not measure naming every block found, at the first."""
    places = ", ".join(
        f"{shown(block.path, workspace)}:{block.begin_line}" for block in blocks
    )
    paths = list(dict.fromkeys(block.path for block in blocks))
    return CouldNotMeasure(
        blocks[0].path,
        blocks[0].begin_line,
        f"{len(blocks)} {TEAM_MAP} blocks, at {places}; no check picks one copy",
        paths,
    )


def _pointer_alone(
    workspace: Path, pointer: MarkedBlock, elsewhere: MarkedBlock | None
) -> CouldNotMeasure:
    """Could not measure at a pointer with no map file in its own folder, naming the map file it
    needs and the one found in another folder, if any."""
    needed = map_path(pointer.path.parent)
    what = (
        f"the {TEAM_MAP} block holds no table, so it is a pointer, and "
        f"{shown(needed, workspace)} beside it holds no {TEAM_MAP} block"
    )
    paths = [pointer.path, needed]
    if elsewhere is not None:
        what += (
            f"; the map file at {shown(elsewhere.path, workspace)}:{elsewhere.begin_line} "
            "is in another folder"
        )
        paths.append(elsewhere.path)
    return CouldNotMeasure(pointer.path, pointer.begin_line, what, paths)


def _fuller(workspace: Path, map_file: MarkedBlock, old: MarkedBlock) -> MarkedBlock:
    """The fuller of a map file and the table in the `AGENTS.md` beside it: the one holding every
    row of the other with every non-empty cell unchanged, the map file when both do. Both tables
    are read with every refusal of the table reader. Could not measure naming both when
    neither holds the other: the team decides which stays."""
    in_map = read_team_map_table(map_file.path, map_file.body, map_file.begin_line)[1]
    in_old = read_team_map_table(old.path, old.body, old.begin_line)[1]
    if _holds(in_map, in_old):
        return map_file
    if _holds(in_old, in_map):
        return old
    raise CouldNotMeasure(
        map_file.path,
        map_file.begin_line,
        f"the {TEAM_MAP} tables at {shown(map_file.path, workspace)}:{map_file.begin_line} "
        f"and {shown(old.path, workspace)}:{old.begin_line} differ, and neither holds every "
        "row and value of the other; no check picks one copy",
        [map_file.path, old.path],
    )


def _holds(outer: Sequence[TeamMapRow], inner: Sequence[TeamMapRow]) -> bool:
    """Whether `outer` holds every row of `inner` with every non-empty cell unchanged. Rows match
    by Service (a repeated one by its place among its copies) and cells by column, so a team's
    column order and a column added empty change nothing."""
    held = _by_service(outer)
    for key, cells in _by_service(inner).items():
        row = held.get(key)
        if row is None:
            return False
        for column, value in cells.items():
            if value.strip() in ("", EMPTY):
                continue
            if column not in row or _as_merged(column, row[column]) != _as_merged(
                column, value
            ):
                return False
    return True


def _by_service(rows: Sequence[TeamMapRow]) -> dict[tuple[str, int], dict[str, str]]:
    """Each row's cells by its Service and its place among the rows of that Service."""
    keyed: dict[tuple[str, int], dict[str, str]] = {}
    copies: dict[str, int] = {}
    for row in rows:
        copies[row.service] = copies.get(row.service, -1) + 1
        keyed[(row.service, copies[row.service])] = dict(row.cells)
    return keyed


def _as_merged(column: str, cell: str) -> str | frozenset[str]:
    """A cell as service-index's merge normalises it: trimmed, Consumes joined again by a comma
    and a space, as the merge rewrites a list cell, and Produces as a set, as the merge
    compares it. A cell the merge rewrote then still matches the one it was read from."""
    if column == PRODUCES:
        return frozenset(split_values(cell, EMPTY))
    if column == CONSUMES:
        return ", ".join(split_values(cell, EMPTY))
    return cell.strip()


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

    The check compares spellings: on a disk that ignores letter case, a path inside that a link spells
    in other letters comes back with `path` None. A caller that must accept every inside path also asks
    the disk, as `scaffold._inside` does; only a run on macOS or Windows tests that.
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


# --- the map that counts at a folder, and the kit project ---------------------------------------

# The two entries the kit project's rules look for: the kit's own folder and git's.
KIT_FOLDER = ".ai"
GIT_ENTRY = ".git"
# The working folders of a `.ai/`: scratch files, hand-off notes, reports of past sessions and task
# notes. A `.ai/` whose every entry is one of them, `FINDER_FILE` left out, is passed over by rules
# 1 and 2 of `resolve_kit_project` (`_working_only`). `usage` and `consolidation-gates` are kept
# out on purpose: a usage ledger and a record of an approved drain are the service's own.
WORKING_FOLDERS = frozenset({"handoffs", "retrospectives", "tasks", "tmp"})
# What macOS writes in a folder that somebody opened in Finder: no sign of a set-up.
FINDER_FILE = ".DS_Store"
# A sign of a team in a folder that holds no `.ai/`: the block `parent-claude --write` places in
# its `CLAUDE.md`, by the kit's marker syntax (`MARKER_RE`).
CLAUDE_FILE = "CLAUDE.md"
TEAM_BLOCK = "team-block"
# The most bytes rule 2 reads of a map file at a repository's parent: a hook runs it on every
# call, and the hooks' own reads are capped (`read_capped`); a map larger than this is a file
# that cannot be read.
MAP_BYTES = 4 * 1024 * 1024
# What a linked worktree's `.git` file starts with, before the path of the worktree's git folder,
# and the most bytes read of it and of the `commondir` file there: each holds one path.
GIT_POINTER = b"gitdir: "
GIT_POINTER_BYTES = 64 * 1024


@dataclass(frozen=True)
class TeamMapAt:
    """A team map that counts at a folder: its tracked location, and the services it lists whose
    names each name one folder."""

    tracked_location: Path
    services: frozenset[str]


@dataclass(frozen=True)
class KitProject:
    """The kit project of a folder (`resolve_kit_project`). `path` is None when no folder from it
    up holds `.ai/` or `.git`. `service` is the folder name of the listed service whose team
    project `path` is, when the team map gave the answer; empty otherwise.

    `passed_over` is the nearest folder whose `.ai/` holds only working files and was passed over
    (`_working_only`), `working` the names it holds, sorted, and `keep` the folder in which a
    `.ai/learnings/` keeps the lessons out of `path`: the folder passed over, or for a linked
    worktree's main folder the worktree. All three are empty when nothing was passed over, and when
    rule 3 answered: that answer is the one the rules gave before such a folder was passed over."""

    path: Path | None
    service: str = ""
    passed_over: Path | None = None
    working: tuple[str, ...] = ()
    keep: Path | None = None


def _holds_git_entry(folder: Path) -> bool:
    """Whether `folder` holds a `.git` entry of any kind: a folder, a worktree's file or a link.
    `os.path.lexists` answers False where the system refuses to say, so a folder the user cannot
    enter is no repository here."""
    return os.path.lexists(folder / GIT_ENTRY)


def _map_file_near(folder: Path) -> bool:
    """Whether the map file sits in `folder` or in a repository directly inside it: one `stat`
    per entry, and one more for an entry that holds the file. A folder that cannot be listed
    holds no map the kit's search could read."""
    try:
        with os.scandir(folder) as entries:
            names = [entry.name for entry in entries]
    except OSError:
        return False
    return os.path.lexists(map_path(folder)) or any(
        os.path.lexists(map_path(folder / name)) and _holds_git_entry(folder / name)
        for name in names
    )


def _is_folder_name(name: str) -> bool:
    """A service name that names one folder: no separator, and neither `.` nor `..`."""
    return bool(name) and name not in (".", "..") and not ({"/", "\\"} & set(name))


def _has_repository(folder: Path, services: frozenset[str]) -> bool:
    """Whether a service in `services` is a repository directly inside `folder`: one `stat` each."""
    return any(_holds_git_entry(folder / name) for name in services)


def team_map_at(folder: Path) -> TeamMapAt | None:
    """The team map that counts at `folder`, or None: no map file near it, or a map whose
    workspace `folder` is not.

    A map counts at `folder` only when `folder` is its workspace: its tracked location is
    `folder` itself, or the tracked location is a repository directly inside `folder`, at least
    one service the map lists is a repository directly inside `folder`, and none is one directly
    inside the tracked location. Could not measure when the kit's search refuses the map or
    cannot complete it (`find_team_map`), or the table reader refuses its table: the caller says
    what that means for it."""
    if not _map_file_near(folder):
        return None
    block = find_team_map(folder)
    rows = read_team_map_table(block.path, block.body, block.begin_line)[1]
    tracked = block.tracked_location
    services = frozenset(row.service for row in rows if _is_folder_name(row.service))
    if same_path(tracked, folder):
        return TeamMapAt(tracked, services)
    beside = same_path(tracked.parent, folder) and _has_repository(folder, services)
    if beside and not _has_repository(tracked, services):
        return TeamMapAt(tracked, services)
    return None


def listing_tracked_location(repository: Path) -> Path | None:
    """The tracked location of the team map that counts at `repository`'s parent and lists
    `repository`'s folder name as a service; None when no map counts there or it does not list
    that name. Could not measure as `team_map_at`."""
    parent = repository.parent
    if parent == repository:
        return None
    above = team_map_at(parent)
    if above is None or repository.name not in above.services:
        return None
    return above.tracked_location


def _seen(path: Path, named: Path) -> bool:
    """Whether anything sits at `path`, a link counted and never followed: False when it is
    absent (`FileNotFoundError`, `NotADirectoryError`), and could not measure naming `named`
    when the system refuses to say. Unlike `os.path.lexists`, which reads such an entry as
    absent, this tells an absent entry from one that cannot be read."""
    try:
        os.lstat(path)
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError as error:
        raise CouldNotMeasure(
            named, None, f"it could not be read ({type(error).__name__})"
        ) from None
    return True


@dataclass(frozen=True)
class _ParentScan:
    """What rule 2 found at the parent of a repository: the map files it read whole, and what it
    could not read (the parent's listing, an entry, an entry's `.ai/` or a map file), each one
    could not measure naming it, in the order met."""

    maps: tuple[Path, ...]
    unread: tuple[CouldNotMeasure, ...]


def _folders_in(parent: Path) -> list[Path]:
    """The folders directly inside `parent`, in name order, a link never among them. An entry
    whose name starts with `.` is skipped by its name, before any `stat`, as discovery skips it:
    no service or team folder starts with `.`, and a dot-folder the user cannot read (a desktop's
    trash in a home folder) must not stop a run. Could not measure, naming `parent`, when it
    cannot be listed."""
    try:
        with os.scandir(parent) as entries:
            return sorted(
                Path(entry.path)
                for entry in entries
                if not entry.name.startswith(".")
                and entry.is_dir(follow_symlinks=False)
                and not is_link(Path(entry.path))
            )
    except OSError as error:
        raise CouldNotMeasure(
            parent, None, f"the folder could not be listed ({type(error).__name__})"
        ) from None


def _bytes_within(path: str | Path, limit: int) -> bytes | None:
    """The bytes of the file at `path` when it is a regular file of at most `limit` bytes, else
    None: opened without waiting and statted open, so a named pipe or a device never holds the
    run, and read no further than one byte past `limit`. OSError when it cannot be opened or
    read."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    descriptor = os.open(path, flags)
    try:
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            return None
        with open(descriptor, "rb", closefd=False) as handle:
            data = handle.read(limit + 1)
    finally:
        os.close(descriptor)
    return data if len(data) <= limit else None


def _map_file_of(parent: Path, folder: Path) -> Path | None:
    """The map file of `folder` (`parent` itself, or a folder directly inside it), read whole
    through the guard, or None when `folder` is no repository (`parent` excepted) or holds no
    map file. Could not measure, naming it, for the entry, its `.ai/` or its map file when it
    cannot be read: any of them may be the team project. A map file that is no regular file (a
    named pipe, a device) or holds more than `MAP_BYTES` is one that cannot be read."""
    if folder != parent and not _seen(folder / GIT_ENTRY, folder):
        return None
    if not _seen(folder / KIT_FOLDER, folder) or not _seen(
        map_path(folder), folder / KIT_FOLDER
    ):
        return None
    guarded = guard(parent, map_path(folder)).path
    if guarded is None:
        raise CouldNotMeasure(map_path(folder), None, NOT_OPENED)
    try:
        regular = _bytes_within(guarded, MAP_BYTES) is not None
    except OSError as error:
        raise CouldNotMeasure(
            map_path(folder),
            None,
            f"the file could not be read ({type(error).__name__})",
        ) from None
    if not regular:
        raise CouldNotMeasure(
            map_path(folder),
            None,
            f"the file is no regular file of at most {MAP_BYTES} bytes; not read",
        )
    return map_path(folder)


def _scan_parent(parent: Path) -> _ParentScan:
    """The map files at `parent` (its own, then each repository's directly inside it, in name
    order) and what could not be read there, every entry looked at whatever another gave."""
    maps: list[Path] = []
    unread: list[CouldNotMeasure] = []
    try:
        folders = [parent, *_folders_in(parent)]
    except CouldNotMeasure as problem:
        unread.append(problem)
        folders = [parent]
    for folder in folders:
        try:
            found = _map_file_of(parent, folder)
        except CouldNotMeasure as problem:
            unread.append(problem)
            continue
        if found is not None:
            maps.append(found)
    return _ParentScan(tuple(maps), tuple(unread))


def _holds_kit_folder(folder: Path) -> bool:
    """Whether `folder` holds a `.ai/` folder; False when the system refuses to say."""
    try:
        return stat.S_ISDIR(os.stat(folder / KIT_FOLDER).st_mode)
    except OSError:
        return False


def _working_only(folder: Path) -> tuple[str, ...]:
    """The names in `folder`'s `.ai/`, sorted, `FINDER_FILE` left out, when there is at least one
    and every one is in `WORKING_FOLDERS`; empty otherwise: with no `.ai/` folder, with one that
    cannot be listed (unknown is never a reason to share), and with an empty one, which git never
    brings, so somebody made or emptied it here. Names only: one listing, no file opened."""
    try:
        with os.scandir(folder / KIT_FOLDER) as entries:
            names = sorted({entry.name for entry in entries} - {FINDER_FILE})
    except OSError:
        return ()
    return tuple(names) if names and WORKING_FOLDERS.issuperset(names) else ()


def _claude_holds_team_block(folder: Path) -> bool:
    """Whether `folder`'s `CLAUDE.md` holds a `team-block` marker outside a code fence, as
    `parent-claude --write` leaves it. A file that is absent, cannot be read or resolves outside
    `folder` shows nothing; a broken `team-block` marker is a marker all the same."""
    path = folder / CLAUDE_FILE
    try:
        guarded = guard(folder, path).path if present(path) else None
        if guarded is None or not is_file(guarded, path):
            return False
        document = read_document(path, guarded)
    except CouldNotMeasure:
        return False
    try:
        return bool(blocks_in(document, TEAM_BLOCK))
    except CouldNotMeasure:
        return True


def _names_listed(lines: Sequence[SourceLine]) -> frozenset[str]:
    """The service names `lines` list, read leniently, with none of the table reader's
    refusals: the cells of the `Service` column under the first row that holds such a cell,
    delimiter rows skipped, each a name of one folder. Lines with no such row list none.
    Enough to tell where a map's services sit, and never a reading of the map itself."""
    rows = [line.text for line in lines if _is_row(line)]
    header = next(
        (index for index, row in enumerate(rows) if SERVICE in _cells(row)), None
    )
    if header is None:
        return frozenset()
    column = _cells(rows[header]).index(SERVICE)
    names: set[str] = set()
    for row in rows[header + 1 :]:
        cells = _cells(row)
        if DELIMITER_ROW_RE.fullmatch(row) or column >= len(cells):
            continue
        if _is_folder_name(cells[column]):
            names.add(cells[column])
    return frozenset(names)


def _counts_at(parent: Path, tracked: Path, services: frozenset[str]) -> bool:
    """Whether a map whose tracked location is `tracked`, listing `services`, counts at `parent`:
    its tracked location is `parent` itself, or its services sit in `parent`, at least one a
    repository directly inside it and none one directly inside the tracked location, as in the
    specs layout. A map whose services sit inside its own folder (a parent-layout team folder, a
    monorepo, whose services are paths) belongs to that folder."""
    if same_path(tracked, parent):
        return True
    return _has_repository(parent, services) and not _has_repository(tracked, services)


def _map_read_whole(parent: Path, map_file: Path) -> TeamMapAt:
    """The map of `map_file`, a map file at `parent`, read with every refusal of the kit: its
    one `team-map` block and that block's table. Could not measure for a broken marker, no
    `team-map` block at all (both its marker lines gone, which the kit's search refuses too),
    two `team-map` blocks, bytes that are not UTF-8 or a table the reader refuses (no `Service`
    column, a row with a stray cell)."""
    blocks = marked_blocks(parent, map_file, TEAM_MAP)
    if not blocks:
        raise CouldNotMeasure(map_file, None, f"the map file holds no {TEAM_MAP} block")
    if len(blocks) > 1:
        raise _copies(parent, blocks)
    block = blocks[0]
    rows = read_team_map_table(block.path, block.body, block.begin_line)[1]
    services = frozenset(row.service for row in rows if _is_folder_name(row.service))
    return TeamMapAt(block.tracked_location, services)


def _names_read_leniently(parent: Path, map_file: Path) -> frozenset[str]:
    """The service names of `map_file`, a map file at `parent` the kit refused, read without the
    marker parser: `_names_listed` over every line of the file. No name when the file cannot be
    read as UTF-8 text or no row of it holds a `Service` cell."""
    guarded = guard(parent, map_file).path
    if guarded is None:
        return frozenset()
    try:
        document = read_document(map_file, guarded, markdown=False)
    except CouldNotMeasure:
        return frozenset()
    return _names_listed(document.lines)


@dataclass(frozen=True)
class _MapJudged:
    """What rule 2 makes of one map file at the parent: `counting`, the map, when it reads and
    counts there; `unread`, the kit's refusal of a map of which nothing can be read, which
    counts as an entry that cannot be read; neither, for a map that does not count there."""

    counting: TeamMapAt | None = None
    unread: CouldNotMeasure | None = None


def _judged_map(parent: Path, map_file: Path) -> _MapJudged:
    """What rule 2 makes of `map_file`, a map file at `parent`: a map that reads and counts
    there (`_counts_at`) is judged; one that reads and does not count is passed over, no sign of
    a team.

    A map the kit refuses (`_map_read_whole`) is not passed over: its service names are read
    leniently (`_names_read_leniently`). Where they show it counts at `parent`, the refusal is
    raised; the parent's own map always counts there, so its refusal always stops the run.
    Where none can be read, the refusal is the map's `unread`, which stops the run only where
    the parent shows a team. A refused map whose names sit elsewhere is passed over: its
    refusal stops nothing."""
    tracked = map_file.parent.parent
    try:
        found = _map_read_whole(parent, map_file)
    except CouldNotMeasure as refusal:
        names = _names_read_leniently(parent, map_file)
        if _counts_at(parent, tracked, names):
            raise
        return _MapJudged() if names else _MapJudged(unread=refusal)
    if not _counts_at(parent, tracked, found.services):
        return _MapJudged()
    return _MapJudged(counting=found)


def _shows_a_team(parent: Path, counting: Sequence[TeamMapAt]) -> bool:
    """Whether `parent` shows a team: it holds `.ai/` (the parent layout), a readable map there
    counts at it (`counting`), or its `CLAUDE.md` holds the `team-block` block (the specs layout
    after `parent-claude --write`). A map that belongs to a folder inside it is no sign."""
    return (
        bool(counting) or _holds_kit_folder(parent) or _claude_holds_team_block(parent)
    )


def listing_team_project(repository: Path) -> Path | None:
    """Rule 2 of the kit project: the tracked location of the one team map at `repository`'s
    parent (its own, or a repository's directly inside it) that counts there (`_judged_map`)
    and lists `repository`'s folder name as a service; None when no map there lists it.

    Every map that counts there is judged, so a team repository beside another never stops a
    repository neither lists, and a map that belongs to a folder inside the parent is passed
    over. Could not measure when two or more list it, naming them, and when a map that counts
    is refused, read leniently to tell. What cannot be read there (the parent's listing, an
    entry, its `.ai/`, its map file, or a refused map of which nothing can be read) may be the
    team project, so it stops the run too, naming the first, but only when the parent shows a
    team (`_shows_a_team`): in a folder that shows none, it is passed over as before, and a
    folder the user cannot read never stops a repository there."""
    parent = repository.parent
    if parent == repository:
        return None
    scan = _scan_parent(parent)
    judged = [_judged_map(parent, map_file) for map_file in scan.maps]
    counting = [found.counting for found in judged if found.counting is not None]
    unread = [
        *scan.unread,
        *(found.unread for found in judged if found.unread is not None),
    ]
    if unread and _shows_a_team(parent, counting):
        raise unread[0]
    listing = [
        found.tracked_location
        for found in counting
        if repository.name in found.services
    ]
    if len(listing) > 1:
        files = [map_path(tracked) for tracked in listing]
        named = " and ".join(shown(map_file, parent) for map_file in files)
        raise CouldNotMeasure(
            files[0],
            None,
            f"{len(listing)} team maps at {parent.name} list {repository.name} as a service, "
            f"{named}; no map is picked",
            files,
        )
    return listing[0] if listing else None


def main_worktree(top: Path) -> Path | None:
    """The main folder of the repository that `top` is a linked worktree of, resolved, read from
    git's own files with no git run: `top`'s `.git` file names the worktree's git folder, the
    `commondir` file there names the repository's, and a repository's folder named `.git` stands
    in its main folder.

    None, never an error, for anything else: a plain clone, whose `.git` is a folder; a
    submodule, whose git folder holds no `commondir`; a worktree whose main folder is gone, so
    that nothing is read there; and a worktree of a bare repository or of a submodule, whose git
    folder has another name and says nothing of a main folder."""
    try:
        named = _bytes_within(top / GIT_ENTRY, GIT_POINTER_BYTES)
        if named is None or not named.startswith(GIT_POINTER):
            return None
        own = os.path.join(
            top, os.fsdecode(named.removeprefix(GIT_POINTER).rstrip(b"\r\n"))
        )
        shared = _bytes_within(os.path.join(own, "commondir"), GIT_POINTER_BYTES)
        if shared is None:
            return None
        common = Path(
            os.path.realpath(os.path.join(own, os.fsdecode(shared.rstrip(b"\r\n"))))
        )
    except (OSError, ValueError):  # ValueError: bytes that are no path
        return None
    return common.parent if common.name == GIT_ENTRY else None


def resolve_kit_project(folder: Path) -> KitProject:
    """The kit project of `folder`, resolved, by three rules, with `T` the git top: the nearest
    folder from `folder` up holding `.git` (a folder, or a worktree's or submodule's file). No
    git is run.

    1. The nearest folder from `folder` up to `T`, both included, that holds a `.ai/` of its own
       (`_working_only`): a service or a monorepo's service folder set up with its own `.ai/`
       is its own kit project. A `.ai/` that holds only working files is passed over.
    2. The tracked location of the one team map that counts at `T`'s parent and lists `T`'s
       folder name as a service (`listing_team_project`): the team project. When none lists `T`
       and `T` is a linked worktree, the same of its main folder (`main_worktree`), unless that
       holds a `.ai/` of its own and so is a kit project of its own: a worktree of a listed
       service belongs to the team project its service does, wherever it stands.
    3. Otherwise `checks.find_project_root(folder)`; with no `T`, rule 3 alone.

    Could not measure when rule 2 meets an entry it cannot read at a parent that shows a team, a
    map that counts there and is refused, or two such maps that list `T`: which project a listed
    service's session writes in is then unknown, and nothing may be written."""
    start = folder.resolve()
    chain = (start, *start.parents)
    top = next((up for up in chain if marks_a_project(up / GIT_ENTRY)), None)
    if top is None:
        return KitProject(find_project_root(start))
    passed: Path | None = None
    working: tuple[str, ...] = ()
    for up in chain[: chain.index(top) + 1]:
        if not marks_a_project(up / KIT_FOLDER):
            continue
        names = _working_only(up)
        if not names:
            return _passing(KitProject(up), passed, working, passed)
        if passed is None:
            passed, working = up, names
    listing = listing_team_project(top)
    if listing is not None:
        return _passing(KitProject(listing, top.name), passed, working, passed)
    main = main_worktree(top)
    held = main is not None and marks_a_project(main / KIT_FOLDER)
    main_working = _working_only(main) if main is not None and held else ()
    if main is not None and (main_working or not held):
        listing = listing_team_project(main)
        if listing is not None:
            found = KitProject(listing, main.name)
            if passed is not None:
                return _passing(found, passed, working, passed)
            # A `.ai/learnings/` in the worktree's own folder keeps its lessons there.
            return _passing(found, main, main_working, top)
    return KitProject(find_project_root(start))


def _passing(
    found: KitProject, passed: Path | None, working: tuple[str, ...], keep: Path | None
) -> KitProject:
    """`found` with the folder `resolve_kit_project` passed over, its names and the folder whose
    `.ai/learnings/` keeps lessons out of `found`; `found` as it is when nothing was passed over:
    no folder, or one whose names are none (it holds no `.ai/`)."""
    if passed is None or not working:
        return found
    return KitProject(found.path, found.service, passed, working, keep)


def kit_project(folder: Path) -> Path | None:
    """The folder whose `.ai/` the lessons and usage of a session at `folder` belong in, by the
    rules of `resolve_kit_project`; None when no folder from `folder` up holds `.ai/` or `.git`.
    Could not measure as `resolve_kit_project`."""
    return resolve_kit_project(folder).path


def _is_bare(git_folder: Path) -> bool:
    """Whether git takes the repository of `git_folder` for bare when it opens it: by its `config`,
    which `config.worktree` overrules once `extensions.worktreeConfig` is on, and by no other file.
    One that is absent, cannot be read or gives no such value says nothing."""

    def says(name: str, key: str) -> bool | None:
        asked = ("config", "--file", name, "--type=bool", "--get", key)
        try:
            return _git(git_folder, *asked) == b"true\n"
        except _GitFailed:
            return None

    own = None
    if says("config", "extensions.worktreeConfig"):
        own = says("config.worktree", "core.bare")
    return bool(says("config", "core.bare") if own is None else own)


def usage_project(folder: Path) -> Path | None:
    """The folder whose usage ledger takes the sessions of `folder`: its kit project, except for
    a repository that no team map lists and that holds no `.ai/`. A folder above it can be its
    kit project, a team folder that shares its ledger among them, and what a member does in a
    personal repository is not the team's: its sessions are recorded in its own git top, and those
    of a linked worktree in its main folder, which outlives the worktree. A bare repository has no
    main folder, one whose git folder is called `.git` neither: a worktree of it is its own. None,
    and could not measure, as `kit_project`."""
    found = resolve_kit_project(folder)
    if found.path is None or found.service:
        return found.path
    start = folder.resolve()
    chain = (start, *start.parents)
    top = next((up for up in chain if marks_a_project(up / GIT_ENTRY)), None)
    if top is not None and found.path in top.parents:
        main = main_worktree(top)
        return top if main is None or _is_bare(main / GIT_ENTRY) else main
    return found.path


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
    remove: Sequence[str] = (),
) -> bytes:
    """The bytes the file at `path` would hold with each of `blocks` in place and each block
    `remove` names taken out.

    `blocks` are ids with their lines, begin marker to end marker, in the order they go in the
    file. A block the file holds is replaced where it stands. A missing block goes after the
    nearest block before it in `blocks`, or else before the nearest one after it. With none of
    them in the file, they go where the first block `remove` names stood; with none of those
    either, at the top, below the file's front matter and its `#` title (`lines_above_blocks`).
    A block taken out goes with the blank line before it when a blank line or the end of the file
    follows it, so no two blank lines meet where it stood. Every other byte is kept, line endings
    and a byte order mark included, and the new lines take the file's first line ending. A file
    that does not exist yet is `header`, then the blocks.

    Could not measure, before anything is written: a git merge conflict that stops a reader of
    one of the blocks (`merge_conflict`), named before a code block it leaves open, a block with
    broken markers, two of one block, two blocks that overlap, and a file that resolves outside
    the workspace, which is never opened.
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
    document = read_document(path, opened, markdown=False)
    for block in (*(block for block, _ in blocks), *remove):
        conflict = merge_conflict(document, block)
        if conflict is not None:
            raise conflict
    _refuse_open_fences(document)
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
    order = [block for block, _ in blocks]
    located = _located(document, [*order, *remove])
    cut = sorted(
        (located.pop(block) for block in remove if block in located),
        key=lambda found: found.begin_line,
    )
    if not located and cut:
        # The first block takes the place of the first block taken out.
        located[order[0]] = cut.pop(0)
    new = {block: list(block_lines) for block, block_lines in blocks}
    if located:
        placed = _replaced(lines, located, order, new, cut)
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


def _located(document: Document, blocks: Sequence[str]) -> dict[str, MarkedBlock]:
    """Each block of the ids `blocks` the document holds, by id; could not measure for two of
    one block or for two blocks that overlap, since no rewrite could tell which lines are
    whose."""
    located: dict[str, MarkedBlock] = {}
    for block in blocks:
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
    cut: Sequence[MarkedBlock] = (),
) -> list[_Line]:
    """`lines` with each located block replaced where it stands, each missing block beside its
    nearest neighbour in `order`, a blank line between them, and each block of `cut` taken out
    with the blank line before it when a blank line or the end follows it."""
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
    taken = {found.begin_line - 1: found.end_line for found in cut}
    placed: list[_Line] = []
    index = 0
    while index < len(lines):
        if index in taken:
            index = taken[index]
            if (
                placed
                and not placed[-1][0].strip()
                and (index == len(lines) or not lines[index][0].strip())
            ):
                placed.pop()
            continue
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


# A line that opens or ends front matter, in full.
FRONT_MATTER_RE = re.compile(r"---[ \t]*")


def below_front_matter(lines: Sequence[str]) -> int | None:
    """The index of the first line below the front matter, 0 when there is none. Claude Code ends
    it at the first `---` after its opening line, wherever on a line that stands; None when that
    is not a line of its own, or other white space follows the opening one, so where the text
    begins is not certain."""
    if not lines or lines[0].rstrip() != "---":
        return 0
    for index in range(1, len(lines)):
        if "---" in lines[index]:
            certain = FRONT_MATTER_RE.fullmatch(lines[0]) and FRONT_MATTER_RE.fullmatch(
                lines[index]
            )
            return index + 1 if certain else None
    return 0


def lines_above_blocks(lines: Sequence[SourceLine]) -> int:
    """How many of a file's `lines` stay above the blocks a first write puts at its top: the front
    matter, which is none once a line stands above it, and the `#` title that is the first line of
    the file or the first text below the front matter. 0 when neither is there, or where the front
    matter ends is not certain (`below_front_matter`)."""
    top = below_front_matter([line.text for line in lines])
    if top is None:
        return 0
    at = top
    while top and at < len(lines) and not lines[at].text.strip():
        at += 1
    title = lines[at] if at < len(lines) else None
    heading = (
        None if title is None or title.fenced else HEADING_RE.fullmatch(title.text)
    )
    return at + 1 if heading is not None and len(heading[1]) == 1 else top


def _inserted(
    lines: Sequence[_Line],
    document: Document,
    order: Sequence[str],
    new: dict[str, list[str]],
) -> list[_Line]:
    """`lines` with every block at the top, below the lines that stay above them
    (`lines_above_blocks`), a blank line between the blocks and around them."""
    at = lines_above_blocks(document.lines)
    if lines and lines[0][1] == "\r" and lines[0][0].startswith("---"):
        at = 0  # Claude Code reads no front matter below a line that ends in a bare CR.
    piece: list[str] = [""] if at else []
    for position, block in enumerate(order):
        if position:
            piece.append("")
        piece += new[block]
    rest = list(lines[at:])
    if rest and rest[0][0].strip():
        piece.append("")
    return [*lines[:at], *_new(piece), *rest]


def write_file(workspace: Path, path: Path, data: bytes, was: bytes | None) -> int:
    """Write `data` to `path` through the guard and return the file's size on disk; a path
    that resolves outside the workspace is could not measure and never opened. So is a file that no
    longer holds `was`, the bytes that the caller read there, None for no file: it stays as it is. A
    write that stops leaves the file as it was, except a file with a second name (a hard link), which
    is written in place."""
    opened = guard(workspace, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    try:
        if opened.exists() and opened.stat().st_nlink > 1:
            # `write_whole` renames, which would leave the old text under the other name, such
            # as a `CLAUDE.md` that is a hard link of `AGENTS.md`.
            stop_if_changed(opened, was)
            opened.write_bytes(data)
        else:
            write_whole(opened, data, was)
        return os.path.getsize(opened)
    except ChangedMeanwhile:
        raise CouldNotMeasure(path, None, CHANGED) from None
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be written ({type(error).__name__})"
        ) from None


def refuse_changed(workspace: Path, path: Path, was: bytes | None) -> None:
    """Could not measure when the file at `path` no longer holds `was`, the bytes that the caller read
    there, None for no file. A run that writes more than one file asks it of each before its first write,
    so that a save which is there by then stops it with nothing written."""
    opened = guard(workspace, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    try:
        stop_if_changed(opened, was)
    except ChangedMeanwhile:
        raise CouldNotMeasure(path, None, CHANGED) from None
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be read ({type(error).__name__})"
        ) from None


def missing_folder(workspace: Path, path: Path) -> bool:
    """Whether no folder sits at `path` yet, so a file goes in only after one is made. Could not
    measure when something else sits there, or when it resolves outside the workspace or cannot
    be resolved, which is never followed."""
    if not present(path):
        return True
    guarded = guard(workspace, path).path
    if guarded is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    if not is_folder(guarded, path):
        raise CouldNotMeasure(path, None, "it is not a folder")
    return False


def make_folder(workspace: Path, path: Path) -> bool:
    """Make the folder `path`, whose parent exists, through the guard when none is there yet,
    and say whether it was made. Could not measure as `missing_folder` says, and when the
    system refuses to make it."""
    if not missing_folder(workspace, path):
        return False
    made = guard(workspace, path).path
    if made is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    try:
        made.mkdir()
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the folder could not be made ({type(error).__name__})"
        ) from None
    return True


def remove_file(workspace: Path, path: Path, was: bytes | None) -> None:
    """Remove the file at `path` through the guard; a path that resolves outside the workspace is
    could not measure and never touched, and so is one the system refuses to remove, and one that no
    longer holds `was`, the bytes that the caller read there."""
    opened = guard(workspace, path).path
    if opened is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    try:
        stop_if_changed(opened, was)
        opened.unlink()
    except ChangedMeanwhile:
        raise CouldNotMeasure(path, None, CHANGED) from None
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be removed ({type(error).__name__})"
        ) from None


def remove_empty_folder(workspace: Path, path: Path) -> bool:
    """Remove the folder at `path` through the guard when it holds nothing, and say whether it
    was removed. A link, a folder that holds anything and a path with nothing at it stay; one
    that resolves outside the workspace is could not measure and never touched, and so is a
    folder the system refuses to remove."""
    if not present(path) or is_link(path):
        return False
    guarded = guard(workspace, path).path
    if guarded is None:
        raise CouldNotMeasure(path, None, NOT_OPENED)
    if not is_folder(guarded, path):
        return False
    try:
        if any(guarded.iterdir()):
            return False
        guarded.rmdir()
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the folder could not be removed ({type(error).__name__})"
        ) from None
    return True
