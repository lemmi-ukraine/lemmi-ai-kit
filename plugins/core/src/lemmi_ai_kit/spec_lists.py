"""`spec-lists`: the lists that one spec keeps by hand, held to each other. Read-only.

A Medium or Large spec writes the same fact in several places: a change row of `overview.md` and
the tasks of `tasks.md`, a row of the Traceability Matrix and the Source cells of the cases, the
cases and the tasks that run them. People keep these lists by hand, so they drift at every round
of fixes. This module reads them from the kit's own forms and compares them:

- **change-tasks**: a change row whose Updated cell names other tasks than the change's own entry
  in `tasks.md`, which is an item or a table row outside the tasks that opens with its id. A change
  with no such entry has no second list, and nothing is said about it.
- **detail-too-low**: a change of the kind `detail` whose Updated cell names a document of the
  spec as edited, or whose Was → now cell opens with a criterion, a use case or a quality target.
- **trace-row**: a row of the matrix that misses a case whose Source names its id, or a
  requirement that has no row and does not stand under Non-Coverage either.
- **case-without-task**: a case that no task's Test requirements cite, and that the spec neither
  retires, nor lists under Non-Coverage or Unowned cases, nor leaves to an owner outside it.
- **case-not-defined**: a case that a task or the matrix cites and no case table defines.

Six more things are only a **note**, which sets no exit code, because each is often right as it
stands: a row of the matrix that lists a case whose Source does not name its id, a task that a
change row names and whose text carries no such id (its Status aside), a matrix written by
condition (rule 3), the cases of an owner whom no task serves and those that a cell of
Non-Coverage only mentions (rule 4), and, in one line for the whole spec, the files that a task's
criteria or tests name and no task's Files lines cover.

Four rules hold:

1. **A form it cannot read is could not measure, never clean**: a table without its columns, a
   change of an unknown kind, cases that name no Source, a line that opens with the id of a
   requirement or a case and defines none, whether anything cites it or not. The other checks still
   run and print what they find, and the exit code is 2.
2. **A document that is not there yet is named with the checks it leaves out**, and changes no exit
   code while another check ran. A Medium spec keeps its cases in `test-plan.md`, which is read when
   there is no `test-cases.md`, and its requirements in `spec.md`.
3. **A cell is read as people write it**: two ids with `to`, `through` or a dash between them name
   each case from the one to the other, a number behind an id's comma or slash is one more id, a
   case is a table row or a block that opens with its id, an id behind `<slug>#` is another spec's,
   and a part of an Updated cell that says "not edited" edits nothing. A matrix with a column
   Condition lists each case once, so there a case is missed only when no row lists it.
4. **An id leaves its list only where the forms say so**. No list says which owner is outside the
   spec, so one whose cases a task cites is not, and the cases of any other are named in the note.
   A row of Non-Coverage counts by what stands in front of its reason, where the form names the
   case that covers it instead, and an item of a list by the ids it opens with. A cell in front of
   the reason may mention the cover too, `50 loans, beyond TC-<n>`: a case that is only mentioned
   so still needs no task, but a note names it when no task cites it. A mark such as
   `retired 2026-01-13` or `(dropped, CH-<n>)` counts beside its id: in a title it is only a word.

Exit codes: 0 no finding (notes or not), 1 findings, 2 could not measure or nothing to compare. It
prints ids, line numbers and the names of documents and files, and no other text of the spec.
Standard library only.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from fnmatch import fnmatchcase
from itertools import pairwise
from pathlib import Path
from typing import TypeVar

from lemmi_ai_kit import plan_board, spec_tables
from lemmi_ai_kit.spec_tables import CouldNotMeasure, SourceLine, Table, shown

OVERVIEW, REQUIREMENTS, SPEC = "overview.md", "requirements.md", "spec.md"
TASKS, CASES, PLAN = "tasks.md", "test-cases.md", "test-plan.md"
# In the order a finding is printed.
DOCUMENTS = (OVERVIEW, REQUIREMENTS, SPEC, "design.md", TASKS, CASES, PLAN)
CHANGES_HEADING = "Changes after approval"
CHANGE_COLUMNS = ("Id", "Was → now", "Kind", "Updated")
KINDS_OF_CHANGE = ("detail", "design", "scope")
MATRIX_HEADING = "Traceability Matrix"
MATRIX_COLUMNS = ("Requirement", "Cases")
# A column of some teams' matrix, which lists each case once, under its condition.
CONDITION = "condition"
TESTS_FIELD, CRITERIA_FIELD = "Test requirements", "Acceptance criteria"
STATUS_FIELD = "Status"
FILES_FIELDS = (
    "Files ",
    "Write scope",
)  # each line that lists a task's files starts so
SOURCE = "source"
# The first column of a case table: the form's own, then two that a table without a Source has.
CASE_COLUMN = "id"
OTHER_CASE_COLUMNS = ("tc", "case")
OWNER_COLUMNS = ("owner", "ownership")

CHANGE_KINDS = "the kind of each change"
CHANGE_TASKS = "the changes against the tasks"
TRACE = "the matrix against the cases"
UNTRACED = "the matrix against the requirements"
CASE_TASKS = "the cases against the tasks"
CHECKS = (CHANGE_KINDS, CHANGE_TASKS, TRACE, UNTRACED, CASE_TASKS)

_NUMBER = r"[0-9]{1,6}(?![0-9])"
_LETTER = r"(?:[a-z](?![\w]))?"
_RANGE = r"(?:\s+(?:to|through)\s+|\s*(?:[\u2013\u2014\u2026]|\.{2,3})\s*|-)"


def _ids_of(prefix: str) -> re.Pattern[str]:
    """`<prefix>-<n>`, or a range of them whose second prefix may be left out. An id behind a `#`
    is another spec's: matched, so that no part of it is read as one of this spec's."""
    return re.compile(
        rf"(?:(?P<other>#)|(?<![\w-]))(?P<kind>{prefix})-(?P<low>{_NUMBER})(?P<letter>{_LETTER})"
        rf"(?:{_RANGE}(?:(?:{prefix})-)?(?P<high>{_NUMBER}))?"
    )


# What joins two ids or numbers of one list.
_AND = r"\s*(?:,\s*(?:and\s+)?|and\s+|[/&]\s*)"
AND_RE = re.compile(_AND)
# The next number of a short list, `03, 04, 07 to 09 and 11`, behind an id. What follows it must end
# a list's item, so that `14 days` is no case.
NEXT_RE = re.compile(
    rf"{_AND}(?P<low>[0-9]{{2,6}})"
    rf"(?:{_RANGE}(?P<high>{_NUMBER}))?(?=\s*(?:[,;:)/&|]|\.(?![0-9])|and\b|$))"
)


CASE_RE = _ids_of("TC")
CHANGE_RE = _ids_of("CH")
REQUIREMENT_RE = _ids_of("AC|UC|NFR")
# `Task 3`, `Tasks 1, 7 and 15`, `Tasks 1 to 4`, `T3`, `T1 to T4`. `T-3` is no task: a test plan
# may number its own notes so.
_JOIN = r"\s*(?:,\s*and\b|,|\band\b|&|/|\bto\b|[\u2013\u2014-])\s*"
_TASK = r"[0-9]{1,6}(?:\.[0-9]+)*[a-z]?(?![\w-])"
TASKS_RE = re.compile(
    rf"\b[Tt]asks?\s+(?P<long>T?{_TASK}(?:{_JOIN}T?{_TASK})*)"
    rf"|(?<![\w#-])(?P<short>T{_TASK}(?:{_JOIN}T{_TASK})*)"
)
ONE_TASK_RE = re.compile(r"[0-9]+(?:\.[0-9]+)*[a-z]?")
# An item, or a table row, whose text opens with one change's id.
ENTRY_RE = re.compile(rf"\s*(?:[-*+]\s+|\|\s*)[*`]*CH-(?P<id>{_NUMBER})")
# A case written as a block: a heading, or a line at the margin in bold, that opens with its id.
CASE_BLOCK_RE = re.compile(r"(?:#{2,6}[ \t]+[*`]*|\*\*`?)(?=TC-[0-9])")
# What may stand in front of the id that opens a line: marks of a list, a table, a heading.
_OPENS = r"[\s|*`#>+-]*(?:[0-9]{1,9}[.)]\s+)?[*`]*"
OPENS_RE = re.compile(_OPENS)
REQUIREMENT_OPENS_RE = re.compile(rf"{_OPENS}(?=(?:AC|UC|NFR)-[0-9])")
# An id and a title that opens with a number, `<id> — 14 days overdue`: no range.
NUMBERED_TITLE_RE = re.compile(r"\s[\u2013\u2014]\s*[0-9]")
# What a block names after `Source:`, up to the end of its sentence, item or paragraph.
SOURCE_RE = re.compile(
    r"\bSource[*`]*\s*:(?P<ids>(?:(?!\.\s|\n\s*(?:[-*+]\s|\n|$)).)*)", re.DOTALL
)
# A mark that takes an id off its list: one of three words, alone or with the day or the change that
# ended it (`retired 2026-01-13`, `(dropped, CH-<n>)`). In front of other text it opens a title.
_ENDED = (
    r"[\s*`~:,(\[\u2013\u2014-]*(?:(?:was|is|has been)\s+)?"
    r"(?:dropped|retired|withdrawn)\b"
)
_SINCE = (
    r"[\s*`:,(\[\u2013\u2014-]*(?:(?:on|by|in|with|since|per|see)\s+)?[*`]*"
    r"(?:[0-9]{4}-[0-9]{2}(?:-[0-9]{2})?|CH-[0-9]{1,6})"
)
RETIRED_RE = re.compile(
    rf"{_ENDED}(?:{_SINCE}|(?=[\s*`~]*(?:[.;)\]|]|$)))", re.IGNORECASE
)
# The same mark in front of the id, with no other word between the two.
RETIRED_BEFORE_RE = re.compile(
    rf"{_ENDED}(?:{_SINCE})?[\s*`~:,)\]\u2013\u2014-]*", re.IGNORECASE
)
# That mark or `N/A` where a requirement's text would begin: right behind its id, or behind a name.
NOT_ASKED_RE = re.compile(
    r"(?:[^:|\u2013\u2014]*[:|\u2013\u2014]){0,2}"
    rf"(?:[\s*`\"(]*N/A\b|{RETIRED_RE.pattern})",
    re.IGNORECASE,
)
# The paragraph that lists the cases without a task. After `None` a case in it is only spoken of.
UNOWNED_RE = re.compile(r"\s*\*\*Unowned cases(?![\s*:`\"]*(?i:none)\b)")
# The column of Non-Coverage that gives the reason or names what covers a condition instead.
REASON_RE = re.compile(r"\W*(?:why|reason|rationale|cover)", re.IGNORECASE)
# What a cell opens with: ids of any kind, alone or in a list, up to the first other word, colon or
# round bracket. A title that opens with a number ends it too: `<id> — 14 days overdue`. The last
# `*` is no `*+`, which Python before 3.11.5 misreads on a group (gh-106052).
_LIST_WORD = r"(?:and|or|to|through)\b"
OPENING_RE = re.compile(
    rf"(?:(?!\s[\u2013\u2014]\s*[0-9]+\s+(?!{_LIST_WORD})\w)"
    rf"(?:[^\w:(]|{_LIST_WORD}|[A-Z]+-[0-9]+[a-z]?\b|[0-9]+\b))*"
)
# An item of a list at the margin: one below another may speak of the cover too.
ITEM_RE = re.compile(r"(?:[-*+]|[0-9]{1,9}[.)])\s")
# A Cases cell that names cases by a word instead of their ids: "every manual case".
IN_WORDS_RE = re.compile(r"\b(?:every|all)\b", re.IGNORECASE)
# A part of an Updated cell that says a document stays as it was, and one that says so of them all.
UNTOUCHED_RE = re.compile(
    r"\bnot (?:edited|changed|touched)\b|\bun(?:changed|touched|affected)\b"
    r"|\bno (?:edit|change)s?\b|\bstays? as (?:it|they)\b",
    re.IGNORECASE,
)
NONE_EDITED_RE = re.compile(r"\bno (?:\w+ )?(?:document|text) edited\b", re.IGNORECASE)
STATUS_RE = re.compile(r"\b(?:status(?:es)?|tick(?:s|ed)?)\b", re.IGNORECASE)
# A file in code marks with a folder before it. A name with no slash is as often a symbol, a branch
# has no ending, and a folder is most often a place that the work only uses.
PATH_RE = re.compile(r"`((?:[\w.@-]+/)+[\w.@-]*\.[A-Za-z][A-Za-z0-9]*)`")
CODE_RE = re.compile(r"`([^`\s]+)`")
NAME_ENDS_RE = re.compile(
    r"^\s*\([^()]*\):"
)  # what stands between a field's name and its colon
DOCUMENT_RE = re.compile(
    r"(?<![\w/.-])(?<!'s )(?:"
    + "|".join(re.escape(name) for name in DOCUMENTS if name != OVERVIEW)
    + r")(?![\w-])"
)
# Where the requirement forms define an id: a scenario's tag, a use case's heading, a target's item.
TAG_LINE_RE = re.compile(r"\s*@")
USE_CASE_RE = re.compile(r"#{2,6}[ \t]+[*`]*(?=UC-[0-9])")
TARGET_RE = re.compile(r"\s*(?:[-*+][ \t]+|\|[ \t]*)[*`]*(?=NFR-[0-9])")

_Id = tuple[str, int, str]  # AC, 7 and "", or TC, 23 and b
_T = TypeVar("_T")


@dataclass(frozen=True)
class Remark:
    path: Path
    line: int
    kind: str
    subject: str


@dataclass(frozen=True)
class Change:
    line: int
    id: _Id
    was_now: str
    kind: str
    updated: str


@dataclass(frozen=True)
class Task:
    id: str
    line: int
    lines: tuple[SourceLine, ...]
    fields: Mapping[str, str]  # each bullet's name and all its text, nested items too


@dataclass(frozen=True)
class Plan:
    tasks: tuple[Task, ...]
    # Change -> the line and the text of its entry outside the tasks.
    entries: Mapping[_Id, tuple[int, str]]
    head: str  # the text outside the tasks, where a list for every task may stand


@dataclass(frozen=True)
class Case:
    line: int
    source: frozenset[_Id] | None  # None: its table or its block names no Source
    owner: str = ""  # who its table's Owner column names
    dropped: bool = False  # its own first cell or its heading says so
    condition: frozenset[_Id] = frozenset()  # what the heading above it names


@dataclass(frozen=True)
class CaseList:
    path: Path
    cases: Mapping[_Id, Case]

    @property
    def sourceless(self) -> list[_Id]:
        """The cases that no row of the matrix can be held to."""
        return sorted(
            number
            for number, case in self.cases.items()
            if case.source is None and not case.dropped
        )


@dataclass(frozen=True)
class TraceRow:
    line: int
    ids: frozenset[_Id]
    cases: frozenset[_Id]
    in_words: bool
    by_condition: bool  # the matrix has a column Condition


@dataclass(frozen=True)
class Report:
    spec: Path
    findings: tuple[Remark, ...] = ()
    notes: tuple[Remark, ...] = ()
    unmeasured: tuple[str, ...] = ()
    not_run: tuple[str, ...] = CHECKS
    absent: tuple[str, ...] = ()
    read: Mapping[str, int] = field(default_factory=dict[str, int])

    @property
    def exit_code(self) -> int:
        if self.unmeasured or len(self.not_run) == len(CHECKS):
            return 2
        return 1 if self.findings else 0


# --- ids ---------------------------------------------------------------------------------------


def _ids(pattern: re.Pattern[str], text: str) -> set[_Id]:
    """The ids of this spec that `text` names, a range counted in full."""
    found: set[_Id] = set()
    text = text.replace("`", "")
    for match in pattern.finditer(text):
        if match["other"]:
            continue
        kind, digits = str(match["kind"]), len(match["low"])
        found.add((kind, int(match["low"]), str(match["letter"])))
        one: re.Match[str] | None = match
        while one is not None and len(one["low"]) <= digits + 1:  # wider: a year
            low, high = int(one["low"]), int(one["high"] or one["low"])
            if (one is not match or high > low) and high - low < plan_board.MAX_RANGE:
                found |= {(kind, number, "") for number in range(low, high + 1)}
            one = NEXT_RE.match(text, one.end())
    return found


@dataclass(frozen=True)
class Group:
    """Ids of this spec that stand together in a line or a cell: one, a range or a list."""

    ids: frozenset[_Id]
    opens: bool  # nothing but marks stands in front of them
    ended: bool  # a mark beside them takes them off their list


def _groups(pattern: re.Pattern[str], text: str) -> list[Group]:
    text = re.sub(r"[*`~]", "", text).lstrip("#|>+ \t")
    found: list[tuple[int, int, set[_Id]]] = []
    for one in pattern.finditer(text):
        if one["other"]:
            continue
        title = NUMBERED_TITLE_RE.search(one[0])
        start, end = one.start(), one.end()
        end = end if title is None else start + title.start()
        ids = _ids(pattern, text[start:end])
        if found and AND_RE.fullmatch(text, found[-1][1], start):
            start, _, before = found.pop()
            before |= ids
            ids = before
        found.append((start, end, ids))
    return [
        Group(
            frozenset(ids),
            OPENS_RE.fullmatch(text, 0, start) is not None,
            RETIRED_RE.match(text, end) is not None
            or RETIRED_BEFORE_RE.fullmatch(text, 0, start) is not None,
        )
        for start, end, ids in found
    ]


def _tasks_named(text: str) -> set[str]:
    found: set[str] = set()
    for match in TASKS_RE.finditer(text.replace("`", "")):
        run = str(match["long"] or match["short"])
        ids = list(ONE_TASK_RE.finditer(run))
        found |= {one[0] for one in ids}
        for low, high in pairwise(ids):
            joined = run[low.end() : high.start()].strip(" \tT")
            if (
                joined in plan_board.RANGE_JOINS
                and low[0].isdigit()
                and high[0].isdigit()
            ):
                span = range(int(low[0]), int(high[0]) + 1)
                if len(span) <= plan_board.MAX_RANGE:
                    found |= {str(number) for number in span}
    return found


def _closes_a_task(part: str) -> bool:
    """Whether a part speaks of a Status in `tasks.md`: that is progress, no change of the text."""
    return any(STATUS_RE.search(one.partition(TASKS)[2]) for one in part.split(","))


def _edited(updated: str) -> str:
    """The parts of an Updated cell that say what was edited: semicolons outside parentheses
    separate them."""
    if NONE_EDITED_RE.search(updated):
        return ""
    text = updated.replace("`", "")
    parts: list[str] = []
    start = depth = 0
    for at, char in enumerate(text):
        depth = max(0, depth + {"(": 1, ")": -1}.get(char, 0))
        if char == ";" and not depth:
            parts.append(text[start:at])
            start = at + 1
    parts.append(text[start:])
    return ";".join(
        part
        for part in parts
        if not UNTOUCHED_RE.search(part) and not _closes_a_task(part)
    )


@dataclass(frozen=True)
class Names:
    """How ids are printed: a case with as many digits as this spec writes it."""

    digits: int

    def one(self, found: _Id) -> str:
        kind, number, letter = found
        return f"{kind}-{number:0{self.digits if kind == 'TC' else 2}}{letter}"

    def all(self, ids: Iterable[_Id]) -> str:
        """The ids in order, three or more in a row as a range."""
        runs: list[list[_Id]] = []
        for one in sorted(ids):
            last = runs[-1][-1] if runs else None
            follows = last is not None and last == (one[0], one[1] - 1, one[2])
            if follows and not one[2]:
                runs[-1].append(one)
            else:
                runs.append([one])
        said: list[str] = []
        for run in runs:
            if len(run) > 2:
                said.append(f"{self.one(run[0])} to {self.one(run[-1])}")
            else:
                said += [self.one(one) for one in run]
        return ", ".join(said)


def _task_order(task: str) -> tuple[list[int], str]:
    return [int(part) for part in re.findall(r"[0-9]+", task)], task


# --- the documents -----------------------------------------------------------------------------


def _section(
    path: Path, lines: Sequence[SourceLine], heading: str
) -> spec_tables.Section:
    section = spec_tables.find_section(path, lines, heading)
    if section is None:
        raise CouldNotMeasure(path, None, f"no `## {heading}` section")
    return section


def _changes(path: Path, lines: Sequence[SourceLine]) -> tuple[Change, ...]:
    section, where = _section(path, lines, CHANGES_HEADING), f"## {CHANGES_HEADING}"
    if not spec_tables.table_starts(section.lines):
        named = next((one for one in section.lines if CHANGE_RE.search(one.text)), None)
        if named is None:
            return ()  # no change yet, and no empty table kept for one
        raise CouldNotMeasure(path, named.number, f"no table under {where}")
    table = spec_tables.read_table(
        path, where, section.heading.line, section.lines, CHANGE_COLUMNS
    )
    changes: list[Change] = []
    for row in table.rows:
        number, was_now, kind, updated = (row.cells[name] for name in CHANGE_COLUMNS)
        ids = _ids(CHANGE_RE, number)
        if len(ids) != 1:
            what = f"{where}: the Id cell is not one `CH-<n>`"
            raise CouldNotMeasure(path, row.line, what)
        opened = re.match(r"[*`]*(\w*)", kind)
        word = "" if opened is None else opened[1].lower()
        if word not in KINDS_OF_CHANGE:
            what = f"{where}: the Kind cell opens with none of {', '.join(KINDS_OF_CHANGE)}"
            raise CouldNotMeasure(path, row.line, what)
        changes.append(Change(row.line, ids.pop(), was_now, word, updated))
    return tuple(changes)


def _task(path: Path, section: spec_tables.Section) -> Task:
    line = section.heading.line
    task_id = plan_board.heading_id(section.heading.text)
    if task_id is None:
        what = (
            f"a level-3 heading under ## {plan_board.TASK_LIST} that reads neither "
            "`### Task <id>: <title>` nor `### T<n>: <title>`"
        )
        raise CouldNotMeasure(path, line, what)
    fields: dict[str, str] = {}
    current = None
    for one in section.lines:
        match = None if one.fenced else spec_tables.TASK_FIELD_RE.fullmatch(one.text)
        if match is not None:
            current = str(match["name"]).strip()
            fields[current] = f"{fields.get(current, '')} {match['value']}"
        elif current is not None:
            fields[current] += f"\n{one.text}"
    if TESTS_FIELD not in fields:
        raise CouldNotMeasure(path, line, f"task {task_id} has no {TESTS_FIELD} bullet")
    return Task(task_id, line, section.lines, fields)


def _indent(line: SourceLine) -> int:
    return len(line.text) - len(line.text.lstrip())


def _plan(path: Path, lines: Sequence[SourceLine]) -> Plan:
    section = _section(path, lines, plan_board.TASK_LIST)
    tasks = tuple(_task(path, one) for one in spec_tables.sections(section.lines, 3))
    if not tasks:
        what = f"no task under ## {plan_board.TASK_LIST}"
        raise CouldNotMeasure(path, section.heading.line, what)
    inside = {line.number for task in tasks for line in task.lines}
    outside = [line for line in lines if line.number not in inside]
    entries: dict[_Id, tuple[int, str]] = {}
    for at, line in enumerate(outside):
        match = None if line.fenced else ENTRY_RE.match(line.text)
        if match is None:
            continue
        text = [line.text]
        if not line.text.lstrip().startswith("|"):
            for below in outside[at + 1 :]:
                if not below.text.strip() or _indent(below) <= _indent(line):
                    break
                text.append(below.text)
        change = ("CH", int(match["id"]), "")
        first, before = entries.get(change, (line.number, ""))
        entries[change] = (first, "\n".join([before, *text]))
    head = "\n".join(line.text for line in outside)
    return Plan(tasks, entries, head)


def _case_tables(path: Path, lines: Sequence[SourceLine]) -> list[Table]:
    """Each table among `lines` whose first column is one that a case table may have. A row that a
    line between two rows has cut off is could not measure, as everywhere."""
    starts = spec_tables.table_starts(lines)
    found: list[Table] = []
    for start, end in zip(starts, [*starts[1:], len(lines)], strict=False):
        first = spec_tables.header_cells(lines[start])[0].lower()
        if first not in (CASE_COLUMN, *OTHER_CASE_COLUMNS):
            continue
        block = lines[start:end]
        for at, line in enumerate(block):
            if not line.fenced and spec_tables.HEADING_RE.fullmatch(line.text):
                block = block[:at]
                break
        number = lines[start].number
        where = f"the header row at line {number}"
        found.append(spec_tables.read_table(path, where, number, block, ()))
    return found


def _named(columns: Sequence[str], wanted: Collection[str]) -> str | None:
    return next((one for one in columns if one.lower() in wanted), None)


def _retires(table: Table) -> bool:
    return any(column.lower().startswith("retired") for column in table.columns)


def _owner(cell: str) -> str:
    """An Owner cell as two rows can write it alike: no marks, no letter case, no remark in brackets."""
    return re.sub(r"[*`]|\([^()]*\)", "", cell).strip(" -\u2013\u2014").lower()


def _cases_of(table: Table) -> Iterable[tuple[_Id, Case]]:
    """The cases of one table: each row whose first cell names one case."""
    first, source = table.columns[0], _named(table.columns, (SOURCE,))
    owner = _named(table.columns, OWNER_COLUMNS)
    for row in table.rows:
        cell = row.cells[first]
        ids = _ids(CASE_RE, cell)
        if len(ids) == 1:
            named = None if source is None else row.cells[source]
            yield (
                ids.pop(),
                Case(
                    row.line,
                    None if named is None else frozenset(_ids(REQUIREMENT_RE, named)),
                    "" if owner is None else _owner(row.cells[owner]),
                    any(group.ended for group in _groups(CASE_RE, cell)),
                ),
            )


def _case_blocks(lines: Sequence[SourceLine]) -> Iterable[tuple[_Id, Case]]:
    """The cases written as blocks. A block ends at the next heading or case."""

    def opens(line: SourceLine) -> bool:
        return not line.fenced and bool(
            CASE_BLOCK_RE.match(line.text)
            or spec_tables.HEADING_RE.fullmatch(line.text)
        )

    marks = [at for at, line in enumerate(lines) if opens(line)]
    for at, end in zip(marks, [*marks[1:], len(lines)], strict=False):
        lead = CASE_BLOCK_RE.match(lines[at].text)
        opened = lead and CASE_RE.match(lines[at].text, lead.end())
        if not opened:
            continue
        said = SOURCE_RE.search("\n".join(line.text for line in lines[at + 1 : end]))
        source = None if said is None else frozenset(_ids(REQUIREMENT_RE, said["ids"]))
        dropped = _groups(CASE_RE, lines[at].text)[0].ended
        number = ("TC", int(opened["low"]), str(opened["letter"]))
        yield number, Case(lines[at].number, source, dropped=dropped)


def _case_list(path: Path, lines: Sequence[SourceLine]) -> CaseList:
    cases: dict[_Id, Case] = {}
    tables = [table for table in _case_tables(path, lines) if not _retires(table)]
    own = [table for table in tables if table.columns[0].lower() == CASE_COLUMN]
    found = [one for table in own for one in _cases_of(table)]
    for number, case in [*found, *_case_blocks(lines)]:
        if number in cases:
            what = f"a second TC-{number[1]:02}{number[2]}; the first is at line {cases[number].line}"
            raise CouldNotMeasure(path, case.line, what)
        cases[number] = case
    if not cases:
        # No case in the form's own table. In a table headed otherwise an id may stand twice (one
        # table defines the case, another only speaks of it), so the first place counts.
        for table in tables:
            for number, case in _cases_of(table):
                cases.setdefault(number, case)
    if not cases:
        what = "no case: neither a table with the column ID nor a block that opens with `TC-<n>`"
        raise CouldNotMeasure(path, None, what)
    above: dict[int, frozenset[_Id]] = {}
    condition: frozenset[_Id] = frozenset()
    for line in lines:
        heading = None if line.fenced else spec_tables.HEADING_RE.fullmatch(line.text)
        if heading is not None and CASE_BLOCK_RE.match(line.text) is None:
            condition = frozenset(_ids(REQUIREMENT_RE, line.text))
        above[line.number] = condition
    placed = {
        number: replace(case, condition=above[case.line])
        for number, case in cases.items()
    }
    return CaseList(path, placed)


def _matrix(path: Path, lines: Sequence[SourceLine]) -> tuple[TraceRow, ...]:
    section, where = _section(path, lines, MATRIX_HEADING), f"## {MATRIX_HEADING}"
    table = spec_tables.read_table(
        path, where, section.heading.line, section.lines, MATRIX_COLUMNS
    )
    by_condition = _named(table.columns, (CONDITION,)) is not None
    rows: list[TraceRow] = []
    for row in table.rows:
        requirement, cases = (row.cells[name] for name in MATRIX_COLUMNS)
        ids = frozenset(_ids(REQUIREMENT_RE, requirement))
        if not ids:
            what = f"{where}: the Requirement cell names no AC-, UC- or NFR- id"
            raise CouldNotMeasure(path, row.line, what)
        named = frozenset(_ids(CASE_RE, cases))
        in_words = IN_WORDS_RE.search(cases) is not None
        rows.append(TraceRow(row.line, ids, named, in_words, by_condition))
    return tuple(rows)


def _requirements(path: Path, lines: Sequence[SourceLine]) -> dict[_Id, int]:
    """Each id the requirements define, with its line; a target that reads N/A is left out, and so is
    an id marked as ended. An id that opens a line and is defined nowhere stands in another form, so
    it is could not measure."""
    found: dict[_Id, int] = {}
    opening: dict[_Id, int] = {}
    for line in lines:
        if TAG_LINE_RE.match(line.text):
            for one in _ids(REQUIREMENT_RE, line.text):
                found.setdefault(one, line.number)
        lead = REQUIREMENT_OPENS_RE.match(line.text)
        opened = lead and REQUIREMENT_RE.match(line.text, lead.end())
        if opened and not NOT_ASKED_RE.match(line.text, opened.end()):
            one = (str(opened["kind"]), int(opened["low"]), str(opened["letter"]))
            known = USE_CASE_RE.match(line.text) or TARGET_RE.match(line.text)
            (found if known else opening).setdefault(one, line.number)
    if not found:
        what = "no requirement: no `@AC-<n>` tag, no heading `UC-<n>` and no item `NFR-<n>`"
        raise CouldNotMeasure(path, None, what)
    for (kind, number, letter), at in opening.items():
        if (kind, number, letter) not in found and (kind, number, "") not in found:
            what = f"{kind}-{number:02}{letter} opens a line that is no form of a requirement"
            raise CouldNotMeasure(path, at, what)
    return found


def _opening(pattern: re.Pattern[str], cell: str) -> set[_Id]:
    """Those ids of a cell that it opens with; any other one it only mentions."""
    lead = OPENING_RE.match(cell)
    return _ids(pattern, cell) & _ids(pattern, lead[0] if lead else "")


def _left_out(
    pattern: re.Pattern[str], lines: Sequence[SourceLine], *, opening: bool
) -> set[_Id]:
    """The ids that a Non-Coverage section is about: those in a row in front of the column that gives
    the reason, and those that an item of a list opens with. An id in the reason is the cover,
    `covered elsewhere by <id>`, and a sentence about an id leaves nothing out. A cell in front of the
    reason may mention the cover too, `50 loans, beyond <id>`: with `opening` it counts only by the
    ids that it opens with."""
    read = _opening if opening else _ids
    found: set[_Id] = set()
    for header, *rows in spec_tables.shown_tables(lines):
        reasons = (at for at, cell in enumerate(header.cells) if REASON_RE.match(cell))
        reason = next(reasons, 1)
        for row in rows:
            # A line without a cell for the reason only goes on with the row above it.
            if len(row.cells) > reason:
                for cell in row.cells[:reason]:
                    found |= read(pattern, cell)
    for line in lines:
        if not line.fenced and ITEM_RE.match(line.text):
            for group in _groups(pattern, line.text):
                found |= group.ids if group.opens else set()
    return found


def _not_covered(
    pattern: re.Pattern[str],
    documents: Mapping[str, Sequence[SourceLine]],
    *,
    opening: bool = False,
) -> set[_Id]:
    """The ids that stand under Non-Coverage; `opening` as `_left_out` reads it."""
    return {
        one
        for name in (CASES, PLAN)
        for section in spec_tables.sections(documents.get(name, ()), 2)
        if section.heading.text.startswith("Non-Coverage")
        for one in _left_out(pattern, section.lines, opening=opening)
    }


def _declared(
    documents: Mapping[str, Sequence[SourceLine]], *, opening: bool = False
) -> set[_Id]:
    """The cases that the spec says no task runs: retired, not covered, or owned outside it. With
    `opening`, without those that a cell of Non-Coverage only mentions."""
    found = _not_covered(CASE_RE, documents, opening=opening)
    for name in (CASES, PLAN):
        lines = documents.get(name, ())
        inside = False  # the paragraph that opens with Unowned cases
        for line in lines:
            opened = not line.fenced and UNOWNED_RE.match(line.text) is not None
            inside = opened or (inside and bool(line.text.strip()))
            if inside:
                found |= _ids(CASE_RE, line.text)
        for table in _case_tables(Path(name), lines):
            if _retires(table):
                for row in table.rows:
                    found |= _ids(CASE_RE, row.cells[table.columns[0]])
    return found


# --- the checks --------------------------------------------------------------------------------


def _too_low(path: Path, changes: Sequence[Change], names: Names) -> Iterable[Remark]:
    for change in changes:
        if change.kind != "detail":
            continue
        documents = dict.fromkeys(DOCUMENT_RE.findall(_edited(change.updated)))
        opened = REQUIREMENT_RE.match(change.was_now.strip(" *`"))
        why: list[str] = []
        if documents:
            why.append(f"its Updated cell names {', '.join(documents)}")
        if opened is not None:
            one = (str(opened["kind"]), int(opened["low"]), "")
            why.append(f"what it changed opens with {names.one(one)}")
        if why:
            subject = (
                f"{names.one(change.id)} is logged as a detail, but {' and '.join(why)}, "
                "which makes it design or scope"
            )
            yield Remark(path, change.line, "detail-too-low", subject)


def _change_tasks(
    path: Path, changes: Sequence[Change], plan: Plan, names: Names
) -> Iterable[Remark]:
    for change in changes:
        if change.id not in plan.entries:
            continue
        line, text = plan.entries[change.id]
        row, entry = _tasks_named(_edited(change.updated)), _tasks_named(text)
        if not row or not entry or row == entry:
            continue
        sides = [
            f"{', '.join(sorted(only, key=_task_order))} only {where}"
            for only, where in (
                (row - entry, "here"),
                (entry - row, f"at {TASKS}:{line}"),
            )
            if only
        ]
        subject = f"{names.one(change.id)} names task {', and task '.join(sides)}"
        yield Remark(path, change.line, "change-tasks", subject)


def _trace(
    path: Path, rows: Sequence[TraceRow], cases: CaseList, names: Names
) -> Iterable[Remark]:
    """A requirement may have several rows, one for each flow of a use case: a case that stands in
    one of them is not missed. A row that names cases in words is not judged, and in a matrix
    written by condition any row will do."""
    listed: dict[_Id, set[_Id]] = {}
    lines: dict[_Id, int] = {}
    in_words = {one for row in rows if row.in_words for one in row.ids}
    for row in rows:
        for one in row.ids:
            listed.setdefault(one, set()).update(row.cases)
            lines.setdefault(one, row.line)
    sources: dict[_Id, set[_Id]] = {}
    for number, case in cases.cases.items():
        for one in case.source or ():
            sources.setdefault(one, set()).add(number)
    anywhere = {one for row in rows if row.by_condition for one in row.cases}
    for one in sorted(sources.keys() - in_words):
        missed = sources[one] - listed.get(one, set())
        if one in lines:
            missed -= anywhere
        if not missed:
            continue
        said = names.all(missed)
        if one in lines:
            subject = (
                f"the row of {names.one(one)} misses {said}, whose Source names it"
            )
            yield Remark(path, lines[one], "trace-row", subject)
        else:
            subject = f"{names.one(one)} has no row in the matrix, and the Source of {said} names it"
            first = cases.cases[min(missed)].line
            yield Remark(cases.path, first, "trace-row", subject)


def _not_named(
    path: Path, rows: Sequence[TraceRow], cases: CaseList, names: Names
) -> Iterable[Remark]:
    """A case that lost an id from its Source is still listed in that id's row. A case under a
    condition of the id belongs to it, and a quality target is often met by the cases of the
    criteria it speaks of."""
    for row in rows:
        if any(kind == "NFR" for kind, _, _ in row.ids):
            continue
        extra = {
            number
            for number in row.cases
            if (case := cases.cases.get(number)) is not None
            and case.source is not None
            and not row.ids & (case.source | case.condition)
        }
        if extra:
            subject = (
                f"the row of {names.all(row.ids)} lists {names.all(extra)}, "
                "whose Source does not name it"
            )
            yield Remark(path, row.line, "not-named", subject)


def _untraced(
    path: Path,
    found: Mapping[_Id, int],
    rows: Sequence[TraceRow],
    not_covered: Collection[_Id],
    names: Names,
) -> Iterable[Remark]:
    held = {one for row in rows for one in row.ids} | set(not_covered)
    for one, line in found.items():
        if one not in held:
            subject = f"{names.one(one)} has no row in the matrix and stands under no Non-Coverage"
            yield Remark(path, line, "trace-row", subject)


def _unknown(
    cited: Iterable[_Id], cases: CaseList, declared: Collection[_Id]
) -> set[_Id]:
    """The cited cases that nothing defines. An id with a letter behind it may name a part of the
    case without one."""
    return {
        one
        for one in cited
        if one not in cases.cases
        and (one[0], one[1], "") not in cases.cases
        and one not in declared
    }


def _uncited(
    plan: Plan, cases: CaseList, declared: Collection[_Id]
) -> tuple[set[_Id], set[_Id]]:
    """The cases that no task cites and the spec does not give up: those that need a task, and those
    of an owner of whose cases no task cites one. Only such an owner can be outside the spec, where
    a case needs no task: no list says who is."""
    cited = {
        one for task in plan.tasks for one in _ids(CASE_RE, task.fields[TESTS_FIELD])
    }
    left = {
        number
        for number, case in cases.cases.items()
        if number not in cited and number not in declared and not case.dropped
    }
    here = {cases.cases[one].owner for one in cited if one in cases.cases} | {""}
    theirs = {one for one in left if cases.cases[one].owner not in here}
    return left - theirs, theirs


def _case_tasks(
    path: Path, plan: Plan, cases: CaseList, declared: Collection[_Id], names: Names
) -> Iterable[Remark]:
    for task in plan.tasks:
        named = _ids(CASE_RE, task.fields[TESTS_FIELD])
        if unknown := _unknown(named, cases, declared):
            subject = f"task {task.id} cites {names.all(unknown)}, which no case table defines"
            yield Remark(path, task.line, "case-not-defined", subject)
    left, _ = _uncited(plan, cases, declared)
    if left:
        subject = f"no task's {TESTS_FIELD} cite {names.all(left)}"
        first = cases.cases[min(left)].line
        yield Remark(cases.path, first, "case-without-task", subject)


def _left_to_owners(
    plan: Plan, cases: CaseList, declared: Collection[_Id], names: Names
) -> Iterable[Remark]:
    _, theirs = _uncited(plan, cases, declared)
    if theirs:
        subject = (
            f"no task cites any case of the owners of {names.all(theirs)}: right only when they "
            "are outside this spec or a Non-Coverage row leaves the cases out"
        )
        first = cases.cases[min(theirs)].line
        yield Remark(cases.path, first, "left-to-owners", subject)


def _only_mentioned(
    plan: Plan,
    cases: CaseList,
    declared: Collection[_Id],
    given_up: Collection[_Id],
    names: Names,
) -> Iterable[Remark]:
    """The cases that need no task only because a cell of Non-Coverage mentions them: in `declared`
    and not in `given_up`, the same list without such a mention."""
    left, _ = _uncited(plan, cases, given_up)
    if mentioned := left.intersection(declared):
        subject = (
            f"no task cites {names.all(mentioned)}, which a cell under Non-Coverage only mentions: "
            "right only when the row leaves the case out, not when it says what the case covers"
        )
        first = cases.cases[min(mentioned)].line
        yield Remark(cases.path, first, "only-mentioned", subject)


def _undefined_rows(
    path: Path,
    rows: Sequence[TraceRow],
    cases: CaseList,
    declared: Collection[_Id],
    names: Names,
) -> Iterable[Remark]:
    for row in rows:
        if unknown := _unknown(row.cases, cases, declared):
            subject = (
                f"the matrix lists {names.all(unknown)}, which no case table defines"
            )
            yield Remark(path, row.line, "case-not-defined", subject)


def _untagged(
    path: Path, changes: Sequence[Change], plan: Plan, names: Names
) -> Iterable[Remark]:
    tags = {
        task.id: {
            one
            for name, text in task.fields.items()
            if name != STATUS_FIELD
            for one in _ids(CHANGE_RE, text)
        }
        for task in plan.tasks
    }
    for change in changes:
        named = _tasks_named(_edited(change.updated))
        left = [task for task in tags if task in named and change.id not in tags[task]]
        if left:
            one = names.one(change.id)
            subject = f"{one} names task {', '.join(left)}, whose text carries no {one}"
            yield Remark(path, change.line, "no-tag", subject)


def _covers(listed: str, path: str) -> bool:
    """Whether a Files line that names `listed` covers the file `path`, either perhaps cut short at
    its front: the file itself, a folder above it or a pattern."""
    if "*" in listed:
        return fnmatchcase(f"/{path}", f"*/{listed}") or fnmatchcase(path, listed)
    one, other = f"/{listed.strip('/')}", f"/{path}"
    if listed.endswith("/"):
        return f"{one}/" in other
    return one.endswith(other) or other.endswith(one)


def _unlisted(path: Path, plan: Plan) -> Iterable[Remark]:
    """The paths that the tasks' criteria or tests name and that no task's Files lines cover, in one
    line: most of them are read or run and not changed, and another task may own the file. A
    document of the spec's own folder is read too, and so is a page that the field's name points
    to, `**Test requirements** (red first: <page>):`."""
    listed = set(CODE_RE.findall(plan.head))
    for task in plan.tasks:
        for name, text in task.fields.items():
            if name.startswith(FILES_FIELDS):
                listed.update(CODE_RE.findall(text))
    said: list[str] = []
    for task in plan.tasks:
        used = " ".join(
            NAME_ENDS_RE.sub("", task.fields.get(name, ""), count=1)
            for name in (CRITERIA_FIELD, TESTS_FIELD)
        )
        left = [
            one
            for one in dict.fromkeys(PATH_RE.findall(used))
            if not any(_covers(other, one) for other in listed)
            and not (path.parent / one).exists()
        ]
        if left:
            said.append(f"task {task.id} uses {', '.join(left)}")
    if said:
        subject = f"no Files line names these files: {'; '.join(said)}"
        yield Remark(path, plan.tasks[0].line, "file-not-listed", subject)


def _unread_case(
    lines: Sequence[SourceLine],
    cases: CaseList,
    declared: Collection[_Id],
    names: Names,
) -> None:
    """Could not measure when a line of the case document opens with a case that nothing defines and
    the spec does not give up, or a heading there names one: it stands in a form that this module
    does not read. Whether anything cites it does not count: a case that no task and no row knows
    is the gap to find."""
    for line in lines:
        if line.fenced:
            continue
        # The title of a case's own block may speak of another case.
        block = CASE_BLOCK_RE.match(line.text)
        heading = not block and spec_tables.HEADING_RE.fullmatch(line.text)
        live = {
            one
            for group in _groups(CASE_RE, line.text)
            if (heading or group.opens) and not group.ended
            for one in group.ids
        }
        if unread := _unknown(live, cases, declared):
            what = f"{names.all(unread)} stands in a line that is neither a case's row nor its block"
            raise CouldNotMeasure(cases.path, line.number, what)


# --- the run -----------------------------------------------------------------------------------


def _without_comments(document: spec_tables.Document) -> tuple[SourceLine, ...]:
    """The document's lines, a comment's left out: a form's comments hold examples of its rows."""
    return tuple(
        line
        for line, shown_line in zip(
            document.lines, spec_tables.without_comments(document), strict=True
        )
        if line.fenced or not shown_line.fenced
    )


def check(spec: Path) -> Report:
    """Hold the lists of the spec folder `spec` to each other."""
    if not spec.is_absolute() or not spec.is_dir():
        what = "is no folder" if spec.is_absolute() else "is no absolute path"
        return Report(spec, unmeasured=(f"could not measure: --spec {what}",))
    documents: dict[str, tuple[SourceLine, ...]] = {}
    unmeasured: list[str] = []
    absent: list[str] = []

    def try_read(read: Callable[[], _T]) -> _T | None:
        try:
            return read()
        except CouldNotMeasure as problem:
            unmeasured.append(problem.render(spec))
            return None

    def either(first: str, other: str) -> str:
        """The document of the two that this spec has: a Medium spec has the other one."""
        return (
            first if (spec / first).exists() or not (spec / other).exists() else other
        )

    wanted, case_home = either(REQUIREMENTS, SPEC), either(CASES, PLAN)
    for name in dict.fromkeys((OVERVIEW, wanted, TASKS, case_home, PLAN)):
        path = spec / name
        if not path.exists():
            absent.append(name)
            continue
        lines = try_read(
            lambda at=path: _without_comments(spec_tables.read_document(at))
        )
        if lines is not None:
            documents[name] = lines

    def part(name: str, read: Callable[[Path, Sequence[SourceLine]], _T]) -> _T | None:
        if name not in documents:
            return None
        return try_read(lambda: read(spec / name, documents[name]))

    changes, plan = part(OVERVIEW, _changes), part(TASKS, _plan)
    cases, matrix = part(case_home, _case_list), part(PLAN, _matrix)
    required = part(wanted, _requirements)
    written = CASE_RE.search("\n".join(x.text for x in documents.get(case_home, ())))
    names = Names(2 if written is None else len(written["low"]))
    findings: list[Remark] = []
    notes: list[Remark] = []
    ran: set[str] = set()

    def run(name: str, check: Callable[[], Iterable[Remark]]) -> None:
        found = try_read(lambda: list(check()))
        if found is not None:
            ran.add(name)
            findings.extend(found)

    if changes is not None:
        run(CHANGE_KINDS, lambda: _too_low(spec / OVERVIEW, changes, names))
        if plan is not None:
            run(
                CHANGE_TASKS,
                lambda: _change_tasks(spec / OVERVIEW, changes, plan, names),
            )
    if matrix is not None and required is not None:
        left_out = _not_covered(REQUIREMENT_RE, documents)
        run(
            UNTRACED,
            lambda: _untraced(spec / wanted, required, matrix, left_out, names),
        )
    if cases is not None:

        def spoken_for() -> set[_Id]:
            found = _declared(documents)
            _unread_case(documents[case_home], cases, found, names)
            return found

        declared = try_read(spoken_for)
        if matrix is not None and declared is not None:
            left = cases.sourceless
            if left:
                what = f"{names.all(left)}: no Source is named, so no row of the matrix is held to it"
                problem = CouldNotMeasure(cases.path, cases.cases[left[0]].line, what)
                unmeasured.append(problem.render(spec))
            if len(left) < len(cases.cases):
                run(TRACE, lambda: _trace(spec / PLAN, matrix, cases, names))
            findings += _undefined_rows(spec / PLAN, matrix, cases, declared, names)
        if plan is not None and declared is not None:
            run(
                CASE_TASKS,
                lambda: _case_tasks(spec / TASKS, plan, cases, declared, names),
            )
            given_up = _declared(documents, opening=True)
            notes += _left_to_owners(plan, cases, given_up, names)
            notes += _only_mentioned(plan, cases, declared, given_up, names)
    if matrix and matrix[0].by_condition:
        subject = (
            "the matrix has a column Condition: a case is looked for in all its rows, "
            "not in the row of each id that its Source names"
        )
        notes.append(Remark(spec / PLAN, matrix[0].line, "by-condition", subject))
    if matrix is not None and cases is not None:
        notes += _not_named(spec / PLAN, matrix, cases, names)
    if plan is not None:
        notes += _untagged(spec / OVERVIEW, changes or (), plan, names)
        notes += _unlisted(spec / TASKS, plan)
    for remarks in (findings, notes):
        remarks.sort(
            key=lambda one: (DOCUMENTS.index(one.path.name), one.line, one.kind)
        )
    read = {
        "changes": len(changes or ()),
        "tasks": 0 if plan is None else len(plan.tasks),
        "cases": 0 if cases is None else len(cases.cases),
        "matrix rows": len(matrix or ()),
        "requirements": len(required or ()),
    }
    not_run = tuple(name for name in CHECKS if name not in ran)
    return Report(
        spec,
        tuple(findings),
        tuple(notes),
        tuple(unmeasured),
        not_run,
        tuple(absent),
        read,
    )


def render(report: Report) -> list[str]:
    """The lines spec-lists prints: what it could not measure, a line for each finding and each note,
    the checks that did not run with the documents that are not there, and what the run read."""
    lines = list(report.unmeasured)
    lines += [
        f"{shown(one.path, report.spec)}:{one.line}: {one.kind}: {one.subject}"
        for one in report.findings
    ]
    lines += [
        f"{shown(one.path, report.spec)}:{one.line}: note: {one.subject}"
        for one in report.notes
    ]
    if report.not_run:
        why = f"; absent: {', '.join(report.absent)}" if report.absent else ""
        lines.append(f"not run: {', '.join(report.not_run)}{why}")
    read = ", ".join(f"{count} {name}" for name, count in report.read.items())
    lines.append(
        f"--- spec-lists: {len(report.findings)} finding(s), {len(report.notes)} note(s); "
        f"read {read or 'nothing'} ---"
    )
    return [spec_tables.UNPRINTABLE_RE.sub("?", line) for line in lines]
