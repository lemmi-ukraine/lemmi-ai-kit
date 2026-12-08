"""The provenance block: the third kit-marked block of the map file, below the overview, which
only `service-index` writes and the team never edits. Per service it records the kit's own
values, so a value the block does not record is the team's, and the stamp: the service's source
files at the last write, the digest of each file a value is read from, and what that write could
not read.

The block holds records only, one a line, a single space between fields and no indentation; a
line that is empty or holds spaces only is skipped:

    service <name>                  starts the entry of a service
    kit <column> <value>            a value of Language, Rules file or Test command, at most once
                                    each, or of Produces, once per interface in the cell's order:
                                    the value as the kit writes it into the cell
    file <path>                     a source file counted by its name
    file <path> sha256:<16 hex>     a source file a value is read from, with its digest
    unread <path>                   a file or folder the write could not read; `.` is the
                                    service's folder itself

A path is relative to the service's folder, its segments joined by `/`, and escaped (`escape`):
each byte of the name as the file system holds it that is not a letter, a digit, `.`, `_`, `-`
or `/` is written `%` and two upper-case hex digits. A record is then one line of printable
ASCII whatever a name holds, and the block and a listing of the folder are compared as escaped
text, never decoded. A digest is `sha256:` and the first 16 hex digits of the document digest its
caller computed (`digest_prefix`). `compose` writes the entries by service name, each with its
`kit` records in column order and then its `file` and `unread` records by escaped path, so two
clones that hold the same commits write the same bytes; the begin marker's note tells a reader of
the raw file where each service's freshness is shown.

`read` finds the block as every kit block is found (`workspace.marked_blocks`: through the guard,
decoded strictly, a begin marker with no end refused at its line), refuses a second block at its
begin marker, and parses the block line by line. The first line it cannot read is could not
measure naming the map file and that line, in a text that quotes nothing of the line: a
merge-conflict marker, a path that is absolute or leaves the service's folder, a record before
the first `service`, a repeated `service`, `file` path or single-value column, an unknown record
or column, a malformed digest, a percent escape the writer never writes, a character outside
printable ASCII. Whether a `file` record agrees with the kit's source classes is the indexer's
check, since only the indexer knows the classes.

Standard library and the kit's `workspace` and `spec_tables` only, so the indexer can import this
module with no cycle.
"""

from __future__ import annotations

import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from lemmi_ai_kit import workspace
from lemmi_ai_kit.spec_tables import TEAM_MAP_COLUMNS, CouldNotMeasure, SourceLine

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
    byte. `os.fsdecode` of them is the name on the system that wrote it."""
    first, *rest = escaped.split("%")
    data = bytearray(first.encode("ascii"))
    for piece in rest:
        data.append(int(piece[:2], 16))
        data += piece[2:].encode("ascii")
    return bytes(data)


def digest_prefix(digest: str) -> str:
    """What a `file` record keeps of a document digest its caller computed, in lower-case hex
    (`checks.document_digest`): `sha256:` and the first 16 digits."""
    return f"{DIGEST}{digest[:DIGEST_DIGITS]}"


def compose(entries: Iterable[Entry]) -> list[str]:
    """The block's lines, begin marker to end marker. The entries stand by service name, a blank
    line between two; in each, the `kit` records in the order of `KIT_COLUMNS`, a Produces value
    per interface in the order given, then the `file` records and the `unread` records, each by
    escaped path. Whatever order the entries, the columns and the paths are handed in, the lines
    are the same."""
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
    blocks = workspace.marked_blocks(workspace_folder, path, workspace.PROVENANCE)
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
