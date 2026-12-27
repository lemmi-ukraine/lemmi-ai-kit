"""The provenance block: the third kit-marked block of the map file, below the overview, which
only `service-index` writes and the team never edits. Per service it records the kit's own
values, so a value the block does not record is the team's, and the stamp: the service's source
files at the last write, a digest of each file a value is read from, taken by the indexer's rule
for its kind (of the parts the readers take, or of the bytes), and what that write could not
read. A write keeps an entry it does not measure again as `read` gave it back, values and stamp:
a service whose clone's stamp differs and that the writer did not accept, and one with no folder
on the writer's machine; an entry goes only with its row.

The block holds records only, one a line, a single space between fields and no indentation; a
line that is empty or holds spaces only is skipped:

    service <name>                  starts the entry of a service
    kit <column> <value>            a value of Language, Rules file or Test command, at most once
                                    each, or of Produces, once per interface in the cell's order:
                                    the value as the kit writes it into the cell
    file <path>                     a source file counted by its name, or a source file a value
                                    is read from that the write could not read, whose path an
                                    `unread` record names
    file <path> sha256:<16 hex>     a source file a value is read from, with its digest
    unread <path>                   a file or folder the write could not read; `.` is the
                                    service's folder itself

A path is relative to the service's folder, its segments joined by `/`, and escaped (`escape`):
each byte of the name as the file system holds it that is not a letter, a digit, `.`, `_`, `-`
or `/` is written `%` and two upper-case hex digits. A record is then one line of printable
ASCII whatever a name holds, and the block and a listing of the folder are compared as escaped
text, never decoded. A digest is `sha256:` and the first 16 hex digits of the SHA-256 digest its
caller computed, by either of the indexer's rules (`digest_prefix`). `compose` writes the entries
by service name, each with its `kit` records in column order and then its `file` and `unread`
records by escaped path, so two clones that hold the same commits write the same bytes; the begin
marker's note tells a reader of the raw file where each service's freshness is shown.

`read` finds the block as every kit block is found (`workspace.marked_blocks`: through the guard,
decoded strictly, a begin marker with no end refused at its line), refuses a second block at its
begin marker, and parses the block line by line. The first line it cannot read is could not
measure naming the map file and that line, in a text that quotes nothing of the line: a
merge-conflict marker, a path that is absolute or leaves the service's folder, a record before
the first `service`, a repeated `service`, `file` path or single-value column, an unknown record
or column, a malformed digest, a percent escape the writer never writes, a character outside
printable ASCII. Whether a `file` record agrees with the kit's source classes is the indexer's
check, since only the indexer knows the classes.

`compare` gives one service's freshness from the facts its caller gathered: `changed since read`
when a difference is measured (a digest that differs, a stamped file the listing no longer
finds, a source file the listing finds and the stamp does not hold), naming each file, then
that this can mean the member's clone differs from the last writer's (`clone_state`), then what
could not be read; else `unknown` with the first reason that holds and all its items; else
`unchanged`. A file the listing finds under a path an `unread` record names waits for a write,
and a stamped file under a folder that cannot be listed waits for the folder: neither is a
difference. Paths are compared as escaped text and decoded only where a verdict names them, by
`os.fsdecode`, or as UTF-8 with each byte that is no UTF-8 kept as one character where it cannot
decode them, then masked as the lookup masks a table line. A verdict holds its paths sorted by
that printed text, and paths that print alike by their escaped text.

`compare` knows one side at a time. `Judged` puts two of its verdicts together, the one over the
clone and the one over the service's shared branch (`Shared`, or why that branch is not known), and
words what follows: `only your clone differs`, `only the shared branch differs`, or the clone's own
state with what the shared branch says of it.

Standard library and the kit's `workspace` and `spec_tables` only, so the indexer can import this
module with no cycle.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Literal

from lemmi_ai_kit import workspace
from lemmi_ai_kit.spec_tables import (
    TEAM_MAP_COLUMNS,
    UNPRINTABLE_RE,
    CouldNotMeasure,
    SourceLine,
)

# The kit's four columns, in the order their records are written.
LANGUAGE, RULES, TEST_COMMAND, PRODUCES = TEAM_MAP_COLUMNS[2:6]
KIT_COLUMNS = (LANGUAGE, RULES, TEST_COMMAND, PRODUCES)
# The columns that hold one value; Produces holds one per interface.
SINGLE_VALUED = (LANGUAGE, RULES, TEST_COMMAND)

BEGIN = (
    f"<!-- lemmi-ai-kit:begin {workspace.PROVENANCE} (service-index writes this block; do not "
    "edit it. The kit's team-map command shows each service's freshness: the digests below say "
    "nothing about it when read here) -->"
)
END = f"<!-- lemmi-ai-kit:end {workspace.PROVENANCE} -->"

DIGEST = "sha256:"
DIGEST_DIGITS = 16
# The path of an `unread` record that names the service's folder itself.
FOLDER_ITSELF = "."

# What the parser says of a line it refuses. No text quotes the line: a could-not-measure text
# names ids, names and paths only.
CONFLICT_MARKER = "a git merge-conflict marker"
PATH_LEAVES = "a path that is absolute or leaves its service's folder"
BEFORE_SERVICE = "a record before the first service record"
SERVICE_TWICE = "a second service record of one name"
FILE_TWICE = "a file path twice in one entry"
COLUMN_TWICE = "a kit column twice in one entry"
UNKNOWN_RECORD = "an unknown record or column"
BAD_DIGEST = f"a digest that is not {DIGEST} and {DIGEST_DIGITS} lower-case hex digits"
BAD_ESCAPE = "a percent escape the writer never writes"
NOT_PRINTABLE = "a character outside printable ASCII"

_SERVICE, _KIT, _FILE, _UNREAD = "service", "kit", "file", "unread"
# The bytes a path keeps as they are: letters, digits, `.`, `_`, `-` and the separator `/`.
_KEPT = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-/")
_CONFLICT_MARKS = ("<<<<<<<", "=======", ">>>>>>>")
_PRINTABLE_RE = re.compile(r"[ -~]*")
# A name or a value: the rest of the line, with no space at either end.
_REST = r"[^ ](?:.*[^ ])?"
_COLUMNS = "|".join(re.escape(column) for column in KIT_COLUMNS)
_SERVICE_RE = re.compile(rf"{_SERVICE} (?P<name>{_REST})")
_KIT_RE = re.compile(rf"{_KIT} (?P<column>{_COLUMNS}) (?P<value>{_REST})")
_FILE_RE = re.compile(rf"{_FILE} (?P<path>[^ ]+)(?: (?P<digest>[^ ]+))?")
_UNREAD_RE = re.compile(rf"{_UNREAD} (?P<path>[^ ]+)")
_DIGEST_RE = re.compile(rf"{re.escape(DIGEST)}[0-9a-f]{{{DIGEST_DIGITS}}}")
_HEX_RE = re.compile(r"[0-9A-F]{2}")


@dataclass(frozen=True)
class StampedFile:
    """A source file of a stamp, kept by its escaped path in its entry: the digest of a file a
    value is read from, None for one counted by its name or not read, and the line of its record
    in the map file, None for an entry not read from one. Two stamped files are equal whatever
    their lines: a line only says where a record stands."""

    digest: str | None
    line: int | None = field(default=None, compare=False)


@dataclass(frozen=True)
class Entry:
    """One service's entry: the kit's values by column, each Produces interface a value of its
    own in the cell's order; the stamped files by escaped path; and the escaped paths the write
    could not read, `.` for the service's folder itself."""

    service: str
    values: Mapping[str, tuple[str, ...]]
    files: Mapping[str, StampedFile]
    unread: tuple[str, ...]


@dataclass
class _Draft:
    """An entry while its records are read."""

    service: str
    values: dict[str, list[str]] = field(default_factory=dict[str, list[str]])
    files: dict[str, StampedFile] = field(default_factory=dict[str, StampedFile])
    unread: list[str] = field(default_factory=list[str])

    def entry(self) -> Entry:
        values = {column: tuple(found) for column, found in self.values.items()}
        return Entry(self.service, values, dict(self.files), tuple(self.unread))


def escape(path: str) -> str:
    """`path`, relative to a service's folder with `/` between its segments, as a record holds
    it: each byte of its name as the file system holds it (`os.fsencode`) that is not a letter,
    a digit, `.`, `_`, `-` or `/` written as `%` and two upper-case hex digits. A name that is not
    valid UTF-8 is escaped like any other."""
    return "".join(
        chr(byte) if byte in _KEPT else f"%{byte:02X}" for byte in os.fsencode(path)
    )


def unescape(escaped: str) -> bytes:
    """The bytes of the name `escape` was given: each `%` and its two hex digits read back as one
    byte. They are the name's bytes on the system that wrote the block, and another system need
    not decode them: `os.fsdecode` raises on Windows for most bytes that are not UTF-8, which a
    block written on Linux can hold. A verdict decodes them with `os.fsdecode`, and only where
    that raises, as UTF-8 with each byte that is not UTF-8 kept as a lone surrogate (`_named`)."""
    first, *rest = escaped.split("%")
    data = bytearray(first.encode("ascii"))
    for piece in rest:
        data.append(int(piece[:2], 16))
        data += piece[2:].encode("ascii")
    return bytes(data)


def digest_prefix(digest: str) -> str:
    """What a `file` record keeps of a SHA-256 digest its caller computed in lower-case hex, of a
    file's bytes (`checks.document_digest`) or of the parts the readers take of it: `sha256:` and
    the first 16 digits."""
    return f"{DIGEST}{digest[:DIGEST_DIGITS]}"


def compose(entries: Iterable[Entry]) -> list[str]:
    """The block's lines, begin marker to end marker. The entries stand by service name, a blank
    line between two; in each, the `kit` records in the order of `KIT_COLUMNS`, a Produces value
    per interface in the order given, then the `file` records and the `unread` records, each by
    escaped path. Whatever order the entries, the columns and the paths are handed in, the lines
    are the same.

    It trusts its entries and checks none of this: each path is already escaped (`escape`);
    each service name and value is one a table cell can hold and the grammar reads back, one
    line of printable ASCII with no space at either end; each digest is a record's
    (`digest_prefix`); each single-value column holds one value and no column holds none; and
    no two entries name one service. So `read` of the composed block gives back entries that
    keep all of it, and need not give back any other."""
    lines = [BEGIN]
    for position, entry in enumerate(sorted(entries, key=lambda item: item.service)):
        if position:
            lines.append("")
        lines.append(f"{_SERVICE} {entry.service}")
        for column in KIT_COLUMNS:
            lines += [
                f"{_KIT} {column} {value}" for value in entry.values.get(column, ())
            ]
        for path in sorted(entry.files):
            digest = entry.files[path].digest
            lines.append(
                f"{_FILE} {path}" if digest is None else f"{_FILE} {path} {digest}"
            )
        lines += [f"{_UNREAD} {path}" for path in sorted(entry.unread)]
    lines.append(END)
    return lines


def read(workspace_folder: Path, path: Path) -> dict[str, Entry] | None:
    """The entries of the provenance block of the map file at `path`, by service; None when the
    file holds no such block or is not there.

    The block is found as every kit block is (`workspace.marked_blocks`), so a file that resolves
    outside the workspace, a file that is not UTF-8 and a begin marker with no end are could not
    measure as they are for any block. A second block is could not measure at its begin marker,
    naming the first's line, since no reader can tell which one the last write made. Then the
    first line that is no record of the block's grammar is could not measure at that line.
    """
    return entries_in(
        workspace.marked_blocks(workspace_folder, path, workspace.PROVENANCE)
    )


def entries_in(blocks: Sequence[workspace.MarkedBlock]) -> dict[str, Entry] | None:
    """What `read` gives for `blocks`, the provenance blocks of one file, wherever it was read."""
    if not blocks:
        return None
    if len(blocks) > 1:
        raise CouldNotMeasure(
            blocks[1].path,
            blocks[1].begin_line,
            f"a second {workspace.PROVENANCE} block; "
            f"the first begins at line {blocks[0].begin_line}",
        )
    drafts: list[_Draft] = []
    for line in blocks[0].body:
        if not line.text.strip(" "):
            continue
        what = _defect(line.text)
        if what is None:
            what = _added(line, drafts)
        if what is not None:
            raise CouldNotMeasure(blocks[0].path, line.number, what)
    return {draft.service: draft.entry() for draft in drafts}


def by_service(block: workspace.MarkedBlock) -> Iterator[tuple[str, str]]:
    """Each line of `block` with the service line it stands under, empty above the first: no other
    record names its service."""
    service = ""
    for line in block.body:
        if line.text.startswith(f"{_SERVICE} "):
            service = line.text
        yield service, line.text


def _defect(text: str) -> str | None:
    """What makes the line `text` no record whatever its first word: a character outside
    printable ASCII or a git merge-conflict marker; None for neither."""
    if _PRINTABLE_RE.fullmatch(text) is None:
        return NOT_PRINTABLE
    if text.startswith(_CONFLICT_MARKS):
        return CONFLICT_MARKER
    return None


def _added(line: SourceLine, drafts: list[_Draft]) -> str | None:
    """Add the record on `line` to the entries read so far, `drafts`, whose last is the current
    one; what is wrong with the record when it cannot be added."""
    word = line.text.split(" ", 1)[0]
    if word == _SERVICE:
        return _service(line.text, drafts)
    if word not in (_KIT, _FILE, _UNREAD):
        return UNKNOWN_RECORD
    if not drafts:
        return BEFORE_SERVICE
    if word == _KIT:
        return _kit(line.text, drafts[-1])
    if word == _FILE:
        return _file(line, drafts[-1])
    return _unread(line.text, drafts[-1])


def _service(text: str, drafts: list[_Draft]) -> str | None:
    match = _SERVICE_RE.fullmatch(text)
    if match is None:
        return UNKNOWN_RECORD
    if any(draft.service == match["name"] for draft in drafts):
        return SERVICE_TWICE
    drafts.append(_Draft(match["name"]))
    return None


def _kit(text: str, draft: _Draft) -> str | None:
    match = _KIT_RE.fullmatch(text)
    if match is None:
        return UNKNOWN_RECORD
    column = match["column"]
    if column in SINGLE_VALUED and column in draft.values:
        return COLUMN_TWICE
    draft.values.setdefault(column, []).append(match["value"])
    return None


def _file(line: SourceLine, draft: _Draft) -> str | None:
    match = _FILE_RE.fullmatch(line.text)
    if match is None:
        return UNKNOWN_RECORD
    path, digest = match["path"], match["digest"]
    what = _path_defect(path, folder=False)
    if what is not None:
        return what
    if digest is not None and _DIGEST_RE.fullmatch(digest) is None:
        return BAD_DIGEST
    if path in draft.files:
        return FILE_TWICE
    draft.files[path] = StampedFile(digest, line.number)
    return None


def _unread(text: str, draft: _Draft) -> str | None:
    match = _UNREAD_RE.fullmatch(text)
    if match is None:
        return UNKNOWN_RECORD
    what = _path_defect(match["path"], folder=True)
    if what is None:
        draft.unread.append(match["path"])
    return what


def _path_defect(path: str, *, folder: bool) -> str | None:
    """What is wrong with the escaped `path` of a record; None when nothing is.

    The whole path `.`, the service's folder itself, is a path only where `folder` is true: in an
    `unread` record. A literal colon or backslash can come only from a hand edit, since the writer
    escapes both, and reads as a drive or a separator. A printable character the writer never
    leaves bare is no path of the grammar.
    """
    if path == FOLDER_ITSELF:
        return None if folder else PATH_LEAVES
    if ":" in path or "\\" in path:
        return PATH_LEAVES
    if any(segment in ("", ".", "..") for segment in path.split("/")):
        return PATH_LEAVES
    at = 0
    while at < len(path):
        if path[at] == "%":
            digits = path[at + 1 : at + 3]
            if _HEX_RE.fullmatch(digits) is None or int(digits, 16) in _KEPT:
                return BAD_ESCAPE
            at += 3
        elif ord(path[at]) in _KEPT:
            at += 1
        else:
            return UNKNOWN_RECORD
    return None


# --- the verdict ------------------------------------------------------------------------------

# The sentence printed once with the verdicts: what a stamp cannot see.
BLIND_SPOT = (
    "Freshness compares only the files service-index reads to fill a row, and in a "
    "package.json or a root AGENTS.md or README.md only the parts it reads; a change anywhere "
    "else in the service, its code included, reads as unchanged, and so does a change to a "
    "file outside the service's folder that a monorepo's service is read from, its root lock "
    "file among them."
)


class State(Enum):
    """A service's freshness, as its verdict line prints it."""

    UNCHANGED = "unchanged"
    CHANGED = "changed since read"
    # The next two never come from `compare`, which knows one side only: `Judged.state`.
    ONLY_CLONE = "only your clone differs"
    ONLY_SHARED = "only the shared branch differs"
    UNKNOWN = "unknown"


class Change(Enum):
    """What a measured difference did to a source file, as a verdict line names it."""

    EDITED = "edited"
    APPEARED = "appeared"
    GONE = "gone"


class Reason(Enum):
    """Why a verdict is `unknown`, numbered in the order in which the first that holds is the
    one given."""

    OLD_LAYOUT = 1
    NO_BLOCK = 2
    BLOCK_UNREADABLE = 3
    NO_FOLDER = 4
    NO_ENTRY = 5
    UNREAD = 6
    UNLISTED = 7
    UNREADABLE = 8
    NOTHING_TO_COMPARE = 9


# What `Shared` says of paths that git's list of a branch does not show the content of.
NEVER_COMPARED = (
    "{paths}: a submodule, or a link git's list cannot follow, which is not compared"
)

# The last way out of a block that cannot be read, with what it costs the team. It stands behind a
# way that loses nothing.
LAST_WAY = (
    "only when that cannot be done, delete the whole provenance block and write the map again: a "
    "service not cloned here then loses its record, and an old value counts as typed"
)
REPAIR = (
    "repair it by hand (`git log -p` on that file shows what it held before); "
    f"{LAST_WAY}"
)

# What each reason prints after `unknown: `: `{service}` is the service's name, `{paths}` the
# reason's paths, joined by `, `, and `{where}` the block's defect with its map file and line.
_REASON_TEXTS = {
    Reason.OLD_LAYOUT: (
        "the table is in AGENTS.md, the old layout, which keeps no digests; only the map-file "
        "layout records them, which the team lead chooses in kit-setup's workspace mode"
    ),
    Reason.NO_BLOCK: (
        "the map file holds no digests yet; the next service-index --write the team lead "
        "approves records them"
    ),
    Reason.BLOCK_UNREADABLE: (
        f"the provenance block cannot be read: {{where}}; {REPAIR}"
    ),
    Reason.NO_FOLDER: (
        "no service repository directly inside the workspace is named {service}"
    ),
    Reason.NO_ENTRY: "the provenance block has no entry for {service}",
    Reason.UNREAD: "the last service-index --write could not read {paths}",
    Reason.UNLISTED: "{paths} cannot be listed now",
    Reason.UNREADABLE: "{paths} cannot be read now",
    Reason.NOTHING_TO_COMPARE: (
        "no source file of {service} to compare: neither the block nor the folder lists one"
    ),
}


@dataclass(frozen=True)
class BlockDefect:
    """Why the provenance block cannot be read: the map file as the run shows it, the line, and
    the defect's text, which quotes nothing of the line."""

    map_file: str
    line: int
    defect: str


@dataclass(frozen=True, kw_only=True)
class Facts:
    """What one service's verdict is computed from, as its caller gathered them. Every path is
    escaped as a record holds it, relative to the service's folder, and compared as text.

    `whole_map` is the reason that holds for every service, when one does: the old layout, a
    map file with no block, or the block's defect. `folder_found` says that the workspace scan
    carries a repository under the service's exact name (the scan leaves out the specs
    repository and child links), and `entry` is the block's entry for the service. `listed`
    holds every source file the walk lists now, `unlisted` every folder of the service the walk
    cannot list now (`.` for the folder itself), and `digests` the digest now, in the form a
    record keeps (`digest_prefix`), of each stamped file with a digest that the walk lists, None
    for one whose bytes cannot be read now.

    Each default is the fact of a service nothing was measured of: no folder, no entry, the
    folder itself not listed, and no digest read. A fact left out therefore never gives
    `unchanged`, and a stamped file with a digest that is listed and missing from `digests`
    counts as one that cannot be read now."""

    whole_map: Literal[Reason.OLD_LAYOUT, Reason.NO_BLOCK] | BlockDefect | None = None
    folder_found: bool = False
    entry: Entry | None = None
    listed: frozenset[str] = frozenset()
    unlisted: frozenset[str] = frozenset({FOLDER_ITSELF})
    digests: Mapping[str, str | None] = field(default_factory=dict[str, str | None])


@dataclass(frozen=True)
class ChangedFile:
    """A source file a verdict names as changed: its escaped path and its change."""

    path: str
    change: Change


@dataclass(frozen=True)
class Verdict:
    """One service's freshness, as `compare` gives it.

    `changes` holds the files of a `changed since read` verdict, and `unread` the paths that
    could not be read, each escaped and in the order the verdict names them: by the path as it
    prints (`_named`), and paths that print alike by their escaped path. `unread` holds, in a
    `changed since read` verdict, every path the stamp marks `unread`, every folder that cannot
    be listed now and every digested file that cannot be read now; in an `unknown` one, the
    paths of its reason. `reason` says why a verdict is `unknown`, and `defect` is the block's
    defect when that is the reason."""

    service: str
    state: State
    changes: tuple[ChangedFile, ...] = ()
    unread: tuple[str, ...] = ()
    reason: Reason | None = None
    defect: BlockDefect | None = None

    @property
    def detail(self) -> str:
        """The text after the state: for `changed since read` the files, each with its change,
        then the clone-state sentence (`clone_state`), then `; could not read: ` and those
        paths when there are any; for `unknown` its reason; nothing for `unchanged`. Every path
        and the service name are masked (`masked`)."""
        return self._detail(clone_state(self.service))

    @property
    def measured(self) -> str:
        """`detail` without the clone-state sentence: what spec-check's `changed-since-read`
        finding quotes as its subject, which an accepted-findings file reads, so a finding a
        team accepted before the sentence came stays the same; the sentence goes on the
        finding's note line."""
        return self._detail(None)

    @property
    def paths(self) -> str:
        """`unread`, each path as the verdict prints it."""
        return ", ".join(_named(self.service, path) for path in self.unread)

    def _detail(self, said: str | None) -> str:
        paths = self.paths
        if self.state is State.CHANGED:
            files = ", ".join(
                f"{_named(self.service, changed.path)} ({changed.change.value})"
                for changed in self.changes
            )
            if said is not None:
                files += f"; {said}"
            return f"{files}; could not read: {paths}" if paths else files
        if self.reason is None:
            return ""
        where = ""
        if self.defect is not None:
            defect = self.defect
            where = masked(f"{defect.map_file}:{defect.line}: {defect.defect}")
        return _REASON_TEXTS[self.reason].format(
            service=masked(self.service), paths=paths, where=where
        )

    @property
    def text(self) -> str:
        """What the verdict line prints after `freshness <service>: `: the state, and then the
        detail after a colon when there is one."""
        detail = self.detail
        return f"{self.state.value}: {detail}" if detail else self.state.value

    @property
    def line(self) -> str:
        """`freshness <service>: <text>`, the service name masked as a table line is."""
        return f"freshness {masked(self.service)}: {self.text}"


@dataclass(frozen=True)
class Shared:
    """What the shared branch says of one service: its name (`origin/dev`), the branch the clone
    stands on (empty for none, None when git could not say), the day of the last fetch (empty when
    not known), and the verdict `compare` gives over the files that branch holds, or `reason`, why
    there is none."""

    branch: str = ""
    here: str | None = ""
    fetched: str = ""
    verdict: Verdict | None = None
    reason: str = ""

    @property
    def state(self) -> State:
        return State.UNKNOWN if self.verdict is None else self.verdict.state

    @property
    def not_known(self) -> str:
        """Why the branch could not be compared; empty when it was. What git's list of a branch
        cannot show stays so until the branch changes, so its text has no `now`."""
        if self.state is not State.UNKNOWN:
            return ""
        if self.verdict is None:
            return masked(self.reason)
        if self.verdict.reason is Reason.UNLISTED:
            return NEVER_COMPARED.format(paths=self.verdict.paths)
        return self.verdict.detail

    @property
    def day(self) -> str:
        """The day of the last fetch, as a line prints it."""
        return self.fetched or "day not known"

    @property
    def dated(self) -> str:
        """The branch with that day."""
        return f"{masked(self.branch)} (last fetched: {self.day})"

    @property
    def standing(self) -> str:
        """Where the clone stands."""
        return f"on {masked(self.here)}" if self.here else "on no branch"


@dataclass(frozen=True)
class Judged:
    """One service's freshness: `clone`, the map compared with the files on this machine, and
    `shared`, the map compared with the shared branch as last fetched. None when there is none to
    ask or nothing to ask it: the service has no remote named `origin`, it is a folder of the
    repository that holds the map, or the clone's own verdict is `unknown`. The lines then say what
    the clone's verdict alone says."""

    clone: Verdict
    shared: Shared | None = None

    @property
    def service(self) -> str:
        return self.clone.service

    @property
    def reason(self) -> Reason | None:
        return self.clone.reason

    @property
    def state(self) -> State:
        """The clone's state, but where the shared branch is known and says the other thing: then
        which of the two differs from the map."""
        states = (self.clone.state, None if self.shared is None else self.shared.state)
        if states == (State.CHANGED, State.UNCHANGED):
            return State.ONLY_CLONE
        if states == (State.UNCHANGED, State.CHANGED):
            return State.ONLY_SHARED
        return self.clone.state

    @property
    def asks_for_a_pull(self) -> bool:
        """Whether `note` says to pull the team project."""
        return self.shared is not None and self.shared.state is State.CHANGED

    @property
    def measured(self) -> str:
        """The files that differ: those of the shared branch when it differs, else the clone's."""
        shared = self.shared
        if (
            shared is not None
            and shared.verdict is not None
            and shared.state is State.CHANGED
        ):
            return f"{shared.verdict.measured} on {masked(shared.branch)}"
        return self.clone.measured

    @property
    def note(self) -> str:
        """What stands behind the files of a service that differs: which branch says so, where the
        clone stands, and what to do. It is the note of spec-check's `changed-since-read`."""
        shared = self.shared
        if shared is None:
            return clone_state(self.service)
        if shared.state is State.CHANGED:
            clone = (
                "matches the map"
                if self.clone.state is State.UNCHANGED
                else "differs too"
            )
            return (
                f"last fetched: {shared.day}; your clone, {shared.standing}, {clone}; a colleague "
                "may have updated the row already: pull the team project, then in "
                f"{masked(self.service)} run git fetch origin, then git remote set-head origin "
                "--auto, and look again: if this stays and your team works on "
                f"{masked(shared.branch)}, the row may be out of date; update it from a clone "
                f"that stands on {masked(shared.branch)}, pulled"
            )
        if shared.state is State.UNCHANGED:
            return f"you are {shared.standing}; {shared.dated} matches the map"
        standing = "" if shared.here is None else f"you are {shared.standing}; "
        return (
            f"{clone_state(self.service)}; {standing}"
            f"shared branch not known: {shared.not_known}"
        )

    @property
    def detail(self) -> str:
        """The text after the state; empty for `unchanged`, whose words about the shared branch
        belong to the state (`text`)."""
        if self.shared is None or self.state is State.UNCHANGED:
            return self.clone.detail
        return f"{self.measured}; {self.note}"

    @property
    def text(self) -> str:
        """What the lookup prints after `freshness <service>: `."""
        shared = self.shared
        if self.state is State.UNCHANGED and shared is not None:
            if shared.state is State.UNCHANGED:
                return f"{self.state.value}, also on {shared.dated}"
            return (
                f"{self.state.value} in your clone; "
                f"shared branch not known: {shared.not_known}"
            )
        detail = self.detail
        return f"{self.state.value}: {detail}" if detail else self.state.value

    @property
    def line(self) -> str:
        return f"freshness {masked(self.service)}: {self.text}"


def compare(service: str, facts: Facts) -> Verdict:
    """The verdict of `service` from `facts`, with no file, clock or environment read, though a
    path's text, and so its order, is what this interpreter's `os.fsdecode` gives.

    A reason that holds for the whole map comes first, then a folder that is not found, then a
    missing entry: none of them leaves anything to measure. Then the stamp and the listing are
    compared. A stamped file the listing does not find is `gone` unless it lies under a folder
    that cannot be listed, where it waits for the folder; a listed source file the stamp does
    not hold is `appeared` unless it lies under a path the stamp marks `unread`, where it waits
    for a write; a stamped file whose digest now differs is `edited`. Any of these is `changed
    since read`, which names what could not be read too. Else the first that holds of: a path
    the stamp marks `unread`, a folder that cannot be listed now, a digested file that cannot be
    read now, and a stamp and a listing that hold no source file between them, gives `unknown`
    with all its paths. Else `unchanged`. The files and the paths a verdict names are sorted
    here, once: by the path as the verdict prints it (`_named`), and paths that print alike by
    their escaped path."""
    if isinstance(facts.whole_map, BlockDefect):
        return Verdict(
            service,
            State.UNKNOWN,
            reason=Reason.BLOCK_UNREADABLE,
            defect=facts.whole_map,
        )
    if facts.whole_map is not None:
        return Verdict(service, State.UNKNOWN, reason=facts.whole_map)
    if not facts.folder_found:
        return Verdict(service, State.UNKNOWN, reason=Reason.NO_FOLDER)
    entry = facts.entry
    if entry is None:
        return Verdict(service, State.UNKNOWN, reason=Reason.NO_ENTRY)
    changes: list[ChangedFile] = []
    unreadable: list[str] = []
    for path, stamped in entry.files.items():
        if path not in facts.listed:
            if not _under(path, facts.unlisted):
                changes.append(ChangedFile(path, Change.GONE))
        elif stamped.digest is not None:
            now = facts.digests.get(path)
            if now is None:
                unreadable.append(path)
            elif now != stamped.digest:
                changes.append(ChangedFile(path, Change.EDITED))
    changes += [
        ChangedFile(path, Change.APPEARED)
        for path in facts.listed
        if path not in entry.files and not _under(path, entry.unread)
    ]
    if changes:
        return Verdict(
            service,
            State.CHANGED,
            tuple(
                sorted(
                    changes,
                    key=lambda changed: (_named(service, changed.path), changed.path),
                )
            ),
            _sorted(service, entry.unread, facts.unlisted, unreadable),
        )
    for reason, paths in (
        (Reason.UNREAD, entry.unread),
        (Reason.UNLISTED, facts.unlisted),
        (Reason.UNREADABLE, unreadable),
    ):
        if paths:
            return Verdict(
                service, State.UNKNOWN, unread=_sorted(service, paths), reason=reason
            )
    if not entry.files and not facts.listed:
        return Verdict(service, State.UNKNOWN, reason=Reason.NOTHING_TO_COMPARE)
    return Verdict(service, State.UNCHANGED)


def clone_state(service: str) -> str:
    """The sentence a `changed since read` verdict and service-index's held service give: what
    a stamp that differs can mean on a team, where each member writes from their own clones. The
    service name is masked (`masked`)."""
    return (
        f"this can mean your {masked(service)} clone is at another commit than the last "
        "writer's, or holds uncommitted edits or a file git ignores there, such as a generated one"
    )


def masked(text: str) -> str:
    """`text` as the lookup prints a table line: each character outside ASCII and each control
    character written as `?`."""
    return UNPRINTABLE_RE.sub("?", text.encode("ascii", "replace").decode("ascii"))


def _under(path: str, folders: Iterable[str]) -> bool:
    """Whether the escaped `path` is one of `folders` or lies inside one; `.` holds them all."""
    return any(
        folder in (FOLDER_ITSELF, path) or path.startswith(f"{folder}/")
        for folder in folders
    )


def _sorted(service: str, *groups: Iterable[str]) -> tuple[str, ...]:
    """The paths of `groups`, escaped, each once in the order the groups hand them, then sorted
    as a verdict of `service` names them: by the path as it prints (`_named`), and paths that
    print alike by their escaped path."""
    paths = dict.fromkeys(path for group in groups for path in group)
    return tuple(sorted(paths, key=lambda path: (_named(service, path), path)))


def _named(service: str, path: str) -> str:
    """How a verdict names the escaped `path` of `service`: `<service>/<path>`, or `<service>`
    for the folder itself, masked. The name's bytes are decoded by `os.fsdecode`, as every path
    the kit prints is. The block may come from a system whose names are bytes this one cannot
    decode: where `os.fsdecode` raises `UnicodeDecodeError`, as it does on Windows for most
    bytes that are not UTF-8, they are decoded as UTF-8 with each byte that is not UTF-8 kept
    as a lone surrogate (`surrogateescape`), which the mask writes as one `?`."""
    if path == FOLDER_ITSELF:
        return masked(service)
    data = unescape(path)
    try:
        name = os.fsdecode(data)
    except UnicodeDecodeError:
        name = data.decode("utf-8", "surrogateescape")
    return masked(f"{service}/{name}")
