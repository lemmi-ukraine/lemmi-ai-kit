#!/usr/bin/env python3
"""Score a blind rescan against an earlier run's findings: recall, blind precision, a rough bound.

The contract is references/scoring.md of the rescan-compare skill: the input tables, the
figures and what each exit code means. The scorer reads markdown files and writes none. It
computes figures; whether a finding is valid stays with the judge, and whether a number decides
anything stays with metric-validity-check and the owner.

USAGE (the line moves into the skill's folder first, so every path is absolute; the two
`--judgments` and `--key` arguments go together or not at all. The lines that run as printed are
in the skill's SKILL.md, "The scorer", and references/scoring.md)
    (cd "${CLAUDE_SKILL_DIR}/" && grep -q '^name: rescan-compare$' SKILL.md && env -i PATH="$PATH" HOME="$HOME" uv tool run --python "~=3.11" python -B -E -I -S "scripts/score_rescan.py" \\
        --reference "<reference.md>" --new "<new.md>" --mapping "<mapping.md>" \\
        --judgments "<judgments.md>" --key "<key.md>")

INPUTS (each file holds one table at the margin, found by its exact header; other text is
ignored, and so is a table in a fenced block at the margin or one with a header of its own)
    reference   | Ref | Title | Confirmed |   Confirmed: yes, no or rejected
    new         | New | Title |              at least one row (an empty list is exit 2)
    mapping     | New | Ref |                 Ref: ids separated by ", ", or - for none
    judgments   | Item | Verdict |            Verdict: valid, invalid or unsure; below the
                                              table, one line `<Item>: <reason>` per judged
                                              item, the planted one among them, outside a
                                              fence or comment
    key         | Item | New |                New: a new-finding id, or CONTROL once
    inputs      | Ref | Input |               optional and no argument: `inputs.md` in the
                                              reference list's folder, read when it is there;
                                              Ref: an item marked yes that rests only on what
                                              the run did not get, which Input names

STRICT READING (a row is never dropped in silence)
    `\\n`, `\\r\\n` and a lone `\\r` each end a line; nothing else does. A table is a header line,
    a separator line, and the lines below them whose first visible character is `|`; a `|` behind
    anything but spaces and tabs (format characters such as U+200B or U+FEFF, marks with no base,
    controls, the Hangul fillers, the braille blank, and spaces a renderer does not count as
    indentation, such as U+00A0, U+3000 or U+2028) still makes a table line, read and reported.
    Inside a cell `\\|` is a pipe. Fenced code follows CommonMark (backtick or tilde fences, closed
    only by a run of the same character at least as long as the opener with nothing after it) and
    is not read; tracking no list item, the reading ends a fence at a line indented less than its
    opener or behind fewer quote markers, as practice-fit's checker does, and opens none inside an
    HTML block. A fence still open at the end makes the file unread (exit 2), and so does an HTML
    comment (`<!--` to a line holding `-->`, also when opened in a list item's content, where it
    runs past the item's less indented lines) never closed. A line indented four columns opens an
    indented block after a blank line, a heading, a thematic break, a closed fence or comment, or a
    table (counted from the table's own indentation, and it ends the table), never after paragraph
    text; the block runs while lines stay indented or blank. It is code at the margin and a list
    item's content in a list, where a renderer shows a table, so it is never skipped: a run of `|`
    lines in it, in a block quote or in an HTML comment (outside a fence a renderer takes for one
    there; a fence still open where the region ends hides nothing) whose header is or could be the
    file's is a problem naming the header's line, and a line there with as many cells as the file's
    header is a problem naming its line; any other nested `|` line is left alone. Each of these is
    a problem naming its line: a `|` line in no table; a line whose first visible character only
    looks like `|`; a line right after a table that a renderer reads as one more row (anything but
    a blank line, an indented line that opens code, or the start of another block); a separator
    line of another length than its header; a row with more or fewer cells than its header; a
    second table with the file's header, with a separator line or without; a table whose header
    holds more than half of the file's header columns, in any order, compared without HTML tags,
    link targets, invisible characters, markup, punctuation, case or spacing, a column counting as
    held when its words equal, hold or are part of the expected column's (one that holds half or
    fewer is a table of its own, ignored); a table written without leading pipes, which GitHub
    renders, under such a header. And the backstop, which trusts none of those container rules:
    any line of two or more unescaped `|` that no table, nested run or reported line holds and
    that stands in no closed fenced block at the margin (read with no container rule).

OUTPUT
    Standard output: when there are problems, first `figures provisional: <n> problems below`;
    recall over the items marked yes and over those marked yes or no, with the missed ids, and
    between the two, only with an `inputs.md`, over the yes items it does not list (`recall over
    reachable yes: 1 of 2 (left out: E1; found anyway, not counted here: E1)`: a listed item the
    run found is in neither number, while the headline counts it); the
    matched rejected items; the new findings (matched, new-only, judged, unjudged); precision
    over the judged new-only findings (`not computed (0 new findings)` for an empty list); the
    control's result; the rough two-run bound, computed only when every new-only finding is
    judged valid or invalid (an unsure one waits like an unjudged one, and the two are counted
    apart: `not computed (<n> unjudged)`, or `not computed (<n> unjudged, <u> unsure)`); then,
    only when there is one, each new-only finding whose item in the key has no judgments row
    read (`key items with no judgments row read: J2 (N5)`), which moves no exit code; then
    each cannot-measure reason and the problems, each with file and line. A judged item with no
    reason line voids precision: `precision: not computed (missing reasons)`. Every printed
    line writes a character a reader does not see (but the space) as a backslash-u escape, so
    an id never reads as another.
    Standard error: the scan surface, each file's lines and rows read.

EXIT CODES
    0  clean
    1  problems: an id that the file it points into does not hold, a duplicate or empty id, a
       value outside its vocabulary, a new finding missing from the mapping, an `inputs.md` that
       lists an item not marked yes, names no input for one or holds no row, and each breach of
       the strict reading above
    2  cannot measure, never a pass, and it takes precedence over 1: a path given relative
       (nothing is read: the printed line runs in the skill's folder, where a relative name
       is another file, and `.` would be the skill itself); an input that cannot be read
       (missing, a folder, a symlink loop, a name too long, not UTF-8, a fence or an HTML comment
       never closed), or holds no table with its header at the margin (the line names every table
       it saw), or its first line with the header has no separator line; no reference item marked
       yes (the headline), or none marked yes or no; every item marked yes listed in `inputs.md`
       (recall over the reachable ones); a new findings list with no row; judgments
       with no CONTROL row in the key; the
       control judged valid or unsure, or left unjudged, or a judged item with no reason line
       (precision void); judgments given and no new-only finding judged valid or invalid; an error
       the scorer did not foresee; Python older than 3.11 (`stopped: Python 3.11 or later is
       needed`, nothing read). The figures that can still be computed are printed.
"""

from __future__ import annotations

import argparse
import html
import io
import re
import sys
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

# An older interpreter stops here: the scorer is written and tested for 3.11 only, so it prints
# no figure an untested interpreter computed (cannot-measure, exit 2).
if sys.version_info[:2] < (3, 11):  # noqa: UP036 - the stop is for interpreters below the target
    sys.stderr.write("stopped: Python 3.11 or later is needed\n")
    raise SystemExit(2)

EXIT_CLEAN = 0
EXIT_PROBLEMS = 1
EXIT_CANNOT_MEASURE = 2

ROLE_REFERENCE = "reference"
ROLE_NEW = "new"
ROLE_MAPPING = "mapping"
ROLE_JUDGMENTS = "judgments"
ROLE_KEY = "key"
ROLE_INPUTS = "inputs"

COLUMN_REF = "Ref"
COLUMN_NEW = "New"
COLUMN_ITEM = "Item"
HEADERS: dict[str, tuple[str, ...]] = {
    ROLE_REFERENCE: (COLUMN_REF, "Title", "Confirmed"),
    ROLE_NEW: (COLUMN_NEW, "Title"),
    ROLE_MAPPING: (COLUMN_NEW, COLUMN_REF),
    ROLE_JUDGMENTS: (COLUMN_ITEM, "Verdict"),
    ROLE_KEY: (COLUMN_ITEM, COLUMN_NEW),
    ROLE_INPUTS: (COLUMN_REF, "Input"),
}
# The optional file of the items a run could not reach, looked for beside the reference list.
INPUTS_FILE = "inputs.md"

CONFIRMED_YES = "yes"
CONFIRMED_NO = "no"
CONFIRMED_REJECTED = "rejected"
CONFIRMED_VALUES = (CONFIRMED_YES, CONFIRMED_NO, CONFIRMED_REJECTED)
VERDICT_VALID = "valid"
VERDICT_INVALID = "invalid"
VERDICT_UNSURE = "unsure"
VERDICT_VALUES = (VERDICT_VALID, VERDICT_INVALID, VERDICT_UNSURE)
CONTROL = "CONTROL"
NONE_MARK = "-"
LIST_SEPARATOR = ","
# utf-8-sig reads UTF-8 and drops a byte-order mark an editor may have written.
ENCODING = "utf-8-sig"

REACHABLE_LABEL = "recall over reachable yes"
BOUND_LABEL = "two-run bound (rough)"

PIPE = "|"
ESCAPED_PIPE = "\\|"
# A line holding this many unescaped `|` is shaped like a table line, wherever it stands.
TABLE_SHAPED = 2
_CELL_BOUNDARY = re.compile(r"(?<!\\)\|")
_SEPARATOR_CELL = re.compile(r":?-+:?")
# CommonMark: up to three spaces, then three or more backticks or tildes; a backtick fence's
# info string holds no backtick.
_FENCE_OPEN = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
_FENCE_CLOSE = re.compile(r" {0,3}(`{3,}|~{3,})[ \t]*")
# A block (a fence, a quote, an HTML block) starts at most three columns past its container's
# content; four or more is indented code.
MAX_BLOCK_INDENT = 3
# Where a line stands against an open fence: inside it; its closing line; or past it, because
# the quote or list item holding the fence ended first.
FENCE_INSIDE = "inside"
FENCE_CLOSED = "closed"
FENCE_LEFT = "left"
# A line that starts another block ends a table: a heading, a block quote, a list item, a fence
# or a thematic break. Any other non-blank line right after a table is one more row to a renderer.
_BLOCK_START = re.compile(
    r" {0,3}(?:#{1,6}(?:[ \t]|$)|>|[-+*](?:[ \t]|$)|[0-9]{1,9}[.)](?:[ \t]|$)|`{3,}|~{3,}"
    r"|(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$)"
)
# CommonMark's HTML block starts (section 4.6, conditions 1 to 7, the 7th only for a tag alone on
# its line). A line that opens with an inline tag and goes on (`<b>x</b> | ...`) starts none.
_HTML_BLOCK_TAGS = (
    "address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|"
    "dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|"
    "header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|"
    "param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul"
)
_HTML_BLOCK_START = re.compile(
    r" {0,3}(?:<(?:script|pre|style|textarea)(?:[ \t>]|$)|<!--|<\?|<![A-Za-z]|<!\[CDATA\["
    rf"|</?(?:{_HTML_BLOCK_TAGS})(?:[ \t]|/?>|$)"
    r"|</?[A-Za-z][A-Za-z0-9-]*(?:[ \t]+[^<>]*)?/?>[ \t]*$)",
    re.IGNORECASE,
)
# The end conditions of the HTML blocks of CommonMark 4.6, conditions 1 to 5; a block of
# conditions 6 and 7 ends at a blank line. Inside any HTML block a fence-like line opens no fence.
_HTML_BLOCK_ENDS = (
    (
        re.compile(r" {0,3}<(?:script|pre|style|textarea)(?:[ \t>]|$)", re.IGNORECASE),
        re.compile(r"</(?:script|pre|style|textarea)>", re.IGNORECASE),
    ),
    (re.compile(r" {0,3}<!--"), re.compile(r"-->")),
    (re.compile(r" {0,3}<\?"), re.compile(r"\?>")),
    (re.compile(r" {0,3}<!\[CDATA\["), re.compile(r"\]\]>")),
    (re.compile(r" {0,3}<![A-Za-z]"), re.compile(r">")),
)
_BLANK_LINE = re.compile(r"\A[ \t]*\Z")
# What a header cell is compared without: an HTML tag, and a link's target (its text stays).
_HTML_TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>")
_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
# A line indented this many columns opens an indented block after a blank line, a heading, a
# thematic break, a closed fence or comment, or past a table's own indentation (it ends the table).
CODE_INDENT = 4
TAB_STOP = 4
# The only characters a renderer counts as indentation; a `|` behind any other is reported.
INDENT_CHARS = " \t"
_ATX_HEADING = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
_THEMATIC_BREAK = re.compile(
    r" {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$"
)
# A block quote line: up to three spaces, then `>`.
_QUOTE_START = re.compile(r" {0,3}>")
QUOTE_MARKER = ">"
# An HTML comment (CommonMark 4.6, block 2) runs from a line opening with `<!--` to the first line
# holding `-->` from the opener's own `--` on, blank lines included, and renders as nothing.
_COMMENT_START = re.compile(r" {0,3}<!--")
COMMENT_OPEN = "<!--"
COMMENT_END = "-->"
# What nests a line in a region: leading spaces and tabs, and block quote markers.
NESTING = " \t>"
# The regions a renderer may show a table in (or, a comment, show nothing of while an agent reads
# it) and the scorer never reads as the file's table: why a table there goes unread, and what to
# do with such a table and with such a row.
IN_CODE = "in indented code or a list item"
IN_QUOTE = "in a block quote"
IN_COMMENT = "in an HTML comment"
NESTED_WHY: dict[str, tuple[str, str, str]] = {
    IN_CODE: (
        "inside a list item a renderer shows it as a table",
        "move it to the margin, or put an example in a fenced block",
        "move it into the table, or put an example in a fenced block",
    ),
    IN_QUOTE: (
        "a renderer shows it as a table inside the quote",
        "move it to the margin, or put an example in a fenced block",
        "move it into the table, or put an example in a fenced block",
    ),
    IN_COMMENT: (
        "a renderer shows nothing of it, while an agent reading the file reads it",
        "move its rows into the table outside the comment, or delete them",
        "move it into the table outside the comment, or delete it",
    ),
}
# A judge's reason line below the judgments table: `<Item>: <reason>`, alone or as a list item;
# a dash with a space on each side (hyphen, en dash or em dash) stands for the colon too.
_REASON_LINE = re.compile(
    r"[ \t]*(?:(?:[-+*]|[0-9]{1,9}[.)])[ \t]+)?(?P<item>[^:]+?)"
    "(?::|[ \t]+[-\u2013\u2014][ \t]+)(?P<reason>.*)"
)
# Emphasis and code marks around a reason line's label (`**J1**`, `` `J1` ``) are no part of it.
LABEL_MARKS = "*_`~ \t"
# What a reader does not see: format characters (zero-width spaces and joiners, bidirectional
# marks, a byte-order mark, a soft hyphen), marks with no base (the combining grapheme joiner,
# variation selectors), controls, unassigned code points (U+2065 among the default-ignorable
# ones), and the letters and symbols that render blank: the Hangul fillers and the braille blank.
# Three sibling scripts hold sets of their own: practice-fit's check_catalogue.py, whose comment
# compares the four, and practice-inventory's scan_hidden_text.py and acquire_local.py. Read all
# three before a change here.
INVISIBLE_CATEGORIES = frozenset({"Cf", "Mn", "Me", "Cc", "Cn"})
BLANK_LETTERS = frozenset(
    chr(code) for code in (0x115F, 0x1160, 0x3164, 0xFFA0, 0x2800)
)
# Characters a renderer or a reader takes for `|`: the full-width and half-width verticals, the
# divides sign, the dental click, the paseq, the vertical line extension, the broken bar, the
# dingbat bars, the vertical em dash and low line, the integral extension, the dandas, the double
# vertical line, the parallel sign and the white vertical bar; besides these, every box-drawing
# character whose name ends in VERTICAL (light, heavy, double and dashed). A name rule wider than
# that ("VERTICAL BAR" or "VERTICAL LINE" anywhere) matched over 50 code points, media and arrow
# symbols among them: count what a name rule matches before it ships.
LOOKALIKE_PIPES = frozenset(
    chr(code)
    for code in (
        0xFF5C,
        0xFFE8,
        0x2502,
        0x2503,
        0x2223,
        0x01C0,
        0x05C0,
        0x23D0,
        0x00A6,
        0x2758,
        0x2759,
        0x275A,
        0xFE31,
        0xFE33,
        0x23AE,
        0x0964,
        0x0965,
        0x2016,
        0x2225,
        0x2AFE,
    )
)
BOX_DRAWINGS = "BOX DRAWINGS"
VERTICAL = "VERTICAL"


@dataclass(frozen=True)
class Row:
    line: int
    cells: tuple[str, ...]


@dataclass(frozen=True)
class RawTable:
    line: int
    header: tuple[str, ...]
    rows: tuple[Row, ...]
    # False: written without leading pipes, which GitHub renders and the scorer never reads.
    piped: bool
    # Of a table that is not piped: the line of its separator written without its leading `|`
    # under a header written with one, or 0 when the header has none either.
    bare_separator: int = 0


@dataclass(frozen=True)
class Stray:
    """A line outside fenced and indented code that breaks the strict reading."""

    line: int
    message: str
    orphan: bool = False  # a `|` line in no table


@dataclass(frozen=True)
class NestedRun:
    """A run of `|` lines in indented code or a list item, a block quote or an HTML comment."""

    where: str
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class Scan:
    tables: tuple[RawTable, ...]
    strays: tuple[Stray, ...]
    nested: tuple[NestedRun, ...]
    open_fence: int  # the line of a fence never closed, or 0
    open_comment: int  # the line of an HTML comment never closed, or 0


@dataclass(frozen=True)
class Fence:
    """A fence a renderer opens, and where: `depth` block quote markers in, then `indent`
    columns (from the line's start when depth is 0, else from after the last marker)."""

    char: str
    length: int
    depth: int = 0
    indent: int = 0

    def step(self, line: str, base: int) -> str:
        """Where the line stands, as practice-fit's checker reads it: inside the fence; its
        closing line; or past it, because the quote or list item holding the fence ended first
        (a line with fewer quote markers, or indented less than the fence). The scorer does not
        track list items, so in doubt the fence ends: a line read too many fails closed, a line
        hidden fails open. `base` is the region's indentation, 0 outside one."""
        depth, rest = quote_markers(line, self.depth, base)
        if depth < self.depth:
            inner = quote_markers(line, base=base)[1].lstrip(INDENT_CHARS)
            return FENCE_CLOSED if fence_closed(inner, self) else FENCE_LEFT
        text = rest if self.depth else line
        if not text.strip():
            return FENCE_INSIDE
        indent = indent_columns(text)
        closer = fence_closed(text.lstrip(INDENT_CHARS), self)
        if indent < self.indent:
            return FENCE_CLOSED if closer else FENCE_LEFT
        if closer and indent - self.indent <= MAX_BLOCK_INDENT:
            return FENCE_CLOSED
        return FENCE_INSIDE


@dataclass(frozen=True)
class TableLine:
    """A line whose first visible character is `|`: its text from there, and what hid it."""

    text: str
    hidden: str  # the invisible characters before the `|`, as U+XXXX, or ""


@dataclass(frozen=True)
class Table:
    role: str
    path: str
    rows: tuple[Row, ...]
    # The file's lines after the table, where the judge's reason lines go.
    below: tuple[str, ...] = ()
    line: int = 0  # the header's line, which names a table that holds no row


@dataclass(frozen=True)
class Problem:
    path: str
    line: int
    message: str

    def render(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


@dataclass
class Found:
    """What the run collects as it reads: problems (exit 1) and cannot-measure reasons (exit 2)."""

    problems: list[Problem] = field(default_factory=lambda: list[Problem]())
    cannot: list[str] = field(default_factory=lambda: list[str]())
    # Lines printed after the figures that change no figure and no exit code.
    report_only: list[str] = field(default_factory=lambda: list[str]())

    def problem(self, table: Table, line: int, message: str) -> None:
        self.problems.append(Problem(table.path, line, message))


@dataclass(frozen=True)
class Arguments:
    reference: str
    new: str
    mapping: str
    judgments: str | None
    key: str | None


# --- reading the tables -------------------------------------------------------------------------


def is_invisible(char: str) -> bool:
    return (
        char.isspace()
        or char in BLANK_LETTERS
        or unicodedata.category(char) in INVISIBLE_CATEGORIES
    )


def visible_start(line: str) -> int:
    """The index of the line's first character a reader sees; the line's length for none."""
    for index, char in enumerate(line):
        if not is_invisible(char):
            return index
    return len(line)


def escaped(char: str) -> str:
    code = ord(char)
    return f"\\u{code:04x}" if code <= 0xFFFF else f"\\U{code:08x}"


def shown(text: str) -> str:
    """Text as printed: every character a reader does not see, but the space, written as a
    backslash-u escape, so an id holding a zero-width space never prints as an id it is not."""
    return "".join(
        escaped(char) if char != " " and is_invisible(char) else char for char in text
    )


def table_line(line: str) -> TableLine | None:
    """The line from its first visible character on, when that is `|`; else None.

    str.strip() removes whitespace but not a zero-width space, a byte-order mark or a variation
    selector, so a `|` behind one still makes a table line: read as a reader sees it, and named.
    Only a space and a tab indent a line, so a no-break, ideographic or other space is named too.
    """
    start = visible_start(line)
    if not line.startswith(PIPE, start):
        return None
    hidden = ", ".join(
        f"U+{ord(char):04X}" for char in line[:start] if char not in INDENT_CHARS
    )
    return TableLine(line[start:], hidden)


def split_cells(text: str) -> tuple[str, ...]:
    """The cells of a table line, with or without its outer pipes; `\\|` stays in its cell."""
    body = text.strip().removeprefix(PIPE)
    if body.endswith(PIPE) and not body.endswith(ESCAPED_PIPE):
        body = body[: -len(PIPE)]
    return tuple(
        cell.strip().replace(ESCAPED_PIPE, PIPE) for cell in _CELL_BOUNDARY.split(body)
    )


def is_separator(cells: tuple[str, ...]) -> bool:
    return bool(cells) and all(_SEPARATOR_CELL.fullmatch(cell) for cell in cells)


def holds_cell_boundary(line: str) -> bool:
    return _CELL_BOUNDARY.search(line) is not None


def looks_like_pipe(char: str) -> bool:
    """A character a reader takes for `|`: one listed, or a box-drawing vertical line."""
    if char in LOOKALIKE_PIPES:
        return True
    name = unicodedata.name(char, "")
    return name.startswith(BOX_DRAWINGS) and name.endswith(VERTICAL)


def lookalike_at_start(line: str) -> str | None:
    """`U+XXXX` of the line's first visible character when it only looks like `|`, else None."""
    start = visible_start(line)
    if start < len(line) and looks_like_pipe(line[start]):
        return f"U+{ord(line[start]):04X}"
    return None


def fence_opened(line: str) -> Fence | None:
    """The fence a line opens, or None; a backtick fence's info string holds no backtick."""
    match = _FENCE_OPEN.fullmatch(line)
    if match is None:
        return None
    run, info = match.group(1), match.group(2)
    if run[0] == "`" and "`" in info:
        return None
    return Fence(run[0], len(run))


def fence_closed(line: str, fence: Fence) -> bool:
    """A run of the fence's character, at least as long as the opener, and nothing after it."""
    match = _FENCE_CLOSE.fullmatch(line)
    if match is None:
        return False
    run = match.group(1)
    return run[0] == fence.char and len(run) >= fence.length


def indent_columns(line: str) -> int:
    """The columns of the line's leading spaces and tabs (a tab runs to the next tab stop)."""
    column = 0
    for char in line:
        if char == " ":
            column += 1
        elif char == "\t":
            column += TAB_STOP - column % TAB_STOP
        else:
            break
    return column


def opens_code_after(line: str) -> bool:
    """Whether a line indented four columns right after `line` opens an indented block: after a
    blank line, a heading or a thematic break, never after paragraph text."""
    return (
        not line.strip()
        or bool(_ATX_HEADING.match(line))
        or bool(_THEMATIC_BREAK.match(line))
    )


def quote_markers(
    text: str, limit: int | None = None, base: int = 0
) -> tuple[int, str]:
    """How many block quote markers open `text` (at most `limit`), and the text after them, as
    practice-fit's checker counts them. Each marker is a `>` at most three columns past what
    precedes it (the first one past `base`, the region's indentation), with one optional space
    or tab after it."""
    depth, rest, allowed = 0, text, base + MAX_BLOCK_INDENT
    while limit is None or depth < limit:
        body = rest.lstrip(INDENT_CHARS)
        if indent_columns(rest) > allowed or not body.startswith(QUOTE_MARKER):
            break
        depth += 1
        rest = body[len(QUOTE_MARKER) :]
        if rest.startswith((" ", "\t")):
            rest = rest[1:]
        allowed = MAX_BLOCK_INDENT
    return depth, rest


def html_block_end(text: str) -> re.Pattern[str] | None:
    """The end condition of the HTML block the line starts (CommonMark 4.6), or None for none:
    a blank line for conditions 6 and 7."""
    if not _HTML_BLOCK_START.match(text):
        return None
    for start, end in _HTML_BLOCK_ENDS:
        if start.match(text):
            return end
    return _BLANK_LINE


def html_block_opened(text: str) -> re.Pattern[str] | None:
    """The end condition of the HTML block a line opens and does not close, or None."""
    end = html_block_end(text)
    return None if end is None or end.search(text) else end


def past_table(line: str, table_indent: int) -> bool:
    """Whether a line is indented four columns past its table's first line: it opens an
    indented block and ends the table, and is no row of it."""
    return indent_columns(line) >= table_indent + CODE_INDENT


def continues_table(line: str) -> bool:
    """Whether a renderer reads the line as one more row of the table above it: anything but a
    blank line or the start of another block (an HTML block only as CommonMark 4.6 starts one)."""
    if not line.strip():
        return False
    return not (_BLOCK_START.match(line) or _HTML_BLOCK_START.match(line))


@dataclass
class Region:
    """The `|` lines of one region the scorer never reads as the file's table: indented code or
    a list item's content, a block quote, an HTML comment. Every `|` line counts, whatever
    nests it. A fence counts only where a renderer takes it for one: at most three columns past
    the region's indentation (`base`, the least indentation of an indented region's lines, since
    a list item's content starts at or before it) or past the line's last quote marker, and
    never in an HTML block; it ends with the quote or list item holding it (`Fence.step`), and
    one still open where the region ends leaves the lines read inside it judged, so a fence-like
    line never hides rows."""

    where: str
    base: int = 0
    runs: list[NestedRun] = field(default_factory=lambda: list[NestedRun]())
    current: list[Row] = field(default_factory=lambda: list[Row]())
    fence: Fence | None = None
    fenced: list[tuple[int, str]] = field(
        default_factory=lambda: list[tuple[int, str]]()
    )
    html: re.Pattern[str] | None = None  # the end of the HTML block the region is in

    def goes_on(self, line: str) -> bool:
        """Indented code runs while lines stay indented or blank; a block quote while they
        open with `>`. A comment ends at the line holding `-->`, which the caller watches."""
        if self.where == IN_CODE:
            return not line.strip() or indent_columns(line) >= CODE_INDENT
        if self.where == IN_QUOTE:
            return bool(_QUOTE_START.match(line))
        return True

    def feed(self, number: int, line: str) -> None:
        if self.where == IN_CODE and line.strip():
            self.base = min(self.base, indent_columns(line))
        if self.fence is not None:
            step = self.fence.step(line, self.base)
            if step == FENCE_INSIDE:
                self.fenced.append((number, line))
                return
            # Closed, or its quote or list item ended first and the fence with it.
            self.fence, self.fenced = None, []
            if step == FENCE_CLOSED:
                return
        in_html = self.html is not None
        if self.html is not None and self.html.search(line.lstrip(NESTING)):
            self.html = None
        if self.take_row(number, line):
            return
        self.flush()
        if not in_html:
            self.open_block(line)

    def open_block(self, line: str) -> None:
        """The fence or HTML block the line opens, where a renderer opens one."""
        depth, rest = quote_markers(line, base=self.base)
        text = rest if depth else line
        indent = indent_columns(text)
        if indent - (0 if depth else self.base) > MAX_BLOCK_INDENT:
            return
        body = text.lstrip(INDENT_CHARS)
        opened = fence_opened(body)
        if opened is not None:
            self.fence = Fence(opened.char, opened.length, depth, indent)
            return
        self.html = html_block_opened(body)

    def comment_at(self, line: str) -> int | None:
        """Where an HTML comment opens on a line of indented content, as practice-fit's checker
        finds it: `<!--` first on the line, at most three columns past the region's indentation,
        outside a fence or an HTML block. A renderer opens one there inside a list item, and it
        runs to its `-->` past the item's less indented lines, showing nothing of them."""
        if self.where != IN_CODE or self.html is not None:
            return None
        if self.fence is not None and self.fence.step(line, self.base) != FENCE_LEFT:
            return None
        body = line.lstrip(INDENT_CHARS)
        indent = indent_columns(line)
        if (
            not body.startswith(COMMENT_OPEN)
            or indent - min(self.base, indent) > MAX_BLOCK_INDENT
        ):
            return None
        return len(line) - len(body)

    def take_row(self, number: int, line: str) -> bool:
        """Add the line to the current run when its first visible character is `|`."""
        found = table_line(line.lstrip(NESTING))
        if found is None:
            return False
        self.current.append(Row(number, split_cells(found.text)))
        return True

    def flush(self) -> None:
        if self.current:
            self.runs.append(NestedRun(self.where, tuple(self.current)))
            self.current = []

    def close(self) -> list[NestedRun]:
        """The region's runs. A fence still open here may be a line no renderer takes for one,
        so the lines read inside it are judged too: fail closed."""
        self.flush()
        for number, line in self.fenced if self.fence is not None else []:
            if not self.take_row(number, line):
                self.flush()
        self.fence, self.fenced = None, []
        self.flush()
        return self.runs


def hidden_message(hidden: str) -> str:
    return (
        f"the line's | stands behind the invisible {hidden}: it is read as a table line, as a "
        "reader sees it; delete the invisible characters"
    )


def stray_reason(line: str) -> str | None:
    """Why a line outside every table still reads as a row, or None."""
    found = table_line(line)
    if found is not None:
        behind = f" (behind the invisible {found.hidden})" if found.hidden else ""
        return (
            f"a line that starts with |{behind} belongs to no table: no table header and "
            "separator line above it, so its row would be dropped"
        )
    lookalike = lookalike_at_start(line)
    if lookalike is not None:
        return (
            f"a line that looks like a row: it starts with {lookalike}, which looks like | "
            "but starts no row"
        )
    return None


def after_table_reason(line: str, first: int) -> str:
    """Why a line right after a table, which a renderer reads as one more row, is a problem;
    `first` is the first such line, which a later `|` line is cut off by."""
    if table_line(line) is not None:
        return (
            f"a table row cut off from the table above by line {first}: its row is dropped; "
            "join it to the table, or leave a blank line before it"
        )
    lookalike = lookalike_at_start(line)
    if lookalike is not None:
        return (
            f"a line after the table above starts with {lookalike}, which looks like | but "
            "starts no row: the row is dropped"
        )
    if holds_cell_boundary(line):
        return (
            "a line after the table above holds | but does not start with it: a row "
            "without its leading | is dropped from the table"
        )
    return (
        "a line right after the table above holds text, which a renderer reads as one more "
        "row: leave a blank line after a table"
    )


def pipeless_table(
    lines: Sequence[str], index: int, header: tuple[str, ...], bare_separator: int
) -> tuple[RawTable, int]:
    """A table written without leading pipes, which GitHub renders: its rows run to the first
    blank line or block start. It is never read; the caller reports it when its header could
    be the file's own. `bare_separator` is the separator's line when only it lacks the pipe."""
    rows: list[Row] = []
    cursor = index + 2
    table_indent = indent_columns(lines[index])
    while (
        cursor < len(lines)
        and continues_table(lines[cursor])
        and not past_table(lines[cursor], table_indent)
    ):
        rows.append(Row(cursor + 1, split_cells(lines[cursor])))
        cursor += 1
    table = RawTable(index + 1, header, tuple(rows), False, bare_separator)
    return table, cursor


def pipeless_note(table: RawTable) -> str:
    """What is wrong with a table that is not piped, for its problem or cannot-measure line."""
    if table.bare_separator:
        return (
            f"its separator line {table.bare_separator} has no leading |, so the scorer never "
            "reads it"
        )
    return "written without leading pipes, which the scorer never reads"


def table_at(
    lines: Sequence[str], index: int, strays: list[Stray]
) -> tuple[RawTable, int] | None:
    """The table whose header is `lines[index]`, with the index of the first line after it and
    after the lines reported below it; None when no table starts there."""
    if index + 1 >= len(lines):
        return None
    head, below = table_line(lines[index]), table_line(lines[index + 1])
    header = split_cells(head.text if head is not None else lines[index])
    delimiter = split_cells(below.text if below is not None else lines[index + 1])
    if not is_separator(delimiter):
        return None
    if head is None or below is None:
        # `---` alone, with no pipe, is a thematic break or a heading's underline.
        if len(delimiter) != len(header) or not holds_cell_boundary(lines[index + 1]):
            return None
        bare = index + 2 if head is not None else 0
        return pipeless_table(lines, index, header, bare)
    for number, found in ((index + 1, head), (index + 2, below)):
        if found.hidden:
            strays.append(Stray(number, hidden_message(found.hidden)))
    if len(delimiter) != len(header):
        strays.append(
            Stray(
                index + 2,
                f"the separator line has {len(delimiter)} cells and the header "
                f"{len(header)}: a renderer shows these lines as text, not as a table",
            )
        )
    rows: list[Row] = []
    cursor = index + 2
    table_indent = indent_columns(lines[index])
    while cursor < len(lines) and not past_table(lines[cursor], table_indent):
        found = table_line(lines[cursor])
        if found is None:
            break
        if found.hidden:
            strays.append(Stray(cursor + 1, hidden_message(found.hidden)))
        rows.append(Row(cursor + 1, split_cells(found.text)))
        cursor += 1
    first = cursor + 1
    while (
        cursor < len(lines)
        and continues_table(lines[cursor])
        and not past_table(lines[cursor], table_indent)
    ):
        strays.append(Stray(cursor + 1, after_table_reason(lines[cursor], first)))
        cursor += 1
    return RawTable(index + 1, header, tuple(rows), piped=True), cursor


@dataclass
class Scanner:
    """What the walk over a file has collected, and the state it carries from line to line."""

    tables: list[RawTable] = field(default_factory=lambda: list[RawTable]())
    strays: list[Stray] = field(default_factory=lambda: list[Stray]())
    nested: list[NestedRun] = field(default_factory=lambda: list[NestedRun]())
    fence: Fence | None = None
    fence_line: int = 0
    region: Region | None = None
    comment_line: int = 0
    may_open_code: bool = True
    html: re.Pattern[str] | None = None  # the end of the HTML block the walk is in

    def in_region(self, number: int, line: str) -> bool:
        """Feed the line to the open region while it goes on; close the region when it ends.
        True when the line was the region's."""
        region = self.region
        if region is None:
            return False
        if region.where == IN_COMMENT:
            # What follows `-->` on its line is no part of the comment, nor a cell of a row in it.
            end = line.find(COMMENT_END)
            region.feed(number, line if end < 0 else line[:end])
            if end >= 0:
                self.close_region()
                self.may_open_code = True
            return True
        if region.goes_on(line):
            opener = region.comment_at(line)
            if opener is None:
                region.feed(number, line)
                return True
            # A comment opened in a list item's content ends the region and runs to its `-->`.
            self.close_region()
            self.open_comment(number, line, opener)
            return True
        self.close_region()
        return False

    def open_region(self, number: int, line: str) -> bool:
        """Open indented code, a block quote or an HTML comment at the line; True when it did."""
        comment = _COMMENT_START.match(line)
        if comment is not None:
            self.open_comment(number, line, comment.end() - len(COMMENT_OPEN))
            return True
        if self.may_open_code and line.strip() and indent_columns(line) >= CODE_INDENT:
            region = Region(IN_CODE, base=indent_columns(line))
            opener = region.comment_at(line)
            if opener is not None:
                self.open_comment(number, line, opener)
                return True
        elif _QUOTE_START.match(line):
            region = Region(IN_QUOTE)
            self.may_open_code = False
        else:
            return False
        region.feed(number, line)
        self.region = region
        return True

    def open_comment(self, number: int, line: str, opener: int) -> None:
        """Open an HTML comment region at the `<!--` that starts at index `opener` of the line.
        It closes on its opening line when the line holds `-->` from the opener's own `--` on,
        as CommonMark reads it: `<!-- a note -->`, and `<!-->` and `<!--->` too."""
        self.region, self.comment_line = Region(IN_COMMENT), number
        start = opener + len(COMMENT_OPEN)
        end = line.find(COMMENT_END, start - 2)  # from the `--` of `<!--`
        self.region.feed(number, line[start : end if end >= 0 else None])
        if end >= 0:
            self.close_region()
            self.may_open_code = True

    def close_region(self) -> None:
        if self.region is not None:
            self.nested += self.region.close()
            self.region = None

    def leave_html(self, line: str) -> bool:
        """Whether the line stands in an HTML block, where a fence-like line opens no fence; the
        block ends on the line that meets its end condition."""
        in_html = self.html is not None
        if self.html is not None and self.html.search(line):
            self.html = None
        return in_html


def scan_tables(lines: Sequence[str]) -> Scan:
    """Every table at the margin, every run of `|` lines nested where the scorer never reads it,
    and every line that breaks the reading.

    A table is a header line and a separator line, then the lines whose first visible character
    is `|`; the lines after it up to a blank line, a block start or a line that opens indented
    code are reported, because a renderer reads them as rows. A fenced block follows CommonMark
    and is skipped; it ends at a line indented less than its opener (the list item holding it
    ended), and a fence-like line in an HTML block opens none. An indented block (after a blank
    line, a heading, a thematic break, a closed fence or comment, or four columns past a table's
    own indentation), a block quote and an HTML comment are regions: their `|` runs are returned
    as `nested`, for the caller to judge against the file's header. A fence or a comment still
    open at the end is returned by its line.
    """
    scan = Scanner()
    index = 0
    while index < len(lines):
        line = lines[index]
        number = index + 1
        index += 1
        if scan.fence is not None:
            step = scan.fence.step(line, 0)
            if step == FENCE_INSIDE:
                continue
            scan.fence = None
            if step == FENCE_CLOSED:
                scan.may_open_code = True
                continue
            # The list item holding the fence ended first: the line is read like any other.
        if scan.in_region(number, line):
            continue
        in_html = scan.leave_html(line)
        if not line.strip():
            scan.may_open_code = True
            continue
        if scan.open_region(number, line):
            continue
        if not in_html:
            opened = fence_opened(line)
            if opened is not None:
                scan.fence = Fence(opened.char, opened.length, 0, indent_columns(line))
                scan.fence_line = number
                continue
            scan.html = html_block_opened(line)
        found = table_at(lines, number - 1, scan.strays)
        if found is None:
            reason = stray_reason(line)
            if reason is not None:
                orphan = table_line(line) is not None
                scan.strays.append(Stray(number, reason, orphan))
            scan.may_open_code = opens_code_after(line)
            continue
        table, index = found
        scan.tables.append(table)
        scan.may_open_code = True
    open_comment = (
        scan.comment_line
        if scan.region is not None and scan.region.where == IN_COMMENT
        else 0
    )
    scan.close_region()
    return Scan(
        tuple(scan.tables),
        tuple(scan.strays),
        tuple(scan.nested),
        scan.fence_line if scan.fence is not None else 0,
        open_comment,
    )


def words(cell: str) -> frozenset[str]:
    """A header cell's words as a reader compares them: a link's target and HTML tags set aside
    and entities decoded, invisible characters dropped, markup and punctuation as spaces, case
    folded, so `**Ref**`, `<b>Ref</b>`, `[Ref](#r)` and `Ref.` all read as `ref`."""
    text = html.unescape(_HTML_TAG.sub(" ", _LINK.sub(r"\1", cell)))
    kept = "".join(
        char
        if char.isalnum()
        else ("" if is_invisible(char) and not char.isspace() else " ")
        for char in text
    )
    return frozenset(kept.casefold().split())


def shared_columns(header: Sequence[str], expected: Sequence[str]) -> int:
    """How many of the expected columns the header holds, in any order: a column counts when its
    words are the expected column's, or hold them, or are part of them (`Ref id` for `Ref`), as a
    renamed column often only gains or drops a qualifier."""
    given = [words(cell) for cell in header]
    held = 0
    for column in expected:
        wanted = words(column)
        if wanted and any(g and (g <= wanted or wanted <= g) for g in given):
            held += 1
    return held


def is_near_miss(header: Sequence[str], expected: Sequence[str]) -> bool:
    """A header that is not the expected one but holds more than half of its columns: its rows
    may be the file's own. One that holds half or fewer (a reasons table such as `| New | Why |`
    beside `| New | Ref |`) is a table of its own."""
    shared = shared_columns(header, expected)
    return tuple(header) != tuple(expected) and 2 * shared > len(expected)


def render_header(header: Sequence[str]) -> str:
    return "| " + " | ".join(header) + " |"


def describe_table(table: RawTable, expected: Sequence[str]) -> str:
    """A table seen in a file with no table of the expected header, for the exit-2 line."""
    notes: list[str] = []
    if not table.piped:
        notes.append(pipeless_note(table))
    if is_near_miss(table.header, expected):
        notes.append(
            f"close to it: {shared_columns(table.header, expected)} of its "
            f"{len(expected)} columns"
        )
    tail = "".join(f", {note}" for note in notes)
    return f"{render_header(table.header)} at line {table.line}{tail}"


def nested_header(run: NestedRun) -> Row | None:
    """The header row of a nested run when its second line is a separator line, else None."""
    if len(run.rows) > 1 and is_separator(run.rows[1].cells):
        return run.rows[0]
    return None


def describe_nested(run: NestedRun, expected: Sequence[str]) -> str | None:
    """A nested table, for the exit-2 line: where it sits, so the reader can move it out."""
    header = nested_header(run)
    if header is None:
        return None
    close = (
        f", close to it: {shared_columns(header.cells, expected)} of its {len(expected)} columns"
        if is_near_miss(header.cells, expected)
        else ""
    )
    return f"{render_header(header.cells)} at line {header.line}, {run.where}{close}"


def nested_problems(
    run: NestedRun, role: str, expected: Sequence[str]
) -> list[tuple[int, str]]:
    """A nested run is never read as the file's table; it fails closed instead. With a separator
    line, its header is a problem when it is or could be the file's (a table of its own stays
    silent); without one, each line with as many cells as the file's header could be one of its
    rows, and is a problem."""
    why, fix_table, fix_row = NESTED_WHY[run.where]
    header = nested_header(run)
    if header is not None:
        exact = header.cells == tuple(expected)
        if not (exact or is_near_miss(header.cells, expected)):
            return []
        how = (
            "is"
            if exact
            else f"holds {shared_columns(header.cells, expected)} of the {len(expected)} "
            "columns of"
        )
        return [
            (
                header.line,
                f"a table {run.where} whose header {how} the {role} header "
                f"{render_header(expected)}: {why}, and the scorer reads only a table at the "
                f"margin, so its rows ({len(run.rows) - 2}) are not read; {fix_table}",
            )
        ]
    return [
        (
            row.line,
            f"a line {run.where} with {len(row.cells)} cells, as many as the {role} header "
            f"{render_header(expected)}: it could be a row of that table, which the scorer "
            f"does not read there; {fix_row}",
        )
        for row in run.rows
        if len(row.cells) == len(expected) and not is_separator(row.cells)
    ]


def headless_header_lines(
    lines: Sequence[str], strays: Sequence[Stray], expected: Sequence[str]
) -> list[int]:
    """The lines in no table that hold the file's header and head their run of `|` lines, with
    no separator line below: a renderer shows them and the rows below as text."""
    found: list[int] = []
    for stray in strays:
        here = table_line(lines[stray.line - 1])
        above = table_line(lines[stray.line - 2]) if stray.line > 1 else None
        if (
            stray.orphan
            and here is not None
            and above is None
            and split_cells(here.text) == tuple(expected)
        ):
            found.append(stray.line)
    return found


def other_table_problem(
    other: RawTable, first: RawTable, role: str, expected: Sequence[str]
) -> str | None:
    """Why a table beside the one read is a problem, or None for a table of its own."""
    exact = other.header == tuple(expected)
    if other.piped and exact:
        return (
            f"a second table with the {role} header (the first is at line {first.line}): its "
            "rows are not read; move them into the first"
        )
    close = is_near_miss(other.header, expected)
    if not other.piped and (exact or close):
        under = (
            f"the {role} header"
            if exact
            else f"a header close to the {role} header {render_header(expected)}"
        )
        if other.bare_separator:
            return (
                f"a table under {under} whose separator line {other.bare_separator} has no "
                "leading |: GitHub renders it, and its rows are not read; start that line with |"
            )
        return (
            f"a table written without leading pipes, under {under}: GitHub renders it, and "
            "its rows are not read; start each of its lines with |"
        )
    if close:
        return (
            f"a table whose header {render_header(other.header)} is close to the {role} "
            f"header {render_header(expected)}: it holds "
            f"{shared_columns(other.header, expected)} of its {len(expected)} columns once "
            "case, spacing, markup, invisible characters and order are set aside, so its rows "
            "may be the file's own and are not read; give it the exact header and merge its "
            "rows, or a header of its own that holds at most half of those columns"
        )
    return None


def read_lines(role: str, path: str, found: Found) -> list[str] | None:
    """The file's lines, or None with the reason recorded: an unreadable input is exit 2."""
    try:
        text = Path(path).read_text(encoding=ENCODING)
    except UnicodeDecodeError as error:
        reason = f"the {role} file is not UTF-8 text ({error})"
    except (OSError, ValueError) as error:
        # OSError: missing, a folder, a symlink loop, a name too long, no permission.
        # ValueError: a path the system cannot name (a NUL byte).
        reason = f"the {role} file cannot be read ({error})"
    else:
        # read_text turns \r\n and a lone \r into \n; split there alone, so a U+2028 in a cell
        # does not shift every later line number away from what grep -n and an editor show.
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        return lines
    found.cannot.append(f"{path}: {reason}")
    note(f"read: {role} {path}: not read")
    return None


def note(text: str) -> None:
    """Print a scan-surface line to standard error, hidden characters escaped as on stdout."""
    print(shown(text), file=sys.stderr)


def read_table(role: str, path: str, found: Found) -> Table | None:
    """The first table of `path` whose header is the role's, or None with the reason recorded."""
    expected = HEADERS[role]
    lines = read_lines(role, path, found)
    if lines is None:
        return None
    scan = scan_tables(lines)
    headless = headless_header_lines(lines, scan.strays, expected)
    unread = unread_reason(scan, role, expected, headless)
    if unread is not None:
        found.cannot.append(f"{path}: {unread}")
        note(f"read: {role} {path}: {len(lines)} lines, not read")
        return None
    raw = next(t for t in scan.tables if t.piped and t.header == expected)
    table = Table(role, path, ())
    # As practice-fit's checker does: a header with no separator line after the table read is a
    # second table (exit 1), reported once at its header; the lines of its run are not repeated.
    orphans = {stray.line for stray in scan.strays if stray.orphan}
    swallowed: set[int] = set()
    for number in headless:
        found.problem(
            table,
            number,
            f"a second table with the {role} header (the first is at line {raw.line}), with "
            "no separator line under it: a renderer shows it and the rows below as text, and "
            "its rows are not read; move them into the first",
        )
        run = number
        while run in orphans:
            swallowed.add(run)
            run += 1
    for stray in scan.strays:
        if stray.line not in swallowed:
            found.problem(table, stray.line, stray.message)
    for other in scan.tables:
        if other is raw:
            continue
        message = other_table_problem(other, raw, role, expected)
        if message is not None:
            found.problem(table, other.line, message)
    for run in scan.nested:
        for number, message in nested_problems(run, role, expected):
            found.problem(table, number, message)
    for number, count in unread_table_lines(lines, scan):
        found.problem(
            table,
            number,
            f"a line with {count} | in no table the scorer read, and outside every closed "
            "fenced block at the margin: a renderer may show it as a row that a fence or a "
            "container read another way hid from the scorer; move it into the table, or put "
            "an example in a fenced block at the margin",
        )
    rows: list[Row] = []
    for row in raw.rows:
        if len(row.cells) == len(expected):
            rows.append(row)
        else:
            found.problem(
                table,
                row.line,
                f"the row has {len(row.cells)} cells; the {role} header has {len(expected)}",
            )
    note(f"read: {role} {path}: {len(lines)} lines, {len(raw.rows)} rows")
    end = raw.rows[-1].line if raw.rows else raw.line + 1
    return Table(role, path, tuple(rows), tuple(lines[end:]), raw.line)


def fenced_at_margin(lines: Sequence[str]) -> set[int]:
    """The lines of every closed fenced block at the margin, its opening and closing lines
    included, read as CommonMark reads a fence with no container around it: whatever the lines
    between hold and however they are indented, only a closing line after at most three spaces
    ends it. No container or HTML block rule of the reading above changes it, so the backstop
    that uses it trusts none of them."""
    inside: set[int] = set()
    fence: Fence | None = None
    start = 0
    for number, line in enumerate(lines, start=1):
        if fence is None:
            fence, start = fence_opened(line), number
        elif fence_closed(line, fence):
            inside.update(range(start, number + 1))
            fence = None
    return inside


def unread_table_lines(lines: Sequence[str], scan: Scan) -> list[tuple[int, int]]:
    """The backstop: each line holding at least two unescaped `|` that the reading placed in no
    table (the file's, another at the margin, with or without leading pipes), no run nested in
    a region and no reported line, and that stands in no closed fenced block at the margin,
    with its count of `|`. A fence or container rule that reads a file otherwise than a renderer
    can hide a table from the reading, and this catches most of them, not every one. These shapes
    are known limits: a fence opened on a list item's marker line
    (`1. ```text`) is seen by neither the reading nor `fenced_at_margin`, so a row after its
    closer can be hidden from both; a fence indented one to three columns outside a list
    item is ended by the reading at a less indented line, so a table inside it is read as
    data, and this does not report it either; a two-column table with no `|` at its line ends
    holds one `|` a line, so in a block quote, or in a list item four or more columns in below a
    blank line, it is neither read nor reported; and a draft that is the file's only table can be
    read as data inside an HTML block other than a comment, in a fence with no blank line between
    it and a line above that is only a tag, or in a fence or a comment opened four or more
    columns in or on a list item's marker line."""
    placed = fenced_at_margin(lines)
    for table in scan.tables:
        placed.update((table.line, table.line + 1))
        placed.update(row.line for row in table.rows)
    placed.update(stray.line for stray in scan.strays)
    placed.update(row.line for run in scan.nested for row in run.rows)
    found: list[tuple[int, int]] = []
    for number, line in enumerate(lines, start=1):
        count = len(_CELL_BOUNDARY.findall(line))
        if number not in placed and count >= TABLE_SHAPED:
            found.append((number, count))
    return found


def unread_reason(
    scan: Scan, role: str, expected: Sequence[str], headless: list[int]
) -> str | None:
    """Why the file cannot be read as the role's table, or None: a fence or a comment never
    closed hides every line after it; the file's first line with the exact header has no
    separator line under it (practice-fit's checker reads it so); or no table of the exact
    header stands at the margin (the reason names every table seen, and where a nested one
    sits). `headless` holds the lines with the header and no separator line."""
    if scan.open_fence:
        return (
            f"a fence opened at line {scan.open_fence} is never closed: the lines after it "
            "are not read"
        )
    if scan.open_comment:
        return (
            f"an HTML comment opened at line {scan.open_comment} is never closed: the lines "
            "after it render as nothing and are not read"
        )
    first = min(
        (t.line for t in scan.tables if t.piped and t.header == tuple(expected)),
        default=None,
    )
    early = [number for number in headless if first is None or number < first]
    if early:
        return (
            f"the {role} header at line {early[0]} has no separator line under it: a renderer "
            "shows it and the rows below as text, which nothing reads; add the separator line"
        )
    if first is not None:
        return None
    seen = [describe_table(t, expected) for t in scan.tables]
    seen += [
        described
        for run in scan.nested
        if (described := describe_nested(run, expected)) is not None
    ]
    return (
        f"no table with the {role} header {render_header(expected)} at the margin, outside "
        f"fenced code (tables seen: {'; '.join(seen) or 'none'})"
    )


def index_ids(table: Table, column: str, found: Found) -> dict[str, Row]:
    """The table's rows by their first cell, the id; an empty or repeated id is a problem."""
    ids: dict[str, Row] = {}
    for row in table.rows:
        ident = row.cells[0]
        if not ident:
            found.problem(table, row.line, f"empty {column} id")
            continue
        first = ids.get(ident)
        if first is not None:
            found.problem(
                table,
                row.line,
                f"duplicate {column} id {ident}, first at line {first.line}",
            )
            continue
        ids[ident] = row
    return ids


# --- the three parts of a score -----------------------------------------------------------------


@dataclass(frozen=True)
class Reference:
    ids: frozenset[str]
    # id -> yes, no or rejected, for the rows whose value is in the vocabulary
    confirmed: dict[str, str]
    rows: int


def read_reference(table: Table, found: Found) -> Reference:
    rows = index_ids(table, COLUMN_REF, found)
    confirmed: dict[str, str] = {}
    for ident, row in rows.items():
        if LIST_SEPARATOR in ident:
            found.problem(
                table,
                row.line,
                f"Ref id {ident} holds a comma, which a mapping list splits",
            )
        if ident == NONE_MARK:
            found.problem(table, row.line, "Ref id - is the mapping's mark for none")
        value = row.cells[2]
        if value not in CONFIRMED_VALUES:
            found.problem(
                table,
                row.line,
                f"Confirmed `{value}` of {ident} is not one of {', '.join(CONFIRMED_VALUES)}",
            )
            continue
        confirmed[ident] = value
    return Reference(frozenset(rows), confirmed, len(table.rows))


@dataclass(frozen=True)
class Mapping:
    matched: dict[str, tuple[str, ...]]  # new id -> the reference ids it covers
    new_only: tuple[str, ...]

    @property
    def covered(self) -> set[str]:
        """The reference ids that some new finding covers."""
        return {ref for refs in self.matched.values() for ref in refs}


def read_new(table: Table, found: Found) -> dict[str, Row]:
    rows = index_ids(table, COLUMN_NEW, found)
    if CONTROL in rows:
        found.problem(
            table,
            rows[CONTROL].line,
            f"New id {CONTROL} is the key's mark for the control",
        )
    return rows


def read_ref_list(
    table: Table, row: Row, reference: Reference, found: Found
) -> list[str]:
    """The known reference ids of one mapping row's Ref list."""
    new_id = row.cells[0]
    refs: list[str] = []
    for piece in row.cells[1].split(LIST_SEPARATOR):
        ref = piece.strip()
        if not ref:
            found.problem(table, row.line, f"an empty id in the Ref list of {new_id}")
        elif ref == NONE_MARK:
            found.problem(
                table,
                row.line,
                f"- among the ids of {new_id}: it stands alone for none",
            )
        elif ref in refs:
            found.problem(
                table, row.line, f"Ref id {ref} twice in the list of {new_id}"
            )
        elif ref not in reference.ids:
            found.problem(
                table,
                row.line,
                f"unknown Ref id {ref} in the list of {new_id}: "
                "the reference list does not hold it",
            )
        else:
            refs.append(ref)
    return refs


def read_mapping(
    table: Table,
    new_table: Table,
    new_rows: dict[str, Row],
    reference: Reference,
    found: Found,
) -> Mapping:
    rows = index_ids(table, COLUMN_NEW, found)
    matched: dict[str, tuple[str, ...]] = {}
    new_only: list[str] = []
    for new_id, row in rows.items():
        cell = row.cells[1]
        if new_id not in new_rows:
            found.problem(
                table,
                row.line,
                f"unknown New id {new_id}: the new findings list does not hold it",
            )
        elif cell == NONE_MARK:
            new_only.append(new_id)
        elif not cell:
            found.problem(
                table, row.line, f"empty Ref cell for {new_id}: write - for none"
            )
        else:
            refs = read_ref_list(table, row, reference, found)
            if refs:
                matched[new_id] = tuple(refs)
    for new_id, row in new_rows.items():
        if new_id not in rows:
            found.problem(
                new_table, row.line, f"New id {new_id} is missing from the mapping"
            )
    return Mapping(matched, tuple(new_only))


@dataclass(frozen=True)
class Judging:
    verdicts: dict[str, str]  # new-only id -> valid, invalid or unsure
    control: str
    void: str  # why precision cannot be measured, or "" when the control holds
    # The judged items with no reason line below the judgments table: precision is void, since
    # the judge was not shown to have tested each claim.
    unreasoned: tuple[str, ...] = ()

    @property
    def control_holds(self) -> bool:
        return not self.void

    @property
    def counts(self) -> bool:
        """Whether precision and the bound may be computed from these verdicts."""
        return self.control_holds and not self.unreasoned


def read_key(
    table: Table,
    new_rows: dict[str, Row],
    mapping: Mapping,
    found: Found,
) -> tuple[dict[str, Row], dict[str, str], list[str]]:
    """The key's rows by item, the sheet items that name a new-only finding, the control items."""
    rows = index_ids(table, COLUMN_ITEM, found)
    item_to_new: dict[str, str] = {}
    first_line: dict[str, int] = {}
    controls: list[str] = []
    for item, row in rows.items():
        target = row.cells[1]
        if target == CONTROL:
            if controls:
                first = rows[controls[0]].line
                found.problem(
                    table,
                    row.line,
                    f"a second CONTROL row (first at line {first}); the key holds exactly one",
                )
            controls.append(item)
        elif target not in new_rows:
            found.problem(
                table,
                row.line,
                f"unknown New id {target} for item {item}: "
                "the new findings list does not hold it",
            )
        elif target not in mapping.new_only:
            # A finding the mapping left unread (no row, or a faulty one) is named there already.
            if target not in mapping.matched:
                continue
            found.problem(
                table,
                row.line,
                f"item {item} names {target}, which is not new-only in the mapping "
                "(Ref -); the judging sheet holds new-only findings and the control",
            )
        elif target in first_line:
            found.problem(
                table,
                row.line,
                f"New id {target} named twice in the key, first at line {first_line[target]}",
            )
        else:
            first_line[target] = row.line
            item_to_new[item] = target
    return rows, item_to_new, controls


def read_judging(
    key: Table,
    judgments: Table,
    new_rows: dict[str, Row],
    mapping: Mapping,
    found: Found,
) -> Judging:
    key_rows, item_to_new, controls = read_key(key, new_rows, mapping, found)
    judged_rows = index_ids(judgments, COLUMN_ITEM, found)
    verdict_of: dict[str, str] = {}
    for item, row in judged_rows.items():
        verdict = row.cells[1]
        if item not in key_rows:
            found.problem(
                judgments, row.line, f"unknown Item {item}: the key does not hold it"
            )
        elif verdict not in VERDICT_VALUES:
            found.problem(
                judgments,
                row.line,
                f"Verdict `{verdict}` of {item} is not one of {', '.join(VERDICT_VALUES)}",
            )
        else:
            verdict_of[item] = verdict
    verdicts = {
        new_id: verdict_of[item]
        for item, new_id in item_to_new.items()
        if item in verdict_of
    }
    # No problem names an item whose row was not read, lost on the way or never judged, so this
    # does. An item whose row was read with a faulty verdict is named by a problem already.
    rowless = [
        f"{item} ({new_id})"
        for item, new_id in item_to_new.items()
        if item not in judged_rows
    ]
    if rowless:
        found.report_only.append(
            f"key items with no judgments row read: {', '.join(rowless)}"
        )
    reasoned = reasoned_items(judgments.below)
    unreasoned = tuple(item for item in verdict_of if seen_label(item) not in reasoned)
    if unreasoned:
        found.cannot.append(
            f"{judgments.path}: no reason line for {', '.join(unreasoned)} below the "
            "judgments table (one line `<Item>: <reason>` per judged item, the planted one "
            "among them), so the judge was not shown to have tested each claim: precision "
            "is void; send the file back to the judge for them"
        )
    if not controls:
        void = "the key holds no CONTROL row, so no planted false finding was judged"
        found.cannot.append(f"{void}: precision is void")
        return Judging(
            verdicts, "missing (no CONTROL row in the key)", void, unreasoned
        )
    states = [verdict_of.get(item) for item in controls]
    if any(state is None for state in states):
        void = "the control was not judged, so the judge was not shown able to reject"
        found.cannot.append(f"{void}: precision is void")
        return Judging(verdicts, "not judged", void, unreasoned)
    failed = [state for state in states if state != VERDICT_INVALID]
    if failed:
        void = f"the control failed: the judge marked the planted false finding {failed[0]}"
        found.cannot.append(
            f"{void}: precision is void; judge again with another judge"
        )
        return Judging(verdicts, f"failed (judged {failed[0]})", void, unreasoned)
    return Judging(verdicts, f"refuted (judged {VERDICT_INVALID})", "", unreasoned)


def seen_label(text: str) -> str:
    """An item label as a reader sees it: the characters a reader does not see dropped, and the
    emphasis or code marks around it."""
    return "".join(char for char in text if not is_invisible(char)).strip(LABEL_MARKS)


def rendered_lines(lines: Sequence[str]) -> list[str]:
    """The lines a reader of the rendered file sees as text: none inside a fenced block or an
    HTML comment, nor the lines that open and close them. A known limit: it sees either only where
    it opens first on its line, at most three columns in, so a reason line in any other counts."""
    shown: list[str] = []
    fence: Fence | None = None
    in_comment = False
    for line in lines:
        if in_comment:
            in_comment = COMMENT_END not in line
            continue
        if fence is not None:
            step = fence.step(line, 0)
            if step == FENCE_INSIDE:
                continue
            fence = None
            if step == FENCE_CLOSED:
                continue
        comment = _COMMENT_START.match(line)
        if comment is not None:
            in_comment = COMMENT_END not in line[comment.end() - 2 :]
            continue
        opened = fence_opened(line)
        if opened is not None:
            fence = Fence(opened.char, opened.length, 0, indent_columns(line))
            continue
        shown.append(line)
    return shown


def reasoned_items(below: Sequence[str]) -> frozenset[str]:
    """The item labels that a line below the judgments table gives a reason for: the judge's
    form `<Item>: <reason>`, alone or as a list item, with a reason a reader can see, on a line
    the rendered file shows (outside a fenced block and an HTML comment)."""
    labels: set[str] = set()
    for line in rendered_lines(below):
        match = _REASON_LINE.fullmatch(line)
        if match is None:
            continue
        reason = match.group("reason")
        if visible_start(reason) < len(reason):
            labels.add(seen_label(match.group("item")))
    return frozenset(labels)


# --- the figures --------------------------------------------------------------------------------


def recall_line(label: str, items: list[str], covered: set[str], marked: str) -> str:
    if not items:
        return f"recall over {label}: not computable (0 items marked {marked})"
    missed = [item for item in items if item not in covered]
    tail = f" (missed: {', '.join(missed)})" if missed else ""
    return f"recall over {label}: {len(items) - len(missed)} of {len(items)}{tail}"


def precision_line(judging: Judging | None, new_count: int) -> str:
    if new_count == 0:
        # Said outright: an empty list may be a run that found nothing or a new.md never filled.
        return "precision: not computed (0 new findings)"
    if judging is None:
        return "precision: not judged (no --judgments and --key given)"
    if not judging.control_holds:
        return f"precision: cannot be measured: {judging.void}"
    if judging.unreasoned:
        return "precision: not computed (missing reasons)"
    verdicts = list(judging.verdicts.values())
    valid = verdicts.count(VERDICT_VALID)
    invalid = verdicts.count(VERDICT_INVALID)
    unsure = verdicts.count(VERDICT_UNSURE)
    if valid + invalid == 0:
        return (
            "precision: not computable (0 new-only findings judged valid or invalid); "
            f"unsure: {unsure}"
        )
    return (
        f"precision over judged new-only: {valid} of {valid + invalid} "
        f"(valid of valid+invalid); unsure: {unsure}"
    )


def bound_line(n1: int, m: int, judging: Judging | None, unjudged: int) -> str:
    """The Lincoln-Petersen estimate n1 x n2 / m of the whole pool from two runs, rounded.

    Only when every new-only finding is judged valid or invalid: an unjudged or an unsure one
    would weigh as an invalid one in n2, and the estimate would read as a smaller pool than the
    runs drew from. The two counts it prints are disjoint: `unjudged` is the same count as on
    the new-findings line (no verdict at all), `unsure` the findings judged unsure.
    """
    if judging is None:
        return f"{BOUND_LABEL}: not computable (no judgments)"
    if not judging.counts:
        return f"{BOUND_LABEL}: not computable (precision cannot be measured)"
    if m == 0:
        return f"{BOUND_LABEL}: not computable (0 reference items matched)"
    unsure = list(judging.verdicts.values()).count(VERDICT_UNSURE)
    if unjudged or unsure:
        tail = f", {unsure} unsure" if unsure else ""
        return f"{BOUND_LABEL}: not computed ({unjudged} unjudged{tail})"
    n2 = m + list(judging.verdicts.values()).count(VERDICT_VALID)
    estimate = (2 * n1 * n2 + m) // (2 * m)  # n1 x n2 / m, rounded half up
    return f"{BOUND_LABEL}: n1 x n2 / m = {n1} x {n2} / {m} = {n1 * n2}/{m}, about {estimate}"


def check_measurable(
    reference: Reference,
    marked_yes: list[str],
    marked_either: list[str],
    judging: Judging | None,
    found: Found,
) -> None:
    """Record each figure that was asked for and cannot be measured: never a pass."""
    if not marked_either:
        found.cannot.append(
            f"the reference list holds 0 items marked yes or no ({reference.rows} items "
            "in all), so recall cannot be measured"
        )
    elif not marked_yes:
        found.cannot.append(
            f"the reference list holds 0 items marked yes ({len(marked_either)} marked "
            "no), so the headline, recall over yes, cannot be measured"
        )
    if judging is None or not judging.control_holds:
        return
    verdicts = list(judging.verdicts.values())
    if verdicts.count(VERDICT_VALID) + verdicts.count(VERDICT_INVALID) == 0:
        found.cannot.append(
            "0 new-only findings were judged valid or invalid, so precision cannot be "
            "measured (with no new-only finding to judge, score without --judgments and --key)"
        )


def figures(
    reference: Reference,
    new_count: int,
    mapping: Mapping,
    judging: Judging | None,
    found: Found,
) -> list[str]:
    covered = mapping.covered
    marked_yes = [i for i, v in reference.confirmed.items() if v == CONFIRMED_YES]
    marked_either = [
        i for i, v in reference.confirmed.items() if v in (CONFIRMED_YES, CONFIRMED_NO)
    ]
    rejected = [i for i, v in reference.confirmed.items() if v == CONFIRMED_REJECTED]
    check_measurable(reference, marked_yes, marked_either, judging, found)
    matched_rejected = [item for item in rejected if item in covered]
    rejected_tail = f" ({', '.join(matched_rejected)})" if matched_rejected else ""
    judged = len(judging.verdicts) if judging is not None else 0
    unjudged = len(mapping.new_only) - judged
    m = sum(1 for item in marked_either if item in covered)
    return [
        recall_line("yes", marked_yes, covered, "yes"),
        recall_line("yes and no", marked_either, covered, "yes or no"),
        f"rejected items matched: {len(matched_rejected)} of {len(rejected)}{rejected_tail}",
        f"new findings: {new_count}; matched: {len(mapping.matched)}; "
        f"new-only: {len(mapping.new_only)}; judged: {judged}; "
        f"unjudged: {unjudged}",
        precision_line(judging, new_count),
        f"control: {judging.control}"
        if judging is not None
        else "control: not run (no judgments)",
        bound_line(len(marked_either), m, judging, unjudged),
    ]


# --- recall over the items a run could reach ----------------------------------------------------


def inputs_beside(reference: str) -> str | None:
    """The path of `inputs.md` in the reference list's folder, or None with no such entry. A
    folder of that name or a link to nothing counts as there: it is read, and fails closed."""
    path = Path(reference).parent / INPUTS_FILE
    return str(path) if path.is_symlink() or path.exists() else None


def read_inputs(table: Table, reference: Reference, found: Found) -> set[str]:
    """The items marked yes that the file lists, each with an input named. A row with a problem
    leaves out no item: until it is repaired, its item counts as one the run could reach. Of a
    repeated id the first row counts."""
    # One cause, one problem: rows lost to another problem of this file are named there.
    if not table.rows and all(p.path != table.path for p in found.problems):
        found.problem(
            table,
            table.line,
            f"the {ROLE_INPUTS} table holds no row: take the file out of the folder, or "
            "restore its rows as scoring.md, section 1, says",
        )
    listed: set[str] = set()
    for ref, row in index_ids(table, COLUMN_REF, found).items():
        marked = reference.confirmed.get(ref)
        given = row.cells[1]
        if ref not in reference.ids:
            found.problem(
                table,
                row.line,
                f"unknown Ref id {ref}: the reference list does not hold it (one id a row)",
            )
        elif marked is None:
            continue  # the reference list's own problem names its Confirmed value
        elif marked != CONFIRMED_YES:
            found.problem(
                table,
                row.line,
                f"Ref id {ref} is marked {marked} in the reference list: only an item marked "
                f"{CONFIRMED_YES} is listed here",
            )
        elif given == NONE_MARK or visible_start(given) == len(given):
            found.problem(
                table,
                row.line,
                f"no input named for {ref}: take the row out, or name the "
                "input as scoring.md, section 1, says",
            )
        else:
            listed.add(ref)
    return listed


def reachable_line(
    table: Table | None, reference: Reference, mapping: Mapping, found: Found
) -> str:
    """Recall over the items marked yes that the file does not list, or why there is none. The
    file is written before the run (scoring.md, section 1), so what the run found moves no item
    in or out: a listed item it found anyway is named, and counts in the headline only."""
    if table is None:
        return f"{REACHABLE_LABEL}: not computed ({INPUTS_FILE} could not be read)"
    listed = read_inputs(table, reference, found)
    marked = [i for i, v in reference.confirmed.items() if v == CONFIRMED_YES]
    left_out = [item for item in marked if item in listed]
    reachable = [item for item in marked if item not in listed]
    anyway = [item for item in left_out if item in mapping.covered]
    tail = f"left out: {', '.join(left_out) or 'none'}"
    if anyway:
        tail += f"; found anyway, not counted here: {', '.join(anyway)}"
    if not reachable:
        if left_out:
            found.cannot.append(
                f"{table.path}: it lists every item marked {CONFIRMED_YES}, so recall over "
                "the reachable ones cannot be measured"
            )
        return f"{REACHABLE_LABEL}: not computable (0 reachable items; {tail})"
    hits = sum(1 for item in reachable if item in mapping.covered)
    return f"{REACHABLE_LABEL}: {hits} of {len(reachable)} ({tail})"


# --- the command --------------------------------------------------------------------------------


class _Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the
    last value silently, so a second --new would decide, unseen, which list is scored."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"{option_string} is given twice")
        setattr(namespace, self.dest, values)


def parse_args(argv: Sequence[str] | None) -> Arguments:
    parser = argparse.ArgumentParser(
        prog="score_rescan.py",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--reference", required=True, metavar="FILE", action=_Once)
    parser.add_argument("--new", required=True, metavar="FILE", action=_Once)
    parser.add_argument("--mapping", required=True, metavar="FILE", action=_Once)
    parser.add_argument("--judgments", metavar="FILE", action=_Once)
    parser.add_argument("--key", metavar="FILE", action=_Once)
    parsed = parser.parse_args(argv)
    judgments: str | None = parsed.judgments
    key: str | None = parsed.key
    if (judgments is None) != (key is None):
        parser.error(
            "--judgments and --key go together: give both or neither; with one alone, "
            "precision and the control cannot be measured"
        )
    return Arguments(parsed.reference, parsed.new, parsed.mapping, judgments, key)


UNREAD_JUDGING = Judging(
    {},
    "not read (the judgments or the key could not be read)",
    "the judgments or the key could not be read",
)


def relative_paths(args: Arguments) -> list[tuple[str, str]]:
    """Each path argument that is not absolute, as (option, value); `.`, an empty name and a
    leading `~` are relative too."""
    given = (
        ("--reference", args.reference),
        ("--new", args.new),
        ("--mapping", args.mapping),
        ("--judgments", args.judgments),
        ("--key", args.key),
    )
    return [
        (option, value)
        for option, value in given
        if value is not None and not Path(value).is_absolute()
    ]


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    # The printed line moves into the skill's folder first: a relative name would be read there,
    # another file or none, and `.` would be the skill itself. Nothing is read.
    relative = relative_paths(args)
    if relative:
        for option, value in relative:
            say(
                f"cannot measure: {option} is not an absolute path ({value!r}): give every "
                "path whole; the printed line runs in the skill's folder"
            )
        say("problems: not checked (a path was relative)")
        return EXIT_CANNOT_MEASURE
    try:
        return score(args)
    except Exception as error:
        # A guard never fails open: an input nobody foresaw is exit 2 with its reason, never a
        # traceback, whose exit 1 would read as "problems" and print figures nobody checked.
        say(f"cannot measure: the scorer stopped on {type(error).__name__}: {error}")
        say("problems: not checked (the scorer stopped)")
        return EXIT_CANNOT_MEASURE


def say(text: str) -> None:
    """Print a line to standard output with the characters a reader does not see escaped."""
    print(shown(text))


def score(args: Arguments) -> int:
    """Read the input files, print the figures, the cannot-measure reasons and the problems."""
    found = Found()
    reference_table = read_table(ROLE_REFERENCE, args.reference, found)
    new_table = read_table(ROLE_NEW, args.new, found)
    mapping_table = read_table(ROLE_MAPPING, args.mapping, found)
    judgments_table = (
        read_table(ROLE_JUDGMENTS, args.judgments, found)
        if args.judgments is not None
        else None
    )
    key_table = read_table(ROLE_KEY, args.key, found) if args.key is not None else None
    if reference_table is None or new_table is None or mapping_table is None:
        for reason in found.cannot:
            say(f"cannot measure: {reason}")
        say("problems: not checked (an input could not be read)")
        return EXIT_CANNOT_MEASURE
    reference = read_reference(reference_table, found)
    new_rows = read_new(new_table, found)
    if not new_rows:
        # A run that found nothing and a new.md never filled read the same: never a pass.
        found.cannot.append(
            f"{new_table.path}: the new findings list holds no row, so a recall of 0 cannot "
            "be told from a list never filled; fill it from the plan's Suggestions table, or "
            "say in score.md that the run found nothing"
        )
    mapping = read_mapping(mapping_table, new_table, new_rows, reference, found)
    judging: Judging | None = None
    if key_table is not None and judgments_table is not None:
        judging = read_judging(key_table, judgments_table, new_rows, mapping, found)
    elif args.judgments is not None:
        # Asked for and not read: recall and the counts still stand, precision is void.
        judging = UNREAD_JUDGING
    lines = figures(reference, len(new_rows), mapping, judging, found)
    inputs_path = inputs_beside(args.reference)
    if inputs_path is not None:
        inputs_table = read_table(ROLE_INPUTS, inputs_path, found)
        # Right below the headline, which it never replaces.
        lines.insert(1, reachable_line(inputs_table, reference, mapping, found))
    if found.problems:
        say(f"figures provisional: {len(found.problems)} problems below")
    for line in (*lines, *found.report_only):
        say(line)
    for reason in found.cannot:
        say(f"cannot measure: {reason}")
    say(f"problems: {len(found.problems)}")
    for problem in sorted(found.problems, key=lambda p: (p.path, p.line)):
        say(problem.render())
    if found.cannot:
        return EXIT_CANNOT_MEASURE
    return EXIT_PROBLEMS if found.problems else EXIT_CLEAN


def _utf8_streams() -> None:
    """Print ids and paths as UTF-8 on every platform, Windows' code pages included."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


if __name__ == "__main__":
    _utf8_streams()
    sys.exit(main())
