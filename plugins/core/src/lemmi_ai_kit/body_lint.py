"""`lint body FILE`: read a pull request's text before it is posted. Report-only by default.

A body is written to a file first, linted, posted with `gh ... --body-file`, and read back. The
check looks for four classes and says, for each finding, the line and the class id, never the
text: a report that quoted a name or a line would put it in a terminal log or a pasted comment.

- `literal-newline`: a backslash and an `n` outside code. A body written through a shell string
  reaches the page with the two characters in place of a line break. Code is a fenced block, an
  indented code block (four spaces or a tab, after a blank line or at the top, as CommonMark reads
  it; an indented line that continues a paragraph is no code) and an inline code span on a line
  read as text: a run of backticks opens it and the next run of the same length on that line
  closes it, as CommonMark reads it but for a backtick after a backslash (see WHAT IT DOES NOT
  SEE), and a run with no such closer is text. GitHub shows a span's backslash-n as written, which
  is what its author meant.
- `name`: a line of the clone's body deny list found in the body, in any case. The list is
  `info/pr-body-deny-list` in the clone's git folder (`git rev-parse --git-common-dir`, so a linked
  worktree reads its main clone's), one entry per line, a blank line or a `#` line skipped (so is
  an entry with no letter or digit). It is never tracked: it holds the names the repository must
  not carry. `--names-from DIR` adds names for this run: each file name in DIR, less its last
  extension, is an entry too (a folder with one page per person or customer is such a list
  already); hidden files and subfolders are not read, and nothing is written. Part 1's
  matcher is the model (the push gate's `tests/check_pushed.py`, on the branch
  `chore/pre-push-hygiene-gate`): entry and
  text are read as their letters and digits, in NFC and case-folded, and every run of other
  characters is a gap, so a hard wrap, a double space, markup, `_`, `-`, `.`, `/` or `@` does not
  hide a name. The text is read as written and with its percent, backslash and HTML escapes
  decoded (`%20`, `&nbsp;`, `\\u0020`, a literal backslash-n), each of those forms also with every
  HTML tag that holds no `@` read as a blank (`<br>`, `<b>`, `</b>`; a line break inside a tag is
  kept, and an address in angle brackets is no tag, nor is a tag with an `@` in an attribute, such
  as a `mailto:` link), in each paragraph (the lines between blank lines, joined), and the finding
  is on the line where the match starts. An entry
  of 6 or more letters and digits counts anywhere in a word; over a gap it does not have itself
  it counts only from the start of a word to the end of one (`Andrew` is no finding in `brand
  rewrite`). A shorter entry counts only from the start of a word to the end of one, over no gap
  but its own, where the text's separator is the entry's own or a single `.`, `/` or `@`, the
  marks an address, a path or a handle joins words with (`Eve` is no finding in `every`, a
  finding in `_Eve_` and `EveClient`; `Ana` none in `an A/B test`; a short entry of two words is
  found written `x.y`, `x/y` or `x@y`, not `x, y`). A word starts and ends at a gap, at a change
  from lower to upper case, between a letter and a digit, and at the last capital of a run of
  capitals that a lower-case letter follows (`XYZClient` reads `XYZ` and `Client`), unless that
  lower-case tail is a lone `s`, a plural (`TODOs` is one word). Three of these
  rules depart from part 1, which has none of them: a short entry's gap written `.`, `/` or `@`,
  a word that starts at a run's last capital, and the forms read with their tags as blanks.
- `role-word`: a role or relationship word (`ROLE_WORDS`, with an optional plural) beside a feedback
  verb (`FEEDBACK_PATTERNS`: review, suggest, report and ask, each bare and in its s, ed and ing
  forms, the agent noun of review, the noun of suggest, and feedback), both as whole words, in any
  case and in either order, on one line or in one sentence of a paragraph (the lines between blank
  lines, joined). A sentence ends at `.`, `!` or `?` before white space, but not at a dot after a
  single letter (an initial, the parts of `i.e.` and `e.g.`) or after a word of `ABBREVIATIONS` in
  the case written there (`Dr.` and `etc.`, not `dr.`, `MS.` or `ms.`), and a line that opens,
  after any indent, with a list mark (`-`, `*` or `+`, or digits and `.` or `)`, then a blank)
  starts a new one. The finding is on the line of the sentence's first role word. The three lists
  are starting lists, uncalibrated. A word alone is not a finding: only the pair says who gave
  feedback. The bare verbs are also nouns, so a noun use beside a role word is a finding too,
  accepted like the two named below. Code is read for this class and for names, as for
  attribution: only the first class skips it.
- `attribution`: a line that begins with a co-author trailer (`co` and `authored` with a hyphen, a
  space or nothing between them, then a hyphen or a space before `by`; with its colon, or without
  it when a tool follows) or with "generated with, by or using <tool>" (symbols and list marks
  before it are skipped), only when `--no-attribution` asks; that rule is the repository owner's,
  not every adopter's.

A body or a list saved with a UTF-8 byte order mark is read without it.

THE EXITS. 0 for a clean body and, report-only, for a body with findings; with `--strict` a
finding exits 1. 2 is "could not check", and it is never a clean pass. A body file that cannot be
read is exit 2, the one stop that prints no findings. A git that cannot say where the clone's git
folder is, and a list that exists and cannot be read, are exit 2 unless `--strict` and a finding
make it 1, which is no pass either; either way a `names: NOT CHECKED` line names what could not be
read, and the checks that did run still report. No list at all is `names: NOT CHECKED (no list
at <path>)` and exit 0, or 2 under `--strict` when no finding already makes it 1; with
`--names-from` the folder's names are the list, and a folder that is not there, cannot be read or
gives no name is exit 2 as an unreadable list is. The path is
shown relative to the project root when the list is inside it, else as
`<git common dir>/info/pr-body-deny-list`, never as an absolute path of the machine.

WHAT IT DOES NOT SEE, and the findings it makes that it should not. Accepted, because a report-only
check that reads a line cannot tell them from the real thing: a Windows path with a `\\new\\folder`
part reads as the first class, and "The HTTP client reported a timeout." as the third; a short
entry that is also a common token (`max` in `max_bytes`) is a finding between underscores, a short
entry of two words is one across a sentence's end (`x. Y`), and a `<` with a letter after it reads
as a tag up to the next `>`, which can only add a finding. A name split across two paragraphs,
spelled with other letters (a look-alike letter, a nickname) or written in an image passes, and so
does a short entry whose gap holds another mark (`x, y`, `x:y`). A list item's text indented four
spaces after a blank line reads as an indented code block. An inline code span that crosses a line
break is read as text, so a backslash-n in it is a finding. A backtick after a backslash, which
CommonMark reads as a plain backtick, opens or closes a span here, so a backslash-n after it on its
line can be read as code where CommonMark reads text, or the reverse. A tag with an `@` in an
attribute (a `mailto:` link) is read as text, not as a blank, so a name with one between its words
passes. An abbreviation outside `ABBREVIATIONS`, or in another case than it is written there
(`DR.`), ends a sentence, so a role word and a verb on either side of it pass, and a word of the
list ends none even where a sentence does end (`etc.`), so the sentences around it are read as
one. An attribution tool outside `_ATTRIBUTION_TOOLS` passes. The report's own `read:` line prints
how many lines were read, how many sat inside code fences and in indented code, and how many
inline code spans the first class skipped on the other lines, so a fence that is never closed
shows as the rest of the body counted as code.

Git is started only through `find_program`, as every program a shipped module starts is, and without
the variables that name another repository (`checks.git_environment`): a hook's `GIT_DIR` does not
choose the list. A work tree whose git folder only `GIT_DIR` names is read as a part of the
repository around it, or as no clone, and the `names:` line then says `GIT_DIR is set and is not
used`, also where the list of the repository around it was read.
"""

from __future__ import annotations

import re
import subprocess
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, replace
from html import unescape
from itertools import groupby
from pathlib import Path

from lemmi_ai_kit.checks import another_git_dir, git_environment, unused_git_dir
from lemmi_ai_kit.programs import find_program

TARGET = "body"
DENY_LIST = Path("info") / "pr-body-deny-list"

LITERAL_NEWLINE = "literal-newline"
NAME = "name"
ROLE_WORD = "role-word"
ATTRIBUTION = "attribution"

ROLE_WORDS: tuple[str, ...] = (
    "colleague",
    "manager",
    "teammate",
    "client",
    "customer",
    "consultant",
    "friend",
    "former",
)
FEEDBACK_PATTERNS: tuple[str, ...] = (
    "review(?:s|ed|ing|er|ers)?",
    "suggest(?:s|ed|ing|ion|ions)?",
    "report(?:s|ed|ing)?",
    "ask(?:s|ed|ing)?",
    "feedback",
)
# A dot after one of these, written as here, ends no sentence: titles, capitalized, and Latin
# shorthand, in lower case, that sit mid-sentence. `ms.` (milliseconds) and `MR.` end one.
ABBREVIATIONS: tuple[str, ...] = (
    "Mr",
    "Mrs",
    "Ms",
    "Dr",
    "Prof",
    "St",
    "vs",
    "cf",
    "etc",
    "approx",
    "incl",
)

_ATTRIBUTION_TOOLS = (
    "claude",
    "codex",
    "cursor",
    "copilot",
    "chatgpt",
    "gemini",
    "grok",
)
_GIT_TIMEOUT_SECONDS = 30
_LINE_BREAK_RE = re.compile(r"\r\n|\r|\n")
_FENCE_RE = re.compile(r"^[ \t]*(`{3,}|~{3,})(.*)$")
_LITERAL_NEWLINE = "\\" + "n"
_ROLE_RE = re.compile(rf"\b(?:{'|'.join(ROLE_WORDS)})s?\b", re.IGNORECASE)
_VERB_RE = re.compile(rf"\b(?:{'|'.join(FEEDBACK_PATTERNS)})\b", re.IGNORECASE)
_TOOL_ALTERNATIVES = "|".join(_ATTRIBUTION_TOOLS)
# The trailer's name is built from its two words, so that no line here holds the trailer's own
# shape, which a push scan flags: a hyphen, a blank or nothing between them, then a hyphen or a
# blank before "by".
_CO_AUTHOR = r"[\s-]?".join(("co", "authored")) + r"[\s-]by"
_ATTRIBUTION_RE = re.compile(
    rf"^\W*(?:{_CO_AUTHOR}(?:\s*:|\s+\W*(?:{_TOOL_ALTERNATIVES})\b)"
    rf"|generated\s+(?:with|by|using)[\s:]+\W*(?:{_TOOL_ALTERNATIVES})\b)",
    re.IGNORECASE,
)
_INDENT_RE = re.compile(r"^(?: {4}|\t)")
_SENTENCE_END_RE = re.compile(r"(?<=[.!?])\s+")
_LIST_MARK_RE = re.compile(r"[ \t]*(?:[-*+]|\d+[.)])[ \t]")
_TAG_RE = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>@]*)?/?>")
_BACKTICKS_RE = re.compile(r"`+")
_JOINING_MARKS = (".", "/", "@")
_LONG_NAME = 6
_BLANK_ESCAPES = "abfnrtv"
_ESCAPE_DIGITS = {"x": 2, "u": 4, "U": 8}
_HEX = frozenset("0123456789abcdefABCDEF")
_CLOSING_MARKS = '`*_)]"'
_LINE_MARKS = " \t#>*/"
_PERCENT_RUN_RE = re.compile(r"(?:%[0-9A-Fa-f]{2})+")
FENCE = "fence"
INDENT = "indent"
_NOT_CODE = ""
_SHOWN_COMMON_DIR = "<git common dir>"

_DESCRIPTIONS = {
    LITERAL_NEWLINE: "a backslash and an n outside code: write a real line break",
    NAME: "a name of the deny list or of --names-from is in this line",
    ROLE_WORD: (
        "a role or relationship word beside a feedback verb, on its line or in its sentence"
    ),
    ATTRIBUTION: "an attribution line",
}
_CLASS_ORDER = (LITERAL_NEWLINE, NAME, ROLE_WORD, ATTRIBUTION)


class BodyUnreadable(Exception):
    """The body file cannot be read as UTF-8 text: the one stop that has no findings to print."""


class _GitUnavailable(Exception):
    """Git could not say where the clone's git folder is. The message is fixed text."""


@dataclass(frozen=True)
class Finding:
    line: int
    kind: str


@dataclass(frozen=True)
class Report:
    """What a run prints, line by line, and the exit code it ends with."""

    lines: tuple[str, ...]
    exit_code: int


@dataclass(frozen=True)
class Names:
    """What the body deny list gave: its entries and where they came from, or why not. The note of a
    list that was read is what its line adds where the list may be another clone's."""

    entries: tuple[str, ...]
    shown: str
    checked: bool
    absent: bool
    note: str


def read_body(path: Path, shown: str) -> str:
    """The body file's text. `shown` is how the file is named in a stop, never an absolute path
    the run did not receive."""
    try:
        return path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BodyUnreadable(f"the body file {shown} is not UTF-8 text") from None
    except OSError as error:
        raise BodyUnreadable(
            f"the body file {shown} cannot be read ({type(error).__name__})"
        ) from None


def split_lines(text: str) -> list[str]:
    """The lines of `text`, numbered from 1 by the position, with `\\n`, `\\r\\n` and `\\r` all
    ending one and a final line break ending none."""
    lines = _LINE_BREAK_RE.split(text)
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def code_states(lines: list[str]) -> list[str]:
    """For each line, FENCE for a fence line or a line inside a fenced block, INDENT for a line of an
    indented code block, else the empty string.

    A fence opens with three or more backticks or tildes, indented by any spaces or tabs (a fence
    nested in a list item is indented, and a line of an indented code block that looks like a
    fence is rare) and with no backtick in a backtick fence's info string, and closes on a line of
    the same character, at least as long, with nothing after it. One that never closes holds the
    rest. An indented code block is a line of four spaces or a tab that follows a blank line (or
    opens the body) or another line of the block; blank lines between its lines keep it open. An
    indented line that follows a line of text continues its paragraph and is no code."""
    states: list[str] = []
    opened: str | None = None
    after_blank = True
    in_block = False
    for line in lines:
        fence = _FENCE_RE.match(line)
        if opened is not None:
            states.append(FENCE)
            if (
                fence is not None
                and fence[1][0] == opened[0]
                and len(fence[1]) >= len(opened)
                and not fence[2].strip()
            ):
                opened = None
            continue
        if fence is not None and not (fence[1][0] == "`" and "`" in fence[2]):
            opened, after_blank, in_block = fence[1], False, False
            states.append(FENCE)
        elif not line.strip():
            states.append(_NOT_CODE)
            after_blank = True
        elif _INDENT_RE.match(line) and (after_blank or in_block):
            states.append(INDENT)
            after_blank, in_block = False, True
        else:
            states.append(_NOT_CODE)
            after_blank, in_block = False, False
    return states


def _paragraphs(lines: list[str]) -> Iterator[list[tuple[int, str]]]:
    """The runs of lines between blank lines, each line with its number from 1."""
    group: list[tuple[int, str]] = []
    for number, line in enumerate(lines, start=1):
        if line.strip():
            group.append((number, line))
        elif group:
            yield group
            group = []
    if group:
        yield group


@dataclass(frozen=True)
class _Stream:
    """The letters and digits of a text as one string, in NFC and case-folded, and where its
    words and the gaps between them are: a word ends at a gap and where the case changes from
    lower to upper or a letter meets a digit; a gap is any run of other characters."""

    text: str
    lines: list[int]  # the line each character is on
    gaps: dict[int, str]  # where a gap stood: it, less blanks, `-`, `_`, line marks
    starts: set[int]  # where a word starts, but for the `s` of a possessive
    ends: set[int]

    def holds_at(self, start: int, name: _Stream) -> bool:
        """Whether `name`, found at `start`, counts. An entry of `_LONG_NAME` letters and digits
        or more counts anywhere in a word, and over a gap it does not have itself (`sentry` in
        `reports entry`) only from the start of a word to the end of one. A shorter entry
        counts only so, and over no gap but its own, where the text's separator is the entry's
        own or one of `_JOINING_MARKS`, as an address, a path or a handle joins words."""
        size = len(name.text)
        whole = start in self.starts and start + size in self.ends
        inside = {
            place: self.gaps[start + place]
            for place in range(1, size)
            if start + place in self.gaps
        }
        if size >= _LONG_NAME:
            return whole or inside.keys() <= name.gaps.keys()
        return whole and all(
            place in name.gaps and gap in (name.gaps[place], *_JOINING_MARKS)
            for place, gap in inside.items()
        )


def _separator(gap: str) -> str:
    """What a gap holds less its blanks, `-` and `_`, and less the marks that begin a line of a
    quotation or a comment, so that `> ` before a wrapped line is no separator."""
    head, *rest = gap.split("\n")
    marks = head + "".join(line.lstrip(_LINE_MARKS) for line in rest)
    return "".join(char for char in marks if not (char.isspace() or char in "-_"))


def _starts_word(before: str, char: str, after: str) -> bool:
    """Whether a word starts at `char` inside a run of letters and digits, `after` being the (up
    to) two characters that follow it in the run: at a capital after a lower-case letter, between
    a letter and a digit, and at the last capital of a run of capitals that a lower-case letter
    follows (`XYZClient` reads `XYZ` and `Client`), unless that lower-case tail is a lone `s`, a
    plural (`TODOs` is one word)."""
    plural = after[:1] == "s" and not after[1:2].islower()
    return (
        (before.islower() and char.isupper())
        or before.isalpha() != char.isalpha()
        or (before.isupper() and char.isupper() and after[:1].islower() and not plural)
    )


def _stream_of(text: str, first: int = 1) -> _Stream:
    kept: list[str] = []
    lines: list[int] = []
    gaps: dict[int, str] = {}
    starts: set[int] = set()
    ends: set[int] = set()
    number, gap, last = first, "", ""
    plain = unicodedata.normalize("NFC", text).replace("\u2019", "'")
    for is_word, run in groupby(plain, str.isalnum):
        piece = "".join(run)
        if not is_word:
            gap = piece
            gaps[len(kept)] = _separator(piece)
            number += piece.count("\n")
            continue
        # the `s` of `Eve's` is no word of its own
        possessive = (
            last
            and gap.strip(_CLOSING_MARKS) == "'"
            and (piece == "s" or (piece == "S" and last.isupper()))
        )
        if not possessive:
            starts.add(len(kept))
        last = piece[-1]
        for place, char in enumerate(piece):
            if place and _starts_word(
                piece[place - 1], char, piece[place + 1 : place + 3]
            ):
                starts.add(len(kept))
                ends.add(len(kept))
            kept.extend(char.casefold())
            lines.extend([number] * (len(kept) - len(lines)))
        ends.add(len(kept))
    return _Stream("".join(kept), lines, gaps, starts, ends)


def _unquoted(text: str) -> str:
    """`text` with each run of `%XX` escapes read as UTF-8, as `urllib.parse.unquote` reads it: that
    module is a network module, which no shipped script imports."""
    return _PERCENT_RUN_RE.sub(
        lambda run: bytes.fromhex(run[0].replace("%", "")).decode("utf-8", "replace"),
        text,
    )


def _decoded(text: str, blanks: str) -> str:
    """The text with its percent, backslash and HTML escapes read as what they stand for, so
    that `two%20words`, `two\\nwords` and `two&nbsp;words` are two words. `blanks` are the
    letters that make a blank after a backslash: with none, the `n` of `docs\\name` stays a
    letter. Each line is decoded on its own and a line break in it becomes a blank, so a line
    keeps its number."""
    out: list[str] = []
    for line in text.split("\n"):
        head, *tails = _unquoted(line).split("\\")
        parts = [head]
        for tail in tails:
            digits = tail[1 : 1 + _ESCAPE_DIGITS.get(tail[:1], 0)]
            if digits and _HEX.issuperset(digits):
                parts.append(f"&#x{digits};{tail[1 + len(digits) :]}")
            elif tail and tail[0] in blanks:
                parts.append(f" {tail[1:]}")
            else:
                parts.append(f"\\{tail}")
        out.append(unescape("".join(parts)).replace("\n", " "))
    return "\n".join(out)


def _untagged(text: str) -> str:
    """The text with every HTML tag that holds no `@` read as a blank, so that `x<br>y` and
    `<b>x</b> y` are two words. A line break inside a tag is kept, so a line keeps its number; an
    address in angle brackets (`<x@example.invalid>`) is no tag, nor is a tag with an `@` in an
    attribute (a `mailto:` link)."""
    return _TAG_RE.sub(lambda tag: " " + "\n" * tag[0].count("\n"), text)


def _places(text: str, wanted: str) -> Iterator[int]:
    start = text.find(wanted)
    while start != -1:
        yield start
        start = text.find(wanted, start + 1)


def find_name_lines(lines: list[str], names: tuple[str, ...]) -> set[int]:
    """The lines where a list entry's match starts, read in each paragraph (the lines between
    blank lines, joined) as written and with its escapes decoded, each of those also with its HTML
    tags read as blanks. Every entry holds a letter or a digit (`read_names` drops the others)."""
    streams = [_stream_of(name) for name in names]
    found: set[int] = set()
    for group in _paragraphs(lines):
        text = "\n".join(line for _, line in group)
        forms = {text, _decoded(text, _BLANK_ESCAPES), _decoded(text, "")}
        for form in forms | {_untagged(form) for form in forms}:
            stream = _stream_of(form, group[0][0])
            for name in streams:
                for start in _places(stream.text, name.text):
                    if stream.holds_at(start, name):
                        found.add(stream.lines[start])
    return found


def _role_beside_verb(text: str) -> re.Match[str] | None:
    """The first role word of `text`, when `text` also holds a feedback verb."""
    role = _ROLE_RE.search(text)
    return role if role and _VERB_RE.search(text) else None


def _ends_sentence(text: str, mark: int) -> bool:
    """Whether the `.`, `!` or `?` at `mark` ends a sentence: a dot after a single letter (an
    initial, the parts of `i.e.` and `e.g.`) or after a word of `ABBREVIATIONS`, in the case
    written there, does not."""
    if text[mark] != ".":
        return True
    start = mark
    while start and text[start - 1].isalnum():
        start -= 1
    word = text[start:mark]
    return not ((len(word) == 1 and word.isalpha()) or word in ABBREVIATIONS)


def _sentence_starts(group: list[tuple[int, str]], text: str) -> list[int]:
    """Where each sentence of a paragraph's joined `text` starts: at its top, after a mark that
    ends one and the white space behind it, and at a line that opens with a list mark."""
    starts = {0}
    starts.update(
        end.end()
        for end in _SENTENCE_END_RE.finditer(text)
        if _ends_sentence(text, end.start() - 1)
    )
    offset = 0
    for _, line in group:
        if _LIST_MARK_RE.match(line):
            starts.add(offset)
        offset += len(line) + 1
    return sorted(starts)


def find_role_lines(lines: list[str]) -> set[int]:
    """The lines that hold a role word beside a feedback verb: both on one line, or both in one
    sentence of a paragraph (the lines between blank lines, joined; a sentence ends at `.`, `!`
    or `?` before white space, but for an abbreviation's dot, and a line that opens with a list
    mark starts one), then on the line of the sentence's first role word."""
    found = {
        number for number, line in enumerate(lines, start=1) if _role_beside_verb(line)
    }
    for group in _paragraphs(lines):
        text = "\n".join(line for _, line in group)
        line_of = [number for number, line in group for _ in range(len(line) + 1)]
        starts = _sentence_starts(group, text)
        for start, stop in zip(starts, [*starts[1:], len(text)], strict=True):
            role = _role_beside_verb(text[start:stop])
            if role:
                found.add(line_of[start + role.start()])
    return found


def _outside_spans(line: str) -> tuple[str, int]:
    """`line` with each inline code span cut out, a blank in its place so that no sequence forms
    across the cut, and how many spans there were. A run of backticks opens a span and the next
    run of the same length on the line closes it, as CommonMark reads it but for a backtick after
    a backslash, which CommonMark reads as a plain backtick and this reads as a run; a run with no
    such closer is text."""
    runs = [run.span() for run in _BACKTICKS_RE.finditer(line)]
    kept: list[str] = []
    at = spans = index = 0
    while index < len(runs):
        start, end = runs[index]
        closer = next(
            (
                later
                for later in range(index + 1, len(runs))
                if runs[later][1] - runs[later][0] == end - start
            ),
            None,
        )
        if closer is None:
            index += 1
            continue
        kept.append(line[at:start])
        at, index, spans = runs[closer][1], closer + 1, spans + 1
    kept.append(line[at:])
    return " ".join(kept), spans


def find_findings(
    lines: list[str], states: list[str], names: tuple[str, ...], attribution: bool
) -> list[Finding]:
    """Every finding of the body, by line and then by class, once per class per line."""
    found = [Finding(number, NAME) for number in find_name_lines(lines, names)]
    found += [Finding(number, ROLE_WORD) for number in find_role_lines(lines)]
    for number, (line, state) in enumerate(zip(lines, states, strict=True), start=1):
        if state == _NOT_CODE and _LITERAL_NEWLINE in _outside_spans(line)[0]:
            found.append(Finding(number, LITERAL_NEWLINE))
        if attribution and _ATTRIBUTION_RE.match(line):
            found.append(Finding(number, ATTRIBUTION))
    return sorted(found, key=lambda f: (f.line, _CLASS_ORDER.index(f.kind)))


def _git_common_dir(root: Path) -> Path:
    """The clone's common git folder, asked of git in `root`. What git says about a failure is
    not repeated: its message can carry an absolute path, and this output is pasted around."""
    try:
        done = subprocess.run(
            [find_program("git"), "rev-parse", "--git-common-dir"],
            cwd=root,
            capture_output=True,
            stdin=subprocess.DEVNULL,
            env=git_environment(),
            timeout=_GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise _GitUnavailable(
            f"git did not answer within {_GIT_TIMEOUT_SECONDS} seconds"
        ) from None
    except (OSError, subprocess.SubprocessError) as error:
        raise _GitUnavailable(
            f"git could not be started ({type(error).__name__})"
        ) from None
    answer = done.stdout.decode("utf-8", "replace").strip()
    if done.returncode != 0 or not answer:
        raise _GitUnavailable(
            f"git rev-parse --git-common-dir gave no folder (exit {done.returncode}), "
            f"so this is not a clone it can read{unused_git_dir()}"
        )
    folder = Path(answer)
    return (folder if folder.is_absolute() else root / folder).resolve()


def _shown(path: Path, root: Path) -> str:
    """The list's path as the report says it: relative to the project root when the list is
    inside it, else under `<git common dir>`, never an absolute path of the machine."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return f"{_SHOWN_COMMON_DIR}/{DENY_LIST.as_posix()}"


def read_names(root: Path) -> Names:
    """The clone's body deny list, read, absent or not readable, each said as it is. `root` is the
    resolved project root, as the command's own lookup gives it."""
    try:
        path = _git_common_dir(root) / DENY_LIST
    except _GitUnavailable as error:
        return Names(
            (),
            "",
            False,
            False,
            f"git could not say where this clone's git folder is: {error}",
        )
    shown = _shown(path, root)
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except (FileNotFoundError, NotADirectoryError):
        return Names((), shown, False, True, f"no list at {shown}{unused_git_dir()}")
    except UnicodeDecodeError:
        return Names((), shown, False, False, f"the list at {shown} is not UTF-8 text")
    except OSError as error:
        return Names(
            (),
            shown,
            False,
            False,
            f"the list at {shown} cannot be read ({type(error).__name__})",
        )
    entries = tuple(
        entry
        for entry in (line.strip() for line in split_lines(text))
        if _stream_of(entry).text and not entry.startswith("#")
    )
    unused = unused_git_dir() if another_git_dir(root) else ""
    return Names(entries, shown, True, False, unused)


def add_folder(names: Names, folder: Path) -> Names:
    """`names` and, as further entries, the file names of `folder` without their last extension. A
    folder that gives none is a list that could not be read; the folder is named by its option,
    never by its path, which can hold a name itself."""
    try:
        stems = [
            path.stem
            for path in sorted(folder.iterdir())
            if path.is_file() and not path.name.startswith(".")
        ]
    except OSError as error:
        problem = f"cannot be read ({type(error).__name__})"
        stems = []
    else:
        problem = "gives no file name to look for"
    found = tuple(stem for stem in stems if _stream_of(stem).text)
    if not found:
        note = f"the folder of --names-from {problem}"
        if not (names.checked or names.absent):
            note = f"{names.note}; {note}"
        return replace(names, checked=False, absent=False, note=note)
    entries = tuple(dict.fromkeys((*names.entries, *found)))
    if names.absent:
        note = f"; {names.note}"
        return Names(entries, "the folder of --names-from", True, False, note)
    shown = f"{names.shown} and the folder of --names-from"
    return replace(names, entries=entries, shown=shown)


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def build_report(
    text: str, shown: str, names: Names, *, strict: bool, attribution: bool
) -> Report:
    """The report of one body: its scan surface, each finding, what was and was not checked,
    and the exit code."""
    lines = split_lines(text)
    states = code_states(lines)
    findings = find_findings(lines, states, names.entries, attribution)
    spans = sum(
        _outside_spans(line)[1]
        for line, state in zip(lines, states, strict=True)
        if state == _NOT_CODE
    )
    out = [
        f"lint body: {shown}",
        f"read: {len(lines)} lines, {states.count(FENCE)} inside code fences, "
        f"{states.count(INDENT)} in indented code, {spans} inline code spans",
    ]
    out += [f"line {f.line}: {f.kind}: {_DESCRIPTIONS[f.kind]}" for f in findings]
    if names.checked:
        out.append(
            f"names: checked {_count(len(names.entries), 'name')} from {names.shown}{names.note}"
        )
    else:
        out.append(f"names: NOT CHECKED ({names.note})")
    out.append(
        "attribution: checked"
        if attribution
        else "attribution: not checked (--no-attribution not given)"
    )
    if strict and findings:
        code = 1
        verdict = f"{_count(len(findings), 'finding')}, and --strict: exit 1"
    elif not names.checked and (strict or not names.absent):
        code = 2
        verdict = "names could not be checked: exit 2, never a pass"
    elif strict:
        code = 0
        verdict = f"{_count(len(findings), 'finding')}, and --strict: exit 0"
    else:
        code = 0
        verdict = (
            f"{_count(len(findings), 'finding')}, report-only: exit 0 "
            "(--strict makes a finding exit 1)"
        )
    out.append(f"result: {verdict}")
    return Report(tuple(out), code)
