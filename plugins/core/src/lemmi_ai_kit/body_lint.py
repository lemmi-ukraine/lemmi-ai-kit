"""`lint body FILE`: read a pull request's text before it is posted. Report-only by default.

A body is written to a file first, linted, posted with `gh ... --body-file`, and read back. The
check looks for four classes and says, for each finding, the line and the class id, never the
text: a report that quoted a name or a line would put it in a terminal log or a pasted comment.

- `literal-newline`: a backslash and an `n` outside a code fence. A body written through a shell
  string reaches the page with the two characters in place of a line break.
- `name`: a line of the clone's body deny list found in a line of the body, in any case. The list
  is `info/pr-body-deny-list` in the clone's git folder (`git rev-parse --git-common-dir`, so a
  linked worktree reads its main clone's), one literal per line, a blank line or a `#` line
  skipped. It is never tracked: it holds the names the repository must not carry.
- `role-word`: a role or relationship word (`ROLE_WORDS`, a starting list, uncalibrated) on a
  line that also holds a feedback verb (`FEEDBACK_VERBS`), both as whole words and in any case.
  A word alone is not a finding: only the pair says who gave feedback.
- `attribution`: a line that begins with a trailer or with "generated with <tool>" (symbols and
  list marks before it are skipped), only when `--no-attribution` asks; that rule is the
  repository owner's, not every adopter's.

THE EXITS. 0 for a clean body and, report-only, for a body with findings; with `--strict` a
finding exits 1. 2 is "could not check", and it is never a clean pass: a body file that cannot be
read (the one stop that prints no findings), a git that cannot say where the clone's git folder
is, and a list that exists and cannot be read are exit 2, each named on a `names: NOT CHECKED`
line while the checks that did run still report. No list at all is `names: NOT CHECKED (no list
at <path>)` and exit 0, or 2 under `--strict` when no finding already makes it 1.

WHAT IT DOES NOT SEE. A name is a literal: a list entry written with other separators than the
body's, or a name split across two lines, passes. A code span is read as prose, so a body that
quotes the two characters of the first class in backticks is a finding, to be reworded or
fenced. An attribution tool outside `_ATTRIBUTION_TOOLS` passes. The report's own `read:` line
prints how many lines were read and how many sat inside code fences, so a fence that is never
closed shows as the rest of the body counted as code.

Git is started only through `find_program`, as every program a shipped module starts is.
"""

from __future__ import annotations

import os
import re
import subprocess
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
FEEDBACK_VERBS: tuple[str, ...] = (
    "reviewed",
    "suggested",
    "reported",
    "asked",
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
_ROLE_RE = re.compile(rf"\b(?:{'|'.join(ROLE_WORDS)})\b", re.IGNORECASE)
_VERB_RE = re.compile(rf"\b(?:{'|'.join(FEEDBACK_VERBS)})\b", re.IGNORECASE)
_ATTRIBUTION_RE = re.compile(
    r"^\W*(?:co-authored-by\s*:"
    rf"|generated\s+(?:with|by)\s+\W*(?:{'|'.join(_ATTRIBUTION_TOOLS)})\b)",
    re.IGNORECASE,
)

_DESCRIPTIONS = {
    LITERAL_NEWLINE: "a backslash and an n outside a code fence: write a real line break",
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
    path: Path | None
    checked: bool
    absent: bool
    note: str


def read_body(path: Path, shown: str) -> str:
    """The body file's text. `shown` is how the file is named in a stop, never an absolute path
    the run did not receive."""
    try:
        return path.read_bytes().decode("utf-8")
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


def fenced_lines(lines: list[str]) -> list[bool]:
    """For each line, whether it is a fence line or inside a fenced block. A fence opens with
    three or more backticks or tildes, indented by any spaces or tabs (a fence nested in a list
    item is indented, and a line of an indented code block that looks like a fence is rare) and
    with no backtick in a backtick fence's info string, and closes on a line of the same
    character, at least as long, with nothing after it. One that never closes holds the rest."""
    marks: list[bool] = []
    opened: str | None = None
    for line in lines:
        fence = _FENCE_RE.match(line)
        if opened is None:
            if fence is not None and not (fence[1][0] == "`" and "`" in fence[2]):
                opened = fence[1]
                marks.append(True)
            else:
                marks.append(False)
            continue
        marks.append(True)
        if (
            fence is not None
            and fence[1][0] == opened[0]
            and len(fence[1]) >= len(opened)
            and not fence[2].strip()
        ):
            opened = None
    return marks


def find_findings(
    lines: list[str], fenced: list[bool], names: tuple[str, ...], attribution: bool
) -> list[Finding]:
    """Every finding of the body, by line and then by class, once per class per line."""
    lowered = [name.casefold() for name in names]
    found: list[Finding] = []
    for number, (line, inside) in enumerate(zip(lines, fenced, strict=True), start=1):
        if not inside and _LITERAL_NEWLINE in line:
            found.append(Finding(number, LITERAL_NEWLINE))
        folded = line.casefold()
        if any(name in folded for name in lowered):
            found.append(Finding(number, NAME))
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
    return folder if folder.is_absolute() else root / folder


def read_names(root: Path) -> Names:
    """The clone's body deny list, read, absent or not readable, each said as it is."""
    try:
        path = _git_common_dir(root) / DENY_LIST
    except _GitUnavailable as error:
        return Names(
            (),
            None,
            False,
            False,
            f"git could not say where this clone's git folder is: {error}",
        )
    try:
        text = path.read_bytes().decode("utf-8")
    except (FileNotFoundError, NotADirectoryError):
        return Names((), path, False, True, f"no list at {path}")
    except UnicodeDecodeError:
        return Names((), path, False, False, f"the list at {path} is not UTF-8 text")
    except OSError as error:
        return Names(
            (),
            path,
            False,
            False,
            f"the list at {path} cannot be read ({type(error).__name__})",
        )
    entries = tuple(
        entry
        for entry in (line.strip() for line in split_lines(text))
        if entry and not entry.startswith("#")
    )
    return Names(entries, path, True, False, "")


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def build_report(
    text: str, shown: str, names: Names, *, strict: bool, attribution: bool
) -> Report:
    """The report of one body: its scan surface, each finding, what was and was not checked,
    and the exit code."""
    lines = split_lines(text)
    fenced = fenced_lines(lines)
    findings = find_findings(lines, fenced, names.entries, attribution)
    out = [
        f"lint body: {shown}",
        f"read: {len(lines)} lines, {sum(fenced)} inside code fences",
    ]
    out += [f"line {f.line}: {f.kind}: {_DESCRIPTIONS[f.kind]}" for f in findings]
    if names.checked:
        out.append(
            f"names: checked {_count(len(names.entries), 'name')} from {names.path}"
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
    else:
        code = 0
        verdict = (
            f"{_count(len(findings), 'finding')}, report-only: exit 0 "
            "(--strict makes a finding exit 1)"
        )
    out.append(f"result: {verdict}")
    return Report(tuple(out), code)
