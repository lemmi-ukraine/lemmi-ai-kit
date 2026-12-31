"""`board`: how far along a plan is, read from its `tasks.md` files and nothing else. Read-only.

A task is a `### Task <id>: <title>` or `### T<n>: <title>` block under `## Task List` (`Task T3`
names task 3), with a `Status` bullet that begins `[x]` (closed) or `[ ]` (open) and a `Depends
on` bullet. Depends on holds parts separated by commas or semicolons outside parentheses, a
leading `and` dropped. A part is `None` (or `N/A`, or `-`), with at most a note after it in
parentheses, after a dash or after a period, which names no task; a reference to tasks of this
plan (`Task 2`, `T2`, `2`, `Tasks 1 and 3`, `Tasks 1 to 4`, at most 1,000 in a range), then
nothing, a note in parentheses, or words (`Task 7 landed`, never after a bare number), which make
the part an outside wait as well; or, when it does not start as a task reference, an outside
wait. A note or words may name only tasks the field's own references name (`Task2`, `Task-2`,
`task #2`, `t2` and `T 2` name task 2; `Tasks 1-3`, `1 or 3`, `1/3` and `1 & 3` name each task,
a dash between numbers as `to`), and so may a None part's note when the field names tasks. The board prints a line
per file with its closed, ready and blocked tasks, then one total, `Progress: <n> of <N> plan
tasks closed`, then `; about <H> h left (measured over <k> closed tasks)` or `; ETA unknown`,
and after an estimate the line it rests on, `estimate basis: median gap <G> times <m> open
tasks`. Three rules hold, because a board that guesses is worse than none:

1. **A file it cannot read gives no figure.** Whatever could hide a task or a dependency is
   refused: a task with no Status or Depends on bullet, two of one, or one indented, quoted or
   marked other than `- `; a Status that begins with neither box, or a closed one that holds two
   different times; an empty Depends on, or a part of one that starts as a task reference (`Task`,
   `Tasks`, `T<digit>`, a digit) and does not read as one, stops at `and` or `to`, or is a bare
   number with words after it; a note or words that name a task the field's own references do not
   name; a number that may be a task in a note that names one or starts with a join (`Tasks 1
   through 3`, `and 3`); a list, a code block or a second paragraph inside the Depends on bullet;
   a line at the margin that Markdown joins to either bullet (a table row and HTML other than a
   comment too); a Status with a box, or a Depends on, under no task heading; a task id no
   reference can name (`Task A`); a task heading that is not a level-3 heading at the margin under
   `## Task List`: under another heading, indented, quoted, inside a list item, or a setext
   heading (a paragraph over `===` or `---`); a code fence whose block Markdown may end elsewhere
   or not read at all (`_unplaced_fences`); a heading or a field bullet inside an HTML comment.
   Where such a shape cannot be told from a harmless one, it is refused. Each line names the file,
   the line and how to fix it, no `Progress:` line is printed, exit 2.
   Not seen: a task straight under an HTML tag (`<pre>`, `<div>`, `<details>`) is counted, though
   Markdown shows none; a setext heading in bold or code is no task; a dependency that a note names
   in words (`after task two`), or as a number with no task beside it (`needs 3`), is dropped.
2. **Ready means every dependency is closed.** A dependency that is open or names no task of the
   plan keeps a task blocked, and so does every outside wait ("the owner's word", the words of
   `Task 7 landed`), printed as written. A dependency that names no task, or a cycle, is a
   broken graph: exit 1. Exit 2 wins over 1.
3. **An estimate only from measured times.** The one UTC stamp in a closed Status
   (`[x] Done 2026-12-15T14:00Z`) is its closing time. The estimate is the median gap between
   consecutive closing times, times the open tasks, never under 0.1 h while one is open, and a
   line of its own names both and the floor; it needs two closing times that differ. Tasks that
   close at one time share the gap before it, each counted once in the median.

The hand-offs of a plan's slug, its folder's name, are read from the `.ai/handoffs/` of the
project that holds the plan's nearest `.specs/` folder (a repository nested under the root, or a
main checkout read from a worktree), or, when that project has none, of the project root. One
written after the file's last change prints a `may be stale` note while tasks are open, and a
note says so when no hand-off folder was read: notes, never findings, so the exit code is
unchanged.
"""

from __future__ import annotations

import os
import re
import statistics
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from itertools import pairwise, takewhile
from pathlib import Path

from lemmi_ai_kit import spec_tables
from lemmi_ai_kit.spec_tables import CouldNotMeasure, SourceLine

STATUS = "Status"
DEPENDS = "Depends on"
FIELDS = (STATUS, DEPENDS)
TASK_LIST = "Task List"
T_HEADING_RE = re.compile(r"T(?P<id>[0-9]+)\s*:\s*(?P<title>.*)")
T_ID_RE = re.compile(r"T(?P<id>[0-9].*)")  # a heading's `Task T3` names task 3
# A task reference: `Task 2`, `Tasks 2`, `T2` or `2`, several joined by `and`, or a range
# `Tasks 1 to 4`; a note in parentheses after it is not part of it.
_ID = r"T?[0-9]+(?:\.[0-9]+)*[a-z]?"
_WORD = r"(?:Tasks?\s+)?"
LIST_RE = re.compile(rf"{_WORD}{_ID}(?:\s+and\s+{_WORD}{_ID})*")
RANGE_RE = re.compile(rf"{_WORD}T?(?P<low>[0-9]+)\s+to\s+{_WORD}T?(?P<high>[0-9]+)")
ID_RE = re.compile(r"(?<![\w.])T?(?P<id>[0-9]+(?:\.[0-9]+)*[a-z]?)")
REFERENCE_START_RE = re.compile(r"Tasks?\b|T?[0-9]")
MAX_RANGE = 1000  # a longer range is a typo, and printing it would flood the board
# The tasks a note names: `Task 2`, `Task2`, `Task-2`, `task #2`, `T2`, `t2`, `T 2`, and runs of
# them joined by a comma, `and`, `or`, `/`, `&`, `to` or a dash (`Tasks 1 to 4`, `Tasks 1-3`,
# `T1 to T3 and T5`), a dash between two numbers read as `to`. A bare number is no task (`PR 12`,
# `wave 4`). A note may name only tasks the field's own references name: any other may be a
# dependency the board would not read.
_NOTE_ID_PREFIX = r"#?(?:[Tt][ \t-]?)?"
_NOTE_ID = rf"{_NOTE_ID_PREFIX}[0-9]+(?:\.[0-9]+)*[a-z]?"
_NOTE_JOIN = r"\s*(?:,\s*(?:and|or)\b|,|/|&|\band\b|\bor\b|\bto\b|[-\u2013\u2014])\s*"
_NOTE_RUN = rf"{_NOTE_ID}(?:{_NOTE_JOIN}{_NOTE_ID})*"
NOTE_TASKS_RE = re.compile(
    rf"\b[Tt]asks?[ \t-]*(?P<word>{_NOTE_RUN})"
    rf"|(?<![\w.])(?P<short>(?=[Tt][ \t-]?[0-9]){_NOTE_RUN})"
)
# One id of a run, found in turn, so `T-2` stays one id where a dash also joins two.
NOTE_ONE_ID_RE = re.compile(rf"{_NOTE_ID_PREFIX}(?P<id>[0-9]+(?:\.[0-9]+)*[a-z]?)")
RANGE_JOINS = ("to", "-", "\u2013", "\u2014")
# A note that speaks of tasks: it names one, or starts by joining a number to the reference
# before it (`and 3`). The output drops a note, so in such a note each number the runs above do
# not read is refused, as a task joined in a form unknown here (`Tasks 1 through 3`), unless it
# is a date, an id of another kind, the number of one of a few things, or an amount of time that
# does not come right after a run (its bar, see `_unread_number`).
SPEAKS_OF_TASKS_RE = re.compile(
    r"(?i:task)|(?<!\w)[Tt][ \t-]?[0-9]"
    r"|^\W*(?i:(?:and|or|also|plus|with|to|after|before|until|once)\b|[&+])\s*#?[0-9]"
)
_TIME = r"[0-9]+(?:\.[0-9]+)?\s?(?:h|min|(?:hour|minute|day|week|month)s?)\b"
NOT_A_TASK_RE = re.compile(
    rf"(\|[^|,;:.()0-9]*{_TIME})|(?<![^\s(]){_TIME}"
    r"|\b(?!T(?:ASKS?)?-?[0-9])[A-Z]+-?[0-9]\w*|\b[0-9]{4}-[0-9]{2}-[0-9]{2}(?:T[0-9:]+Z)?\b"
    r"|\b(?i:wave|PR|phase|step|commit)\s+#?\w+"
)
# After a part's reference, `and` or `to` with nothing after it, or with the start of another
# reference, is a list or a range cut short: unreadable, never a wait.
CUT_SHORT_RE = re.compile(r"(?:and|to)\b\s*(?P<after>.*)")
NONE_RE = re.compile(r"none|n/a", re.IGNORECASE)
# After `None`, a note after a dash (an en or em dash, or a hyphen with a space on each side) or
# after a period; a note in parentheses is matched apart, as it must close at the end.
NONE_NOTE_RE = re.compile(r"\s*[\u2013\u2014]\s*\S.*|\s+-\s+\S.*|\.(?:\s+\S.*)?")
LEADING_AND_RE = re.compile(r"and\s+", re.IGNORECASE)
SEPARATORS = ",;"
QUOTE_RE = re.compile(r"\s*>")
# A line at the margin that opens a block of its own, so it ends the bullet above it rather than
# continuing it: a quote, an HTML comment or a thematic break (a heading and a list item are
# matched with spec_tables' own patterns). A table row or other HTML at the margin is joined to
# the value it follows (GFM), so it is a line the board cannot read.
MARGIN_BLOCK_RE = re.compile(r"<!--|>|(?:[-*_][ \t]*){3,}$")
# A heading Markdown reads that spec_tables' pattern does not: indented, inside a block quote
# or inside a list item, at any depth (`  ### Task 2`, `> ### Task 2`, `- ### Task 2`,
# `1. ### Task 2`, `> - ### Task 2`), and a setext heading, a line of text over a line of `=` or
# `-`. A task heading written so is neither counted nor dropped: refused. Four spaces at the top
# level is a code block, not a heading, and is refused too: the board does not track containers.
# One space or tab after each marker, then any more with the quotes: `[ \t]+[ \t>]*` would try
# every split of a run of spaces, and a line of many markers took seconds. A setext heading's
# text may run on over more lines, so its first line may stop before the colon.
_CONTAINER = r"[ \t>]*(?:(?:[-*+]|[0-9]{1,9}[.)])[ \t][ \t>]*)*"
HIDDEN_HEADING_RE = re.compile(rf"{_CONTAINER}(#{{1,6}})[ \t]+(.*?)[ \t]*")
SETEXT_TASK_RE = re.compile(
    rf"{_CONTAINER}(?:Task(?:\s*$|\s+[^\s:]+\s*(?::|$))|T[0-9]+\s*(?::|$))"
)
SETEXT_UNDERLINE_RE = re.compile(r"[ \t>]*(?:=+|-+)[ \t]*")
# A code fence, and the two things beside one that the shared fence reader does not see: a fence
# on a list marker's own line, and an HTML tag's line, whose block runs on to a blank line.
_FENCE = r"(?:`{3,}[^`]*|~{3,}.*)"
FENCE_RE = re.compile(rf"[ \t]*{_FENCE}")
MARKED_FENCE_RE = re.compile(rf"[ \t]*(?:(?:[-*+]|[0-9]{{1,9}}[.)])[ \t]+)+{_FENCE}")
HTML_TAG_RE = re.compile(rf"{_CONTAINER}</?[A-Za-z][A-Za-z0-9-]*(?:[ \t/>]|$)")
# A bullet of any kind; asked only of a line that is not `- ` and a field at the margin.
OTHER_BULLET_RE = re.compile(r"[ \t>]*(?:[-*+]|[0-9]{1,9}[.)])[ \t]+")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
STAMP_RE = re.compile(
    r"(?<![0-9])(?P<at>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2})?)Z"
)
# The hand-off name rule `lint handoffs` holds (`checks._handoff_name_fits`):
# `<YYYY-MM-DD>-<slug>.md`, or `<YYYY-MM-DD>-<slug>--<part>.md` with `<part>` 1 to 12
# lowercase letters or digits.
NOTE_NAME_RE = re.compile(r"(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})-(?P<rest>.+)\.md")
NOTE_PART_RE = re.compile(r"[a-z0-9]{1,12}")
HANDOFFS = ".ai/handoffs/"

FIX_REFERENCE = (
    "write each task of this plan as Task 2, T2, 2, Tasks 1 and 3 or Tasks 1 to 4, with any "
    "other words in parentheses after it or in a part of their own after a comma"
)


@dataclass(frozen=True)
class Task:
    id: str
    closed: bool
    closed_at: datetime | None
    depends: tuple[str, ...]  # the ids of this plan its Depends on names
    depends_line: int
    waits: tuple[str, ...]  # every other part, as written


@dataclass(frozen=True)
class Plan:
    path: Path
    tasks: tuple[Task, ...]
    changed: float  # the file's modification time


@dataclass(frozen=True)
class Board:
    lines: tuple[str, ...]
    exit_code: int  # 0 read and sound, 1 a broken graph, 2 a file it could not read


def _problem(path: Path, line: int | None, what: str, fix: str) -> CouldNotMeasure:
    return CouldNotMeasure(path, line, f"{what}; to fix, {fix}")


def _closes_at_end(text: str) -> bool:
    """Whether the parenthesis that opens `text` closes at its last character."""
    depth = 0
    for index, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index == len(text) - 1
    return False


def _none_note(part: str) -> str | None:
    """The note of a part that names no task, `None`, `N/A` or `-` with at most a note after it
    in parentheses, after a dash or after a period (`""` for none); None for any other part.
    A part is cut at the separators first, so a note never runs on into the next part."""
    if part == "-":
        return ""
    match = NONE_RE.match(part)
    if match is None:
        return None
    rest = part[match.end() :]
    if rest.lstrip().startswith("("):
        return rest if _closes_at_end(rest.lstrip()) else None
    return rest if not rest or NONE_NOTE_RE.fullmatch(rest) else None


def _parts(value: str) -> list[str]:
    """`value` split at each separator outside parentheses, each part stripped."""
    parts: list[str] = []
    depth = 0
    current = ""
    for char in value:
        if char == "(":
            depth += 1
        elif char == ")" and depth:
            depth -= 1
        if char in SEPARATORS and not depth:
            parts.append(current.strip())
            current = ""
        else:
            current += char
    return [*parts, current.strip()]


def _noted(note: str) -> set[str]:
    """The ids of the tasks a note names, a range in it counted in full."""
    ids: set[str] = set()
    for match in NOTE_TASKS_RE.finditer(note):
        run = str(match["word"] or match["short"])
        found = list(NOTE_ONE_ID_RE.finditer(run))
        ids.update(str(one["id"]) for one in found)
        for earlier, later in pairwise(found):
            low, high = str(earlier["id"]), str(later["id"])
            joined = run[earlier.end() : later.start()].strip()
            if joined in RANGE_JOINS and low.isdigit() and high.isdigit():
                span = range(int(low), int(high) + 1)
                ids.update(str(n) for n in span if len(span) <= MAX_RANGE)
    return ids


def _unread_number(note: str) -> str | None:
    """The first number, in a note that speaks of tasks, that is neither in a run of task ids nor
    known to be something else. A run leaves a bar behind, which marks what comes after it."""
    if SPEAKS_OF_TASKS_RE.search(note) is None:
        return None
    rest = NOT_A_TASK_RE.sub(r"\1", NOTE_TASKS_RE.sub("|", note))
    number = re.search(r"\d+", rest)
    return None if number is None else number[0]


def _bounded(part: str, end: int) -> bool:
    """Whether a reference that ends at `end` stops at a word's end: the part ends there, or
    goes on after a space, a colon, a note's parenthesis or a sentence's period."""
    rest = part[end:]
    return not rest or rest[0] in " \t:(" or (rest[0] == "." and rest[1:2] in ("", " "))


def _reference(part: str) -> tuple[tuple[str, ...], str, str | None] | str:
    """The ids a task-reference part names, what follows them, and that again when it is words;
    or what keeps it from reading. The reference comes first and stops at a word's end; what
    follows is nothing, a note in parentheses, or words (`Task 7 landed`), which make the part
    an outside wait as well. `and` or `to` with nothing after it, or with another reference
    after it, is a list or a range cut short."""
    unread = (
        "starts as a task reference and does not read as one (Task <id>, T<id>, <id>, Tasks "
        f"<id> and <id>, Tasks <id> to <id>); to fix, {FIX_REFERENCE}"
    )
    span = RANGE_RE.match(part)
    listed = LIST_RE.match(part)
    if span is not None and _bounded(part, span.end()):
        end = span.end()
    elif listed is not None and _bounded(part, listed.end()):
        end, span = listed.end(), None
    else:
        return unread
    rest = part[end:].strip()
    words = (
        None if rest in ("", ".") or (rest[0] == "(" and _closes_at_end(rest)) else rest
    )
    cut = None if words is None else CUT_SHORT_RE.match(words)
    if cut is not None and (not cut["after"] or REFERENCE_START_RE.match(cut["after"])):
        return unread
    if words is not None and part[:1].isdigit():  # `3 reviewers approve` names no task
        return unread
    if span is None:
        named = tuple(match["id"] for match in ID_RE.finditer(part[:end]))
        return named, rest, words
    low, high = int(span["low"]), int(span["high"])
    if low > high:
        return (
            "is a range from a higher id to a lower one; to fix, write it low to high"
        )
    if high - low >= MAX_RANGE:
        return (
            f"is a range of more than {MAX_RANGE:,} tasks; to fix, name the tasks of this "
            "plan it waits for"
        )
    return tuple(str(n) for n in range(low, high + 1)), rest, words


def _depends(value: str) -> tuple[tuple[str, ...], tuple[str, ...]] | str:
    """`(ids, waits)` of a Depends on value, or what makes it unreadable and how to fix it."""
    if not value:
        return "is empty; to fix, write None, or the tasks it waits for"
    # Markdown hides what an HTML comment holds: the board can neither read it nor drop it.
    if "<!--" in value or "-->" in value:
        return "holds an HTML comment; to fix, delete the comment or move it off the bullet"
    ids: list[str] = []
    waits: list[str] = []
    # Each part's number, its note or its words, and which of the two. A None
    # part's note is checked only when the field names tasks: a field that is None alone may
    # name other plans' tasks.
    notes: list[tuple[int, str, str]] = []
    for number, written in enumerate(_parts(value), start=1):
        lead = LEADING_AND_RE.match(written)
        part = written if lead is None else written[lead.end() :]
        if not part:
            return f"has an empty part {number}; to fix, remove the extra comma or semicolon"
        if (note := _none_note(part)) is not None:
            notes.append((number, note, "inside its note"))
            continue
        if REFERENCE_START_RE.match(part) is None:
            waits.append(part)
            continue
        named = _reference(part)
        if isinstance(named, str):
            return f"part {number} {named}"
        ids.extend(named[0])
        words = named[2]
        notes.append(
            (number, named[1], "inside its note" if words is None else "in its words")
        )
        if words is not None:
            waits.append(part)
    for number, text, where in notes if ids else ():
        if others := sorted(_noted(text) - set(ids)):
            return (
                f"part {number} names {'task' if len(others) == 1 else 'tasks'} "
                f"{', '.join(others)} {where} and nowhere else in the field; to fix, name "
                "each task it waits for as a part of its own"
            )
        # Words are printed as an outside wait, so nothing in them is lost.
        if where != "in its words" and (unread := _unread_number(text)) is not None:
            return (
                f"part {number} has the number {unread} {where}, which may be a task; to fix, if "
                f"it is one, move it out of the note as Task {unread}; if not, write it in words "
                "or remove it"
            )
    return tuple(dict.fromkeys(ids)), tuple(waits)


def _status(value: str) -> tuple[bool, datetime | None] | str:
    """`(closed, closing time)` of a Status value, or what makes it unreadable and how to fix
    it. A closed Status's closing time is the one UTC stamp in it that is a calendar time. A
    closed Status that holds two different times is refused: no rule that picks one is right
    both ways, a start before the close and a due date after it."""
    if value.startswith("[ ]"):
        return False, None
    if not value.startswith("[x]"):
        return (
            "begins with neither [x] nor [ ]; to fix, begin it with `[ ]` (open) or `[x]` "
            "(closed, a lower-case x)"
        )
    times: set[datetime] = set()
    for match in STAMP_RE.finditer(value):
        try:
            times.add(datetime.fromisoformat(match["at"]).replace(tzinfo=UTC))
        except ValueError:  # no calendar time: not a closing time
            continue
    if len(times) > 1:
        return (
            "of a closed task holds more than one time; to fix, keep only the closing time, "
            "as `[x] Done <YYYY-MM-DDTHH:MMZ>`"
        )
    return True, min(times, default=None)


def _below(line: SourceLine, blank: bool) -> str:
    """What a line below a field bullet is to that bullet: `blank`; `continues` its value (an
    indented line); `ends` it (a line at the margin that opens a block, any line at the margin
    after a blank line, or an indented quote such as a `> Changed after approval` note);
    `nested` inside it (a list, a code block, or a paragraph after a blank line); or `lazy`, a
    line at the margin that Markdown joins to the bullet's value."""
    text = line.text
    if not text.strip():
        return "blank"
    if text[:1] not in (" ", "\t"):
        opens = (
            line.fenced
            or spec_tables.LIST_ITEM_RE.match(text) is not None
            or spec_tables.HEADING_RE.fullmatch(text) is not None
            or MARGIN_BLOCK_RE.match(text) is not None
        )
        return "ends" if blank or opens else "lazy"
    if QUOTE_RE.match(text):
        return "ends"
    if blank or line.fenced or spec_tables.LIST_ITEM_RE.match(text):
        return "nested"
    return "continues"


def _other_field(line: SourceLine) -> re.Match[str] | None:
    """The field of a bullet that is not `- ` at the margin, or None."""
    other = None if line.fenced else OTHER_BULLET_RE.match(line.text)
    if other is None:
        return None
    return spec_tables.TASK_FIELD_RE.fullmatch(f"- {line.text[other.end() :]}")


def _fields(
    path: Path, section: spec_tables.Section, owner: str, commented: set[int]
) -> tuple[dict[str, tuple[int, str]], list[CouldNotMeasure]]:
    """`name -> (line, value)` for the Status and Depends on bullets of one task, an indented
    continuation line joined to its value. A second bullet of either is a problem, and so is
    whatever Markdown would make part of a bullet that the board does not read: a line at the
    margin joined to either, and a block nested in Depends on. Under Status a nested block is
    read past: a Status is read from its first characters, and plans nest evidence notes there.
    A line inside an HTML comment (`commented`) continues nothing: the comment is refused on its
    own (`_outside_the_list`)."""
    found: dict[str, tuple[int, str]] = {}
    problems: list[CouldNotMeasure] = []
    current: str | None = None  # the field the next line may belong to
    blank = False  # a blank line has come since the field's bullet
    for line in section.lines:
        match = None if line.fenced else spec_tables.TASK_FIELD_RE.fullmatch(line.text)
        if match is None and line.number in commented:
            current = None
            continue
        inner = None if match is not None else _other_field(line)
        if inner is not None and inner["name"].strip() in FIELDS:
            problems.append(
                _problem(
                    path,
                    line.number,
                    f"{owner} has a {inner['name'].strip()} bullet that is indented, quoted "
                    "or not marked `- `, which the board does not read",
                    f"keep one {inner['name'].strip()} bullet, at the margin, marked `- ` (a "
                    "dash and one space)",
                )
            )
            found.setdefault(inner["name"].strip(), (line.number, ""))  # it is there
            current = None
            continue
        if match is not None:
            name = match["name"].strip()
            current, blank = None, False
            if name in found:
                problems.append(
                    _problem(
                        path,
                        line.number,
                        f"{owner} has a second {name} bullet",
                        "keep one",
                    )
                )
            elif name in FIELDS:
                found[name] = (line.number, match["value"])
                current = name
            continue
        if current is None:
            continue
        kind = _below(line, blank)
        if kind == "blank":
            blank = True
        elif kind == "continues":
            number, value = found[current]
            found[current] = (number, f"{value} {line.text.strip()}".strip())
        elif kind == "lazy":
            problems.append(
                _problem(
                    path,
                    line.number,
                    f"{owner}: a line at the margin under the {current} bullet, which "
                    "Markdown joins to its value",
                    "indent it to continue the value, or put a blank line above it",
                )
            )
            current = None
        elif kind == "nested" and current == DEPENDS:
            problems.append(
                _problem(
                    path,
                    line.number,
                    f"{owner}: a list, a code block or a second paragraph inside the "
                    "Depends on bullet, which the board does not read",
                    "write the tasks on the bullet's own line, separated by commas",
                )
            )
            current = None
        else:
            current = None
    return found, problems


def _task(
    path: Path, section: spec_tables.Section, task_id: str, commented: set[int]
) -> Task | list[CouldNotMeasure]:
    owner = f"task {task_id}"
    found, problems = _fields(path, section, owner, commented)
    fixes = {
        STATUS: "add `- **Status**: [ ] Not started`, or `[x] Done` when it is closed, with "
        "the name in bold",
        DEPENDS: "add `- **Depends on**: None`, or the tasks it waits for, with the name in bold",
    }
    problems += [
        _problem(
            path, section.heading.line, f"{owner} has no {name} bullet", fixes[name]
        )
        for name in FIELDS
        if name not in found
    ]
    if problems:
        return problems
    status_line, status_value = found[STATUS]
    depends_line, depends_value = found[DEPENDS]
    status = _status(status_value)
    depends = _depends(depends_value)
    if isinstance(status, str):
        problems.append(
            CouldNotMeasure(path, status_line, f"{owner}: the Status bullet {status}")
        )
    if isinstance(depends, str):
        problems.append(
            CouldNotMeasure(
                path, depends_line, f"{owner}: the Depends on bullet {depends}"
            )
        )
    if isinstance(status, str) or isinstance(depends, str):
        return problems
    return Task(task_id, status[0], status[1], depends[0], depends_line, depends[1])


def heading_id(heading: str) -> str | None:
    """The task id a heading's text names, or None when it is no task heading."""
    match = spec_tables.TASK_HEADING_RE.fullmatch(heading) or T_HEADING_RE.fullmatch(
        heading
    )
    if match is None:
        return None
    short = T_ID_RE.fullmatch(match["id"])
    return match["id"] if short is None else short["id"]


def _in_comments(lines: Sequence[SourceLine]) -> Iterator[SourceLine]:
    """Each line that begins inside an HTML comment opened above it, outside code blocks."""
    inside = False
    for line in lines:
        if inside:
            yield line
        if line.fenced:
            continue
        text = INLINE_CODE_RE.sub("", line.text)
        position = 0
        while (at := text.find("-->" if inside else "<!--", position)) >= 0:
            position = at + (3 if inside else 4)
            inside = not inside


def _outside_the_list(
    path: Path,
    document: spec_tables.Document,
    counted: set[int],
    commented: Sequence[SourceLine],
) -> list[CouldNotMeasure]:
    """A problem for each heading or field bullet inside an HTML comment (`commented`), and for
    each task heading that is not one of the Task List's level-3 headings (`counted`): the board
    would count the first and drop the second without a word."""
    problems: list[CouldNotMeasure] = []
    for line in commented:
        field = spec_tables.TASK_FIELD_RE.fullmatch(line.text)
        if spec_tables.HEADING_RE.fullmatch(line.text) or (
            field is not None and field["name"].strip() in FIELDS
        ):
            problems.append(
                _problem(
                    path,
                    line.number,
                    "a heading or a Status or Depends on bullet inside an HTML comment, "
                    "which the board can neither count nor drop",
                    "delete the comment, or move the text out of it",
                )
            )
    skipped = counted | {line.number for line in commented}
    # A line that may start a setext task heading, until a blank line, a heading or a code block.
    # Where its paragraph ends is not worked out: an underline below it is refused, unless it
    # starts a list item and the underline is not indented into the item (a thematic break).
    start: SourceLine | None = None
    for line in document.lines:
        heading = spec_tables.HEADING_RE.fullmatch(line.text)
        item = start is None or spec_tables.LIST_ITEM_RE.match(start.text) is not None
        if line.fenced or heading is not None or not line.text.strip(" \t"):
            start = None
        elif item and SETEXT_TASK_RE.match(line.text):
            start = line
        elif (
            start is not None
            and SETEXT_UNDERLINE_RE.fullmatch(line.text)
            and (not item or _indent(line.text) >= 2)
        ):
            problems.append(
                _problem(
                    path,
                    start.number,
                    "text that starts as a task, over a line of === or ---, which Markdown may "
                    "show as a heading, so the board may miss a task",
                    "write a task as `### Task <id>: <title>` under ## Task List; if it is none, "
                    "put a blank line above the line of === or ---",
                )
            )
            start = None
        heading = heading or HIDDEN_HEADING_RE.fullmatch(line.text)
        if line.fenced or line.number in skipped:
            heading = None
        if heading is not None and heading_id(heading[2]) is not None:
            problems.append(
                _problem(
                    path,
                    line.number,
                    "a task heading the board does not count: tasks are the level-3 "
                    "headings under ## Task List",
                    "make it a level-3 heading (`### Task <id>: <title>`) at the margin "
                    "under ## Task List, outside any list or quote, or reword it so it does "
                    "not read as a task",
                )
            )
    return problems


def _fields_of_no_task(
    path: Path, document: spec_tables.Document, owned: set[int]
) -> list[CouldNotMeasure]:
    """A problem for each Status that holds a box, and each Depends on, outside every task block
    (`owned`): its task has no heading the board reads, and would be left out of the count."""
    return [
        _problem(
            path,
            line.number,
            f"a {name} bullet under no task heading, so its task is not counted",
            "put `### Task <id>: <title>` above it, under ## Task List, or remove it",
        )
        for line in document.lines
        if not line.fenced
        and line.number not in owned
        and (
            field := spec_tables.TASK_FIELD_RE.fullmatch(line.text)
            or _other_field(line)
        )
        and (name := field["name"].strip()) in FIELDS
        and (name == DEPENDS or field["value"].startswith("["))
    ]


def _indent(text: str) -> int:
    """The columns of space before a line's text, a tab counted as four."""
    expanded = text.expandtabs(4)
    return len(expanded) - len(expanded.lstrip(" "))


def _unplaced_fences(
    path: Path, document: spec_tables.Document, commented: set[int]
) -> list[CouldNotMeasure]:
    """A problem for each code fence that Markdown may read otherwise than the shared reader
    does, which would hide a task or show an example as one. The board does not track lists, so
    a block is certain only when its lines and its closing fence are indented at least as its
    opening fence is, the closing one no deeper than that or three spaces, and when the opening
    one stands in no comment, under no HTML tag and after no list marker."""
    lines = document.lines
    unplaced = [
        line.number
        for line in lines
        if not line.fenced and MARKED_FENCE_RE.fullmatch(line.text)
    ]
    for fence in spec_tables.fences(document):
        opening = lines[fence.open_line - 1].text
        closing = lines[(fence.close_line or fence.open_line) - 1].text
        left = _indent(opening)
        above = takewhile(
            lambda line: not line.fenced and line.text.strip(" \t"),
            (lines[index] for index in range(fence.open_line - 2, -1, -1)),
        )
        if (
            fence.open_line in commented
            or FENCE_RE.fullmatch(opening) is None
            or len(set(closing.strip(" \t"))) != 1  # a no-break space beside the fence
            or not left <= _indent(closing) <= max(left, 3)
            or any(b.text.strip(" \t") and _indent(b.text) < left for b in fence.body)
            or any(HTML_TAG_RE.match(line.text) for line in above)
        ):
            unplaced.append(fence.open_line)
    return [
        _problem(
            path,
            number,
            "a code block that Markdown may start or end at another line than the board does, "
            "so a task in it or below it may be missed",
            "put its two ``` (or ~~~) lines at the margin, alone on their lines, with a blank "
            "line above the block and outside any HTML comment; inside a list item, indent both "
            "and every line between them by the same spaces; write inline code with one backtick",
        )
        for number in unplaced
    ]


def _read_fix(what: str) -> str:
    """How to fix a file the shared reader refused, by what it said."""
    if what == "the file is absent":
        return "name a tasks.md, or the spec folder that holds one"
    if what.startswith("the file could not be read"):
        return "make the file readable"
    if "UTF-8" in what:
        return "save the file as UTF-8 text"
    return "close the code block it names, or put a longer fence around an example"


def read_plan(path: Path) -> Plan | list[CouldNotMeasure]:
    """The tasks under the `## Task List` of the `tasks.md` at `path`, or every reason it
    cannot be read: a plan read in part would give a figure for a plan nobody wrote."""
    try:
        document = spec_tables.read_document(path)
    except CouldNotMeasure as problem:
        return [_problem(path, problem.line, problem.what, _read_fix(problem.what))]
    try:
        section = spec_tables.find_section(path, document.lines, TASK_LIST)
        changed = path.stat().st_mtime
    except CouldNotMeasure as problem:
        return [_problem(path, problem.line, problem.what, "keep one ## Task List")]
    except OSError as error:
        what = f"the file could not be read ({type(error).__name__})"
        return [_problem(path, None, what, "make the file readable")]
    if section is None:
        return [
            _problem(
                path,
                None,
                "no `## Task List` section",
                "put the tasks under a `## Task List` heading, each as `### Task <id>: <title>` "
                "with a `- **Status**: [ ]` and a `- **Depends on**: None` bullet",
            )
        ]
    tasks: list[Task] = []
    problems: list[CouldNotMeasure] = []
    seen: dict[str, int] = {}
    commented = list(_in_comments(document.lines))
    inside = {line.number for line in commented}
    task_sections = spec_tables.sections(section.lines, 3)
    for task_section in task_sections:
        heading = task_section.heading
        task_id = heading_id(heading.text)
        if task_id is None:
            problems.append(
                _problem(
                    path,
                    heading.line,
                    "a level-3 heading under ## Task List that reads neither "
                    "`### Task <id>: <title>` nor `### T<n>: <title>`",
                    "name it `### Task <id>: <title>`, or move it out of the Task List",
                )
            )
        elif re.fullmatch(_ID, task_id) is None:
            problems.append(
                _problem(
                    path,
                    heading.line,
                    f"task {task_id} has an id that no Depends on can name",
                    "use a number, as in Task 3, Task 3b or Task 3.1",
                )
            )
        elif task_id in seen:
            problems.append(
                _problem(
                    path,
                    heading.line,
                    f"a second task {task_id}; the first is at line {seen[task_id]}",
                    "give each task its own id",
                )
            )
        else:
            seen[task_id] = heading.line
            task = _task(path, task_section, task_id, inside)
            if isinstance(task, Task):
                tasks.append(task)
            else:
                problems += task
    counted = {task_section.heading.line for task_section in task_sections}
    problems += _outside_the_list(path, document, counted, commented)
    problems += _unplaced_fences(path, document, inside)
    owned = {line.number for section in task_sections for line in section.lines}
    problems = problems or _fields_of_no_task(path, document, owned)
    if not seen and not problems:
        problems.append(
            _problem(
                path,
                section.heading.line,
                "no task under ## Task List",
                "add a `### Task <id>: <title>` block under it",
            )
        )
    problems.sort(key=lambda problem: problem.line or 0)  # top-down, as the file reads
    return problems or Plan(path, tuple(tasks), changed)


def cycles(tasks: Sequence[Task]) -> list[list[Task]]:
    """Each set of tasks that depend on one another in a loop, in the plan's order: the strongly
    connected components of more than one task, or of one task that depends on itself (Tarjan's
    algorithm, iterative, so a long chain needs neither deep recursion nor a set per task)."""
    by_id = {task.id: task for task in tasks}
    edges = {task.id: [d for d in task.depends if d in by_id] for task in tasks}
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    groups: list[list[str]] = []
    for start in edges:
        if start in index:
            continue
        work: list[tuple[str, Iterator[str]]] = [(start, iter(edges[start]))]
        index[start] = low[start] = len(index)
        stack.append(start)
        on_stack.add(start)
        while work:
            node, children = work[-1]
            child = next((c for c in children if c not in index or c in on_stack), None)
            if child is not None and child not in index:
                index[child] = low[child] = len(index)
                stack.append(child)
                on_stack.add(child)
                work.append((child, iter(edges[child])))
                continue
            if child is not None:
                low[node] = min(low[node], index[child])
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                group: list[str] = []
                while not group or group[-1] != node:
                    group.append(stack.pop())
                    on_stack.discard(group[-1])
                if len(group) > 1 or node in edges[node]:
                    groups.append(group)
    order = {task.id: position for position, task in enumerate(tasks)}
    loops = [sorted(group, key=order.__getitem__) for group in groups]
    loops.sort(key=lambda loop: order[loop[0]])
    return [[by_id[member] for member in loop] for loop in loops]


def _plan_lines(plan: Plan, where: str) -> tuple[list[str], bool]:
    """The plan's own line and its broken-graph lines, and whether its graph is broken."""
    by_id = {task.id: task for task in plan.tasks}
    faults = [
        f"{where}:{task.depends_line}: broken graph: task {task.id} depends on "
        f"{', '.join(missing)}, which this plan does not have"
        for task in plan.tasks
        if (missing := [d for d in task.depends if d not in by_id])
    ]
    faults += [
        f"{where}:{loop[0].depends_line}: broken graph: a dependency cycle through "
        f"tasks {', '.join(task.id for task in loop)}"
        for loop in cycles(plan.tasks)
    ]
    ready: list[str] = []
    blocked: list[str] = []
    for task in plan.tasks:
        if task.closed:
            continue
        by = [d for d in task.depends if d not in by_id or not by_id[d].closed]
        reasons = [f"by {', '.join(by)}"] if by else []
        reasons += [f"waits for: {wait}" for wait in task.waits]
        if reasons:
            blocked.append(f"{task.id} ({'; '.join(reasons)})")
        else:
            ready.append(task.id)
    closed = [task.id for task in plan.tasks if task.closed]
    line = (
        f"{where}: {len(closed)} of {len(plan.tasks)} closed"
        f" | closed: {', '.join(closed) or 'none'}"
        f" | ready: {', '.join(ready) or 'none'}"
        f" | blocked: {', '.join(blocked) or 'none'}"
    )
    return [line, *faults], bool(faults)


def _under(path: Path, root: Path) -> bool:
    try:
        Path(os.path.abspath(path)).relative_to(os.path.abspath(root))
    except ValueError:
        return False
    return True


def _placed(path: Path, root: Path) -> tuple[str, list[Path]]:
    """How a plan is named in a line, and the projects whose hand-offs its stale check may read,
    in order: the folder that holds the plan's nearest `.specs/` folder (a repository nested
    under the root, or a main checkout read from a worktree), then the project root. Under the
    root a plan is named from the root; elsewhere from the folder that holds its `.specs/`, or
    by its full path when it has none."""
    absolute = Path(os.path.abspath(path))
    holder = next(
        (folder.parent for folder in absolute.parents if folder.name == ".specs"), None
    )
    projects = [root]
    if holder is not None and Path(os.path.abspath(holder)) != Path(
        os.path.abspath(root)
    ):
        projects.insert(0, holder)
    if _under(absolute, root):
        return spec_tables.shown(path, root), projects
    if holder is not None:
        return absolute.relative_to(holder).as_posix(), projects
    return absolute.as_posix(), projects


def _notes(folder: Path) -> list[tuple[str, float]] | str:
    """Each file name in a `.ai/handoffs/` folder with its modification time, or why none was
    read: it cannot be listed."""
    try:
        with os.scandir(folder) as entries:
            return [
                (entry.name, entry.stat().st_mtime)
                for entry in entries
                if entry.is_file()
            ]
    except OSError as error:
        return f"{HANDOFFS} could not be listed ({type(error).__name__})"


def _note_fits(name: str, slug: str) -> bool:
    match = NOTE_NAME_RE.fullmatch(name)
    if match is None:
        return False
    try:
        date.fromisoformat(match["day"])
    except ValueError:
        return False
    rest = match["rest"]
    part = rest.removeprefix(f"{slug}--")
    return rest == slug or (part != rest and NOTE_PART_RE.fullmatch(part) is not None)


def _stale(
    plan: Plan,
    where: str,
    projects: Sequence[Path],
    root: Path,
    read: dict[Path, list[tuple[str, float]] | str],
) -> str | None:
    """The `may be stale` note when a hand-off of the plan's slug is newer than the file, or the
    note that no hand-off was read; None when no task is open. The hand-offs are those of the
    first of `projects` that has a hand-off folder. `read` keeps each folder's listing, so a
    folder is listed once."""
    if all(task.closed for task in plan.tasks):
        return None
    folder = next(
        (project / HANDOFFS for project in projects if (project / HANDOFFS).is_dir()),
        None,
    )
    if folder is None:
        holders = (
            "its project has no"
            if len(projects) == 1
            else "neither its project nor the project root has a"
        )
        return f"note: {where}: no stale check, {holders} {HANDOFFS} folder"
    if folder not in read:
        read[folder] = _notes(folder)
    notes = read[folder]
    if isinstance(notes, str):
        return f"note: {where}: no stale check, {notes}"
    slug = plan.path.parent.name
    newest = max(
        ((changed, name) for name, changed in notes if _note_fits(name, slug)),
        default=None,
    )
    if newest is None or newest[0] <= plan.changed:
        return None
    changed = datetime.fromtimestamp(plan.changed, UTC).strftime("%Y-%m-%dT%H:%MZ")
    named = (
        spec_tables.shown(folder / newest[1], root)
        if _under(folder, root)
        else f"{HANDOFFS}{newest[1]}"
    )
    return (
        f"note: {where} may be stale: {named} was written after the file's last change at "
        f"{changed}"
    )


def _hours(hours: float) -> str:
    return f"{hours:.1f}".removesuffix(".0")


def _gap(seconds: float) -> str:
    """A gap between closing times in the unit that shows it: seconds, minutes or hours."""
    if seconds < 60:
        return f"{seconds:.0f} s"
    if seconds < 3600:
        return f"{seconds / 60:.0f} min"
    return f"{_hours(seconds / 3600)} h"


def _estimate(plans: Sequence[Plan]) -> tuple[str, str | None]:
    """`about <H> h left (measured over <k> closed tasks)` and the line it rests on,
    `estimate basis: median gap <G> times <m> open tasks`; or `ETA unknown` and None.

    Tasks that close at one time, a batch, share the gap before it: the gap is divided by the
    batch's size and counted once per task of it, so a batch neither shrinks the median to zero
    nor counts as one task. The first time's batch has no gap before it. While a task is open
    the estimate is never under 0.1 h, and the basis says when that floor was applied."""
    batches = Counter(
        t.closed_at for p in plans for t in p.tasks if t.closed_at is not None
    )
    gaps: list[float] = []
    for earlier, later in pairwise(sorted(batches)):
        share = (later - earlier).total_seconds() / batches[later]
        gaps += [share] * batches[later]
    if not gaps:
        return "ETA unknown", None
    left = sum(not task.closed for plan in plans for task in plan.tasks)
    median = statistics.median(gaps)
    hours = median * left / 3600
    floor = bool(left) and hours < 0.1
    return (
        f"about {_hours(0.1 if floor else hours)} h left (measured over "
        f"{sum(batches.values())} closed tasks)",
        f"estimate basis: median gap {_gap(median)} times {left} open "
        f"{'task' if left == 1 else 'tasks'}"
        + (", raised to the 0.1 h floor" if floor else ""),
    )


def _named(paths: Sequence[Path], root: Path) -> list[Path]:
    """Each named plan once: a relative path read against `root`, a folder as its tasks.md, and
    two names of one file (a link, `..`) counted as one, the first as given."""
    found: dict[Path, Path] = {}
    for given in paths:
        path = Path(os.path.normpath(given if given.is_absolute() else root / given))
        path = path / "tasks.md" if path.is_dir() else path
        try:
            key = path.resolve()
        except (OSError, RuntimeError):  # a link loop: the file is refused when read
            key = path
        found.setdefault(key, path)
    return list(found.values())


def _render(problem: CouldNotMeasure, where: str) -> str:
    """`<where>[:<line>]: could not measure: <what>`, as `CouldNotMeasure.render` writes it,
    with the plan named as the board names it."""
    at = where if problem.line is None else f"{where}:{problem.line}"
    unprintable = spec_tables.UNPRINTABLE_RE.search(problem.what)
    return f"{at}: could not measure: {'unprintable value' if unprintable else problem.what}"


def board(paths: Sequence[Path], root: Path) -> Board:
    """The board over the named plans: each file's lines, then the total `Progress:` line
    unless a file could not be read."""
    lines: list[str] = []
    plans: list[Plan] = []
    unreadable = broken = False
    read: dict[Path, list[tuple[str, float]] | str] = {}
    for path in _named(paths, root):
        where, projects = _placed(path, root)
        plan = read_plan(path)
        if not isinstance(plan, Plan):
            unreadable = True
            lines += [_render(problem, where) for problem in plan]
            continue
        plans.append(plan)
        own, faulty = _plan_lines(plan, where)
        broken = broken or faulty
        stale = _stale(plan, where, projects, root, read)
        lines += [*own, stale] if stale else own
    if unreadable:
        return Board(tuple(lines), 2)
    closed = sum(task.closed for plan in plans for task in plan.tasks)
    total = sum(len(plan.tasks) for plan in plans)
    estimate, basis = _estimate(plans)
    lines.append(f"Progress: {closed} of {total} plan tasks closed; {estimate}")
    lines += [basis] if basis else []
    return Board(tuple(lines), 1 if broken else 0)
