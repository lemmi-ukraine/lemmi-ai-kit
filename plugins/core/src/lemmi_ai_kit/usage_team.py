"""The rules a team's shared kit-usage records follow: whether a folder opts in, which repository
a run's records go to, the team file's name, how team files are read, when two records are equal
or the same, and the dates a record may hold.

A team that opts in keeps its members' records in one repository, the **team repository**, as
**team files** under `.ai/team-usage/`. The share writes them, the table reads them and the check
judges a change to them. Each applies the rules below, defined once here, so the three cannot
disagree. Nothing here prints, writes or exits: every outcome is a returned value.

- **The opt-in.** A folder opts in when it holds a `.git` entry (a folder, a worktree's file or a
  link: the test the sweep applies to the folders it reads, written again here) and its
  `.ai/kit-usage.toml` parses as TOML whose top-level `share` is the boolean `true`. `false` and
  an absent key opt nothing in. Any other value opts nothing in either and gives a reason to
  print, because it is a mistyped opt-in. A file that does not parse (a value nested deeper than
  the parser can follow included) or cannot be read (an OS error, a folder in its place) opts
  nothing in and gives no reason: the table's mandated part already names it. Only a regular
  file is opened, a link to one followed as the table follows it: a FIFO in its place would
  block the run, and a device could be read for ever. The file is read as the table reads it,
  so the two never disagree on whether it parses.
- **The team repository of a run at a folder P.** Each of these is a candidate when it opts in,
  in this order: P itself; the tracked location of the team map found at P, when P is that map's
  workspace; and the tracked location of the team map found at P's parent, when that parent is
  the map's workspace and the map lists P's folder name as a service. One distinct candidate is
  the team repository. None shares nothing and says nothing. Two or more share nothing and give
  one line naming them.
- **A team map at a folder F.** It is looked for only when F can be listed and the map file
  `.ai/team-map.md` sits in F or in a repository directly inside it (one `stat` per entry); then
  the kit's own search reads it (`workspace.find_team_map`), and a map the search refuses or
  cannot complete is no map. So a team whose map is still in `AGENTS.md` (the old layout) shares
  from its tracked location only. A map counts at F only when F is its workspace: its tracked
  location is F itself, or the tracked location is a repository directly inside F, at least one
  service the map lists is a repository directly inside F, and none is one directly inside the
  tracked location. So a team workspace repository kept in a personal code folder takes nothing
  from that folder. An entry that cannot be listed or stat'ed gives no candidate and no reason,
  and nothing here raises for it.
- **The team file.** `.ai/team-usage/<YYYY-MM>/<YYYYMMDD>T<HHMMSS>Z-<event>-<8 hex>.jsonl`: the
  share's one reading of the UTC clock in whole seconds, in the month folder of that reading;
  the writing run's kind; 8 random lowercase hex digits. No `:`, which Windows forbids, and no
  person, host or path. The share writes the file under a temporary name in the same month
  folder: a leading `.` and a `.tmp` suffix.
- **Reading.** A team file's lines are copies of ledger lines, so it is read by the ledger's own
  rules (`usage_ledger.parse_ledger_lines`): each record with its line's number and exact bytes,
  and the counts of malformed lines and of records of another version or shape. The same rules
  give each line's verdict, for a check that names a line: a record, a blank line, a malformed
  line, a last line without its LF, or a record of another version or shape, with the gate's
  reason, which names fields and never a value. A folder read also counts the files of another
  name and the entries that could not be read, and says why the team folder itself could not be
  read; a link is never followed, nor is a `.ai` that is a link.
- **Equality and identity.** Two records are equal when they parse to equal JSON values, a
  boolean never equal to a number. A session record's identity is its `session`, `slug`,
  `event` and `at`; a lesson record's is its `key`.
- **The date rules.** An `at` must name a real UTC instant (the ledger's gate checks only its
  shape, so `2026-02-30T10:00:00Z` passes the gate) that is not after a given time, and a session
  record's `date` must name a calendar day (`2026-02-30` passes the gate too) that is not after
  the UTC day of its `at`. A time is real by its fields (hour 0 to 23, minute and second 0 to
  59, a real day), the same on every Python. Instants are compared, never text. A record's month
  is its `at`'s first seven characters.
"""

from __future__ import annotations

import datetime
import os
import re
import secrets
import stat
import tomllib
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import cast

from lemmi_ai_kit.spec_tables import CouldNotMeasure, read_team_map_table

# `_AT_RE` and `_DAY_RE` are the ledger gate's own shapes for an `at` and a day, imported so a
# date rule here applies to exactly the values the gate lets through. The byte-order mark, the
# bytes of a blank line, the line parser and the version test are the ledger reader's own, so
# a line's verdict here (`team_file_lines`) is reached by the reader's own steps.
from lemmi_ai_kit.usage_ledger import (
    _AT_RE,  # pyright: ignore[reportPrivateUsage]
    _BLANK_LINE_BYTES,  # pyright: ignore[reportPrivateUsage]
    _DAY_RE,  # pyright: ignore[reportPrivateUsage]
    _UTF8_BOM,  # pyright: ignore[reportPrivateUsage]
    LESSON_TYPE,
    SESSION_TYPE,
    LedgerLine,
    LedgerLines,
    LedgerRecord,
    _is_current_version,  # pyright: ignore[reportPrivateUsage]
    _parse_line,  # pyright: ignore[reportPrivateUsage]
    parse_ledger_lines,
    record_problem,
)
from lemmi_ai_kit.workspace import find_team_map, map_path, same_path

# --- the opt-in ---------------------------------------------------------------------------------

KIT_USAGE_RELATIVE_PATH = ".ai/kit-usage.toml"
SHARE_KEY = "share"
GIT_ENTRY = ".git"
NOT_A_BOOLEAN = (
    f"its {SHARE_KEY} value is not a boolean; write {SHARE_KEY} = true to share"
)


def kit_usage_path(folder: Path) -> Path:
    """`<folder>/.ai/kit-usage.toml`: it opts the folder in and lists its mandated skills."""
    return folder.joinpath(*KIT_USAGE_RELATIVE_PATH.split("/"))


@dataclass(frozen=True)
class OptIn:
    """Whether a folder opts in, and the reason to print when its `share` is not a boolean (an
    empty `reason` otherwise: there is then nothing to print)."""

    opts_in: bool
    reason: str = ""


def _holds_git_entry(folder: Path) -> bool:
    """Whether `folder` holds a `.git` entry of any kind. `os.path.lexists` answers False where
    the system refuses to say, so a folder the user cannot enter is no repository here."""
    return os.path.lexists(folder / GIT_ENTRY)


def _regular_file_bytes(path: Path) -> bytes | None:
    """The bytes of the regular file at `path`, a link to one followed; None for an OS error and
    for anything else in its place (a folder, a FIFO, a device), which is never opened: opening
    a FIFO waits for a writer, and a device can be read for ever."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return None
        return path.read_bytes()
    except OSError:
        return None


def read_opt_in(folder: Path) -> OptIn:
    """Whether `folder` opts in: it holds a `.git` entry and its `.ai/kit-usage.toml` parses with
    the top-level `share` set to the boolean `true`.

    A folder with no `.git` entry, a file that is absent, cannot be read or does not parse, and
    a `share` that is absent or `false` opt nothing in and give no reason. A file that is not a
    regular file is never opened, and one nested deeper than the parser can follow does not
    parse. Any other `share` value opts nothing in and gives `NOT_A_BOOLEAN`. Never raises or
    waits for what the folder holds.
    """
    if not _holds_git_entry(folder):
        return OptIn(False)
    raw = _regular_file_bytes(kit_usage_path(folder))
    if raw is None:
        return OptIn(False)
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError):
        # `tomllib` reads nested values by recursion: a file nested deeper than the recursion
        # limit does not parse, as the table's mandated part reads it.
        return OptIn(False)
    if SHARE_KEY not in data:
        return OptIn(False)
    value: object = data[SHARE_KEY]
    if not isinstance(value, bool):
        return OptIn(False, NOT_A_BOOLEAN)
    return OptIn(value)


# --- the team repository ------------------------------------------------------------------------


@dataclass(frozen=True)
class Candidate:
    """A folder that opts in for a run, with its label relative to the run's project: `.` for
    the project itself, else a relative path such as `..`, `../specs` or `specs`."""

    path: Path
    label: str


@dataclass(frozen=True)
class Mistyped:
    """A folder that would be a candidate but whose `share` is not a boolean."""

    label: str
    reason: str


@dataclass(frozen=True)
class TeamCandidates:
    """The distinct candidates of a run, in the order the rule finds them, and the folders whose
    `share` is mistyped. `team_repository` is the one candidate, or None for none or several."""

    candidates: tuple[Candidate, ...]
    mistyped: tuple[Mistyped, ...]

    @property
    def team_repository(self) -> Candidate | None:
        return self.candidates[0] if len(self.candidates) == 1 else None

    def lines(self, held_back: str = "") -> tuple[str, ...]:
        """What a run prints about its candidates, without a prefix of its own: one line per
        mistyped folder, then one line when two or more candidates stop the share. Nothing for
        one candidate or none.

        `held_back` is the label of the folder whose records two candidates hold back, when that
        folder is not the run's project (one folder of a sweep): the line then names it, since
        the run's other folders may still share. Empty: the run's project, "this one"."""
        lines = [
            f"the folder {folder.label} does not opt in: {folder.reason}"
            for folder in self.mistyped
        ]
        if len(self.candidates) > 1:
            listed = _listed([candidate.label for candidate in self.candidates])
            claimed = (
                f"nothing shared from {held_back}: the folders {listed} each opt in for it"
                if held_back
                else f"nothing shared: the folders {listed} each opt in for this one"
            )
            lines.append(f"{claimed}; keep {SHARE_KEY} = true in only one of them")
        return tuple(lines)


def _listed(labels: list[str]) -> str:
    """`a and b`, `a, b and c`."""
    return (
        labels[0] if len(labels) == 1 else f"{', '.join(labels[:-1])} and {labels[-1]}"
    )


@dataclass(frozen=True)
class _TeamMap:
    """A team map that counts at a folder: its tracked location and the services it lists."""

    tracked_location: Path
    services: frozenset[str]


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


def _team_map_at(folder: Path) -> _TeamMap | None:
    """The team map that counts at `folder`, or None: no map file near it, a map the kit's search
    refuses or cannot complete, a table its reader refuses, or a map whose workspace `folder` is
    not."""
    if not _map_file_near(folder):
        return None
    try:
        block = find_team_map(folder)
        rows = read_team_map_table(block.path, block.body, block.begin_line)[1]
    except (CouldNotMeasure, OSError):
        return None
    tracked = block.tracked_location
    services = frozenset(row.service for row in rows if _is_folder_name(row.service))
    if same_path(tracked, folder):
        return _TeamMap(tracked, services)
    beside = same_path(tracked.parent, folder) and _has_repository(folder, services)
    if beside and not _has_repository(tracked, services):
        return _TeamMap(tracked, services)
    return None


def _label(folder: Path, project: Path) -> str:
    """`folder` relative to `project`, POSIX style: `.`, `..`, `../specs`, `specs`."""
    return Path(os.path.relpath(folder, project)).as_posix()


def team_candidates(project: Path) -> TeamCandidates:
    """The candidates of a run whose `--project` is `project`, an absolute folder.

    Step a is `project` itself; step b the tracked location of the map that counts at `project`;
    step c the tracked location of the map that counts at its parent, when that map lists
    `project`'s folder name as a service. Each folder is read once, and it is a candidate when it
    opts in, or a mistyped folder when its `share` is not a boolean. Whatever cannot be listed,
    stat'ed or read gives no candidate and no line; nothing is raised for it.
    """
    project = Path(os.path.abspath(project))
    looked: list[Path] = []
    candidates: list[Candidate] = []
    mistyped: list[Mistyped] = []

    def consider(folder: Path) -> None:
        if any(same_path(folder, seen) for seen in looked):
            return
        looked.append(folder)
        verdict = read_opt_in(folder)
        if verdict.opts_in:
            candidates.append(Candidate(folder, _label(folder, project)))
        elif verdict.reason:
            mistyped.append(Mistyped(_label(folder, project), verdict.reason))

    consider(project)
    here = _team_map_at(project)
    if here is not None:
        consider(here.tracked_location)
    parent = project.parent
    if parent != project:
        above = _team_map_at(parent)
        if above is not None and project.name in above.services:
            consider(above.tracked_location)
    return TeamCandidates(tuple(candidates), tuple(mistyped))


# --- the team file's name -----------------------------------------------------------------------

TEAM_FOLDER_RELATIVE_PATH = ".ai/team-usage"
# The writing run's kind, the `<event>` of a team file's name. It mirrors the events the writing runs
# hand the share (usage_commands.APPEND_EVENTS, usage_share's SWEEP_EVENT and LESSONS_EVENT), and
# team_file_name raises on any other: tests/test_usage_share.py holds the two to one set, so change both.
TEAM_EVENTS: tuple[str, ...] = ("handoff", "close", "sweep", "lessons")
TEAM_FILE_EXTENSION = ".jsonl"
TEMPORARY_PREFIX = "."
TEMPORARY_SUFFIX = ".tmp"
_SUFFIX_BYTES = 4  # the name's suffix: 8 random lowercase hex digits
_SUFFIX_RE = re.compile(r"[0-9a-f]{8}")
_TEAM_NAME_RE = re.compile(
    r"(?P<month>[0-9]{4}-[0-9]{2})/"
    r"(?P<year>[0-9]{4})(?P<mon>[0-9]{2})(?P<day>[0-9]{2})"
    r"T(?P<hour>[0-9]{2})(?P<minute>[0-9]{2})(?P<second>[0-9]{2})Z"
    rf"-(?P<event>{'|'.join(TEAM_EVENTS)})-(?P<suffix>[0-9a-f]{{8}})"
    + re.escape(TEAM_FILE_EXTENSION)
)


def team_folder(repository: Path) -> Path:
    """`<repository>/.ai/team-usage`, the folder that holds a team repository's team files."""
    return repository.joinpath(*TEAM_FOLDER_RELATIVE_PATH.split("/"))


@dataclass(frozen=True)
class TeamFileName:
    """A team file's name, read: its month folder, its time (aware, UTC), event and suffix."""

    month: str
    at: datetime.datetime
    event: str
    suffix: str


def new_suffix() -> str:
    """A new team file name's suffix: 8 random lowercase hex digits."""
    return secrets.token_hex(_SUFFIX_BYTES)


def team_file_name(at: datetime.datetime, event: str, suffix: str) -> str:
    """The path, relative to `.ai/team-usage/`, of the team file written at `at` by a run of
    kind `event`: the month folder of `at`, then `<YYYYMMDD>T<HHMMSS>Z-<event>-<suffix>.jsonl`.

    `at` is an aware UTC time in whole seconds, `event` one of `TEAM_EVENTS` and `suffix` 8
    lowercase hex digits; anything else is the caller's mistake and raises ValueError.
    """
    if at.utcoffset() != datetime.timedelta(0):
        raise ValueError("a team file's time must be an aware UTC time")
    if at.microsecond:
        raise ValueError("a team file's time must be in whole seconds")
    if event not in TEAM_EVENTS:
        raise ValueError(f"a team file's event must be one of {', '.join(TEAM_EVENTS)}")
    if _SUFFIX_RE.fullmatch(suffix) is None:
        raise ValueError("a team file's suffix must be 8 lowercase hex digits")
    month = f"{at.year:04d}-{at.month:02d}"
    day = f"{at.year:04d}{at.month:02d}{at.day:02d}"
    time = f"{at.hour:02d}{at.minute:02d}{at.second:02d}"
    return f"{month}/{day}T{time}Z-{event}-{suffix}{TEAM_FILE_EXTENSION}"


def parse_team_file_name(relative: str) -> TeamFileName | None:
    """The name read from `relative`, a path relative to `.ai/team-usage/` with `/` between its
    parts, or None when it is no team file's name: another pattern, a time that is no real UTC
    time, or a month folder that is not the month of the name's time. A file at the folder's top,
    a temporary name and a name holding a `:` are all None."""
    match = _TEAM_NAME_RE.fullmatch(relative)
    if match is None:
        return None
    if match["month"] != f"{match['year']}-{match['mon']}":
        return None
    try:
        at = datetime.datetime(
            int(match["year"]),
            int(match["mon"]),
            int(match["day"]),
            int(match["hour"]),
            int(match["minute"]),
            int(match["second"]),
            tzinfo=datetime.UTC,
        )
    except ValueError:
        return None
    return TeamFileName(match["month"], at, match["event"], match["suffix"])


def temporary_name(relative: str) -> str:
    """The temporary path the share writes the team file `relative` under, in the same month
    folder: its name with a leading `.` and a `.tmp` suffix. ValueError for no team file's name."""
    if parse_team_file_name(relative) is None:
        raise ValueError("not a team file's name")
    month, name = relative.split("/")
    return f"{month}/{TEMPORARY_PREFIX}{name}{TEMPORARY_SUFFIX}"


def is_temporary_name(relative: str) -> bool:
    """Whether `relative`, a path relative to `.ai/team-usage/`, is the temporary path of a team
    file's name."""
    month, slash, name = relative.partition("/")
    if not slash or not name.startswith(TEMPORARY_PREFIX):
        return False
    if not name.endswith(TEMPORARY_SUFFIX):
        return False
    inner = name[len(TEMPORARY_PREFIX) : -len(TEMPORARY_SUFFIX)]
    return parse_team_file_name(f"{month}/{inner}") is not None


# --- reading team files -------------------------------------------------------------------------


def read_team_file(data: bytes) -> LedgerLines:
    """The bytes of one team file, read by the ledger's rules: each version-1 record of a known
    shape with its line's number and exact bytes, and the malformed lines and the records of
    another version or shape. The bytes may come from a file or from a git object."""
    return parse_ledger_lines(data)


class LineKind(Enum):
    """What one line of a team file is, in plain words."""

    RECORD = "a record"
    BLANK = "a blank line"
    MALFORMED = "a line that is not one JSON object"
    TORN = "a last line without its LF"
    OTHER_VERSION = "a record of another version"
    OTHER_SHAPE = "a record of another shape"


@dataclass(frozen=True)
class LineVerdict:
    """One line of a team file: its 1-based number and what it is. A record of another shape has
    the gate's reason, which names fields and never a value; a record has the ledger's line
    (its number, exact bytes and record)."""

    number: int
    kind: LineKind
    reason: str = ""
    line: LedgerLine | None = None


@dataclass(frozen=True)
class TeamFileLines:
    """Every line of a team file, in order, and whether its bytes began with a UTF-8 byte-order
    mark, which is never part of the first line."""

    lines: tuple[LineVerdict, ...]
    bom: bool


# The one text of a record that the gate's reason can hold: the top-level key of `counts` or
# `notCounted` above a refused value (`counts: key at depth 2 under 'tools'`). A key the gate
# takes holds no quote, so the pattern takes the whole key, and the verdict's reason leaves it
# out.
_UNDER_KEY_RE = re.compile(r" under '[^']*'")


def _verdict(number: int, raw: bytes, torn: bool) -> LineVerdict:
    """The verdict of line `number`, its bytes `raw`, in `parse_ledger_lines`' order of steps."""
    if not raw.strip(_BLANK_LINE_BYTES):
        return LineVerdict(number, LineKind.BLANK)
    if torn:
        return LineVerdict(number, LineKind.TORN)
    record = _parse_line(raw)
    if record is None:
        return LineVerdict(number, LineKind.MALFORMED)
    if not _is_current_version(record.get("v")):
        return LineVerdict(number, LineKind.OTHER_VERSION)
    problem = record_problem(record)
    if problem is not None:
        return LineVerdict(number, LineKind.OTHER_SHAPE, _UNDER_KEY_RE.sub("", problem))
    return LineVerdict(number, LineKind.RECORD, line=LedgerLine(number, raw, record))


def team_file_lines(data: bytes) -> TeamFileLines:
    """Every line of a team file's bytes with its verdict, read by `parse_ledger_lines`' rules,
    step for step: one leading UTF-8 byte-order mark dropped and reported, lines split on LF
    only, a line of only spaces, tabs and carriage returns blank, a last line without its LF
    torn unless it is blank, and each other line a record, a malformed line, or a record of
    another version or shape. So its records are exactly `read_team_file`'s lines, its malformed
    and torn lines that reader's malformed lines, and its lines of another version or shape
    that reader's counts. Empty bytes have no line."""
    body = data.removeprefix(_UTF8_BOM)
    raw_lines = body.split(b"\n") if body else []
    torn_last = not body.endswith(b"\n")
    if raw_lines and not torn_last:
        raw_lines.pop()  # the empty piece after the final LF
    return TeamFileLines(
        tuple(
            _verdict(number, raw, torn_last and number == len(raw_lines))
            for number, raw in enumerate(raw_lines, start=1)
        ),
        bom=data.startswith(_UTF8_BOM),
    )


@dataclass(frozen=True)
class TeamRecord:
    """One record of a team file: the file's path relative to `.ai/team-usage/`, the line's
    1-based number and exact bytes (without its LF), and the record."""

    path: str
    line: int
    data: bytes
    record: LedgerRecord


@dataclass(frozen=True)
class TeamFolderRead:
    """What one read of a team folder found. `files` is the number of team files read; their
    records are in `records`, by path and then line. `malformed_lines`, `unknown_version` and
    `unknown_shape` add up those of every file. `other_names` counts the entries that are no team
    file (a temporary file, a file at the folder's top, a folder inside a month folder), and
    `unread` the entries that could not be read: an OS error, a link (never followed), or
    anything else that is neither a regular file nor a folder. `exists` is False when there is
    no team folder.

    `problem` says, in plain words and no path, why the team folder itself could not be read
    (`team_folder_problem`'s words); that folder then counts as one entry in `unread`, and
    nothing else is read. It is empty when the folder was listed or is not there.
    `unlisted_months` counts the month folders, among `unread`, that could not be listed."""

    records: tuple[TeamRecord, ...]
    files: int
    malformed_lines: int
    unknown_version: int
    unknown_shape: int
    other_names: int
    unread: int
    exists: bool
    problem: str = ""
    unlisted_months: int = 0


@dataclass
class _Tally:
    records: list[TeamRecord]
    files: int = 0
    malformed_lines: int = 0
    unknown_version: int = 0
    unknown_shape: int = 0
    other_names: int = 0
    unread: int = 0
    unlisted_months: int = 0

    def read(self, exists: bool, problem: str = "") -> TeamFolderRead:
        return TeamFolderRead(
            tuple(self.records),
            self.files,
            self.malformed_lines,
            self.unknown_version,
            self.unknown_shape,
            self.other_names,
            self.unread,
            exists,
            problem,
            self.unlisted_months,
        )


def _listed_entries(folder: Path) -> list[os.DirEntry[str]] | None:
    """The entries of `folder` by name, or None when it cannot be listed."""
    try:
        with os.scandir(folder) as entries:
            return sorted(entries, key=lambda entry: entry.name)
    except OSError:
        return None


def _read_file(entry: os.DirEntry[str], relative: str, tally: _Tally) -> None:
    """Read one entry of a month folder: a team file's records, or a count."""
    try:
        if entry.is_symlink():
            tally.unread += 1
            return
        if entry.is_dir(follow_symlinks=False):
            tally.other_names += 1
            return
        regular = entry.is_file(follow_symlinks=False)
    except OSError:
        tally.unread += 1
        return
    if not regular:
        tally.unread += 1
        return
    if parse_team_file_name(relative) is None:
        tally.other_names += 1
        return
    try:
        data = Path(entry.path).read_bytes()
    except OSError:
        tally.unread += 1
        return
    read = read_team_file(data)
    tally.files += 1
    tally.records += [
        TeamRecord(relative, line.number, line.data, line.record) for line in read.lines
    ]
    tally.malformed_lines += len(read.malformed_lines)
    tally.unknown_version += read.unknown_version
    tally.unknown_shape += read.unknown_shape


def _read_month(entry: os.DirEntry[str], tally: _Tally) -> None:
    """Read one entry of the team folder's top: a month folder's files, or a count."""
    try:
        if entry.is_symlink():
            tally.unread += 1
            return
        folder = entry.is_dir(follow_symlinks=False)
    except OSError:
        tally.unread += 1
        return
    if not folder:
        tally.other_names += 1
        return
    inside = _listed_entries(Path(entry.path))
    if inside is None:
        tally.unread += 1
        tally.unlisted_months += 1
        return
    for child in inside:
        _read_file(child, f"{entry.name}/{child.name}", tally)


# Why a team folder cannot be read, in plain words and no path (`team_folder_problem`).
_NOT_READ = "the folder could not be read: "
_NOT_LISTED = "the folder could not be listed: "
_FOLDER_IS_A_LINK = "the folder is a link, which is never followed"
_HOLDER_IS_A_LINK = "the .ai folder that holds it is a link, which is never followed"
_NOT_A_FOLDER = "something other than a folder is in its place"
_REASON_LENGTH = 200


def _os_words(error: OSError) -> str:
    """An OS error as its description alone, on one line and cut, never `str(error)`, which
    names the file, a machine path. These are the words the kit prints for one
    (`usage_sweep.os_reason`), written again here, since this module imports neither the sweep
    nor the commands."""
    return " ".join((error.strerror or type(error).__name__).split())[:_REASON_LENGTH]


@dataclass(frozen=True)
class _Opened:
    """A team folder opened for reading: its entries by name, or why it cannot be read, or that
    it is not there."""

    entries: tuple[os.DirEntry[str], ...] = ()
    problem: str = ""
    exists: bool = True


def _open_team_folder(repository: Path) -> _Opened:
    """List `<repository>/.ai/team-usage`, never through a link at `.ai` or at the folder."""
    root = team_folder(repository)
    try:
        if stat.S_ISLNK(os.lstat(root.parent).st_mode):
            return _Opened(problem=_HOLDER_IS_A_LINK)
        mode = os.lstat(root).st_mode
    except (FileNotFoundError, NotADirectoryError):
        return _Opened(exists=False)
    except OSError as error:
        return _Opened(problem=f"{_NOT_READ}{_os_words(error)}")
    if stat.S_ISLNK(mode):
        return _Opened(problem=_FOLDER_IS_A_LINK)
    if not stat.S_ISDIR(mode):
        return _Opened(problem=_NOT_A_FOLDER)
    try:
        with os.scandir(root) as entries:
            return _Opened(tuple(sorted(entries, key=lambda entry: entry.name)))
    except OSError as error:
        return _Opened(problem=f"{_NOT_LISTED}{_os_words(error)}")


def team_folder_problem(repository: Path) -> str:
    """Why `<repository>/.ai/team-usage` cannot be read, in plain words and no path: it, or the
    `.ai` folder that holds it, is a link, which is never followed; something other than a
    folder is in its place; or the system refuses to stat or list it, in the OS's own words.
    Empty when it is a folder that can be listed, and when it is not there."""
    return _open_team_folder(repository).problem


def read_team_folder(
    repository: Path, months: Collection[str] | None = None
) -> TeamFolderRead:
    """Read the team files under `<repository>/.ai/team-usage/`: every entry, or with `months`
    only the month folders it names (`YYYY-MM`), each entry outside them left unread and
    uncounted. Never raises for what the folder holds: an entry that cannot be read is counted in
    `unread`, and a team folder that is a link, sits in a `.ai` that is a link, is no folder or
    cannot be listed is one such entry, with its `problem`."""
    opened = _open_team_folder(repository)
    tally = _Tally([])
    if not opened.exists:
        return tally.read(exists=False)
    if opened.problem:
        tally.unread += 1
        return tally.read(exists=True, problem=opened.problem)
    for entry in opened.entries:
        if months is None or entry.name in months:
            _read_month(entry, tally)
    return tally.read(exists=True)


# --- equality and identity ----------------------------------------------------------------------


def _same_value(first: object, second: object) -> bool:
    """JSON value equality: a boolean equals only a boolean, numbers compare by value, and lists
    and objects compare item by item. Python's `==` alone takes `true` for `1`."""
    if isinstance(first, bool) or isinstance(second, bool):
        return isinstance(first, bool) and isinstance(second, bool) and first == second
    if isinstance(first, int | float) and isinstance(second, int | float):
        return first == second
    if isinstance(first, list) and isinstance(second, list):
        left, right = cast(list[object], first), cast(list[object], second)
        return len(left) == len(right) and all(
            _same_value(a, b) for a, b in zip(left, right, strict=True)
        )
    if isinstance(first, dict) and isinstance(second, dict):
        left_map = cast(dict[str, object], first)
        right_map = cast(dict[str, object], second)
        return left_map.keys() == right_map.keys() and all(
            _same_value(value, right_map[key]) for key, value in left_map.items()
        )
    if isinstance(first, str) and isinstance(second, str):
        return first == second
    return first is None and second is None


def records_equal(first: Mapping[str, object], second: Mapping[str, object]) -> bool:
    """Whether two records parse to equal JSON values, whatever their bytes: key order, spaces
    and escapes do not count, and a boolean never equals a number."""
    return _same_value(dict(first), dict(second))


_IDENTITY_FIELDS: dict[str, tuple[str, ...]] = {
    SESSION_TYPE: ("session", "slug", "event", "at"),
    LESSON_TYPE: ("key",),
}


def record_identity(record: Mapping[str, object]) -> tuple[str, ...] | None:
    """`(type, session, slug, event, at)` for a session record and `(type, key)` for a lesson
    record; None for any other record, or one whose identity fields are not all text."""
    kind = record.get("type")
    if not isinstance(kind, str) or kind not in _IDENTITY_FIELDS:
        return None
    values = [record.get(field) for field in _IDENTITY_FIELDS[kind]]
    texts = [value for value in values if isinstance(value, str)]
    return (kind, *texts) if len(texts) == len(values) else None


# --- the date rules -----------------------------------------------------------------------------


class DateProblem(Enum):
    """A date rule a record breaks, in plain words that name the field and never its value."""

    AT_NOT_A_TIME = "its 'at' names no real time"
    AT_AFTER_LIMIT = "its 'at' is after the time it is judged against"
    DATE_NOT_A_DAY = "its 'date' names no calendar day"
    DATE_AFTER_AT = "its 'date' is after the UTC day of its 'at'"

    @property
    def field(self) -> str:
        """The record field the problem is in: `at` or `date`."""
        return (
            "date"
            if self in (DateProblem.DATE_NOT_A_DAY, DateProblem.DATE_AFTER_AT)
            else "at"
        )


_EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.UTC)
_NANOSECONDS_PER_MICROSECOND = 1_000
_FRACTION_DIGITS = 9
_FRACTION_RE = re.compile(r"\.([0-9]+)")
# The fields of an `at` of the gate's shape down to its whole seconds, which that shape begins
# with: year, month, day, hour, minute and second.
_AT_FIELDS_RE = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})"
)


@dataclass(frozen=True)
class _Moment:
    """An `at`'s instant, in nanoseconds since 1970-01-01T00:00:00Z, and its UTC day."""

    nanoseconds: int
    day: datetime.date


def _moment(value: object) -> _Moment | None:
    """The instant an `at` of the gate's shape names, or None when it is not of that shape or
    names no real time (a 30 February, an hour 24, a minute or second 60).

    Its fields go one by one to the `datetime` constructor, whose ranges are the same on every
    Python: from Python 3.14 on, `datetime.fromisoformat` reads an hour 24 (`24:00:00`) as the
    next day's midnight."""
    if not isinstance(value, str) or _AT_RE.fullmatch(value) is None:
        return None
    fields = _AT_FIELDS_RE.match(value)
    if fields is None:  # never for the gate's shape, which begins with these fields
        return None
    year, month, day, hour, minute, second = (int(part) for part in fields.groups())
    try:
        whole = datetime.datetime(
            year, month, day, hour, minute, second, tzinfo=datetime.UTC
        )
    except ValueError:
        return None
    fraction = _FRACTION_RE.match(value, fields.end())
    nanoseconds = int(fraction[1].ljust(_FRACTION_DIGITS, "0")) if fraction else 0
    seconds = (whole - _EPOCH) // datetime.timedelta(seconds=1)
    return _Moment(seconds * 10**_FRACTION_DIGITS + nanoseconds, whole.date())


def _nanoseconds(limit: datetime.datetime) -> int:
    """`limit` in nanoseconds since 1970-01-01T00:00:00Z; a time with no zone is read as UTC."""
    aware = limit if limit.tzinfo is not None else limit.replace(tzinfo=datetime.UTC)
    micro = (aware - _EPOCH) // datetime.timedelta(microseconds=1)
    return micro * _NANOSECONDS_PER_MICROSECOND


def _day(value: object) -> datetime.date | None:
    """The calendar day a value of the gate's day shape names, or None."""
    if not isinstance(value, str) or _DAY_RE.fullmatch(value) is None:
        return None
    try:
        return datetime.date.fromisoformat(value)
    except ValueError:
        return None


def date_problems(
    record: Mapping[str, object], limit: datetime.datetime
) -> tuple[DateProblem, ...]:
    """The date rules `record` breaks against `limit` (the share's clock reading, or a team
    file's time), in the order `at`, then `date`; empty when it breaks none.

    Its `at` must name a real UTC instant, fraction included, that is not after `limit`. A
    session record's `date` must name a calendar day that is not after the UTC day of its `at`
    (judged only when the `at` names a real time). Never raises for what the record holds.
    """
    problems: list[DateProblem] = []
    moment = _moment(record.get("at"))
    if moment is None:
        problems.append(DateProblem.AT_NOT_A_TIME)
    elif moment.nanoseconds > _nanoseconds(limit):
        problems.append(DateProblem.AT_AFTER_LIMIT)
    if record.get("type") == SESSION_TYPE:
        day = _day(record.get("date"))
        if day is None:
            problems.append(DateProblem.DATE_NOT_A_DAY)
        elif moment is not None and day > moment.day:
            problems.append(DateProblem.DATE_AFTER_AT)
    return tuple(problems)


def record_month(record: Mapping[str, object]) -> str:
    """A record's month: the first seven characters of its `at` (`YYYY-MM` for any `at` the gate
    accepts, a real time or not); empty when its `at` is not text."""
    at = record.get("at")
    return at[:7] if isinstance(at, str) else ""
