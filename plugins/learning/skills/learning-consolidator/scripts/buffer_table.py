"""The triage table's copied columns, generated from the learnings store, with the decisions joined on them.

Phase 3 of the consolidator builds a table with one row per intake entry and the decision on it. The
columns that merely copy the store are generated here and never typed, and the decisions, which are
typed, are joined to the entries on a key no other lesson's change can move. "One row per entry"
then becomes a set difference this script reports, instead of something to spot by eye in a table
of a hundred rows.

Usage:

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/buffer_table.py" --project "<absolute project root>"
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/buffer_table.py" --project "<absolute project root>" \\
        --today <YYYY-MM-DD> --decisions <decisions file>
    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/buffer_table.py" --project "<absolute project root>" \\
        --decisions <decisions file> --rehearse

The command names the project root and never a store file, so a session may run it under the rule
that a session never names the buffer on a shell line. The run only reads. It makes no commit and
no copy and writes no file.

The store is the files every reader lists, in one order: the legacy buffer `.ai/learnings.md` if
present, then every top-level `*.md` file of `.ai/learnings/` except `README.md`, sorted by path.
A `*.md` in a subfolder is not a store file. This script runs from a plugin install and imports
nothing of the kit, so it keeps its own small enumerator of that list.

The table has one row per entry, an entry being a `### [` heading outside a fenced code block (the
lint's reading of an entry). A heading inside a fence is example text, and a `### ` heading without
`[` is no entry either: it ends the entry above it, as any heading does, and the run lists each one
it skips with its path and line. A file is read in the store's one line model, the lint's: one
leading byte order mark dropped, a CRLF and a lone CR each the end of a line, then a line ends at
the newline alone, so a form feed or a line separator inside a line ends nothing. Its columns:

    key        `<relative path>: <title>`, the title being the heading's text without its leading
               `[YYYY-MM-DD]`: the key of the join, and what a `Repeats` record names
    path       the entry's file, relative to the project root
    line       the heading's line in that file, the inventory's (git's too, unless a lone CR
               stands above it: git ends a line at the newline alone)
    date       the `[YYYY-MM-DD]` the title starts with, or `-`
    age        the days from --today (default: the machine's calendar day) to that date, or `-`
    home       the entry's `Home:` field, the first one, or `-`
    anchor     the entry's `Verify-at:` field, the first one, or `-`
    committed  `yes` when every non-blank line of the entry is in a commit, `no` when one is not
               (a new entry, or an edit to one), `unknown` when git could not answer, read from
               `git blame --porcelain` on the entry's own file as it stands in the working tree,
               each line at its number in git
    repeats    how many `- **Repeats**: <file>: <title>` records, in any store file, name the
               entry: by its key, or by its file and its whole title, date included, as a copy
               of its heading. A value is read as the lint reads it: backticks around it or its
               file dropped, a leading `./` dropped and `\\` read as `/`
    title      the heading's text

Two entries of one file with the same title share a key, so no decision could be joined to either:
the run refuses them. One title in two files gives two keys.

`--decisions` names a JSON Lines file, one object per entry with `key`, `action` (one of the actions
of Phase 2's Step 3) and optionally `target` and `rationale`, and no other key: the copied columns
are generated, so one typed into the file is refused, and a row keyed by `line`, the form before the
store, is refused as the old key form. The decisions are joined to the entries on `key`, three
columns are added, and the set difference is reported both ways: an entry with no decision row, a
decision row whose key is no entry, and a key with more than one decision row. A key typed as the
table prints it joins, a pipe the cell escapes as `\\|` included, and so does one typed with a bare
`|` or with the title's date, as the heading writes it. Adding or removing another lesson moves no
key, so a decisions file typed before a peer appended a lesson still joins.

`--rehearse`, with `--decisions`, prints in place of the table what a removal by those decisions
would do, and removes nothing: for each store file how many lessons it holds, how many go, stay and
are left, with a line for each lesson. A lesson goes on every action but KEEP. One with no decision
row stays and is named, because it can have been written after the approval. The run gives no count
when a decision fits no lesson or a lesson has two, when a fence never closes, or when a lesson with
a date lies inside one, as between two lessons that each leave a fence open: a number
beside a problem would pass for a rehearsal. What it says is left is the count to compare with the
table's after the real removal. It cannot see a lesson that is still to be written from merged ones.

Exit codes, as in `drain_audit.py`:

    0  a complete table, and with --decisions a complete join; with --rehearse, every decision
       fits one lesson
    1  rows to adjudicate: a set difference, an entry whose `committed` is `unknown`, or a code
       fence that never closes (it hides every heading after it in its file). It is not an error,
       and it is not a clean table either
    2  input the run could not read: no store, a store with no entry, a store file that cannot be
       read or is not UTF-8 (a folder or a named pipe in a file's place included), a file where the folder
       `.ai/learnings/` should be or a folder it cannot list, a symbolic link that names nothing
       at any of those paths, a duplicate key, a decisions file
       that is unreadable or holds a row it cannot use, or a bad option. It names the path and
       prints no table: a store that could not be read is never measured as the part that could.
       A run that could not measure never exits 0

Forces UTF-8 stdout so the output is readable on consoles that default to a legacy codepage.
"""

import argparse
import contextlib
import errno
import json
import ntpath
import os
import posixpath
import re
import stat
import subprocess
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from enum import Enum
from pathlib import Path
from typing import cast

# The legacy buffer's path under the project root: the file `lint learnings` read before the store.
BUFFER = ".ai/learnings.md"
# The store's folder under the project root, and the one top-level file in it that is not a lesson.
STORE = ".ai/learnings"
STORE_README = "README.md"
STORE_SUFFIX = ".md"

# The actions of the table under Step 3 of Phase 2 in SKILL.md; a test holds the two in step.
ACTIONS = (
    "PROMOTE_TO_RULE",
    "PROMOTE_TO_SKILL",
    "UPDATE_SKILL",
    "PROPOSE_TO_KIT",
    "PROMOTE_TO_README",
    "PROMOTE_TO_COMMENT",
    "MERGE_ENTRIES",
    "KEEP",
    "ARCHIVE",
)
# The one action after which a lesson stays in its store file.
STAYS = "KEEP"
DECISION_KEYS = ("key", "action", "target", "rationale")
# The key of a decisions row before the store: an entry's line number, which moves with every edit.
OLD_DECISION_KEY = "line"
REPEATS_FIELD = "Repeats"

GIT_TIMEOUT_SECONDS = 120
# Set in a hook: with one of them, git reads the same repository or index whatever folder it runs in.
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")

# The shapes `lint learnings` reads: any level-3 heading (it ends the entry above it), an entry
# heading (a level-3 heading that opens with `[`), a section heading, a fence marker, an entry's
# `**Field**: value` bullet and a title's leading date.
HEADING_RE = re.compile(r"^### (.*)$")
ENTRY_RE = re.compile(r"^### (\[.*)$")
SECTION_RE = re.compile(r"^## ")
FENCE_RE = re.compile(r"^\s*(?:```|~~~)")
FIELD_RE = re.compile(r"^- \*\*(.+?):?\*\*:?\s*(.*)$")
TITLE_DATE_RE = re.compile(r"^\[(\d{4})-(\d{2})-(\d{2})\]")
KEY_DATE_RE = re.compile(r"^\[\d{4}-\d{2}-\d{2}\]\s*")
ISO_DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
# One line of `git blame --porcelain` that starts a line's block: the commit, the line it came
# from, the line it is now, and (for the first line of a group) the group's size.
BLAME_HEADER_RE = re.compile(r"^([0-9a-f]{40,64}) \d+ (\d+)(?: \d+)?$")


def key_title(title: str) -> str:
    """The title as a key holds it: without its leading `[YYYY-MM-DD]`, whitespace collapsed."""
    return " ".join(KEY_DATE_RE.sub("", title, count=1).split())


def normal_key(value: str) -> str:
    """A value with its whitespace collapsed."""
    return " ".join(value.split())


def repeats_target(value: str) -> str:
    """A `Repeats` record's value as `lint learnings` reads it (`checks._repeats_target`), so a
    value the lint takes with no note is counted here: one pair of backticks around the whole
    value dropped, then the file before the first `: ` stripped of backticks, `\\` read as `/`
    and a leading `./` dropped, and the title's whitespace collapsed. A value with no `: `
    names no file: it is kept with its whitespace collapsed, and names no entry. A test feeds
    both readers the same values."""
    text = value.strip()
    if len(text) > 1 and text.startswith("`") and text.endswith("`"):
        text = text[1:-1]
    path, separator, title = text.partition(": ")
    if not separator:
        return normal_key(value)
    path = path.strip().strip("`").replace("\\", "/").removeprefix("./")
    return f"{path}: {normal_key(title)}"


def typed_key(value: str) -> str:
    """A decisions row's key, typed from the table: a pipe the key cell escapes reads as `|`."""
    return normal_key(value).replace("\\|", "|")


@dataclass(frozen=True)
class Entry:
    # The entry's file, relative to the project root, with forward slashes.
    path: str
    line: int
    title: str
    day: date | None
    home: str
    anchor: str
    # Every `Repeats` record of the entry, read as the lint reads one (`repeats_target`): what
    # names the lesson it repeats.
    repeats: tuple[str, ...]
    # The git line numbers of the entry's lines that are not blank, its heading's included: what
    # `committed` judges against `git blame`.
    content: tuple[int, ...]

    @property
    def key(self) -> str:
        return f"{self.path}: {key_title(self.title)}"

    @property
    def heading_key(self) -> str:
        """The entry's file and its whole title, date included, as a copy of its heading."""
        return f"{self.path}: {normal_key(self.title)}"


def key_names(entries: Sequence[Entry]) -> dict[str, str]:
    """Each way a typed key names an entry, mapped to the entry's key.

    The key itself, and the entry's file with its whole title, date included, as a session that
    copies the heading writes it. A name that two entries share, which a title with its date
    written twice makes, names neither.
    """
    held: dict[str, set[str]] = {}
    for entry in entries:
        for name in (entry.heading_key, entry.key):
            held.setdefault(name, set()).add(entry.key)
    return {name: next(iter(keys)) for name, keys in held.items() if len(keys) == 1}


def count_repeats(entries: Sequence[Entry], names: Mapping[str, str]) -> Counter[str]:
    """How many `Repeats` records, in any store file, name each entry, by the entry's key."""
    return Counter(
        names[record]
        for entry in entries
        for record in entry.repeats
        if record in names
    )


@dataclass(frozen=True)
class Scan:
    path: str
    entries: tuple[Entry, ...]
    # The lines of headings inside a code fence: example text, skipped and listed, not entries.
    fenced: tuple[int, ...]
    # Those of them that open with `[` and a date, as a lesson does.
    hidden: tuple[int, ...]
    # The lines of `### ` headings without `[` outside a fence: no entry, skipped and listed.
    loose: tuple[int, ...]
    # The line of the fence marker that never closes, which hides every heading after it.
    unclosed: int | None


@dataclass(frozen=True)
class Decision:
    # The line of the decisions file this row came from; `key` is the entry's key it names.
    source: int
    key: str
    action: str
    target: str
    rationale: str


@dataclass(frozen=True)
class Join:
    by_key: dict[str, list[Decision]]
    missing: tuple[Entry, ...]
    extra: tuple[Decision, ...]
    duplicated: tuple[tuple[Entry, list[Decision]], ...]

    def problems(self) -> list[str]:
        lines = [
            f"entry without a decision row: {entry.key} (line {entry.line})"
            for entry in self.missing
        ]
        lines += [
            f"decision row without an entry: {row.key} (decisions file line {row.source})"
            for row in self.extra
        ]
        lines += [
            f"key with more than one decision row: {entry.key} holds {len(rows)} rows "
            f"(decisions file lines {', '.join(str(row.source) for row in rows)})"
            for entry, rows in self.duplicated
        ]
        return lines


def fence_mask(lines: Sequence[str]) -> list[bool]:
    """True for every line inside a fenced code block, the fence markers included.

    The definition of `lint learnings` (`checks._fence_mask`), copied because this script runs
    from a plugin install and imports nothing of the kit; a test holds the two in step.
    """
    mask: list[bool] = []
    inside = False
    for line in lines:
        if FENCE_RE.match(line) is not None:
            mask.append(True)
            inside = not inside
            continue
        mask.append(inside)
    return mask


@dataclass(frozen=True)
class Lines:
    # The file's lines in the store's one line model, the inventory's.
    text: tuple[str, ...]
    # git's line number for each of them: git ends a line at the newline alone, so a lone CR
    # starts a line for the inventory and none for git, and every later line sits that much
    # earlier in `git blame`.
    git: tuple[int, ...]


def file_bytes(path: Path) -> bytes:
    """The file's bytes. Anything but a regular file, or a link to one, is never opened and raises
    an `OSError`: opening a named pipe would wait for a writer."""
    if not stat.S_ISREG(path.stat().st_mode):
        raise OSError(errno.EINVAL, "not a regular file")
    return path.read_bytes()


def read_lines(path: Path) -> Lines:
    """The file's lines as the lint reads them (`read_text`, then `newline_lines`), each with
    its line number in git.

    One leading BOM is dropped, a CRLF and a lone CR each end a line (universal newlines), and
    the text is then split on the newline alone: `str.splitlines` also breaks on a form feed, a
    Unicode line separator and others, which would put every later line number off from the
    inventory's. The `line` column is the inventory's line; `committed` reads `git blame` at
    each line's git number.
    """
    text = file_bytes(path).decode("utf-8-sig")
    lines: list[str] = []
    git: list[int] = []
    segments = text.split("\n")
    for number, segment in enumerate(segments, start=1):
        # The CR of a CRLF ends this line with its newline; every other CR ends a line alone.
        raw = segment.removesuffix("\r") if number < len(segments) else segment
        for piece in raw.split("\r"):
            lines.append(piece)
            git.append(number)
    return Lines(tuple(lines), tuple(git))


def title_day(title: str) -> date | None:
    match = TITLE_DATE_RE.match(title)
    if match is None:
        return None
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def scan(lines: Sequence[str], path: str, git: Sequence[int] | None = None) -> Scan:
    """The entries of one store file, the headings it skips, and a fence that never closes.

    Each file gets its own fence mask, so a fence left open in one file hides nothing in the next.
    `git` gives each line's number in git (`read_lines`), in which an entry's `content` is kept
    for `committed`; without it a line's number is its own.
    """
    numbers = git if git is not None else range(1, len(lines) + 1)
    mask = fence_mask(lines)
    closers = [
        index
        for index, line in enumerate(lines)
        if not mask[index] and (HEADING_RE.match(line) or SECTION_RE.match(line))
    ]
    entries: list[Entry] = []
    loose: list[int] = []
    for position, start in enumerate(closers):
        if HEADING_RE.match(lines[start]) is None:
            continue
        heading = ENTRY_RE.match(lines[start])
        if heading is None:
            loose.append(start + 1)
            continue
        end = closers[position + 1] if position + 1 < len(closers) else len(lines)
        fields: dict[str, str] = {}
        repeats: list[str] = []
        for index in range(start + 1, end):
            field = None if mask[index] else FIELD_RE.match(lines[index].strip())
            if field is None:
                continue
            name = field.group(1).rstrip(":")
            fields.setdefault(name, field.group(2))
            if name == REPEATS_FIELD:
                repeats.append(repeats_target(field.group(2)))
        title = heading.group(1).strip()
        entries.append(
            Entry(
                path=path,
                line=start + 1,
                title=title,
                day=title_day(title),
                home=fields.get("Home", ""),
                anchor=fields.get("Verify-at", ""),
                repeats=tuple(repeats),
                content=tuple(
                    numbers[i] for i in range(start, end) if lines[i].strip()
                ),
            )
        )
    fenced = tuple(
        index + 1
        for index, line in enumerate(lines)
        if mask[index] and HEADING_RE.match(line)
    )
    hidden = tuple(
        number
        for number in fenced
        if TITLE_DATE_RE.match(lines[number - 1].removeprefix("### "))
    )
    markers = [index for index, line in enumerate(lines) if FENCE_RE.match(line)]
    unclosed = markers[-1] + 1 if len(markers) % 2 else None
    return Scan(path, tuple(entries), fenced, hidden, tuple(loose), unclosed)


class Kind(Enum):
    ABSENT = "absent"
    FOLDER = "folder"
    FILE = "file"
    # A symbolic link that names nothing: there for `lstat`, and opening it fails.
    DANGLING = "dangling"


# What the run says of a store path that cannot be read, beside an `OSError`'s own text.
FOLDER_FOR_FILE = "a folder where a file is expected"
FILE_FOR_FOLDER = "a file where the store folder should be"
DANGLING_LINK = "a symbolic link that names nothing"


def _kind(path: Path) -> Kind:
    """What stands at `path`; an `OSError` other than a missing path is raised. A link that
    names nothing is no absent path: the part it stands for cannot be read."""
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return Kind.DANGLING if path.is_symlink() else Kind.ABSENT
    return Kind.FOLDER if stat.S_ISDIR(mode) else Kind.FILE


def _reason(error: OSError) -> str:
    return f"{type(error).__name__}: {error.strerror or error}"


@dataclass(frozen=True)
class Unreadable:
    # The part of the store that could not be read, relative to the project root, and why.
    path: str
    reason: str


@dataclass(frozen=True)
class Listing:
    # The store's files in the order every reader lists them.
    files: tuple[str, ...]
    unreadable: tuple[Unreadable, ...]
    # Whether the store's folder is there, so a folder holding no lesson is told from no store.
    folder: bool


def store_files(root: Path) -> Listing:
    """The store's files in the order every reader lists them, and each part it cannot read.

    A part it cannot read is named by its path: a folder where a file is expected, a file where
    the store's folder should be, a folder it cannot list (an `OSError`), or a symbolic link that
    names nothing at any of those paths. Such a store is never read as "no store", and never as
    the part that could be read.
    """
    files: list[str] = []
    unreadable: list[Unreadable] = []
    try:
        legacy = _kind(root / BUFFER)
    except OSError as error:
        unreadable.append(Unreadable(BUFFER, _reason(error)))
    else:
        if legacy is Kind.FOLDER:
            unreadable.append(Unreadable(BUFFER, FOLDER_FOR_FILE))
        elif legacy is Kind.DANGLING:
            unreadable.append(Unreadable(BUFFER, DANGLING_LINK))
        elif legacy is Kind.FILE:
            files.append(BUFFER)
    folder = root / STORE
    try:
        kind = _kind(folder)
        listed = folder.iterdir() if kind is Kind.FOLDER else iter(())
        names = sorted(child.name for child in listed)
    except OSError as error:
        reason = f"the folder cannot be listed ({_reason(error)})"
        unreadable.append(Unreadable(f"{STORE}/", reason))
        return Listing(tuple(files), tuple(unreadable), folder=True)
    if kind is Kind.FILE:
        unreadable.append(Unreadable(STORE, FILE_FOR_FOLDER))
    elif kind is Kind.DANGLING:
        unreadable.append(Unreadable(STORE, DANGLING_LINK))
    for name in names:
        if not name.endswith(STORE_SUFFIX) or name == STORE_README:
            continue
        relative = f"{STORE}/{name}"
        try:
            found = _kind(folder / name)
        except OSError as error:
            unreadable.append(Unreadable(relative, _reason(error)))
            continue
        if found is Kind.FOLDER:
            unreadable.append(Unreadable(relative, FOLDER_FOR_FILE))
        elif found is Kind.DANGLING:
            unreadable.append(Unreadable(relative, DANGLING_LINK))
        else:
            files.append(relative)
    return Listing(tuple(files), tuple(unreadable), folder=kind is Kind.FOLDER)


def read_store(root: Path, files: Sequence[str]) -> tuple[list[Scan], list[Unreadable]]:
    """Each store file scanned, and each one that could not be read, named by its path."""
    scans: list[Scan] = []
    unreadable: list[Unreadable] = []
    for relative in files:
        try:
            lines = read_lines(root / relative)
            scans.append(scan(lines.text, relative, lines.git))
        except UnicodeDecodeError as error:
            reason = f"not UTF-8 ({error.reason} at byte {error.start})"
            unreadable.append(Unreadable(relative, reason))
        except OSError as error:
            unreadable.append(Unreadable(relative, _reason(error)))
    return scans, unreadable


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a skill script imports only the standard library.
def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    """One git call in `root`, None when git cannot be run. No file monitor starts: the repository can
    name any program as one."""
    try:
        return subprocess.run(
            [
                find_program("git"),
                "--no-optional-locks",
                "-c",
                "core.fsmonitor=",
                "-C",
                str(root),
                *args,
            ],
            env={k: v for k, v in os.environ.items() if k not in PINNED},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def unused_git_dir() -> str:
    """What an answer adds when a `GIT_DIR` was left out: it may name the project's own git folder,
    which cannot be told from a hook of another repository."""
    return "; GIT_DIR is set and is not used" if "GIT_DIR" in os.environ else ""


def another_git_dir(root: Path) -> bool:
    """Whether a yes for `root` may be another project's: `GIT_DIR`, which was left out, names another
    git folder than the repository around `root`, and may name the project's own. No in a hook of
    that repository, where both are one folder, and no for a `root` at the top of one."""
    given = os.environ.get("GIT_DIR")
    if given is None:
        return False
    kept = {k: v for k, v in os.environ.items() if k not in PINNED}
    question = ("rev-parse", "--show-prefix", "--absolute-git-dir", "--show-toplevel")

    def answer(folder: str | Path | None, env: dict[str, str]) -> list[str]:
        return subprocess.run(
            [find_program("git"), *question],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
        ).stdout.split("\n")

    try:
        own = answer(root, kept)
        if own[0] == "":
            return False
        theirs = {**kept, "GIT_DIR": given}
        # A relative `GIT_DIR` counts from the folder this process runs in. Git also hands a hook
        # one that counts from the top of the work tree, which names nothing once the hook has
        # gone into a subfolder: then it is asked from that top.
        named = answer(None, theirs)
        if len(named) == 1 and not os.path.isabs(given):
            named = answer(own[2], theirs)
        return not os.path.samefile(own[1], named[1])
    except (OSError, IndexError):
        return True  # `GIT_DIR` names no git folder


def _first_line(text: str) -> str:
    return next(
        (line.strip() for line in text.split("\n") if line.strip()), "no message"
    )


def committed_lines(root: Path, path: str) -> tuple[frozenset[int] | None, str]:
    """The lines of one store file that are in a commit, or None and the reason when git cannot say.

    `git blame --porcelain` of the working-tree file names, for every line, the commit it came
    from, and gives a line no commit holds (a new line, an edit, a staged one) the all-zero id.
    Each file is judged against its own commits. A file that is not in HEAD has no line in a
    commit, which is an answer; a directory that is no work tree, or a git that cannot run, is
    not one.
    """
    blamed = _git(root, "blame", "--porcelain", "--", path)
    if blamed is None:
        return None, "git could not be run"
    if blamed.returncode == 0:
        committed: set[int] = set()
        for line in blamed.stdout.split("\n"):
            header = BLAME_HEADER_RE.match(line)
            if header is not None and set(header.group(1)) != {"0"}:
                committed.add(int(header.group(2)))
        return frozenset(committed), ""
    reason = _first_line(blamed.stderr)
    inside = _git(root, "rev-parse", "--is-inside-work-tree")
    if inside is None or inside.returncode != 0 or inside.stdout.strip() != "true":
        return None, reason
    in_head = _git(root, "cat-file", "-e", f"HEAD:{path}")
    if in_head is not None and in_head.returncode != 0:
        return frozenset(), ""
    return None, reason


def committed_state(entry: Entry, committed: frozenset[int] | None) -> str:
    if committed is None:
        return "unknown"
    return "yes" if all(number in committed for number in entry.content) else "no"


def _decision(number: int, raw: str) -> Decision | str:
    """One decisions line as a decision, or the reason it cannot be used."""
    where = f"decisions file line {number}"
    try:
        value: object = json.loads(raw)
    except json.JSONDecodeError as error:
        return f"{where}: not valid JSON ({error.msg})"
    if not isinstance(value, dict):
        return f"{where}: not a JSON object"
    row = cast("dict[str, object]", value)
    if OLD_DECISION_KEY in row:
        return (
            f"{where}: the old key form, keyed by line number (`{OLD_DECISION_KEY}`), which "
            "moves with every edit; key each row by `key`, the `<relative path>: <title>` the "
            "table prints, and type it again"
        )
    unknown = [key for key in row if key not in DECISION_KEYS]
    if unknown:
        return (
            f"{where}: unknown key `{unknown[0]}` (the copied columns are generated; "
            f"type only {', '.join(f'`{key}`' for key in DECISION_KEYS)})"
        )
    if "key" not in row:
        return f"{where}: missing key `key`"
    key = row["key"]
    if not isinstance(key, str) or not key.strip():
        return f"{where}: `key` must be the entry's `<relative path>: <title>`, as the table prints it"
    if "action" not in row:
        return f"{where}: missing key `action`"
    action = row["action"]
    if not isinstance(action, str) or action not in ACTIONS:
        return f"{where}: `action` must be one of {', '.join(ACTIONS)}"
    text: dict[str, str] = {}
    for name in ("target", "rationale"):
        item = row.get(name, "")
        if not isinstance(item, str):
            return f"{where}: `{name}` must be a string"
        text[name] = item
    return Decision(number, typed_key(key), action, text["target"], text["rationale"])


def read_decisions(path: Path) -> tuple[list[Decision], list[str]]:
    """The decisions of a JSON Lines file, and one reason for each line that cannot be used."""
    decisions: list[Decision] = []
    problems: list[str] = []
    for number, raw in enumerate(
        file_bytes(path).decode("utf-8-sig").split("\n"), start=1
    ):
        if not raw.strip():
            continue
        parsed = _decision(number, raw.strip())
        if isinstance(parsed, Decision):
            decisions.append(parsed)
        else:
            problems.append(parsed)
    return decisions, problems


def join_decisions(
    entries: Sequence[Entry], decisions: Sequence[Decision], names: Mapping[str, str]
) -> Join:
    """The decisions joined to the entries they name (`key_names`), and the set difference."""
    by_key: dict[str, list[Decision]] = {}
    extra: list[Decision] = []
    for decision in decisions:
        key = names.get(decision.key)
        if key is None:
            extra.append(decision)
        else:
            by_key.setdefault(key, []).append(decision)
    return Join(
        by_key=by_key,
        missing=tuple(entry for entry in entries if entry.key not in by_key),
        extra=tuple(extra),
        duplicated=tuple(
            (entry, by_key[entry.key])
            for entry in entries
            if len(by_key.get(entry.key, [])) > 1
        ),
    )


def duplicate_keys(entries: Sequence[Entry]) -> dict[str, list[Entry]]:
    """Each key more than one entry holds: two entries of one file with the same title."""
    by_key: dict[str, list[Entry]] = {}
    for entry in entries:
        by_key.setdefault(entry.key, []).append(entry)
    return {key: held for key, held in by_key.items() if len(held) > 1}


def cell(value: str) -> str:
    """A markdown table cell: one line, a pipe escaped, `-` when empty."""
    return " ".join(value.split()).replace("|", "\\|") or "-"


def render(
    entries: Sequence[Entry],
    states: Sequence[str],
    repeats: Counter[str],
    today: date,
    joined: Join | None,
) -> list[str]:
    columns = [
        "key",
        "path",
        "line",
        "date",
        "age",
        "home",
        "anchor",
        "committed",
        "repeats",
        "title",
    ]
    if joined is not None:
        columns += ["action", "target", "rationale"]
    lines = ["| " + " | ".join(columns) + " |", "|" + "---|" * len(columns)]
    for entry, state in zip(entries, states, strict=True):
        cells = [
            cell(entry.key),
            cell(entry.path),
            str(entry.line),
            entry.day.isoformat() if entry.day else "-",
            str((today - entry.day).days) if entry.day else "-",
            cell(entry.home),
            cell(entry.anchor),
            state,
            str(repeats[entry.key]),
            cell(entry.title),
        ]
        if joined is not None:
            rows = joined.by_key.get(entry.key, [])
            if len(rows) == 1:
                cells += [rows[0].action, cell(rows[0].target), cell(rows[0].rationale)]
            else:
                cells += ["(duplicate)" if rows else "(no row)", "-", "-"]
        lines.append("| " + " | ".join(cells) + " |")
    return lines


def rehearse(scans: Sequence[Scan], joined: Join, problems: Sequence[str]) -> list[str]:
    """What a removal by the joined decisions would leave: a line for each file and each lesson,
    then the sum. With `problems` no count at all, only what to put right first."""
    if problems:
        return [
            "rehearsal: no count is given, because a removal by these decisions could take the "
            "wrong lessons. Put this right, then run it again:",
            *(f"  {problem}" for problem in problems),
        ]
    lines = ["rehearsal: nothing is removed by this run"]
    held = going = merged = 0
    for found in scans:
        rows: list[str] = []
        go = 0
        for entry in found.entries:
            decided = joined.by_key.get(entry.key)
            action = decided[0].action if decided else "no decision row"
            goes = decided is not None and action != STAYS
            go += goes
            merged += action == "MERGE_ENTRIES"
            rows.append(
                f"  {'goes ' if goes else 'stays'}  line {entry.line}  {action}  {entry.title}"
            )
        held += len(found.entries)
        going += go
        others = (
            f"; {len(found.loose)} other ### heading(s) stay, so the file is not empty"
            if found.loose
            else ""
        )
        lines.append(_rehearsal_count(found.path, len(found.entries), go) + others)
        lines += rows
    lines.append(_rehearsal_count("all", held, going))
    if merged:
        lines.append(
            f"{merged} of those that go are merged: each lesson written from them, a merged lesson, "
            "adds one to its file"
        )
    return lines


def _rehearsal_count(name: str, held: int, going: int) -> str:
    left = held - going
    return f"{name}: holds {held}, {going} go, {left} stay, {left} left"


def iso_day(value: str) -> date:
    if ISO_DAY_RE.fullmatch(value) is None:
        raise argparse.ArgumentTypeError(f"{value!r} is not a date written YYYY-MM-DD")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"{value!r} is not a date: {error}") from error


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="buffer_table.py",
        description=(
            "Print the triage table's copied columns for the learnings store, one row per "
            "entry keyed by '<relative path>: <title>', and join the typed decisions on that "
            "key. Reads only."
        ),
        epilog=(
            "exit codes: 0 a complete table (with --decisions, a complete join); "
            "1 rows to adjudicate (a set difference, a committed that is unknown, a code fence "
            "that never closes), which is not an error; 2 input the run could not read"
        ),
    )
    parser.add_argument(
        "--project",
        default=".",
        metavar="DIR",
        help=(
            f"the project root, whose store ({BUFFER}, then {STORE}/*.md but {STORE_README}) "
            "is read (default: the working directory)"
        ),
    )
    parser.add_argument(
        "--today",
        type=iso_day,
        metavar="YYYY-MM-DD",
        help="the day each age is counted to (default: the machine's calendar day)",
    )
    parser.add_argument(
        "--decisions",
        type=Path,
        metavar="FILE",
        help=(
            "a JSON Lines file with one object per entry: key ('<relative path>: <title>', as "
            f"the table prints it), action (one of {', '.join(ACTIONS)}) and optionally target "
            "and rationale; joined on the key, with the set difference reported both ways"
        ),
    )
    parser.add_argument(
        "--rehearse",
        action="store_true",
        help=(
            "with --decisions: print for each store file which lessons a removal by them takes, "
            "which stay and how many are left, in place of the table; removes nothing, and exits 1 "
            "without a count when a decision fits no lesson, a lesson has two or a fence hides one"
        ),
    )
    return parser


def _force_utf8_stdout() -> None:
    with contextlib.suppress(Exception):
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]


def _skipped(label: str, found: Sequence[tuple[str, Sequence[int]]]) -> str | None:
    """One line listing the headings the run skipped, each as `path:line`, or None for none."""
    places = [f"{path}:{number}" for path, numbers in found for number in numbers]
    return f"{label}: {len(places)} [{', '.join(places)}]" if places else None


def _read_input(
    root: Path, decisions_path: Path | None
) -> tuple[list[Scan], list[Decision] | None] | int:
    """The store's files scanned and the decisions read, or the exit code 2 once it is reported."""
    listing = store_files(root)
    scans: list[Scan] = []
    unreadable = list(listing.unreadable)
    if not unreadable:
        scans, unreadable = read_store(root, listing.files)
    if unreadable:
        for part in unreadable:
            print(f"ERROR: cannot read the store at {part.path}: {part.reason}")
        print(
            "Nothing was measured and no table is printed: a store that cannot be read is "
            "never measured as the part that could be."
        )
        return 2
    if not listing.files and not listing.folder:
        print(
            f"ERROR: no store: neither {BUFFER} nor a {STORE}/ folder is under {root}, so "
            "nothing was measured."
        )
        return 2
    entries = [entry for found in scans for entry in found.entries]
    if not entries:
        fenced = sum(len(found.fenced) for found in scans)
        print(
            f"ERROR: no entry in the store's {len(listing.files)} file(s) under {root} (an "
            f"entry heading starts with '### [' outside a code fence; {fenced} heading(s) "
            "inside a fence were skipped), so nothing was measured. A run that cannot see its "
            "subject must not report a clean table."
        )
        return 2
    duplicates = duplicate_keys(entries)
    if duplicates:
        for key, held in duplicates.items():
            print(
                f"ERROR: duplicate key {key}: {len(held)} entries of one file share the title "
                f"(lines {', '.join(str(entry.line) for entry in held)}), so no decision can be "
                "joined to either. Give one of them another title, then run again."
            )
        return 2
    if decisions_path is None:
        return scans, None
    try:
        decisions, unusable = read_decisions(decisions_path)
    except (OSError, UnicodeDecodeError) as error:
        print(f"ERROR: could not read the decisions file {decisions_path}: {error}")
        return 2
    if unusable:
        print(
            f"ERROR: the decisions file is not usable, so nothing was joined "
            f"({len(unusable)} problems):"
        )
        for problem in unusable:
            print(f"  {problem}")
        return 2
    return scans, decisions


def _unclosed(found: Scan) -> str:
    return (
        f"code fence that never closes: {found.path}, opened at line {found.unclosed}, so every "
        "heading after it in that file was skipped"
    )


def _rehearsal(scans: Sequence[Scan], decisions: Sequence[Decision]) -> int:
    entries = [entry for found in scans for entry in found.entries]
    joined = join_decisions(entries, decisions, key_names(entries))
    problems = [_unclosed(found) for found in scans if found.unclosed is not None]
    problems += [
        f"a lesson inside a code fence: {found.path}:{number}. Close the fence that an entry above "
        "it left open; in an example, write no real date"
        for found in scans
        for number in found.hidden
    ]
    problems += replace(joined, missing=()).problems()
    for line in rehearse(scans, joined, problems):
        print(line)
    examples = _skipped("fenced headings skipped", [(s.path, s.fenced) for s in scans])
    if examples is not None and not problems:
        print(examples)
    return 1 if problems else 0


def main(argv: Sequence[str] | None = None) -> int:
    _force_utf8_stdout()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.rehearse and args.decisions is None:
        parser.error("--rehearse needs --decisions, the file it rehearses")
    root = Path(args.project).resolve()
    read = _read_input(root, args.decisions)
    if isinstance(read, int):
        return read
    scans, decisions = read
    if args.rehearse and decisions is not None:
        return _rehearsal(scans, decisions)
    entries = [entry for found in scans for entry in found.entries]
    states: list[str] = []
    unknown: dict[str, list[str]] = {}
    for found in scans:
        committed, reason = committed_lines(root, found.path)
        if committed is None:
            unknown.setdefault(reason, []).append(found.path)
        states += [committed_state(entry, committed) for entry in found.entries]
    names = key_names(entries)
    repeats = count_repeats(entries, names)
    today = args.today or date.today()
    joined = None if decisions is None else join_decisions(entries, decisions, names)

    print(f"store: {len(scans)} file(s)")
    for found in scans:
        count = len(found.entries)
        print(f"  {found.path}: {count} {'entry' if count == 1 else 'entries'}")
    print(f"entries: {len(entries)}")
    print(
        f"today: {today.isoformat()} ({'from --today' if args.today else 'from the machine clock'})"
    )
    print(
        f"committed: {states.count('yes')} yes, {states.count('no')} no, "
        f"{states.count('unknown')} unknown"
        f"{unused_git_dir() if states.count('yes') < len(states) or another_git_dir(root) else ''}"
    )
    flagged = False
    for reason, paths in unknown.items():
        flagged = True
        print(f"committed could not be read: {reason} [{', '.join(paths)}]")
    for line in (
        _skipped("fenced headings skipped", [(s.path, s.fenced) for s in scans]),
        _skipped("headings without [ skipped", [(s.path, s.loose) for s in scans]),
    ):
        if line is not None:
            print(line)
    for found in scans:
        if found.unclosed is not None:
            flagged = True
            print(_unclosed(found))
    if joined is not None and decisions is not None:
        print(f"decision rows: {len(decisions)}")
        for problem in joined.problems():
            flagged = True
            print(problem)
    print()
    for line in render(entries, states, repeats, today, joined):
        print(line)
    return 1 if flagged else 0


if __name__ == "__main__":
    raise SystemExit(main())
