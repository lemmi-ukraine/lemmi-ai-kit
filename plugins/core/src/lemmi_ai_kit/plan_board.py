"""`board`: how far along a plan is, read from its `tasks.md` files and nothing else. Read-only.

A task is a `### Task <id>: <title>` or `### T<n>: <title>` block under `## Task List`, with a
`Status` bullet that begins `[x]` (closed) or `[ ]` (open) and a `Depends on` bullet that holds
`None` (any text after it ignored) or this plan's tasks: `Task 2`, `T2`, `2`, `Tasks 1 and 3`,
`Tasks 1 to 4`, each with an optional note in parentheses, the parts separated by commas or
semicolons outside parentheses. The board prints a line per file with its closed, ready and
blocked tasks, and last one total, `Progress: <n> of <N> plan tasks closed`, then `; about <H> h
left (measured over <k> closed tasks)` or `; ETA unknown`. Three rules hold, because a board that
guesses is worse than none:

1. **A file it cannot read gives no figure.** A task with no Status or Depends on bullet, a
   Status that begins with neither box, an empty Depends on, or a part of one that starts as a
   task reference (`Task`, `Tasks`, `T<digit>`, a digit) and does not read as one in full: the
   line names the file, the line and the field, no `Progress:` line is printed, exit 2.
2. **Ready means every dependency is closed.** A dependency that is open or names no task of the
   plan keeps a task blocked, and so does every other part (an outside wait, "the owner's
   word"), printed as written. A dependency that names no task, or a cycle, is a broken graph:
   exit 1. Exit 2 wins over 1.
3. **An estimate only from measured times.** A closed Status that carries a UTC stamp
   (`[x] Done 2026-12-15T14:00Z`) gives a closing time. The estimate is the median gap between
   consecutive closing times, times the open tasks, and needs two or more stamps. A zero gap,
   tasks closed in one batch, measures no work, so it is left out of the median.

A hand-off of the plan's slug, its folder's name, in the project's `.ai/handoffs/` that was
written after the file's last change prints a `may be stale` note while tasks are open: a note,
never a finding, so the exit code is unchanged.
"""

from __future__ import annotations

import os
import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from itertools import pairwise
from pathlib import Path

from lemmi_ai_kit import spec_tables
from lemmi_ai_kit.spec_tables import CouldNotMeasure

STATUS = "Status"
DEPENDS = "Depends on"
FIELDS = (STATUS, DEPENDS)
T_HEADING_RE = re.compile(r"T(?P<id>[0-9]+)\s*:\s*(?P<title>.*)")
# A task reference: `Task 2`, `Tasks 2`, `T2` or `2`, several joined by `and`, or a range
# `Tasks 1 to 4`; a note in parentheses after it is not part of it.
_ID = r"T?[0-9]+(?:\.[0-9]+)*[a-z]?"
_WORD = r"(?:Tasks?\s+)?"
LIST_RE = re.compile(rf"{_WORD}{_ID}(?:\s+and\s+{_WORD}{_ID})*")
RANGE_RE = re.compile(rf"{_WORD}T?(?P<low>[0-9]+)\s+to\s+{_WORD}T?(?P<high>[0-9]+)")
ID_RE = re.compile(r"(?<![\w.])T?(?P<id>[0-9]+(?:\.[0-9]+)*[a-z]?)")
REFERENCE_START_RE = re.compile(r"Tasks?\b|T?[0-9]")
NOTED_RE = re.compile(r"(?P<reference>[^(]*)(?:\(.*\))?")
NONE_RE = re.compile(r"none\b", re.IGNORECASE)
SEPARATORS = ",;"
# An indented line under a bullet continues its value, unless it opens a block of its own: a
# nested list item, or a quote such as a `> Changed after approval: CH-nn` note.
CONTINUATION_STOP_RE = re.compile(rf"{spec_tables.LIST_ITEM_RE.pattern}|\s*>")
STAMP_RE = re.compile(
    r"(?<![0-9])(?P<at>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::[0-9]{2})?)Z"
)
# The hand-off name rule `lint handoffs` holds (`checks._handoff_name_fits`):
# `<YYYY-MM-DD>-<slug>.md`, or `<YYYY-MM-DD>-<slug>--<part>.md` with `<part>` 1 to 12
# lowercase letters or digits.
NOTE_NAME_RE = re.compile(r"(?P<day>[0-9]{4}-[0-9]{2}-[0-9]{2})-(?P<rest>.+)\.md")
NOTE_PART_RE = re.compile(r"[a-z0-9]{1,12}")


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


def _reference(part: str) -> tuple[str, ...] | None:
    """The ids a task-reference part names, or None when it does not read as one in full."""
    noted = NOTED_RE.fullmatch(part)
    if noted is None:
        return None
    reference = noted["reference"].strip()
    if LIST_RE.fullmatch(reference):
        return tuple(match["id"] for match in ID_RE.finditer(reference))
    span = RANGE_RE.fullmatch(reference)
    if span is None or int(span["low"]) > int(span["high"]):
        return None
    return tuple(str(n) for n in range(int(span["low"]), int(span["high"]) + 1))


def _depends(value: str) -> tuple[tuple[str, ...], tuple[str, ...]] | str:
    """`(ids, waits)` of a Depends on value, or what makes it unreadable."""
    if not value:
        return "is empty"
    if NONE_RE.match(value):
        return (), ()
    ids: list[str] = []
    waits: list[str] = []
    for number, part in enumerate(_parts(value), start=1):
        if not part:
            return f"has an empty part {number}"
        if REFERENCE_START_RE.match(part) is None:
            waits.append(part)
            continue
        named = _reference(part)
        if named is None:
            return (
                f"part {number} starts as a task reference and does not read as one "
                "(Task <id>, T<id>, <id>, Tasks <id> and <id>, Tasks <id> to <id>)"
            )
        ids.extend(named)
    return tuple(dict.fromkeys(ids)), tuple(waits)


def _status(value: str) -> tuple[bool, datetime | None] | None:
    """`(closed, closing time)` of a Status value, or None when it begins with neither box."""
    if value.startswith("[ ]"):
        return False, None
    if not value.startswith("[x]"):
        return None
    stamp = STAMP_RE.search(value)
    try:
        at = None if stamp is None else datetime.fromisoformat(stamp["at"])
    except ValueError:  # no calendar time: closed, with nothing measured
        at = None
    return True, None if at is None else at.replace(tzinfo=UTC)


def _fields(
    path: Path, section: spec_tables.Section, owner: str
) -> tuple[dict[str, tuple[int, str]], list[CouldNotMeasure]]:
    """`name -> (line, value)` for the Status and Depends on bullets of one task, an indented
    continuation line joined to its value; a second bullet of either is a problem."""
    found: dict[str, tuple[int, str]] = {}
    problems: list[CouldNotMeasure] = []
    current: str | None = None
    for line in section.lines:
        match = None if line.fenced else spec_tables.TASK_FIELD_RE.fullmatch(line.text)
        if match is not None:
            name = match["name"].strip()
            current = name if name in FIELDS else None
            if current in found:
                problems.append(
                    CouldNotMeasure(
                        path, line.number, f"{owner} has a second {name} bullet"
                    )
                )
                current = None
            elif current is not None:
                found[current] = (line.number, match["value"])
        elif (
            current is not None
            and not line.fenced
            and line.text[:1] in (" ", "\t")
            and line.text.strip()
            and CONTINUATION_STOP_RE.match(line.text) is None
        ):
            number, value = found[current]
            found[current] = (number, f"{value} {line.text.strip()}".strip())
        else:
            current = None
    return found, problems


def _task(
    path: Path, section: spec_tables.Section, task_id: str
) -> Task | list[CouldNotMeasure]:
    owner = f"task {task_id}"
    found, problems = _fields(path, section, owner)
    problems += [
        CouldNotMeasure(path, section.heading.line, f"{owner} has no {name} bullet")
        for name in FIELDS
        if name not in found
    ]
    if problems:
        return problems
    status_line, status_value = found[STATUS]
    depends_line, depends_value = found[DEPENDS]
    status = _status(status_value)
    depends = _depends(depends_value)
    if status is None:
        problems.append(
            CouldNotMeasure(
                path,
                status_line,
                f"{owner}: the Status bullet begins with neither [x] nor [ ]",
            )
        )
    if isinstance(depends, str):
        problems.append(
            CouldNotMeasure(
                path, depends_line, f"{owner}: the Depends on bullet {depends}"
            )
        )
    if status is None or isinstance(depends, str):
        return problems
    return Task(task_id, status[0], status[1], depends[0], depends_line, depends[1])


def read_plan(path: Path) -> Plan | list[CouldNotMeasure]:
    """The tasks under the `## Task List` of the `tasks.md` at `path`, or every reason it
    cannot be read: a plan read in part would give a figure for a plan nobody wrote."""
    try:
        document = spec_tables.read_document(path)
        section = spec_tables.find_section(path, document.lines, "Task List")
        changed = path.stat().st_mtime
    except CouldNotMeasure as problem:
        return [problem]
    except OSError as error:
        return [
            CouldNotMeasure(
                path, None, f"the file could not be read ({type(error).__name__})"
            )
        ]
    if section is None:
        return [CouldNotMeasure(path, None, "no `## Task List` section")]
    tasks: list[Task] = []
    problems: list[CouldNotMeasure] = []
    seen: dict[str, int] = {}
    for task_section in spec_tables.sections(section.lines, 3):
        heading = task_section.heading
        named = spec_tables.TASK_HEADING_RE.fullmatch(heading.text)
        match = named or T_HEADING_RE.fullmatch(heading.text)
        if match is None:
            what = (
                "a level-3 heading under ## Task List that reads neither "
                "`### Task <id>: <title>` nor `### T<n>: <title>`"
            )
        elif match["id"] in seen:
            what = (
                f"a second task {match['id']}; the first is at line {seen[match['id']]}"
            )
        else:
            seen[match["id"]] = heading.line
            task = _task(path, task_section, match["id"])
            if isinstance(task, Task):
                tasks.append(task)
            else:
                problems += task
            continue
        problems.append(CouldNotMeasure(path, heading.line, what))
    if not seen and not problems:
        problems.append(
            CouldNotMeasure(path, section.heading.line, "no task under ## Task List")
        )
    return problems or Plan(path, tuple(tasks), changed)


def _cycles(tasks: Sequence[Task]) -> list[list[Task]]:
    """Each set of tasks that depend on one another in a loop, in the plan's order."""
    ids = {task.id for task in tasks}
    edges = {task.id: [d for d in task.depends if d in ids] for task in tasks}

    def reached(start: str) -> set[str]:
        seen: set[str] = set()
        stack = list(edges[start])
        while stack:
            node = stack.pop()
            if node not in seen:
                seen.add(node)
                stack.extend(edges[node])
        return seen

    reach = {task.id: reached(task.id) for task in tasks}
    loops: list[list[Task]] = []
    placed: set[str] = set()
    for task in tasks:
        if task.id in reach[task.id] and task.id not in placed:
            loop = [
                t for t in tasks if t.id in reach[task.id] and task.id in reach[t.id]
            ]
            placed.update(t.id for t in loop)
            loops.append(loop)
    return loops


def _plan_lines(plan: Plan, root: Path) -> tuple[list[str], bool]:
    """The plan's own line and its broken-graph lines, and whether its graph is broken."""
    where = spec_tables.shown(plan.path, root)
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
        for loop in _cycles(plan.tasks)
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


def _notes(root: Path) -> list[tuple[str, float]] | str:
    """Each file name in `.ai/handoffs/` with its modification time, none when the folder is
    absent, or what went wrong when it cannot be listed."""
    folder = root / ".ai" / "handoffs"
    if not folder.is_dir():
        return []
    try:
        with os.scandir(folder) as entries:
            return [
                (entry.name, entry.stat().st_mtime)
                for entry in entries
                if entry.is_file()
            ]
    except OSError as error:
        return f".ai/handoffs/ could not be listed ({type(error).__name__}): no stale check"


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


def _stale(plan: Plan, notes: list[tuple[str, float]], root: Path) -> str | None:
    """The `may be stale` note when a hand-off of the plan's slug is newer than the file."""
    if all(task.closed for task in plan.tasks):
        return None
    slug = plan.path.parent.name
    newest = max(
        ((changed, name) for name, changed in notes if _note_fits(name, slug)),
        default=None,
    )
    if newest is None or newest[0] <= plan.changed:
        return None
    changed = datetime.fromtimestamp(plan.changed, UTC).strftime("%Y-%m-%dT%H:%MZ")
    return (
        f"note: {spec_tables.shown(plan.path, root)} may be stale: .ai/handoffs/{newest[1]} "
        f"was written after the file's last change at {changed}"
    )


def _estimate(plans: Sequence[Plan]) -> str:
    """`about <H> h left (measured over <k> closed tasks)`, or `ETA unknown`."""
    stamps = sorted(
        t.closed_at for p in plans for t in p.tasks if t.closed_at is not None
    )
    gaps = [(later - earlier).total_seconds() for earlier, later in pairwise(stamps)]
    gaps = [gap for gap in gaps if gap > 0]
    if len(stamps) < 2 or not gaps:
        return "ETA unknown"
    left = sum(not task.closed for plan in plans for task in plan.tasks)
    hours = f"{statistics.median(gaps) * left / 3600:.1f}".removesuffix(".0")
    return f"about {hours} h left (measured over {len(stamps)} closed tasks)"


def _named(paths: Sequence[Path], root: Path) -> list[Path]:
    """Each named plan once: a relative path read against `root`, a folder as its tasks.md."""
    found: list[Path] = []
    for given in paths:
        path = Path(os.path.normpath(given if given.is_absolute() else root / given))
        found.append(path / "tasks.md" if path.is_dir() else path)
    return list(dict.fromkeys(found))


def board(paths: Sequence[Path], root: Path) -> Board:
    """The board over the named plans: each file's lines, then the total `Progress:` line
    unless a file could not be read."""
    lines: list[str] = []
    plans: list[Plan] = []
    unreadable = broken = False
    notes = _notes(root)
    if isinstance(notes, str):
        lines.append(f"note: {notes}")
        notes = []
    for path in _named(paths, root):
        plan = read_plan(path)
        if not isinstance(plan, Plan):
            unreadable = True
            lines += [problem.render(root) for problem in plan]
            continue
        plans.append(plan)
        own, faulty = _plan_lines(plan, root)
        broken = broken or faulty
        stale = _stale(plan, notes, root)
        lines += [*own, stale] if stale else own
    if unreadable:
        return Board(tuple(lines), 2)
    closed = sum(task.closed for plan in plans for task in plan.tasks)
    total = sum(len(plan.tasks) for plan in plans)
    lines.append(f"Progress: {closed} of {total} plan tasks closed; {_estimate(plans)}")
    return Board(tuple(lines), 1 if broken else 0)
