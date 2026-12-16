"""`lint body FILE`: read a pull request's text before it is posted. Report-only by default.

A body is written to a file first, linted, posted with `gh ... --body-file`, and read back. The
check looks for four classes and says, for each finding, the line and the class id, never the
text: a report that quoted a name or a line would put it in a terminal log or a pasted comment.

- `literal-newline`: a backslash and an `n` outside code. A body written through a shell string
  reaches the page with the two characters in place of a line break. Code is a fenced block and an
  indented code block (four spaces or a tab, after a blank line or at the top, as CommonMark reads
  it; an indented line that continues a paragraph is no code).
- `name`: a line of the clone's body deny list found in the body, in any case. The list is
  `info/pr-body-deny-list` in the clone's git folder (`git rev-parse --git-common-dir`, so a linked
  worktree reads its main clone's), one literal per line, a blank line or a `#` line skipped. It is
  never tracked: it holds the names the repository must not carry. A name is compared with
  whitespace, `_`, `-`, `*`, `~` and backticks removed from both sides, so a hard wrap, a double
  space, markup, an underscore, a hyphen or no separator at all does not hide it; the match runs
  across the lines of one paragraph and the finding is on the line where it starts. An entry of 6
  or more letters and digits matches anywhere, a shorter one only at word edges (`Eve` is no
  finding in `every`).
- `role-word`: a role or relationship word (`ROLE_WORDS`, with an optional plural) on a line that
  also holds a feedback verb (`FEEDBACK_PATTERNS`: review, suggest, report and ask, each bare and
  in its s, ed and ing forms, the agent noun of review, the noun of suggest, and feedback), both as
  whole words, in any case and in either order. Both lists are starting lists, uncalibrated. A word
  alone is not a finding: only the pair says who gave feedback. The bare verbs are also nouns, so a
  noun use beside a role word is a finding too, accepted like the two named below.
- `attribution`: a line that begins with a co-author trailer (with its colon, or without it when a
  tool follows) or with "generated with, by or using <tool>" (symbols and list marks before it
  are skipped), only when `--no-attribution` asks; that rule is the repository owner's, not every
  adopter's.

A body or a list saved with a UTF-8 byte order mark is read without it.

THE EXITS. 0 for a clean body and, report-only, for a body with findings; with `--strict` a
finding exits 1. 2 is "could not check", and it is never a clean pass: a body file that cannot be
read (the one stop that prints no findings), a git that cannot say where the clone's git folder
is, and a list that exists and cannot be read are exit 2, each named on a `names: NOT CHECKED`
line while the checks that did run still report. No list at all is `names: NOT CHECKED (no list
at <path>)` and exit 0, or 2 under `--strict` when no finding already makes it 1. The path is
shown relative to the project root when the list is inside it, else as
`<git common dir>/info/pr-body-deny-list`, never as an absolute path of the machine.

WHAT IT DOES NOT SEE, and the findings it makes that it should not. Accepted, because a report-only
check that reads a line cannot tell them from the real thing: a Windows path with a `\\new\\folder`
part reads as the first class, and "The HTTP client reported a timeout." as the third. A name with
other punctuation inside it (a dot, an apostrophe) than the separators above, or one split across
two paragraphs, passes. A list item's text indented four spaces after a blank line reads as an
indented code block. A code span is read as prose, so a body that quotes the two characters of the
first class in backticks is a finding, to be reworded or fenced. An attribution tool outside
`_ATTRIBUTION_TOOLS` passes. The report's own `read:` line prints how many lines were read and how
many sat inside code fences and in indented code, so a fence that is never closed shows as the rest
of the body counted as code.

Git is started only through `find_program`, as every program a shipped module starts is.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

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
_ATTRIBUTION_RE = re.compile(
    rf"^\W*(?:co-authored-by(?:\s*:|\s+\W*(?:{_TOOL_ALTERNATIVES})\b)"
    rf"|generated\s+(?:with|by|using)[\s:]+\W*(?:{_TOOL_ALTERNATIVES})\b)",
    re.IGNORECASE,
)
_INDENT_RE = re.compile(r"^(?: {4}|\t)")
_SEPARATORS = frozenset("_-*~`")
_ANYWHERE_FROM = 6
FENCE = "fence"
INDENT = "indent"
_NOT_CODE = ""
_SHOWN_COMMON_DIR = "<git common dir>"

_DESCRIPTIONS = {
    LITERAL_NEWLINE: "a backslash and an n outside code: write a real line break",
    NAME: "a line of the clone's body deny list is in this line",
    ROLE_WORD: "a role or relationship word on a line that also holds a feedback verb",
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
    """What the body deny list gave: its entries and where they came from, or why not."""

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


def _is_separator(char: str) -> bool:
    return char.isspace() or char in _SEPARATORS


def _squeeze(text: str) -> str:
    """`text` in lower case, with whitespace and the markup separators removed."""
    return "".join(
        folded for char in text if not _is_separator(char) for folded in char.casefold()
    )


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


def _at_word_edge(text: str, index: int) -> bool:
    """Whether `text` has no letter, digit or underscore at `index` (or none at all there)."""
    return not 0 <= index < len(text) or not (
        text[index].isalnum() or text[index] == "_"
    )


def find_name_lines(lines: list[str], names: tuple[str, ...]) -> set[int]:
    """The lines where a list entry's match starts; every entry is non-empty once squeezed
    (`read_names` drops the others). Entry and text are compared with whitespace,
    `_`, `-`, `*`, `~` and backticks removed, across the lines of one paragraph; an entry of
    `_ANYWHERE_FROM` letters and digits or more matches anywhere, a shorter one only where the
    characters around the match in the text itself are no letter, digit or underscore."""
    prepared = [
        (squeezed, sum(char.isalnum() for char in squeezed) >= _ANYWHERE_FROM)
        for squeezed in map(_squeeze, names)
    ]
    found: set[int] = set()
    for group in _paragraphs(lines):
        joined = "\n".join(text for _, text in group)
        line_of = [number for number, text in group for _ in range(len(text) + 1)]
        kept: list[str] = []
        origin: list[int] = []
        for index, char in enumerate(joined):
            if not _is_separator(char):
                for folded in char.casefold():
                    kept.append(folded)
                    origin.append(index)
        flat = "".join(kept)
        for entry, anywhere in prepared:
            at = flat.find(entry)
            while at != -1:
                first, last = origin[at], origin[at + len(entry) - 1]
                if anywhere or (
                    _at_word_edge(joined, first - 1) and _at_word_edge(joined, last + 1)
                ):
                    found.add(line_of[first])
                at = flat.find(entry, at + 1)
    return found


def find_findings(
    lines: list[str], states: list[str], names: tuple[str, ...], attribution: bool
) -> list[Finding]:
    """Every finding of the body, by line and then by class, once per class per line."""
    found = [Finding(number, NAME) for number in find_name_lines(lines, names)]
    for number, (line, state) in enumerate(zip(lines, states, strict=True), start=1):
        if state == _NOT_CODE and _LITERAL_NEWLINE in line:
            found.append(Finding(number, LITERAL_NEWLINE))
        if _ROLE_RE.search(line) and _VERB_RE.search(line):
            found.append(Finding(number, ROLE_WORD))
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
            env={**os.environ, "MSYS_NO_PATHCONV": "1"},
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
            "so this is not a clone it can read"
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
        return Names((), shown, False, True, f"no list at {shown}")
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
        if _squeeze(entry) and not entry.startswith("#")
    )
    return Names(entries, shown, True, False, "")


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
    out = [
        f"lint body: {shown}",
        f"read: {len(lines)} lines, {states.count(FENCE)} inside code fences, "
        f"{states.count(INDENT)} in indented code",
    ]
    out += [f"line {f.line}: {f.kind}: {_DESCRIPTIONS[f.kind]}" for f in findings]
    if names.checked:
        out.append(
            f"names: checked {_count(len(names.entries), 'name')} from {names.shown}"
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
