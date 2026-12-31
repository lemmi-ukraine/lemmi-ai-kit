"""The tables a multi-service spec carries, read once for every check.

`spec-check`, `brief-check` and `service-index` read the same documents: a design's three
fixed-heading sections, `tasks.md`'s four task bullets and two plan tables, a brief's
`## Service` block and the team map. This module is the one parse they share, so a cell
means one thing to every check. Three rules hold throughout:

1. **Every parsed element keeps its line**, because a finding names the line of the element it
   is about (a node its Services row, a task its heading).
2. **Cannot-measure is never a pass.** A missing required column, a cell that breaks its
   column's grammar, or a task block without one of its four bullets raises
   `CouldNotMeasure` naming the file, the line and what is missing. Nothing
   here returns an empty result for an input it could not read. Where a broken cell is a
   finding rather than an unreadable input (empty or partial migration steps, an empty
   contract test on a changed contract), the reader returns the value as written and leaves
   the verdict to the check.
3. **Fenced lines are never content.** A heading, table or bullet inside a code block is an
   example, so the readers skip every line of one. A block closes only on a fence line of its
   own character, at least as long as the line that opened it and with nothing after it
   (`_fence_spans`), so a longer fence may hold an example that itself holds a block. A block
   that never closes would hide every line below it: `read_document` refuses it in every
   Markdown document.

Values in one cell are separated by commas, spaces around them ignored, and the empty token
is `-` in the team map and the design's tables and `none` in `tasks.md` and a brief's
predecessor bullets. Mermaid blocks come back as `Fence` objects; `mermaid.py` reads
them. Standard library only.
"""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal

# A value holding one of these is never printed: the line says only where it is.
UNPRINTABLE_RE = re.compile(r"[\x00-\x1f\x7f]")


def shown(path: Path, root: Path) -> str:
    """`path` relative to `root`, POSIX style, read lexically: a link is never followed to
    name a file, so a printed path is where the file sits (a brief that resolves outside is
    printed where it sits). A path outside `root` prints as its bare name.

    Every path a check prints goes through this one rule, because resolving a path to print
    it can fail on a link loop and names a linked file by where it leads."""
    try:
        relative = Path(os.path.abspath(path)).relative_to(os.path.abspath(root))
    except ValueError:
        return path.name
    return relative.as_posix()


class CouldNotMeasure(Exception):
    """An input a check needs is missing or cannot be read to its grammar: exit 2, never a pass.

    `path` and `line` locate it; `line` is None when no single line is at fault, as for an
    absent file or a missing section. `what` says what is missing or broken, and quotes no
    file content beyond ids, names and paths. `paths` names every file involved,
    `path` first, for one error about several (two team maps, every file searched for one).
    """

    path: Path
    line: int | None
    what: str
    paths: tuple[Path, ...]

    def __init__(
        self, path: Path, line: int | None, what: str, paths: Sequence[Path] = ()
    ) -> None:
        super().__init__(what)
        self.path = path
        self.line = line
        self.what = what
        self.paths = tuple(paths) or (path,)

    def render(self, root: Path) -> str:
        """`<file>[:<line>]: could not measure: <what>`, the file named where it sits under
        `root` (`shown`). A `what` holding a control character may quote a file value, so
        it prints as `unprintable value` and nothing of it is echoed."""
        where = shown(self.path, root)
        if self.line is not None:
            where = f"{where}:{self.line}"
        what = "unprintable value" if UNPRINTABLE_RE.search(self.what) else self.what
        return f"{where}: could not measure: {what}"


# --- documents ------------------------------------------------------------------------------


@dataclass(frozen=True)
class SourceLine:
    """One line of a document, numbered from 1 as an editor numbers it."""

    number: int
    text: str
    fenced: bool  # inside a fenced code block, the fence lines included


@dataclass(frozen=True)
class Document:
    path: Path
    lines: tuple[SourceLine, ...]


def split_lines(text: str) -> list[str]:
    """`text` as an editor numbers it: CRLF, CR and LF each end one line."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and not lines[-1]:
        lines.pop()
    return lines


# A fence line: any indentation, three or more backticks or tildes, then the rest of the line.
# Backticks with another one further on are inline code, as CommonMark says.
FENCE_LINE_RE = re.compile(r"\s*(?P<run>`{3,}+(?!.*`)|~{3,})(?P<rest>.*)")


def _fence_line(text: str) -> tuple[str, str] | None:
    """A fence line's run of backticks or tildes and the text after it, stripped; None for a
    line that is no fence line."""
    match = FENCE_LINE_RE.fullmatch(text)
    return None if match is None else (match["run"], match["rest"].strip())


def _reaches(run: str, opening: str) -> bool:
    """Whether a fence line's run is of the opening fence's character and at least as long."""
    return run[0] == opening[0] and len(run) >= len(opening)


def _fence_spans(texts: Sequence[str]) -> list[tuple[int, int | None]]:
    """The fenced blocks among `texts`: each one's opening index and its closing index, None
    for a block that runs to the end.

    A fence line opens a block. As in CommonMark, the block closes only on a fence line of the
    same character, at least as long as the opening one and with nothing after it; every other
    fence line inside it is the block's own text. So four backticks around an example that
    holds a three-backtick block, or tildes around one, are one block.

    This is the spec readers' own reading of a fence. The ledger lints toggle on every fence
    line (`checks.fence_mask`), which would cut such an example in two.
    """
    spans: list[tuple[int, int | None]] = []
    opened: tuple[int, str] | None = None  # the open block's index and its fence run
    for index, text in enumerate(texts):
        fence = _fence_line(text)
        if fence is None:
            continue
        run, rest = fence
        if opened is None:
            opened = (index, run)
        elif _reaches(run, opened[1]) and not rest:
            spans.append((opened[0], index))
            opened = None
    if opened is not None:
        spans.append((opened[0], None))
    return spans


def parse_document(path: Path, text: str) -> Document:
    """`text` as the document at `path`, every line numbered and marked fenced or not."""
    raw = split_lines(text)
    fenced = [False] * len(raw)
    for first, last in _fence_spans(raw):
        for index in range(first, len(raw) if last is None else last + 1):
            fenced[index] = True
    numbered = (
        SourceLine(number, line, mark)
        for number, (line, mark) in enumerate(zip(raw, fenced, strict=True), start=1)
    )
    return Document(path, tuple(numbered))


BYTE_ORDER_MARK = b"\xef\xbb\xbf"


def _line_after(text: str) -> int:
    """The number of the line a position just after `text` falls on, as an editor numbers it."""
    return text.replace("\r\n", "\n").replace("\r", "\n").count("\n") + 1


def _first_fault(body: bytes) -> tuple[int, str] | None:
    """The offset of the first byte of `body` that is not UTF-8 text, and what is wrong with it:
    a byte that is no UTF-8, or a NUL, which UTF-16 text holds between its characters."""
    faults: list[tuple[int, str]] = []
    nul = body.find(b"\0")
    if nul >= 0:
        faults.append((nul, "the file holds a NUL character, so it is not UTF-8 text"))
    try:
        body.decode("utf-8")
    except UnicodeDecodeError as error:
        faults.append((error.start, "the file is not UTF-8 text"))
    return min(faults, default=None)


def read_document(
    path: Path, opened: Path | None = None, *, markdown: bool = True
) -> Document:
    """The document at `path`; could not measure when it is absent, unreadable or not UTF-8.

    `opened` is the path to read when that is not `path` itself: the one the workspace guard
    returned, which is the only path that may be opened. `path` still names the document in
    every error and every line, where the file sits.

    The text is decoded strictly, a leading byte order mark dropped. A file in another
    encoding (UTF-16, which Windows PowerShell writes by default) would otherwise read as
    another text or as no text at all, and the check would pass over what it never read: the
    error names the first line that holds a byte that is not UTF-8 text.

    A Markdown document, which every document of a spec is, is also could not measure when it
    holds a code block the readers cannot close (`_refuse_open_fences`): the block would hide
    the lines below it from every reader. This is the one place every reader passes, so the
    refusal holds for a design, `tasks.md`, a brief, a flow document and an `AGENTS.md` alike.
    A caller passes `markdown=False` for a file in which a fence line means nothing:
    `service-index` reads YAML, JSON, `.proto`, GraphQL and make files through this function.
    """
    try:
        data = (path if opened is None else opened).read_bytes()
    except FileNotFoundError:
        raise CouldNotMeasure(path, None, "the file is absent") from None
    except OSError as error:
        raise CouldNotMeasure(
            path, None, f"the file could not be read ({type(error).__name__})"
        ) from None
    return document_of(path, data, markdown=markdown)


def document_of(path: Path, data: bytes, *, markdown: bool = True) -> Document:
    """The document whose bytes are `data`, as `read_document` reads the file at `path`: the one
    text rule for a file on the disk and for a file that git holds in a commit."""
    body = data.removeprefix(BYTE_ORDER_MARK)
    fault = _first_fault(body)
    if fault is not None:
        offset, what = fault
        before = body[:offset].decode("utf-8", errors="replace")
        raise CouldNotMeasure(path, _line_after(before), what)
    document = parse_document(path, body.decode("utf-8"))
    if markdown:
        _refuse_open_fences(document)
    return document


# The title is empty or starts and ends with a character that is no space or tab, so the
# pattern never rescans a run of spaces from each of its positions (quadratic on a long one).
HEADING_RE = re.compile(r"(#{1,6})[ \t]+((?:[^ \t](?:.*[^ \t])?)?)[ \t]*")


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    line: int


@dataclass(frozen=True)
class Section:
    """A heading and its lines, up to the next heading of its level or above."""

    heading: Heading
    lines: tuple[SourceLine, ...]


def _heading(line: SourceLine) -> Heading | None:
    if line.fenced:
        return None
    match = HEADING_RE.fullmatch(line.text)
    if match is None:
        return None
    return Heading(len(match[1]), match[2], line.number)


def sections(lines: Sequence[SourceLine], level: int) -> tuple[Section, ...]:
    """Every heading of exactly `level` among `lines`, each with the lines it holds."""
    marks = [
        (index, heading)
        for index, line in enumerate(lines)
        if (heading := _heading(line))
    ]
    found: list[Section] = []
    for position, (index, heading) in enumerate(marks):
        if heading.level != level:
            continue
        end = next(
            (later for later, other in marks[position + 1 :] if other.level <= level),
            len(lines),
        )
        found.append(Section(heading, tuple(lines[index + 1 : end])))
    return tuple(found)


def find_section(
    path: Path,
    lines: Sequence[SourceLine],
    matches: str | Callable[[str], bool],
    level: int = 2,
) -> Section | None:
    """The one section whose heading text is `matches` (or satisfies it); None when there is
    none. Two are could not measure: no check reads one copy and ignores the other."""

    def wanted(text: str) -> bool:
        return matches(text) if callable(matches) else text == matches

    found = [
        section for section in sections(lines, level) if wanted(section.heading.text)
    ]
    if len(found) > 1:
        first, second = found[0].heading, found[1].heading
        raise CouldNotMeasure(
            path,
            second.line,
            f"a second `{second.text}` heading; the first is at line {first.line}",
        )
    return found[0] if found else None


FENCE_INFO_RE = re.compile(r"\s*(?:`{3,}|~{3,})\s*([^\s`~]*)")


@dataclass(frozen=True)
class Fence:
    """A fenced code block. `info` is its info string's first word: `mermaid` for a diagram."""

    path: Path
    open_line: int
    close_line: int | None  # None: never closed, so it runs to the end of the file
    info: str
    body: tuple[SourceLine, ...]


def fences(
    document: Document, lines: Sequence[SourceLine] | None = None
) -> tuple[Fence, ...]:
    """The fenced blocks of `lines`, the whole document by default.

    `lines` are a document, a section or the lines between two lines that are not fenced, so
    they hold whole blocks only. The blocks are read as `parse_document` marks them, through
    `_fence_spans`, so a block here is always a run of lines marked fenced.
    """
    scanned = document.lines if lines is None else lines
    found: list[Fence] = []
    for first, last in _fence_spans([line.text for line in scanned]):
        body = scanned[first + 1 : len(scanned) if last is None else last]
        closed = None if last is None else scanned[last].number
        found.append(
            Fence(
                document.path,
                scanned[first].number,
                closed,
                _info(scanned[first]),
                tuple(body),
            )
        )
    return tuple(found)


def _info(line: SourceLine) -> str:
    match = FENCE_INFO_RE.match(line.text)
    return match[1] if match else ""


def _refuse_open_fences(document: Document) -> None:
    """Could not measure at the opening line of a code block the readers cannot close.

    A block with no closing fence runs to the end of the file, so every heading, table and
    bullet below it reads as code: a section goes missing far from the cause, or a brief, a
    task or a hop is skipped without a word.

    A block that holds a fence line of its own character, at least as long as its opening
    fence and followed by an info string, is refused too. That line cannot close the block,
    and it is what the next block's opening fence looks like when this block's closing fence
    is missing: the block would then run on to the next block's closing fence and hide what
    lies between. An example that shows such a line needs a longer fence around it.
    """
    for fence in fences(document):
        if fence.close_line is None:
            raise CouldNotMeasure(
                document.path, fence.open_line, "a code block that is never closed"
            )
        opening = _fence_line(document.lines[fence.open_line - 1].text)
        for line in fence.body:
            inner = _fence_line(line.text)
            if opening and inner and _reaches(inner[0], opening[0]):
                raise CouldNotMeasure(
                    document.path,
                    fence.open_line,
                    "a code block that holds the opening fence of another block, at line "
                    f"{line.number}: its own closing fence is missing, or it shows a block "
                    "and needs a longer fence around it",
                )


def readable_lines(document: Document) -> int:
    """How many lines stand above the first block `_refuse_open_fences` refuses, else all."""
    try:
        _refuse_open_fences(document)
    except CouldNotMeasure as error:
        return (error.line or 1) - 1
    return len(document.lines)


def mermaid_fences(
    document: Document, lines: Sequence[SourceLine]
) -> tuple[Fence, ...]:
    return tuple(fence for fence in fences(document, lines) if fence.info == "mermaid")


# --- tables ---------------------------------------------------------------------------------

# No two runs of spaces stand side by side here without a character between them that must match,
# so a long line of spaces that is no delimiter row is refused in one pass over it.
DELIMITER_ROW_RE = re.compile(r"\s*(?:\|\s*)?:?-+:?\s*(?:\|\s*:?-+:?\s*)*(?:\|\s*)?")
UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)\|")


@dataclass(frozen=True)
class Row:
    line: int
    text: str  # the row exactly as written
    cells: Mapping[str, str]  # column -> cell, stripped, an escaped `\|` read as `|`


@dataclass(frozen=True)
class Table:
    path: Path
    where: str  # what the table sits under, as a message names it
    line: int  # the header row
    columns: tuple[str, ...]
    rows: tuple[Row, ...]


def _cells(text: str) -> list[str]:
    stripped = text.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]
    return [
        cell.strip().replace("\\|", "|") for cell in UNESCAPED_PIPE_RE.split(stripped)
    ]


def header_cells(line: SourceLine) -> list[str]:
    """The cells of one row, for a caller that chooses among tables by their header."""
    return _cells(line.text)


def _is_row(line: SourceLine) -> bool:
    return not line.fenced and "|" in line.text and bool(line.text.strip())


def _leads_with_a_pipe(line: SourceLine) -> bool:
    """Whether the line starts with a pipe, indentation aside, as a row written with its outer
    pipes does."""
    return line.text.lstrip().startswith("|")


def table_starts(lines: Sequence[SourceLine]) -> list[int]:
    starts: list[int] = []
    index = 0
    while index + 1 < len(lines):
        header, delimiter = lines[index], lines[index + 1]
        if (
            _is_row(header)
            and _is_row(delimiter)
            and DELIMITER_ROW_RE.fullmatch(delimiter.text)
        ):
            starts.append(index)
            index += 2
            while index < len(lines) and _is_row(lines[index]):
                index += 1
            continue
        index += 1
    return starts


# The start of another block, which ends a table on a page as a blank line and a fence do.
_BLOCK_START_RE = re.compile(
    r"\s*(?:#{1,6}(?:\s|$)|[<>]|[-*+]\s|[0-9]+[.)]\s|(?:[-*_]\s*){3,}$)"
)


def _is_shown_row(line: SourceLine) -> bool:
    """Whether a page shows the line right under a table's row as one more row of it. A line
    without a pipe is one too, of one cell, so a row wrapped onto a second line does not hide
    the rows below it."""
    return _is_row(line) or not (
        line.fenced or not line.text.strip() or _BLOCK_START_RE.match(line.text)
    )


def without_comments(document: Document) -> tuple[SourceLine, ...]:
    """The lines of `document`, those of an HTML comment marked as a fenced block's are, since a page
    shows no table in either. A comment is one that opens its line, behind three spaces at most,
    since four make it a block of code; it ends with the line that holds its closing mark, a line of
    a block of code inside it too, as `A --> B` is.

    Could not measure at a comment, or at a block below one, that is never closed: a page hides or
    shows as code every line below it."""
    lines: list[SourceLine] = []
    comment = block = (
        0  # the first line of the open comment and of the open block, 0 for none
    )
    run = ""  # the open block's fence
    for line in document.lines:
        fence = _fence_line(line.text)
        hidden = True
        if comment:
            pass
        elif block:
            if fence is not None and _reaches(fence[0], run) and not fence[1]:
                block = 0
        elif fence is not None:
            block, run = line.number, fence[0]
        elif re.match(r" {0,3}<!--", line.text):
            comment = line.number
        else:
            hidden = False
        if comment and "-->" in line.text:
            comment = 0
        lines.append(replace(line, fenced=hidden))
    if comment:
        what = "a comment that is never closed, so a page hides every line below it"
        raise CouldNotMeasure(document.path, comment, what)
    if block:
        what = (
            "a code block that is never closed: the comment above it ended inside a block, at a line "
            "that holds -->"
        )
        raise CouldNotMeasure(document.path, block, what)
    return tuple(lines)


# --- the address of a heading ---------------------------------------------------------------
#
# The address that github.com gives a heading, which is what stands after the `#` of a link to it.
# Hosts build it in different ways, so a heading whose address turns on more than its letters gets
# none here, and a caller lists what it could not judge. This is the kit's one reading of it.


def code_spans(text: str) -> list[tuple[int, int]]:
    """The inline code spans of `text` as (start, end): a run of backticks and the next run of
    as many. A run with no closing run of its length is literal text."""
    spans: list[tuple[int, int]] = []
    index = 0
    while (start := text.find("`", index)) != -1:
        run_end = start
        while run_end < len(text) and text[run_end] == "`":
            run_end += 1
        size = run_end - start
        search, close = run_end, -1
        while (found := text.find("`" * size, search)) != -1:
            end = found
            while end < len(text) and text[end] == "`":
                end += 1
            if end - found == size:
                close = end
                break
            search = end
        if close == -1:
            index = run_end
        else:
            spans.append((start, close))
            index = close
    return spans


PAGE_SUFFIXES = (".md", ".markdown")
_LINE_FRAGMENT_RE = re.compile(r"L\d+(?:C\d+)?(?:-L\d+(?:C\d+)?)?")
_PERCENT_RE = re.compile(r"(?:%[0-9A-Fa-f]{2})+")
MARKDOWN_ESCAPE_RE = re.compile(r"\\([!-/:-@\[-`{-~])")


def _percent_decoded(text: str) -> str:
    """`text` with each `%20` as the letter it stands for. The standard library's own function lies in
    a package that also opens addresses, and no module of the payload imports one of those."""
    return _PERCENT_RE.sub(
        lambda run: bytes.fromhex(run[0].replace("%", "")).decode("utf-8", "replace"),
        text,
    )


def link_parts(place: str) -> tuple[str, str]:
    """The file and the heading that the place of a link names, as a host reads them: Markdown's
    escapes undone (`a\\_b`), `%20` as its letter, and no query (`?plain=1`) in the file."""
    path, _, fragment = MARKDOWN_ESCAPE_RE.sub(r"\1", place).partition("#")
    return _percent_decoded(path.partition("?")[0]), _percent_decoded(fragment)


# What a heading may hold that a host turns into something else than its own letters: an image, a
# link whose place stands elsewhere on the page (`[text][label]`), raw HTML (a tag, a comment,
# `<name>`), a character reference, an emoji's short name, and an underscore that may be emphasis.
_HOST_BUILT_RE = re.compile(
    r"!\[|\]\[|<[A-Za-z/!]|&(?:\#?[A-Za-z0-9]+);|:[a-z0-9_+-]+:|(?<!\w)_(?=\S)|(?<=\S)_(?!\w)"
)
_HEADING_LINK_RE = re.compile(r"\[([^\[\]]*)\]\([^()]*\)")
_CLOSING_HASHES_RE = re.compile(r"(?:^|[ \t])#+$")
_HEADING_MARKERS_RE = re.compile(r" {0,3}(?:(?:>|[-*+]|[0-9]+[.)])[ \t]+| {0,3}>)*")
_UNDERLINE_RE = re.compile(r" {0,3}(?:=+|-+)[ \t]*")
_OWN_ADDRESS_RE = re.compile(r"""<[A-Za-z][^<>]*?\s(?:id|name)=["']([^"'<>]+)["']""")
_HTML_HEADING_RE = re.compile(r"<[hH][1-6][\s>]")


@dataclass(frozen=True)
class HeadingAddresses:
    """The addresses a page has. `known` are those of its headings, a repeated one numbered, and those
    it writes by hand (`<a id="x">`); `unsure` are the lines of the headings whose address turns on
    the host. While a page has one of those, an address that is not in `known` proves nothing."""

    known: frozenset[str]
    unsure: tuple[int, ...]

    def answer(
        self, fragment: str
    ) -> Literal["there", "line", "other-case", "unsure", "missing"]:
        """What the page says to a link that names `fragment`, percent-decoded, after its `#`.
        `missing` is the one fault: a line of the page (`L3`) is not looked up, a host may accept
        an address in other letter case, and a heading of `unsure` may be the one that is named."""
        if fragment in self.known or fragment.lower() == "top":
            return "there"
        if _LINE_FRAGMENT_RE.fullmatch(fragment):
            return "line"
        if fragment.lower() in {each.lower() for each in self.known}:
            return "other-case"
        return "unsure" if self.unsure else "missing"


def heading_address(text: str) -> str | None:
    """The address of a heading whose text is `text`, written without its hashes: letters in lower
    case, everything deleted but letters, digits, marks, `-`, `_` and spaces, and only then each
    space made a hyphen, so a dash between two spaces leaves two hyphens. A link counts as its text
    and inline code as its content. `None` when hosts differ on it."""
    spans = code_spans(text)
    kept: list[str] = []
    plain: list[str] = []
    place = 0
    for start, end in (*spans, (len(text), len(text))):
        plain.append(text[place:start])
        # Code stands as itself, so an underscore or a tag in it is only a letter or is deleted.
        size = end - start - len(text[start:end].lstrip("`"))
        kept.append(text[start + size : end - size])
        place = end
    # A link's text may hold code, so the links are taken out with a mark in place of each span.
    marked = "\0".join(plain)
    if _HOST_BUILT_RE.search(marked):
        return None
    marked = _HEADING_LINK_RE.sub(r"\1", marked)
    parts = marked.split("\0")
    inside = iter(kept)
    shown_text = parts[0] + "".join(next(inside) + part for part in parts[1:])
    address: list[str] = []
    for letter in shown_text.lower():
        kind = unicodedata.category(letter)
        if kind in ("Nl", "No", "Cf") or letter == "\ufe0f":
            return None
        if letter in "-_ " or kind[0] in "LM" or kind == "Nd":
            address.append("-" if letter == " " else letter)
    return "".join(address)


def heading_addresses(document: Document) -> HeadingAddresses:
    """The addresses of a Markdown page. A heading in a code block or in a comment has none; could
    not measure at a comment that never closes, because it hides every heading below it."""
    known: set[str] = set()
    unsure: list[int] = []
    seen: dict[str, int] = {}
    above = ""  # the line above, when it can be the text of an underlined heading
    for line in without_comments(document):
        if line.fenced:
            above = ""
            continue
        markers = _HEADING_MARKERS_RE.match(line.text)
        text = line.text[markers.end() if markers else 0 :]
        known.update(_OWN_ADDRESS_RE.findall(text))
        heading = HEADING_RE.fullmatch(text)
        title = None
        if heading is not None:
            title = _CLOSING_HASHES_RE.sub("", heading[2]).strip()
        elif above and _UNDERLINE_RE.fullmatch(line.text):
            title = above
        above = "" if heading is not None or title is not None else text.strip()
        if _HTML_HEADING_RE.search(text):
            unsure.append(line.number)
        if title is None:
            continue
        address = heading_address(title)
        if address is None:
            unsure.append(line.number)
            continue
        times = seen.get(address, 0)
        seen[address] = times + 1
        known.add(f"{address}-{times}" if times else address)
    return HeadingAddresses(frozenset(known), tuple(unsure))


@dataclass(frozen=True)
class CountedRow:
    line: int
    cells: int
    columns: int  # how many cells the table's header row has


def counted_rows(lines: Sequence[SourceLine]) -> list[list[CountedRow]]:
    """Each table among `lines` as its delimiter row and then its body rows, counted.

    `read_table` stops at the first row it cannot use; this is for a caller that names every
    row of a document whose cells are not as many as its header's."""
    tables: list[list[CountedRow]] = []
    index = 0
    for start in table_starts(lines):
        if start < index:
            continue  # inside the table above, which goes on past a line without a pipe
        columns = len(_cells(lines[start].text))
        rows: list[CountedRow] = []
        index = start + 1
        while index < len(lines) and _is_shown_row(lines[index]):
            line = lines[index]
            rows.append(CountedRow(line.number, len(_cells(line.text)), columns))
            index += 1
        tables.append(rows)
    return tables


@dataclass(frozen=True)
class ShownRow:
    line: int
    cells: tuple[str, ...]  # stripped, an escaped `\|` read as `|`


def shown_tables(lines: Sequence[SourceLine]) -> list[list[ShownRow]]:
    """Each table among `lines` as its header row and then its body rows, cells and all.

    For a caller that looks for a column in every table of a document; `read_table` reads the one
    table of a section and refuses a row it cannot use."""
    texts = {line.number: line.text for line in lines}
    return [
        [
            ShownRow(number, tuple(_cells(texts[number])))
            for number in (rows[0].line - 1, *(row.line for row in rows[1:]))
        ]
        for rows in counted_rows(lines)
    ]


def loose_rows(
    lines: Sequence[SourceLine], tables: Sequence[Sequence[CountedRow]]
) -> list[tuple[int, int]]:
    """Each run of lines that start with a pipe and are in none of `tables`, which `counted_rows`
    found among `lines`: its first line, and how many it has. A page shows them as text, but one
    behind four spaces or a tab as code, so none of those counts."""
    held = {row.line for table in tables for row in table}
    held |= {table[0].line - 1 for table in tables}  # the header row
    runs: list[tuple[int, int]] = []
    for line in lines:
        if line.fenced or line.number in held or not re.match(r" {0,3}\|", line.text):
            continue
        first, count = runs[-1] if runs else (0, 0)
        if first + count == line.number:
            runs[-1] = (first, count + 1)
        else:
            runs.append((line.number, 1))
    return runs


def read_table(
    path: Path,
    where: str,
    where_line: int | None,
    lines: Sequence[SourceLine],
    required: Sequence[str],
) -> Table:
    """The one table among `lines`, which sit under `where` (a heading, or a block's name).

    Could not measure when there is no table or a second one, a required column is missing,
    a column name repeats, a row's cell count differs from the header's, or a row follows
    the table after a line that is not a row (a blank line ends a table, so the rows below it
    would otherwise be dropped without a word).

    Such a stranded row is a later line that starts with a pipe, as every line of a table
    written with its outer pipes does: a sentence below the table that only holds a pipe (a
    shell pipe in a command, a label on a quoted edge) is no row. A table with a line written
    without its leading pipe gives no such mark, and a row of it cannot be told from that
    sentence, so below it any later line that holds a pipe is refused.
    """
    starts = table_starts(lines)
    if not starts:
        raise CouldNotMeasure(path, where_line, f"no table under {where}")
    if len(starts) > 1:
        raise CouldNotMeasure(
            path, lines[starts[1]].number, f"a second table under {where}"
        )
    header, delimiter = lines[starts[0]], lines[starts[0] + 1]
    columns = _cells(header.text)
    if len(_cells(delimiter.text)) != len(columns):
        raise CouldNotMeasure(
            path,
            delimiter.number,
            f"the table under {where} has a delimiter row unlike its header",
        )
    repeated = sorted({column for column in columns if columns.count(column) > 1})
    if repeated:
        raise CouldNotMeasure(
            path,
            header.number,
            f"the table under {where} repeats the column {', '.join(repeated)}",
        )
    missing = [column for column in required if column not in columns]
    if missing:
        noun = "column" if len(missing) == 1 else "columns"
        raise CouldNotMeasure(
            path,
            header.number,
            f"the table under {where} has no {', '.join(missing)} {noun}",
        )
    rows: list[Row] = []
    after = starts[0] + 2
    while after < len(lines) and _is_row(lines[after]):
        line = lines[after]
        cells = _cells(line.text)
        if len(cells) != len(columns):
            raise CouldNotMeasure(
                path,
                line.number,
                f"a row of the table under {where} has {len(cells)} cells, its header {len(columns)}",
            )
        rows.append(Row(line.number, line.text, dict(zip(columns, cells, strict=True))))
        after += 1
    piped = all(_leads_with_a_pipe(line) for line in lines[starts[0] : after])
    stranded = next(
        (
            line
            for line in lines[after:]
            if _is_row(line) and (_leads_with_a_pipe(line) or not piped)
        ),
        None,
    )
    if stranded is not None:
        found = (
            "a row"
            if piped
            else "a line holding a pipe, which cannot be told from a row of a table "
            "written without its leading pipes,"
        )
        raise CouldNotMeasure(
            path,
            stranded.number,
            f"{found} after the end of the table under {where}: a line that is not a row "
            "ends a table, and the rows below it are not read",
        )
    return Table(path, where, header.number, tuple(columns), tuple(rows))


def split_values(cell: str, empty: str) -> tuple[str, ...]:
    """The values of one cell: split at every comma outside parentheses, spaces around
    it ignored. A blank cell and the empty token (`-` or `none`) hold no value. An empty value
    between two commas comes back as `""`, for the typed reader to refuse."""
    text = cell.strip()
    if not text or text == empty:
        return ()
    values: list[str] = []
    current: list[str] = []
    depth = 0
    for char in text:
        if char == "," and depth == 0:
            values.append("".join(current).strip())
            current = []
            continue
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        current.append(char)
    values.append("".join(current).strip())
    return tuple(values)


class _Cells:
    """Typed reads of one table row; each refusal names the file, the row's line and the cell."""

    def __init__(self, table: Table, row: Row) -> None:
        self.table = table
        self.row = row

    def broken(self, column: str, problem: str) -> CouldNotMeasure:
        return CouldNotMeasure(
            self.table.path,
            self.row.line,
            f"{self.table.where}: the {column} cell {problem}",
        )

    def text(self, column: str) -> str:
        return self.row.cells[column]

    def required(self, column: str) -> str:
        value = self.row.cells[column]
        if value in ("", "-"):
            raise self.broken(column, "is empty")
        return value

    def single(self, column: str) -> str:
        value = self.required(column)
        if "," in value:
            raise self.broken(column, "names more than one value")
        return value

    def matching(self, column: str, pattern: re.Pattern[str], problem: str) -> str:
        value = self.row.cells[column]
        if pattern.fullmatch(value) is None:
            raise self.broken(column, problem)
        return value

    def values(self, column: str, empty: str) -> tuple[str, ...]:
        values = split_values(self.row.cells[column], empty)
        if "" in values:
            raise self.broken(column, "holds an empty value between two commas")
        return values


# --- the design's multi-service sections ----------------------------------------------------

GRAPH_HEADING = "Service dependency graph"
CONTRACT_HEADING = "Contract table"
FLOWS_HEADING = "Cross-service flows"
DESIGN_HEADINGS = (GRAPH_HEADING, CONTRACT_HEADING, FLOWS_HEADING)
SERVICES_COLUMNS = ("Service", "Role", "Wave")
CONTRACT_COLUMNS = (
    "Id",
    "Kind",
    "Producer",
    "Consumers",
    "Version from",
    "Version to",
    "Backward compatible",
    "Migration steps",
    "Contract test",
)
ROLES = ("touched", "party")

# At most nine digits: `int` refuses a string of thousands, and a Wave or a Step that long is no
# number any plan means.
POSITIVE_RE = re.compile(r"[1-9][0-9]{0,8}")
ROLE_RE = re.compile(r"touched|party")
YES_NO_RE = re.compile(r"yes|no")
# A letter, then letters, digits or hyphens, and no dot: a capital-led dotted label reads as a
# code symbol to flow-mapping.
CONTRACT_ID_RE = re.compile(r"[A-Za-z][A-Za-z0-9-]*")
VERSION = r"v[0-9]+(?:\.[0-9]+)*"
REMOVED = "removed"  # a Version to cell: the contract this change removes
VERSION_FROM_RE = re.compile(rf"{VERSION}|none")  # none: a contract this change adds
VERSION_TO_RE = re.compile(rf"{VERSION}|{REMOVED}")
CONTRACT_REF_RE = re.compile(rf"(?P<id>[A-Za-z][A-Za-z0-9-]*)@(?P<version>{VERSION})")
CONSUMER_RE = re.compile(r"(?P<service>[^\s(),]+)(?P<new>\s+\(new\))?")
MIGRATION_STEP_RE = re.compile(r"(?P<name>[^:]+):(?P<services>.*)")
# One path or several with commas between them, each without a space.
TEST_AT_RE = re.compile(
    r"(?P<what>.+?)\s+at\s+(?P<paths>[^\s,]+(?:\s*,\s*[^\s,]+)*)(?:\s+\(published by\s+(?P<stream>[^()]+?)\s*\))?"
)
WRITTEN_BY_RE = re.compile(r"written by\s+(?P<services>.+)")
RUN_BY_RE = re.compile(r"run by\s+(?P<service>[^\s,]+)")
NO_TEST_RE = re.compile(r"none:\s*(?P<reason>.*)")
FLOW_HEADING_RE = re.compile(r"Flow:\s*(?P<name>.*)")
FLOW_MARK_RE = re.compile(
    r"\*\*(?P<mark>Before|After)(?::\*\*|\*\*:?)[ \t]*(?P<rest>.*?)[ \t]*"
)
NO_DIAGRAM = {"Before": "none (new flow)", "After": "none (removed flow)"}


@dataclass(frozen=True)
class ServiceRow:
    line: int
    service: str
    role: str  # "touched" or "party"
    wave: int  # the build-and-deploy wave, a positive integer


@dataclass(frozen=True)
class Consumer:
    service: str
    new: bool  # written `<service> (new)`: an edge this change adds


@dataclass(frozen=True)
class MigrationStep:
    """One `<name>: <services>` part of a Migration steps cell, as written. Whether the
    parts are expand, migrate and contract in that order is the check's verdict
    (`no-migration-steps`), so a part that names no step keeps its text as `name`."""

    name: str
    services: tuple[str, ...]


@dataclass(frozen=True)
class ContractTestAt:
    """`<what> at <path>[, <path>][ (published by <stream>)]; written by <services>; run by
    <service>`."""

    what: str
    paths: tuple[str, ...]  # one or more
    published_by: str | None  # the contract-first stream that creates it
    written_by: tuple[str, ...]
    run_by: str


@dataclass(frozen=True)
class NoContractTest:
    """`none: <reason>`."""

    reason: str


@dataclass(frozen=True)
class ContractRow:
    line: int
    id: str
    kind: str
    producer: str
    consumers: tuple[Consumer, ...]
    version_from: (
        str  # `v<digits>[.<digits>...]`, or `none` for a contract this change adds
    )
    version_to: str  # `v<digits>[.<digits>...]`, or `removed` for one it removes
    backward_compatible: bool
    migration_steps: tuple[MigrationStep, ...]  # () when the cell is `-` or blank
    # None only on a changed contract whose cell is `-` or blank: `no-contract-test`.
    contract_test: ContractTestAt | NoContractTest | None

    @property
    def changed(self) -> bool:
        """A contract is changed when its two versions differ."""
        return self.version_from != self.version_to

    @property
    def removed(self) -> bool:
        """A contract this change removes: its Version to cell reads `removed`."""
        return self.version_to == REMOVED


@dataclass(frozen=True)
class Flow:
    """One `### Flow: <name>` of `## Cross-service flows`."""

    name: str
    line: int  # the flow's heading
    before_line: int  # its `**Before**` line
    before: Fence | None  # None: `**Before:** none (new flow)`
    after_line: int
    after: Fence | None  # None: `**After:** none (removed flow)`


@dataclass(frozen=True)
class Design:
    """A design's three multi-service sections; a section it lacks is None.

    `headings` lists which of the three fixed level-2 headings exist, in file order. None of
    them means "not a multi-service spec"; some without `graph` means "no service
    dependency graph". Both verdicts are the check's: this reader only reports.
    """

    path: Path
    headings: tuple[Heading, ...]
    services: tuple[ServiceRow, ...] | None
    graph: Fence | None  # the graph section's one Mermaid block
    contracts: tuple[ContractRow, ...] | None
    flows: tuple[Flow, ...] | None


def read_design(document: Document) -> Design:
    """A design's three multi-service sections, every row's cells read to their grammar.

    Every Mermaid block under the three headings must be one the readers read: the graph
    block or a flow's Before or After diagram (a block anywhere else is could not measure,
    never skipped). A code block with no closing fence never reaches this reader:
    `read_document` refuses it.
    """
    path = document.path
    graph_section = find_section(path, document.lines, GRAPH_HEADING)
    contract_section = find_section(path, document.lines, CONTRACT_HEADING)
    flows_section = find_section(path, document.lines, FLOWS_HEADING)
    present = [s.heading for s in (graph_section, contract_section, flows_section) if s]
    services: tuple[ServiceRow, ...] | None = None
    graph: Fence | None = None
    if graph_section is not None:
        services = _services(path, graph_section)
        graph = _one_fence(
            document,
            graph_section.lines,
            f"under ## {GRAPH_HEADING}",
            graph_section.heading.line,
            optional=True,
        )
    contracts = None if contract_section is None else _contracts(path, contract_section)
    flows = None if flows_section is None else _flows(document, flows_section)
    _refuse_unread_blocks(
        document, (graph_section, contract_section, flows_section), graph, flows
    )
    return Design(
        path,
        tuple(sorted(present, key=lambda h: h.line)),
        services,
        graph,
        contracts,
        flows,
    )


def _refuse_unread_blocks(
    document: Document,
    sections_read: Sequence[Section | None],
    graph: Fence | None,
    flows: Sequence[Flow] | None,
) -> None:
    """Could not measure at the opening line of a Mermaid block under one of the three
    headings that no reader looked at: not the graph block, not a flow's Before or After
    diagram. A line in it that is outside the subset, or a message with no contract id, would
    pass unseen."""
    read = {fence.open_line for fence in (graph,) if fence}
    for flow in flows or ():
        read.update(fence.open_line for fence in (flow.before, flow.after) if fence)
    for section in sections_read:
        if section is None:
            continue
        for fence in mermaid_fences(document, section.lines):
            if fence.open_line not in read:
                raise CouldNotMeasure(
                    document.path,
                    fence.open_line,
                    "a Mermaid block that is not the graph block and not a Before or "
                    "After diagram of a flow",
                )


def _table(path: Path, section: Section, required: Sequence[str]) -> Table:
    where = f"## {section.heading.text}"
    return read_table(path, where, section.heading.line, section.lines, required)


def _services(path: Path, section: Section) -> tuple[ServiceRow, ...]:
    table = _table(path, section, SERVICES_COLUMNS)
    rows: list[ServiceRow] = []
    for row in table.rows:
        cells = _Cells(table, row)
        service = cells.single("Service")
        role = cells.matching("Role", ROLE_RE, "is not touched or party")
        wave = cells.matching(
            "Wave", POSITIVE_RE, "is not a positive integer of at most nine digits"
        )
        rows.append(ServiceRow(row.line, service, role, int(wave)))
    return tuple(rows)


def _contracts(path: Path, section: Section) -> tuple[ContractRow, ...]:
    table = _table(path, section, CONTRACT_COLUMNS)
    return tuple(_contract(_Cells(table, row)) for row in table.rows)


def _contract(cells: _Cells) -> ContractRow:
    contract_id = cells.matching(
        "Id", CONTRACT_ID_RE, "is not a letter followed by letters, digits or hyphens"
    )
    kind = cells.required("Kind")
    producer = cells.single("Producer")
    consumers: list[Consumer] = []
    for value in cells.values("Consumers", "-"):
        match = CONSUMER_RE.fullmatch(value)
        if match is None:
            raise cells.broken(
                "Consumers",
                "holds a value that is not `<service>` or `<service> (new)`",
            )
        consumers.append(Consumer(match["service"], match["new"] is not None))
    if not consumers:
        raise cells.broken("Consumers", "names no service")
    version_from = cells.matching(
        "Version from", VERSION_FROM_RE, "is not `v<digits>[.<digits>...]` or `none`"
    )
    version_to = cells.matching(
        "Version to", VERSION_TO_RE, "is not `v<digits>[.<digits>...]` or `removed`"
    )
    compatible = cells.matching("Backward compatible", YES_NO_RE, "is not yes or no")
    steps = tuple(
        _migration_step(part) for part in _parts(cells.text("Migration steps"), "-")
    )
    test = _contract_test(cells, changed=version_from != version_to)
    return ContractRow(
        cells.row.line,
        contract_id,
        kind,
        producer,
        tuple(consumers),
        version_from,
        version_to,
        compatible == "yes",
        steps,
        test,
    )


def _parts(cell: str, empty: str) -> list[str]:
    text = cell.strip()
    if not text or text == empty:
        return []
    return [part.strip() for part in text.split(";")]


def _migration_step(part: str) -> MigrationStep:
    match = MIGRATION_STEP_RE.fullmatch(part)
    if match is None:
        return MigrationStep(part, ())
    services = tuple(value for value in split_values(match["services"], "-") if value)
    return MigrationStep(match["name"].strip(), services)


def _contract_test(
    cells: _Cells, *, changed: bool
) -> ContractTestAt | NoContractTest | None:
    text = cells.text("Contract test")
    reason = NO_TEST_RE.fullmatch(text)
    if text in ("", "-", "none") or (
        reason is not None and not reason["reason"].strip()
    ):
        if changed:
            return None
        raise cells.broken("Contract test", "is empty on an unchanged contract")
    if reason is not None:
        return NoContractTest(reason["reason"].strip())
    parts = [part.strip() for part in text.split(";")]
    grammar = (
        "does not read `<what> at <path>[, <path>]; written by <services>; "
        "run by <service>`"
    )
    if len(parts) != 3:
        raise cells.broken("Contract test", grammar)
    at, written, run = (
        TEST_AT_RE.fullmatch(parts[0]),
        WRITTEN_BY_RE.fullmatch(parts[1]),
        RUN_BY_RE.fullmatch(parts[2]),
    )
    if at is None or written is None or run is None:
        raise cells.broken("Contract test", grammar)
    writers = split_values(written["services"], "-")
    if not writers or "" in writers:
        raise cells.broken("Contract test", grammar)
    paths = split_values(at["paths"], "-")
    return ContractTestAt(at["what"], paths, at["stream"], writers, run["service"])


def _one_fence(
    document: Document,
    lines: Sequence[SourceLine],
    where: str,
    line: int,
    *,
    optional: bool,
) -> Fence | None:
    """The one Mermaid block among `lines`, which sit under `where` (its line `line`)."""
    found = mermaid_fences(document, lines)
    if len(found) > 1:
        raise CouldNotMeasure(
            document.path, found[1].open_line, f"a second Mermaid block {where}"
        )
    if not found and not optional:
        raise CouldNotMeasure(document.path, line, f"no Mermaid block {where}")
    return found[0] if found else None


def _flows(document: Document, section: Section) -> tuple[Flow, ...]:
    flows: list[Flow] = []
    for flow_section in sections(section.lines, 3):
        heading = FLOW_HEADING_RE.fullmatch(flow_section.heading.text)
        if heading is None:
            # Every level-3 heading here is one flow: a heading spelled any other way would
            # drop its diagrams without a word.
            raise CouldNotMeasure(
                document.path,
                flow_section.heading.line,
                f"a level-3 heading under ## {FLOWS_HEADING} that does not read "
                "`### Flow: <name>`",
            )
        name = heading["name"]
        if not name:
            raise CouldNotMeasure(
                document.path, flow_section.heading.line, "a flow with no name"
            )
        flows.append(_flow(document, flow_section, name))
    return tuple(flows)


def _flow(document: Document, section: Section, name: str) -> Flow:
    marks: dict[str, tuple[int, str]] = {}
    for index, line in enumerate(section.lines):
        match = None if line.fenced else FLOW_MARK_RE.fullmatch(line.text)
        if match is None:
            continue
        if match["mark"] in marks:
            raise CouldNotMeasure(
                document.path,
                line.number,
                f"a second **{match['mark']}** line in flow {name}",
            )
        marks[match["mark"]] = (index, match["rest"])
    for mark in ("Before", "After"):
        if mark not in marks:
            raise CouldNotMeasure(
                document.path,
                section.heading.line,
                f"flow {name} has no **{mark}** line",
            )
    (before_at, before_rest), (after_at, after_rest) = marks["Before"], marks["After"]
    if after_at < before_at:
        raise CouldNotMeasure(
            document.path,
            section.lines[after_at].number,
            f"the **After** line of flow {name} comes before its **Before** line",
        )
    spans = {
        "Before": (before_at, before_rest, section.lines[before_at + 1 : after_at]),
        "After": (after_at, after_rest, section.lines[after_at + 1 :]),
    }
    diagrams: dict[str, Fence | None] = {}
    for mark, (at, rest, lines) in spans.items():
        where = f"after the **{mark}** line of flow {name}"
        if rest == NO_DIAGRAM[mark]:
            if mermaid_fences(document, lines):
                raise CouldNotMeasure(
                    document.path,
                    section.lines[at].number,
                    f"a Mermaid block {where}, which says none",
                )
            diagrams[mark] = None
        else:
            marked = section.lines[at].number
            diagrams[mark] = _one_fence(document, lines, where, marked, optional=False)
    return Flow(
        name,
        section.heading.line,
        section.lines[before_at].number,
        diagrams["Before"],
        section.lines[after_at].number,
        diagrams["After"],
    )


# --- tasks.md: the four task bullets and the two plan tables -------------------------------

TASK_LIST_HEADING = "Task List"
STREAMS_HEADING = "Streams"
MERGE_HEADING = "Merge and deploy order"
TASK_FIELDS = ("Repository", "Write scope", "Contracts", "Stream")
STREAMS_COLUMNS = ("Stream", "Owner session", "State", "Predecessors")
MERGE_COLUMNS = (
    "Step",
    "Pull request",
    "Repository",
    "Stream",
    "Contract action",
    "Waits for",
)
STATES = ("not started", "running", "done")

TASK_HEADING_RE = re.compile(r"Task\s+(?P<id>[^\s:]+)\s*:\s*(?P<title>.*)")
# The template's own fields put the colon after the bold (`**Size**:`), the multi-service
# bullets inside it (`**Repository:**`); both read the same.
TASK_FIELD_RE = re.compile(r"- \*\*(?P<name>[^*]+?):?\*\*:?[ \t]*(?P<value>.*?)[ \t]*")
LIST_ITEM_RE = re.compile(r"\s*(?:[-*+]|[0-9]+[.)])(?:\s|$)")
TASK_CONTRACTS_RE = re.compile(
    r"produces\s+(?P<produces>.+?)\s*;\s*consumes\s+(?P<consumes>.+?)\s*;\s*changes\s+(?P<changes>.+)"
)
SCOPE_RE = re.compile(r"(?P<path>.+?)(?P<scratch>\s+\(scratch\))?")
STATE_RE = re.compile("|".join(STATES))
ACTION_RE = re.compile(r"(?P<verb>add|move|remove)\s+(?P<ref>\S+)")
OUTSIDE = "(outside)"  # after a pull request that another spec merges
OUTSIDE_RE = re.compile(rf"(?P<pull_request>\S+)\s+{re.escape(OUTSIDE)}")


@dataclass(frozen=True)
class ScopePath:
    path: str
    scratch: bool  # written `<path> (scratch)`


@dataclass(frozen=True)
class ContractRef:
    id: str
    version: str


@dataclass(frozen=True)
class TaskContracts:
    """`produces <refs>; consumes <refs>; changes <ids>`, `none` for an empty list."""

    produces: tuple[ContractRef, ...]
    consumes: tuple[ContractRef, ...]
    changes: tuple[str, ...]


@dataclass(frozen=True)
class TaskBlock:
    id: str  # `1` of `### Task 1: <title>`
    title: str
    line: int  # the task's heading
    repository: str
    write_scope: tuple[ScopePath, ...]
    contracts: TaskContracts
    stream: str
    field_lines: Mapping[str, int]  # each of the four bullets' line, by field name


@dataclass(frozen=True)
class StreamRow:
    line: int
    stream: str
    owner_session: str
    state: str  # not started, running or done
    predecessors: tuple[str, ...]


@dataclass(frozen=True)
class ContractAction:
    verb: str  # add, move or remove
    contract: ContractRef


@dataclass(frozen=True)
class MergeStep:
    line: int
    step: int
    pull_request: str
    repository: str
    stream: str
    action: ContractAction | None  # None: `none`
    waits_for: tuple[str, ...]
    waits_outside: tuple[str, ...]  # those marked `(outside)`, the mark left out


@dataclass(frozen=True)
class TaskPlan:
    path: Path
    tasks: tuple[TaskBlock, ...]
    streams: tuple[StreamRow, ...]
    merge_order: tuple[MergeStep, ...]


def read_tasks(document: Document) -> TaskPlan:
    """The task blocks under `## Task List`, `## Streams` and `## Merge and deploy order`.

    Each is required: a multi-service `tasks.md` without one cannot have its relations
    computed. Relations between them (a Stream that names no Streams row) are the check's.
    """
    path = document.path
    required: dict[str, Section] = {}
    for heading in (TASK_LIST_HEADING, STREAMS_HEADING, MERGE_HEADING):
        section = find_section(path, document.lines, heading)
        if section is None:
            raise CouldNotMeasure(path, None, f"no `## {heading}` section")
        required[heading] = section
    tasks: list[TaskBlock] = []
    for task_section in sections(required[TASK_LIST_HEADING].lines, 3):
        heading = TASK_HEADING_RE.fullmatch(task_section.heading.text)
        if heading is None:
            # Every level-3 heading here is one task: a heading spelled any other way would
            # drop its four bullets without a word.
            raise CouldNotMeasure(
                path,
                task_section.heading.line,
                f"a level-3 heading under ## {TASK_LIST_HEADING} that does not read "
                "`### Task <id>: <title>`",
            )
        tasks.append(_task(path, task_section, heading))
    streams = _table(path, required[STREAMS_HEADING], STREAMS_COLUMNS)
    merge = _table(path, required[MERGE_HEADING], MERGE_COLUMNS)
    return TaskPlan(
        path,
        tuple(tasks),
        tuple(_stream(_Cells(streams, row)) for row in streams.rows),
        tuple(_merge_step(_Cells(merge, row)) for row in merge.rows),
    )


def _bullets(
    path: Path,
    lines: Sequence[SourceLine],
    pattern: re.Pattern[str],
    owner: str,
    only: Sequence[str] | None = None,
    one_line: Sequence[str] | None = None,
) -> dict[str, tuple[int, str]]:
    """`name -> (line, value)` for every bullet `pattern` reads among `lines` (only the names
    in `only`, when given), an indented continuation line joined to its value. A name given
    twice is could not measure: no reader picks one of two values. So is a list item nested
    under a bullet that is one line (the names in `one_line`, or else the `only` names): it
    would be dropped unread, and the bullet would read as empty. Under any other bullet a
    nested list is read past."""
    single = only if one_line is None else one_line
    found: dict[str, tuple[int, str]] = {}
    current: str | None = None
    for line in lines:
        match = None if line.fenced else pattern.fullmatch(line.text)
        if match is not None:
            name = match["name"].strip()
            current = None
            if only is not None and name not in only:
                continue
            if name in found:
                raise CouldNotMeasure(
                    path, line.number, f"{owner} has a second {name} bullet"
                )
            found[name] = (line.number, match["value"].strip())
            current = name
            continue
        indented = (
            current is not None
            and not line.fenced
            and line.text[:1] in (" ", "\t")
            and bool(line.text.strip())
        )
        if not indented or current is None:
            current = None
        elif LIST_ITEM_RE.match(line.text) is None:
            number, value = found[current]
            found[current] = (number, f"{value} {line.text.strip()}".strip())
        elif single is not None and current in single:
            raise CouldNotMeasure(
                path,
                line.number,
                f"{owner} has a list item nested under its {current} bullet, "
                "which is one line",
            )
        else:
            current = None
    return found


def _task(path: Path, section: Section, heading: re.Match[str]) -> TaskBlock:
    owner = f"task {heading['id']}"
    bullets = _bullets(path, section.lines, TASK_FIELD_RE, owner, TASK_FIELDS)
    missing = [name for name in TASK_FIELDS if name not in bullets]
    if missing:
        noun = "bullet" if len(missing) == 1 else "bullets"
        raise CouldNotMeasure(
            path, section.heading.line, f"{owner} has no {', '.join(missing)} {noun}"
        )

    def broken(name: str, problem: str) -> CouldNotMeasure:
        return CouldNotMeasure(
            path, bullets[name][0], f"{owner}: the {name} bullet {problem}"
        )

    def single(name: str) -> str:
        value = bullets[name][1]
        if not value or value in ("-", "none") or "," in value:
            raise broken(name, "does not name exactly one value")
        return value

    scope: list[ScopePath] = []
    for value in split_values(bullets["Write scope"][1], "none"):
        match = SCOPE_RE.fullmatch(value)
        if match is None:
            raise broken("Write scope", "holds an empty value between two commas")
        scope.append(ScopePath(match["path"], match["scratch"] is not None))
    if not scope:
        raise broken("Write scope", "names no path")
    contracts = TASK_CONTRACTS_RE.fullmatch(bullets["Contracts"][1])
    grammar = (
        "does not read `produces <id>@<version>; consumes <id>@<version>; changes <id>`"
    )
    if contracts is None:
        raise broken("Contracts", grammar)
    references: dict[str, tuple[ContractRef, ...]] = {}
    for part in ("produces", "consumes"):
        refs = [
            CONTRACT_REF_RE.fullmatch(value)
            for value in split_values(contracts[part], "none")
        ]
        if any(ref is None for ref in refs):
            raise broken("Contracts", grammar)
        references[part] = tuple(
            ContractRef(ref["id"], ref["version"]) for ref in refs if ref
        )
    changes = split_values(contracts["changes"], "none")
    if any(CONTRACT_ID_RE.fullmatch(value) is None for value in changes):
        raise broken("Contracts", grammar)
    return TaskBlock(
        heading["id"],
        heading["title"],
        section.heading.line,
        single("Repository"),
        tuple(scope),
        TaskContracts(references["produces"], references["consumes"], changes),
        single("Stream"),
        {name: bullets[name][0] for name in TASK_FIELDS},
    )


def _stream(cells: _Cells) -> StreamRow:
    return StreamRow(
        cells.row.line,
        cells.single("Stream"),
        cells.text("Owner session"),
        cells.matching("State", STATE_RE, "is not not started, running or done"),
        cells.values("Predecessors", "none"),
    )


def _merge_step(cells: _Cells) -> MergeStep:
    step = cells.matching(
        "Step", POSITIVE_RE, "is not a positive integer of at most nine digits"
    )
    action_text = cells.text("Contract action")
    action: ContractAction | None = None
    if action_text != "none":
        verb = ACTION_RE.fullmatch(action_text)
        ref = CONTRACT_REF_RE.fullmatch(verb["ref"]) if verb else None
        if verb is None or ref is None:
            problem = "is not `add <id>@<version>`, `move <id>@<version>`, `remove <id>@<version>` or `none`"
            raise cells.broken("Contract action", problem)
        action = ContractAction(verb["verb"], ContractRef(ref["id"], ref["version"]))
    waits: list[str] = []
    outside: list[str] = []
    for value in cells.values("Waits for", "none"):
        marked = OUTSIDE_RE.fullmatch(value)
        if marked is None:
            waits.append(value)
        else:
            outside.append(marked["pull_request"])
    return MergeStep(
        cells.row.line,
        int(step),
        cells.single("Pull request"),
        cells.single("Repository"),
        cells.single("Stream"),
        action,
        tuple(waits),
        tuple(outside),
    )


# --- a brief's Service block ----------------------------------------------------------------

SERVICE_FIELDS = (
    "Repository",
    "Team-map row",
    "Team-map lookup",
    "Rules file",
    "Contracts",
    "Contract tests",
    "Write scope",
    "Predecessor streams",
    "Predecessor pull requests",
    "Spec revision",
)
BRIEF_FIELD_RE = re.compile(
    r"- (?P<name>[A-Za-z][A-Za-z -]*?):[ \t]*(?P<value>.*?)[ \t]*"
)


@dataclass(frozen=True)
class BriefField:
    name: str
    value: str
    line: int


@dataclass(frozen=True)
class ServiceBlock:
    """The `## Service` section of a brief: every `- <name>: <value>` bullet, in order.

    Nothing here judges the values: a missing field, an unpinned contract or a path that does
    not resolve is a `brief-check` finding, not an unreadable input.
    """

    path: Path
    heading: Heading
    fields: tuple[BriefField, ...]

    def field(self, name: str) -> BriefField | None:
        return next((field for field in self.fields if field.name == name), None)


def is_service_heading(text: str) -> bool:
    """`Service`, or a heading that starts with `Service (`: not `Service notes`."""
    return text == "Service" or text.startswith("Service (")


def read_service_block(document: Document) -> ServiceBlock | None:
    """The brief's Service section; None when it has none (no verdict).

    Each of the section's own fields (`SERVICE_FIELDS`) is one line, as a task's four bullets
    are: a list nested under one is could not measure at the nested item, where it would
    otherwise be dropped and the field read as empty."""
    section = find_section(document.path, document.lines, is_service_heading)
    if section is None:
        return None
    bullets = _bullets(
        document.path,
        section.lines,
        BRIEF_FIELD_RE,
        f"the `## {section.heading.text}` section",
        one_line=SERVICE_FIELDS,
    )
    fields = tuple(
        BriefField(name, value, line)
        for name, (line, value) in sorted(bullets.items(), key=lambda item: item[1][0])
    )
    return ServiceBlock(document.path, section.heading, fields)


# --- the team map ---------------------------------------------------------------------------

TEAM_MAP_COLUMNS = (
    "Service",
    "Owner",
    "Language",
    "Rules file",
    "Test command",
    "Produces",
    "Consumes",
)


@dataclass(frozen=True)
class TeamMapRow:
    line: int
    text: str  # the row exactly as written: a brief carries it byte for byte
    service: str  # the repository's folder name
    owner: str
    language: str
    rules_file: str
    test_command: str
    produces: tuple[str, ...]  # interface names, `<name>@<version>`; () for `-`
    consumes: tuple[str, ...]
    # Every cell as read, by its column in the header's order, a column the team added included.
    cells: tuple[tuple[str, str], ...] = ()


def read_team_map(
    path: Path, body: Sequence[SourceLine], begin_line: int | None = None
) -> tuple[TeamMapRow, ...]:
    """The rows of a team-map block's table; `body` is the block between its markers and
    `begin_line` its begin marker's line, which an error about a block with nothing in it
    names (a body gives it too, as the line above its first)."""
    return read_team_map_table(path, body, begin_line)[1]


def read_team_map_table(
    path: Path, body: Sequence[SourceLine], begin_line: int | None = None
) -> tuple[tuple[str, ...], tuple[TeamMapRow, ...]]:
    """The columns of a team-map block's table, in the order its header gives them and with any
    column the team added, and its rows, as `read_team_map` reads them."""
    where_line = begin_line
    if where_line is None and body:
        where_line = body[0].number - 1
    table = read_table(path, "the team-map block", where_line, body, TEAM_MAP_COLUMNS)
    rows: list[TeamMapRow] = []
    for row in table.rows:
        cells = _Cells(table, row)
        rows.append(
            TeamMapRow(
                row.line,
                row.text,
                cells.single("Service"),
                cells.text("Owner"),
                cells.text("Language"),
                cells.text("Rules file"),
                cells.text("Test command"),
                cells.values("Produces", "-"),
                cells.values("Consumes", "-"),
                tuple((column, row.cells[column]) for column in table.columns),
            )
        )
    return table.columns, tuple(rows)
