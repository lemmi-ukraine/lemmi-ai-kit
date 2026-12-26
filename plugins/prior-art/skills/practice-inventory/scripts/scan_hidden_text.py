"""Report the invisible characters in a source's files and names before an agent reads them.

A rule file, a skill or an instruction file can hide text from a human reviewer with
characters that render as nothing: zero-width characters, bidirectional controls, tag
characters, fillers, and variation selectors that can carry data after an ordinary letter.
This script reads files as data, never runs or imports them, and reports every such
character with its place, so the reader reads that line knowing what is in it. A hit is data
to read, not a verdict on the file: an emoji followed by VARIATION SELECTOR-16 is ordinary
text.

A hit is a code point that Unicode marks Default_Ignorable_Code_Point (carried below as the
ranges of the Unicode Character Database, because unicodedata does not expose the
property), or one of category Cf (format characters), read from the interpreter's
unicodedata at run time; except U+FEFF at a file's first position, where it is a byte-order
mark. The bidirectional controls (embeddings, overrides, isolates and the marks) are all of
category Cf and in the table, and the variation selectors are in the table. Every control
character (category Cc: C0, DELETE and C1) is a hit too, but a tab, a line feed and a
carriage return right before a line feed: an escape sequence can conceal text in a terminal,
and a carriage return or a backspace can overwrite it there, while an agent reads it all. The
same set is reported in the name of every file and folder below a path given as an argument,
as line 0, and there every line break is a hit too (a line feed, U+2028 and U+2029): no file
name holds one legitimately, and it splits a list of paths read line by line. Only a tab is
left out of a name.

Arguments are files or folders, at least one. A folder is walked in name order without
following links; a folder reached twice is walked once, and a file reached twice (named
twice, or through a hard link on POSIX) is read once: the same file is known by its device
and inode on POSIX and by its resolved path on Windows, whose file ids can collide. A file
that starts with a UTF-8, UTF-16 or UTF-32 byte-order mark is decoded by it; any other file
is read as UTF-8, and one holding a NUL byte is binary.

Excluded, each on standard error as `excluded: <path> (<reason>)`: the `.git` folder or file
directly in a folder given as an argument (a `.git` deeper down is scanned), and every path
named by `--exclude` or listed in the `--exclude-from` file (UTF-8, a byte-order mark
allowed), as this script prints it: its escapes are read back, so an entry names one path.
Nothing else is left out. Skipped, each on standard error as `skipped: <path> (<reason>)`: a
binary, a file that does not decode, a symlink (named with its target) or a junction, never
followed, a path that is not there or cannot be read or listed, and anything that is neither
a regular file nor a folder. A skipped path was not read, so the run never calls itself clean.

Lines are counted on line feeds only, so a line number is the one `grep -n` prints, and a
column counts code points from 1. A printed path has every hidden, control or separator
character and every backslash written as a backslash-u escape, so no output line hides
anything itself and two different names never print alike.

Standard output: one line per hit, `<path>:<line>:<column> U+XXXX <NAME>`, ending
` (in the name)` with line 0 for a hit in a name; a tag character that stands for an ASCII
character (U+E0020 to U+E007E) prints as `U+E00xx TAG CHARACTER`, never which one, so no hit
spells out the text it hides. At most 20 hits for one path, then
`+<k> more in <path>`; then the summary line `<h> hits across <n> files, <m> lines
scanned, <k> skipped, <e> excluded; Unicode <v>, ignorable table <t>`, which starts
`nothing was scanned: 0 files, 0 lines` instead when no file was read. When a path had more
than 20 hits, every hit line goes to a side file, `--hits-file` or else a new file in the
system's temporary area, and the summary ends `; every hit in <side file>`. A file named by
`--hits-file` is written on every run, empty when there is no hit, so it never holds an
earlier run's hits.

Exit codes: 0 no hit and nothing skipped; 1 at least one hit and nothing skipped; 2 cannot
measure: a path was skipped, no file was read, the exclude list could not be read, a usage
error, Python older than 3.11 (`stopped: Python 3.11 or later is needed`, nothing scanned), or
an error the script did not foresee. Exit 2 takes precedence over 1, and the hits
found are printed all the same.

Run with the source's folder outside every working folder:

    (cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: practice-inventory$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/scan_hidden_text.py" "<source root>")

The standard library only; it starts no program. Its tests, from the kit's repository root:

    uv tool run --python "~=3.11" --with pytest python -B -E -P -m pytest -p no:cacheprovider -q "${CLAUDE_SKILL_DIR}/scripts/test_scan_hidden_text.py"
"""

from __future__ import annotations

import argparse
import io
import os
import re
import stat
import sys
import tempfile
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

# An older interpreter stops here, before the module-level union `Key` below raises at import:
# cannot-measure, never a traceback read as exit 1 ("at least one hit").
if sys.version_info[:2] < (3, 11):  # noqa: UP036 - the stop is for interpreters below the target
    sys.stderr.write("stopped: Python 3.11 or later is needed\n")
    raise SystemExit(2)

BYTE_ORDER_MARK = 0xFEFF
GIT = ".git"
BACKSLASH = chr(0x5C)
CARRIAGE_RETURN = chr(0x0D)
# The two controls that are layout everywhere; a carriage return is one only before a line feed.
LAYOUT_CONTROLS = frozenset({0x09, 0x0A})
# In a name, the line breaks that are not hits in a file's text: a line feed and the line and
# paragraph separators.
NAME_LINE_BREAKS = frozenset({0x0A, 0x2028, 0x2029})
# An ASCII line with none of these holds no hit, so it is not read character by character.
ASCII_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
# The tag characters that stand for ASCII 0x20 to 0x7E, and how a hit on one is printed.
TAG_ASCII = range(0xE0020, 0xE007F)
TAG_SHOWN = "U+E00xx TAG CHARACTER"

# Default_Ignorable_Code_Point, range by range as DerivedCoreProperties.txt of the Unicode
# Character Database lists it. Its Cf members are in it too, so the table stands alone; the
# variation selectors, the Hangul fillers and the reserved tag block are in it.
# The pack's other three sets of such characters differ; the comment at INVISIBLE_CATEGORIES in
# practice-fit's check_catalogue.py compares them, so read it before a change here. After one, scan
# the parent of a commit that removed such characters, then that commit: one gave 12 hits, then 0.
IGNORABLE_TABLE_VERSION = "18.0.0"
DEFAULT_IGNORABLE = (
    (0x00AD, 0x00AD),
    (0x034F, 0x034F),
    (0x061C, 0x061C),
    (0x115F, 0x1160),
    (0x17B4, 0x17B5),
    (0x180B, 0x180D),
    (0x180E, 0x180E),
    (0x180F, 0x180F),
    (0x200B, 0x200F),
    (0x202A, 0x202E),
    (0x2060, 0x2064),
    (0x2065, 0x2065),
    (0x2066, 0x206F),
    (0x3164, 0x3164),
    (0xFE00, 0xFE0F),
    (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0),
    (0xFFF0, 0xFFF8),
    (0x1BCA0, 0x1BCA3),
    (0x1D173, 0x1D17A),
    (0xE0000, 0xE0000),
    (0xE0001, 0xE0001),
    (0xE0002, 0xE001F),
    (0xE0020, 0xE007F),
    (0xE0080, 0xE00FF),
    (0xE0100, 0xE01EF),
    (0xE01F0, 0xE0FFF),
)
# Byte-order marks, the four-byte ones first: a UTF-32-LE mark starts with the UTF-16-LE one.
BYTE_ORDER_MARKS = (
    (b"\x00\x00\xfe\xff", "utf-32-be"),
    (b"\xff\xfe\x00\x00", "utf-32-le"),
    (b"\xef\xbb\xbf", "utf-8"),
    (b"\xfe\xff", "utf-16-be"),
    (b"\xff\xfe", "utf-16-le"),
)
BINARY = "binary: a NUL byte and no UTF-16 or UTF-32 byte-order mark"
# Categories escaped in a printed path besides the hits: controls (a line feed in a file
# name would split an output line) and the line and paragraph separators.
ESCAPED_IN_PATHS = frozenset({"Cc", "Zl", "Zp"})
# Windows marks a junction, and every other reparse point, with this file attribute.
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
# Windows reports a name past its path limit as a path not found (ERROR_FILENAME_EXCED_RANGE).
WINDOWS_NAME_TOO_LONG = 206
WINDOWS_PATH_LIMIT = 260
# Hit lines printed for one path; the rest are counted, and every hit goes to the side file.
HITS_PER_PATH = 20
# A printed path's escapes, read back so an exclude entry may be copied from the output.
PRINTED_ESCAPE = re.compile(r"\\u([0-9a-fA-F]{4})|\\U([0-9a-fA-F]{8})")

Key = tuple[int, int] | str


def read_flags() -> int:
    if sys.platform == "win32":
        return os.O_RDONLY | os.O_BINARY
    # Non-blocking, so a special file put in place after the walk's check cannot hang the
    # read; no following, so a link put in place fails instead of being read.
    return os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW


def is_hidden(code_point: int) -> bool:
    """Whether a code point is one the scan reports (the byte-order-mark exception aside)."""
    if any(low <= code_point <= high for low, high in DEFAULT_IGNORABLE):
        return True
    category = unicodedata.category(chr(code_point))
    return category == "Cf" or (category == "Cc" and code_point not in LAYOUT_CONTROLS)


def character_name(code_point: int) -> str:
    char = chr(code_point)
    if unicodedata.category(char) == "Cn":
        return "<unassigned>"
    if unicodedata.category(char) == "Cc":
        return "<control>"
    return unicodedata.name(char, "<unnamed>")


def escape(code_point: int) -> str:
    return f"\\u{code_point:04x}" if code_point <= 0xFFFF else f"\\U{code_point:08x}"


def shown(path: Path) -> str:
    """A path as printed: forward slashes; backslashes, hidden, control and separator characters escaped."""
    return "".join(
        escape(ord(char))
        if char == BACKSLASH
        or is_hidden(ord(char))
        or unicodedata.category(char) in ESCAPED_IN_PATHS
        else char
        for char in path.as_posix()
    )


def describe(error: Exception) -> str:
    strerror = error.strerror if isinstance(error, OSError) else None
    return strerror or str(error) or type(error).__name__


def exclusion_key(path: Path | str) -> str | None:
    try:
        return os.path.normcase(os.path.abspath(path))
    except ValueError:  # a path the system rejects is never on the list
        return None


def unescaped(entry: str) -> str:
    """An exclude entry as written, with the escapes this script prints turned back."""

    def char(match: re.Match[str]) -> str:
        code_point = int(match.group(1) or match.group(2), 16)
        return chr(code_point) if code_point <= 0x10FFFF else match.group(0)

    return PRINTED_ESCAPE.sub(char, entry)


def read_once_key(
    path: Path, status: os.stat_result, platform: str = sys.platform
) -> Key:
    """The same file's key: device and inode on POSIX, the resolved path on Windows."""
    if platform == "win32" or status.st_ino == 0:
        return exclusion_key(os.path.realpath(path)) or path.as_posix()
    return (status.st_dev, status.st_ino)


def missing_reason(error: OSError, path: Path, platform: str = sys.platform) -> str:
    """`not found`, except a name too long for Windows, which is unreadable, not missing."""
    winerror: int | None = getattr(error, "winerror", None)
    too_long = winerror == WINDOWS_NAME_TOO_LONG or (
        platform == "win32" and len(os.path.abspath(path)) >= WINDOWS_PATH_LIMIT
    )
    return "cannot be read: name too long" if too_long else "not found"


@dataclass(frozen=True)
class Hit:
    path: Path
    line: int
    column: int
    code_point: int

    def render(self) -> str:
        where = " (in the name)" if self.line == 0 else ""
        # A tag character stands for the ASCII character of its low byte, so its code point or its
        # name would spell the hidden text out: the hit says where one is, never which.
        what = (
            TAG_SHOWN
            if self.code_point in TAG_ASCII
            else f"U+{self.code_point:04X} {character_name(self.code_point)}"
        )
        return f"{shown(self.path)}:{self.line}:{self.column} {what}{where}"


@dataclass
class Scan:
    exclusions: dict[str, str] = field(default_factory=lambda: {})
    folders: set[Key] = field(default_factory=lambda: set())
    matched: set[str] = field(default_factory=lambda: set())
    hits: list[Hit] = field(default_factory=lambda: [])
    notes: list[str] = field(default_factory=lambda: [])
    files: int = 0
    lines: int = 0
    skipped: int = 0
    excluded: int = 0
    seen: set[Key] = field(default_factory=lambda: set())

    def skip(self, path: Path, reason: str) -> None:
        self.notes.append(f"skipped: {shown(path)} ({reason})")
        self.skipped += 1

    def exclude(self, path: Path, reason: str) -> None:
        self.notes.append(f"excluded: {shown(path)} ({reason})")
        self.excluded += 1

    def listed(self, path: Path) -> bool:
        key = exclusion_key(path)
        if key is None or key not in self.exclusions:
            return False
        self.matched.add(key)
        return True

    def summary(self) -> str:
        if self.files == 0:
            head = "nothing was scanned: 0 files, 0 lines"
        else:
            head = (
                f"{len(self.hits)} hits across {self.files} files, "
                f"{self.lines} lines scanned"
            )
        return (
            f"{head}, {self.skipped} skipped, {self.excluded} excluded; "
            f"Unicode {unicodedata.unidata_version}, "
            f"ignorable table {IGNORABLE_TABLE_VERSION}"
        )


def scan_text(path: Path, text: str) -> tuple[list[Hit], int]:
    """The hits in `text` and its line count, lines split on line feeds only."""
    hits: list[Hit] = []
    lines = text.split("\n")
    for number, line in enumerate(lines, 1):
        # A carriage return that a line feed follows ends the line (CRLF); any other is a hit.
        if number < len(lines) and line.endswith(CARRIAGE_RETURN):
            line = line[:-1]
        if line.isascii() and not ASCII_CONTROL.search(line):
            continue
        for column, char in enumerate(line, 1):
            code_point = ord(char)
            if not is_hidden(code_point):
                continue
            if code_point == BYTE_ORDER_MARK and number == 1 and column == 1:
                continue
            hits.append(Hit(path, number, column, code_point))
    ends_open = bool(text) and not text.endswith("\n")
    return hits, text.count("\n") + (1 if ends_open else 0)


def name_hits(path: Path) -> list[Hit]:
    return [
        Hit(path, 0, column, ord(char))
        for column, char in enumerate(path.name, 1)
        if is_hidden(ord(char)) or ord(char) in NAME_LINE_BREAKS
    ]


def decoded(data: bytes) -> tuple[str | None, str]:
    """The text, or None and the reason it is skipped."""
    for mark, codec in BYTE_ORDER_MARKS:
        if data.startswith(mark):
            return strictly(data, codec)
    if b"\x00" in data:
        return None, BINARY
    return strictly(data, "utf-8")


def strictly(data: bytes, codec: str) -> tuple[str | None, str]:
    # An explicit byte order keeps the mark as U+FEFF, so the first-position rule applies.
    try:
        return data.decode(codec), ""
    except UnicodeDecodeError as error:
        return None, f"not {codec.upper()} at byte {error.start}"


def read_regular(path: Path) -> bytes | None:
    """The bytes of a regular file, or None when what was opened is not one."""
    descriptor = os.open(path, read_flags())
    with open(descriptor, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None
        return handle.read()


def scan_file(path: Path, key: Key, scan: Scan) -> None:
    if key in scan.seen:
        return
    scan.seen.add(key)
    try:
        data = read_regular(path)
    except MemoryError:
        scan.skip(path, "too large to read into memory")
        return
    except (OSError, ValueError) as error:
        scan.skip(path, f"cannot be read: {describe(error)}")
        return
    if data is None:
        scan.skip(path, "not a regular file")
        return
    text, reason = decoded(data)
    if text is None:
        scan.skip(path, reason)
        return
    hits, lines = scan_text(path, text)
    scan.hits.extend(hits)
    scan.files += 1
    scan.lines += lines


def admit(path: Path, scan: Scan, in_root: bool = False) -> tuple[bool, Key] | None:
    """(is a folder, read-once key) for a path to go on with; None when excluded or skipped.

    `in_root`: the path lies directly in a folder given as an argument, where a `.git` is the
    clone's own version-control data; a `.git` anywhere else is scanned.
    """
    if scan.listed(path):
        scan.exclude(path, "exclude list")
        return None
    if in_root and path.name == GIT:
        scan.exclude(path, ".git: version-control data")
        return None
    try:
        status = path.lstat()
    except FileNotFoundError as error:
        scan.skip(path, missing_reason(error, path))
        return None
    except (OSError, ValueError) as error:
        scan.skip(path, f"cannot be read: {describe(error)}")
        return None
    mode = status.st_mode
    if stat.S_ISLNK(mode):
        # Never the target: a link's text is whatever its author wrote, a machine path included.
        scan.skip(path, "symlink, not followed")
        return None
    attributes: int = getattr(status, "st_file_attributes", 0)
    if attributes & FILE_ATTRIBUTE_REPARSE_POINT:
        scan.skip(path, "junction or other reparse point, not followed")
        return None
    key = read_once_key(path, status)
    if stat.S_ISDIR(mode):
        return True, key
    if stat.S_ISREG(mode):
        return False, key
    scan.skip(path, "not a regular file")
    return None


def children(folder: Path, scan: Scan) -> Iterator[Path]:
    try:
        with os.scandir(folder) as entries:
            names = sorted(entry.name for entry in entries)
    except OSError as error:
        scan.skip(folder, f"cannot be listed: {describe(error)}")
        return iter(())
    return iter([folder / name for name in names])


def scan_path(top: Path, scan: Scan) -> None:
    """Scan one argument; a folder depth first in name order, with no recursion limit."""
    admitted = admit(top, scan)
    if admitted is None:
        return
    is_folder, key = admitted
    if not is_folder:
        scan_file(top, key, scan)
        return
    if key in scan.folders:
        return
    scan.folders.add(key)
    stack = [children(top, scan)]
    while stack:
        child = next(stack[-1], None)
        if child is None:
            stack.pop()
            continue
        scan.hits.extend(name_hits(child))
        admitted = admit(child, scan, in_root=len(stack) == 1)
        if admitted is None:
            continue
        is_folder, key = admitted
        if not is_folder:
            scan_file(child, key, scan)
        elif key not in scan.folders:
            scan.folders.add(key)
            stack.append(children(child, scan))


def exclude_list(path: str) -> list[str]:
    """The paths a list file names, one a line; blank lines and `#` lines are ignored."""
    with open(path, encoding="utf-8-sig") as handle:
        entries = [line.rstrip("\r\n") for line in handle]
    return [entry for entry in entries if entry.strip() and not entry.startswith("#")]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Report invisible characters in files and names, read as data. "
            "Exit 0 no hit, 1 hits, 2 cannot measure (a path skipped, or none read)."
        )
    )
    parser.add_argument("paths", nargs="+", metavar="path", help="a file or a folder")
    parser.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="path",
        help="leave this file or folder out, and say so (may be repeated)",
    )
    parser.add_argument(
        "--exclude-from",
        metavar="file",
        help="a file naming paths to leave out, one a line",
    )
    parser.add_argument(
        "--hits-file",
        metavar="file",
        help="the side file for every hit line, rewritten each run (default: a new temporary file, made only when a path has more than 20)",
    )
    return parser


def _tolerate_any_console() -> None:
    """A console that cannot print a path's characters gets escapes, not an error."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="backslashreplace")


def printed_hits(hits: list[Hit]) -> tuple[list[str], bool]:
    """The hit lines to print, at most HITS_PER_PATH a path, and whether any was cut."""
    lines: list[str] = []
    cut = False
    index = 0
    while index < len(hits):
        end = index
        while end < len(hits) and hits[end].path == hits[index].path:
            end += 1
        lines += [hit.render() for hit in hits[index : min(end, index + HITS_PER_PATH)]]
        if end - index > HITS_PER_PATH:
            lines.append(
                f"+{end - index - HITS_PER_PATH} more in {shown(hits[index].path)}"
            )
            cut = True
        index = end
    return lines, cut


def side_file(hits: list[Hit], named: str | None) -> str:
    """Write every hit line to the named file, or to a new one in the temporary area."""
    target: int | str = "" if named is None else named
    if named is None:
        target, named = tempfile.mkstemp(prefix="hidden-text-hits-", suffix=".txt")
    with open(target, "w", encoding="utf-8", errors="backslashreplace") as handle:
        handle.writelines(f"{hit.render()}\n" for hit in hits)
    return shown(Path(named))


def run(
    paths: list[str],
    excludes: list[str],
    exclude_from: str | None,
    hits_file: str | None = None,
) -> int:
    if exclude_from is not None:
        try:
            excludes = [*excludes, *exclude_list(exclude_from)]
        except (OSError, ValueError) as error:
            print(
                f"cannot measure: the exclude list {shown(Path(exclude_from))} "
                f"cannot be read: {describe(error)}",
                file=sys.stderr,
            )
            return 2
    scan = Scan()
    for entry in excludes:
        # The printed form only: a printed path escapes every backslash, so reading the
        # escapes back names one path, never a raw name that spells the escape text.
        key = exclusion_key(unescaped(entry))
        if key is not None:
            scan.exclusions.setdefault(key, entry)
    for raw in paths:
        scan_path(Path(raw), scan)
    for line in scan.notes:
        print(line, file=sys.stderr)
    matched = {scan.exclusions[key] for key in scan.matched}
    for entry in dict.fromkeys(scan.exclusions.values()):
        if entry not in matched:
            print(
                f"exclude entry matched nothing: {shown(Path(entry))}", file=sys.stderr
            )
    lines, cut = printed_hits(scan.hits)
    for line in lines:
        print(line)
    # A named side file is written on every run, empty when there is no hit, so an earlier
    # run's hits never read as this run's.
    side = side_file(scan.hits, hits_file) if cut or hits_file is not None else None
    if cut:
        print(f"{scan.summary()}; every hit in {side}")
    else:
        print(scan.summary())
    if scan.files == 0 or scan.skipped:
        return 2
    return 1 if scan.hits else 0


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    paths: list[str] = arguments.paths
    excludes: list[str] = arguments.exclude
    exclude_from: str | None = arguments.exclude_from
    hits_file: str | None = arguments.hits_file
    _tolerate_any_console()
    # The printed line moves into the skill's folder first: a relative path would name a file
    # there, and `.` would scan the skill itself and call it clean.
    given = [*paths, *(name for name in (hits_file, exclude_from) if name)]
    if not all(os.path.isabs(name) for name in given):
        print(
            "cannot measure: give every path whole (absolute); the printed line runs in the skill's folder",
            file=sys.stderr,
        )
        return 2
    try:
        return run(paths, excludes, exclude_from, hits_file)
    # A guard never fails open: whatever the script did not foresee is cannot-measure.
    except Exception as error:
        print(f"cannot measure: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
