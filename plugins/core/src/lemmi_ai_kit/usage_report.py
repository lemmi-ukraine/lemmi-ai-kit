"""`usage table`: the per-entity usage table of a window.

session-retrospective prints it under its report's Skill Effectiveness section, after
`usage sweep` recorded the sessions no hand-off or close covered. It reads, and never writes:

- the ledger of `--project` and of each repository directly inside it;
- each of those folders' learnings buffer and store, for the entries the ledger holds no lesson
  record of, counted as `usage lessons` records them (`read_learnings`): the lint's entries less
  four rules of its own, since a lesson is keyed by its date and heading. No entry whose title
  has no real `[YYYY-MM-DD]` date, or no text after the date and whitespace (text glued to its `]` is none),
  is counted, none above its file's first `## ` heading, and one date and heading two files hold
  counts once;
- each folder's last sweep output (`.ai/tmp/usage-sweep/aggregate.json`, in its kit project as
  `usage_sweep.sweep_place` places it): only its window and its sessions' first days, to name
  the days with no transcript left;
- each folder's last sweep status (`status.json` beside that output): its window, its state and
  its reason, to tell a day a finished sweep covered from one it did not;
- `<project>/.ai/kit-usage.toml` for the mandated skills, and the kit's registry for names.

The window is `--since` to `--until`, both included; no clock is read. Per (session, slug) only
the newest measured record counts (a "row"). A session is counted in the one window that holds
the date of its newest measured record, whichever task that record is for, and there all its
rows count; a session never measured reads not measured in the one window that holds the date
of its newest record. Every total counts a session once, by its newest row, however many slugs
it has; a per-task cell counts it under each slug. Missing data reads not measured, never 0: per
folder, the days before its first session record and the days after its last one
that no finished sweep of that folder covered. A record's key whose value has another shape than
capture writes reads as 0, and Coverage prints how many there are. The table prints ids, registry
names, slugs, tool, program and Workflow-kind names, model keys, plugin versions, folder labels,
counts and dates only: never a full path. When the records of `--project` are kept in another
folder, its kit project (`workspace.usage_project`), a line before the parts names that folder
relative to `--project`, since its ledger is not one the table reads.

The seven parts, each under its own `###` heading: Kit entities, Mandated skills, Never used,
Unregistered names, Context tables, Tokens and Coverage.
"""

from __future__ import annotations

import datetime
import json
import re
import stat
import statistics
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import cast

from lemmi_ai_kit.manifest import ManifestError, Registry, load_manifest
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.usage_commands import (
    _known_slugs,  # pyright: ignore[reportPrivateUsage]
    _read_aggregate,  # pyright: ignore[reportPrivateUsage]
    _relative_path_refusal,  # pyright: ignore[reportPrivateUsage]
    _short,  # pyright: ignore[reportPrivateUsage]
    read_learnings,
)
from lemmi_ai_kit.usage_ledger import (
    LESSON_TYPE,
    NONE_DERIVED,
    SESSION_TYPE,
    UNATTRIBUTED,
    LearningEntry,
    LedgerRead,
    LedgerRecord,
    entry_key,
    lesson_entities,
    lesson_slug,
    newest_session_records,
    read_ledger,
    require_regular_file,
)
from lemmi_ai_kit.usage_share import (
    _label,  # pyright: ignore[reportPrivateUsage]
)
from lemmi_ai_kit.usage_sweep import (
    AGGREGATE_NAME,
    STATUS_NAME,
    RunState,
    StatusReason,
    folder_label,
    os_reason,
    sweep_place,
    usage_folders,
)
from lemmi_ai_kit.usage_team import (
    KIT_USAGE_RELATIVE_PATH,
    TEAM_FOLDER_RELATIVE_PATH,
    TeamFolderRead,
    TeamRecord,
    read_opt_in,
    read_team_folder,
    record_identity,
)
from lemmi_ai_kit.usage_tokens import TokenRow, TokenWindow, render_part
from lemmi_ai_kit.workspace import usage_project

PREFIX = "usage table: "
NOT_MEASURED = "not measured"
# The opt-in file's path is defined once, in `usage_team`, where the share reads it too.
KIT_USAGE_FILE = tuple(KIT_USAGE_RELATIVE_PATH.split("/"))
KIT_USAGE_SHOWN = KIT_USAGE_RELATIVE_PATH
_NOT_A_REGULAR_FILE = "not a regular file"
MANDATED_KEY = "mandated"
# the mandated skills when a project lists none.
DEFAULT_MANDATED: tuple[str, ...] = (
    "post-task-review",
    "task-learnings",
    "plan-critic",
)
# A closed task exists only when task-learnings writes its close record.
BY_CONSTRUCTION = "task-learnings"
TASKS_SHOWN = 10
CONTEXT_ROWS = 15
LESSON_RATE_MIN_TASKS = 5
NO_RETIREMENT = "Low use alone is no reason to retire."
NO_TIME_WINDOW = "not applicable: the join uses explicit ids, with no time window"
# The seven headings of metric-validity-check's references/join-diagnostics.md, in order, in
# ASCII (`>=` for the file's sign); tests/test_usage_report.py compares the two.
JOIN_DIAGNOSTICS: tuple[str, ...] = (
    "Match rate, both directions",
    "The full gap distribution",
    "Multi-candidate events",
    "Unmatched on both sides",
    "Linked vs unlinked comparison",
    "Window sensitivity across >=3 widths",
    "Coverage per arm, never overall",
)

_THREADS = ("main", "agent", "workflow")
_MAIN_SOURCES = ("operator", "harness", "model")
_SPAN_LENGTH = 3
_NAME_SHAPE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
_LINT_TARGETS = "targets"

# The kinds of thing a use is counted under: the first item of a `Key`.
SKILL = "skill"
COMMAND = "command"
TARGET = "target"
TOOL = "tool"
PROGRAM = "program"
WORKFLOW = "workflow"
UNREGISTERED_SKILL = "unregistered skill"
UNREGISTERED_COMMAND = "unregistered command"
# (kind, name or id, lint target or "")
Key = tuple[str, str, str]


def parse_day(text: str) -> datetime.date:
    """A `YYYY-MM-DD` calendar date, else ValueError (argparse reports it as a usage error)."""
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text) is None:
        raise ValueError(text)
    return datetime.date.fromisoformat(text)


# --- reading a `counts` object ------------------------------------------------------------------


def _mapping(value: object) -> dict[str, object]:
    return cast(dict[str, object], value) if isinstance(value, dict) else {}


class _Reader:
    """Reads the value of a record's key. A missing key reads as 0 uses, never an error; so does
    one whose value has another shape than capture writes, and `unread` counts those."""

    def __init__(self) -> None:
        self.unread = 0

    def mapping(self, value: object) -> dict[str, object]:
        """An object, or an empty one for anything else."""
        if isinstance(value, dict):
            return cast(dict[str, object], value)
        self.unread += value is not None
        return {}

    def count(self, value: object) -> int:
        """A counter, or 0 for anything else."""
        if type(value) is int and value >= 0:
            return value
        self.unread += value is not None
        return 0

    def total(self, value: object) -> int:
        """A counter, or the sum of an object of counters."""
        if isinstance(value, dict):
            return sum(map(self.count, cast(dict[str, object], value).values()))
        return self.count(value)


@dataclass
class Use:
    """Uses by thread, errors and spans (`[calls, seconds, errors]`) of one thing."""

    main: int = 0
    agent: int = 0
    workflow: int = 0
    errors: int = 0
    spans: list[tuple[int, int, int]] = field(default_factory=lambda: [])

    @property
    def total(self) -> int:
        return self.main + self.agent + self.workflow

    @property
    def sub_agents(self) -> int:
        return self.agent + self.workflow

    def add(self, other: Use) -> None:
        self.main += other.main
        self.agent += other.agent
        self.workflow += other.workflow
        self.errors += other.errors
        self.spans.extend(other.spans)


def _leaf(read: _Reader, value: object) -> Use:
    leaf = read.mapping(value)
    return Use(
        main=read.count(leaf.get("main")),
        agent=read.count(leaf.get("agent")),
        workflow=read.count(leaf.get("workflow")),
        errors=read.count(leaf.get("errors")),
    )


def _spans(read: _Reader, value: object) -> list[tuple[int, int, int]]:
    spans: list[tuple[int, int, int]] = []
    if not isinstance(value, list):
        read.unread += value is not None
        return spans
    items = cast(list[object], value)
    for item in items:
        if isinstance(item, list) and len(cast(list[object], item)) == _SPAN_LENGTH:
            calls, seconds, errors = map(read.count, cast(list[object], item))
            spans.append((calls, seconds, errors))
    read.unread += len(spans) < len(items)
    return spans


def _skill_use(read: _Reader, value: object) -> Use:
    """A skill's loads: `operator`, `harness` and `model` are the main thread's."""
    entry = read.mapping(value)
    loads = read.mapping(entry.get("loads"))
    spans = _spans(read, entry.get("spans"))
    return Use(
        main=sum(read.count(loads.get(source)) for source in _MAIN_SOURCES),
        agent=read.count(loads.get("agent")),
        workflow=read.count(loads.get("workflow")),
        errors=sum(span[2] for span in spans),
        spans=spans,
    )


def _thread_use(thread: str, number: int) -> Use:
    return Use(
        main=number if thread == "main" else 0,
        agent=number if thread == "agent" else 0,
        workflow=number if thread == "workflow" else 0,
    )


class _Uses(_Reader):
    """The uses of one `counts` object by key, nothing with no use or error kept."""

    def __init__(self) -> None:
        super().__init__()
        self.by_key: dict[Key, Use] = {}

    def put(self, key: Key, use: Use) -> None:
        if use.total or use.errors or use.spans:
            self.by_key.setdefault(key, Use()).add(use)


def _put_command(uses: _Uses, command: str, value: object) -> None:
    held = uses.mapping(value)
    uses.put((COMMAND, command, ""), _leaf(uses, held))
    for target, leaf in uses.mapping(held.get(_LINT_TARGETS)).items():
        uses.put((TARGET, command, target), _leaf(uses, leaf))


def _put_kit(uses: _Uses, counts: Mapping[str, object], registry: Registry) -> None:
    """Skills and commands by id; with no registry read, by name through this registry."""
    for skill, value in uses.mapping(counts.get("skills")).items():
        uses.put((SKILL, skill, ""), _skill_use(uses, value))
    for command, value in uses.mapping(counts.get("commands")).items():
        _put_command(uses, command, value)
    for name, value in uses.mapping(counts.get("skillsByName")).items():
        hit = registry.lookup(name, "skill")
        use = _skill_use(uses, value)
        if hit is not None:
            uses.put((SKILL, hit.id, ""), use)
        else:
            uses.put((UNREGISTERED_SKILL, name, ""), Use(main=use.total))
    for name, value in uses.mapping(counts.get("commandsByName")).items():
        hit = registry.lookup(name, "command")
        if hit is not None:
            _put_command(uses, hit.id, value)
        else:
            use = _leaf(uses, value)
            uses.put((UNREGISTERED_COMMAND, name, ""), Use(main=use.total))
    unregistered = uses.mapping(counts.get("unregistered"))
    for name, number in uses.mapping(unregistered.get("skills")).items():
        uses.put((UNREGISTERED_SKILL, name, ""), Use(main=uses.count(number)))
    for name, number in uses.mapping(unregistered.get("commands")).items():
        uses.put((UNREGISTERED_COMMAND, name, ""), Use(main=uses.count(number)))


def counts_uses(counts: Mapping[str, object], registry: Registry) -> _Uses:
    """Every use one `counts` object holds, by key. A key of an unexpected shape reads as 0 and
    is counted in `unread`; a name the table does not know adds nothing and is not."""
    uses = _Uses()
    _put_kit(uses, counts, registry)
    tools = uses.mapping(counts.get("tools"))
    for thread in _THREADS:
        for name, number in uses.mapping(tools.get(thread)).items():
            uses.put((TOOL, name, ""), _thread_use(thread, uses.count(number)))
    for name, value in uses.mapping(counts.get("programs")).items():
        uses.put((PROGRAM, name, ""), _leaf(uses, value))
    for kind, value in uses.mapping(counts.get("workflows")).items():
        uses.put((WORKFLOW, kind, ""), _leaf(uses, value))
    return uses


# --- what the folders hold ----------------------------------------------------------------------


@dataclass(frozen=True)
class Transcripts:
    """What a folder's last sweep saw: its window and the first day of a session in its store
    (None when the store held no session of that window)."""

    since: datetime.date
    until: datetime.date
    first: datetime.date | None


@dataclass(frozen=True)
class SweepStatus:
    """A folder's last sweep: its window, how it ended and why."""

    since: datetime.date
    until: datetime.date
    state: RunState
    reason: StatusReason

    def covers(self, day: datetime.date) -> bool:
        """The sweep finished over `day`: it found the sessions there, or that no store exists."""
        return self.state is not RunState.FAILED and self.since <= day <= self.until

    def overlaps(self, since: datetime.date, until: datetime.date) -> bool:
        return self.since <= until and since <= self.until


@dataclass(frozen=True)
class Folder:
    """One folder's ledger read (None when it could not be read, with the reason), its buffer
    entries, the slugs `usage lessons` would know there, and its last sweep's transcripts and
    status."""

    label: str
    read: LedgerRead | None
    problem: str
    entries: tuple[LearningEntry, ...]
    known_slugs: frozenset[str]
    transcripts: Transcripts | None
    status: SweepStatus | None = None
    # False for a team source (`read_team_sources`): its records are the team's, and it is no
    # session store and no ledger of this machine, so no line that describes one names it.
    store: bool = True
    # A team source's days: the `date` of every session record its team files hold, the equal
    # copies and conflicts `read` leaves out included. Coverage names the source's days with no
    # data and its `none before` from them (`_session_days`). None for this machine's folders.
    held_days: tuple[datetime.date, ...] | None = None


def _day(value: object) -> datetime.date | None:
    if not isinstance(value, str):
        return None
    try:
        return parse_day(value[:10])
    except ValueError:
        return None


def _sweep_output(folder: Path, label: str) -> Path | None:
    """Where the sweep leaves `folder`'s output and status (`usage_sweep.sweep_place`, in its kit
    project); None when its kit project cannot be measured, since the sweep then wrote none."""
    try:
        return sweep_place(folder, label).output
    except CouldNotMeasure:
        return None


def _transcripts(output: Path) -> Transcripts | None:
    """The window and the first session day of a folder's last sweep output, in `output`, read
    from three fields of its aggregate and nothing else."""
    data, _ = _read_aggregate(output / AGGREGATE_NAME)
    if data is None:
        return None
    generated = _mapping(data.get("generatedFor"))
    since, until = _day(generated.get("since")), _day(generated.get("until"))
    if since is None or until is None:
        return None
    sessions = data.get("sessions")
    starts = [
        day
        for entry in (
            cast(list[object], sessions) if isinstance(sessions, list) else []
        )
        if (day := _day(_mapping(entry).get("startTime"))) is not None
    ]
    return Transcripts(since, until, min(starts) if starts else None)


def _status_day(value: object) -> datetime.date | None:
    try:
        return parse_day(value) if isinstance(value, str) else None
    except ValueError:
        return None


def _consistent(state: RunState, reason: StatusReason) -> bool:
    """The pairs the sweep writes: swept and no_store with their own reason, failed with a
    reason of a failure."""
    if state is RunState.SWEPT:
        return reason is StatusReason.SWEPT
    if state is RunState.NO_STORE:
        return reason is StatusReason.NO_STORE
    return reason not in (StatusReason.SWEPT, StatusReason.NO_STORE)


def _status(output: Path) -> SweepStatus | None:
    """A folder's last sweep status, in `output`, or None when it has none or holds anything but
    what the sweep writes (a file that is not JSON, an unknown state or reason): one that cannot
    be trusted covers no day."""
    try:
        require_regular_file(output / STATUS_NAME)
        raw = (output / STATUS_NAME).read_bytes()
        fields = _mapping(json.loads(raw.decode("utf-8")))
        state = RunState(fields.get("state"))
        reason = StatusReason(fields.get("reason"))
    except (OSError, ValueError, RecursionError):  # UnicodeDecodeError is a ValueError
        return None
    since, until = _status_day(fields.get("since")), _status_day(fields.get("until"))
    if (
        since is None
        or until is None
        or since > until
        or not _consistent(state, reason)
    ):
        return None
    return SweepStatus(since, until, state, reason)


def _entries(folder: Path) -> tuple[LearningEntry, ...]:
    """The legacy buffer's entries, then the store's, as `usage lessons` reads them
    (`read_learnings`), one per key (`entry_key`, the date and heading only): of two entries of
    one key the first in that order is kept, as `usage lessons` records the first and holds the
    other as already recorded, so an entry two files hold counts once before it is recorded as
    after. A file it cannot read or decode adds none, as an unreadable buffer added none before
    the store; the report only reads, so it refuses nothing. `_lessons` counts an entry a lesson
    record holds by its record, whichever file holds it now."""
    kept: dict[str, LearningEntry] = {}
    for entry in read_learnings(folder).entries:
        kept.setdefault(entry_key(entry.date, entry.heading), entry)
    return tuple(kept.values())


def _folder(folder: Path, label: str) -> Folder:
    try:
        read: LedgerRead | None = read_ledger(folder)
        problem = ""
    except OSError as error:
        read, problem = None, os_reason(error)
    output = _sweep_output(folder, label)
    return Folder(
        label=label,
        read=read,
        problem=problem,
        entries=_entries(folder),
        known_slugs=frozenset(_known_slugs(folder)[0]),
        transcripts=None if output is None else _transcripts(output),
        status=None if output is None else _status(output),
    )


# --- rows ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Row:
    """The newest measured `session` record of one (session, slug), and where it came from."""

    folder: str
    session: str
    slug: str
    day: datetime.date
    at: str
    order: int
    kit: str
    uses: dict[Key, Use]
    # The record's `counts` as read. The Tokens part reads the token figures of the rows it
    # prints from it, each row once, so a record outside the window costs no token read.
    counts: dict[str, object]
    not_counted: dict[str, object]
    exposure: tuple[str, ...]
    # How many keys of `counts` the uses and the exposure read as 0 for their shape.
    unread: int


def _text(record: LedgerRecord, name: str) -> str:
    value = record.get(name)
    return value if isinstance(value, str) else ""


def _session_records(folders: Sequence[Folder]) -> list[tuple[int, LedgerRecord]]:
    """Every `session` record of every readable ledger, with its folder's index."""
    return [
        (index, record)
        for index, folder in enumerate(folders)
        if folder.read is not None
        for record in folder.read.records
        if record.get("type") == SESSION_TYPE
    ]


def _in(
    day: datetime.date | None, first: datetime.date | None, last: datetime.date
) -> bool:
    return day is not None and day <= last and (first is None or day >= first)


def _exposure_of(read: _Reader, counts: Mapping[str, object]) -> tuple[str, ...]:
    exposure = counts.get("exposure")
    if not isinstance(exposure, list):
        read.unread += exposure is not None
        return ()
    items = cast(list[object], exposure)
    names = tuple(item for item in items if isinstance(item, str))
    read.unread += len(names) < len(items)
    return names


# build_model builds rows twice (every row, and rows_until), so a ledger read placed here runs twice
# per record of every date: read where the part prints, over the rows it prints. Time a new read
# on a synthetic ledger of 10,000 records in two shapes (few in the window, all in it) before the
# real-data run: a small real ledger times the interpreter's start.
def _row(
    folder: Folder, index: int, order: int, record: LedgerRecord, registry: Registry
) -> Row:
    counts = _mapping(record.get("counts"))
    uses = counts_uses(counts, registry)
    exposure = _exposure_of(uses, counts)
    return Row(
        folder=folder.label,
        session=_text(record, "session"),
        slug=_text(record, "slug"),
        day=_day(record.get("date")) or datetime.date.min,
        at=_text(record, "at"),
        order=index * 1_000_000_000 + order,
        kit=_text(record, "kit"),
        uses=uses.by_key,
        counts=counts,
        not_counted=_mapping(record.get("notCounted")),
        exposure=exposure,
        unread=uses.unread,
    )


def _rows(
    folders: Sequence[Folder],
    first: datetime.date | None,
    last: datetime.date,
    registry: Registry,
) -> dict[tuple[str, str], Row]:
    """Per (session, slug), the newest measured record dated from `first` (None: any day) to
    `last`: the later `at`, then the later folder, then the later place in the ledger. Within a
    ledger the records go to `newest_session_records` in that order, not in file order, so a line
    with an earlier `at` below a later one (a clock stepped back, a hand edit) does not win. A
    row's `order` is its folder's index, then its record's place in that ledger, so that of two
    records with one `at` the later wins."""
    rows: dict[tuple[str, str], Row] = {}
    for index, folder in enumerate(folders):
        if folder.read is None:
            continue
        chosen = [
            record
            for record in folder.read.records
            if record.get("type") == SESSION_TYPE
            and _in(_day(record.get("date")), first, last)
        ]
        place = {id(record): line for line, record in enumerate(folder.read.records)}
        chosen.sort(key=lambda record: (_text(record, "at"), place[id(record)]))
        for pair, record in newest_session_records(chosen).items():
            row = _row(folder, index, place[id(record)], record, registry)
            held = rows.get(pair)
            if held is None or (row.at, row.order) >= (held.at, held.order):
                rows[pair] = row
    return rows


def _newest_by_session(rows: Mapping[tuple[str, str], Row]) -> dict[str, Row]:
    """Each session's newest row over all its slugs and ledgers, in the order of `_rows`: the
    later `at`, then the later folder, then the later place in the ledger."""
    newest: dict[str, Row] = {}
    for row in rows.values():
        held = newest.get(row.session)
        if held is None or (row.at, row.order) >= (held.at, held.order):
            newest[row.session] = row
    return newest


def _window_rows(
    every: Mapping[tuple[str, str], Row], since: datetime.date, until: datetime.date
) -> dict[tuple[str, str], Row]:
    """The rows of the window, from `every`, the rows of every ledger of any date (`_rows`). A
    session is counted in the one window that holds the date of its newest measured record,
    whichever task that record is for (`_newest_by_session`): there all its rows count, each
    (session, slug) by its own newest measured record, and in every other window none does. So a
    later measured record that dates a session on another day takes all of it out of an earlier
    window's table; a `measured: false` record never moves a measured session."""
    newest = _newest_by_session(every)
    return {
        pair: row
        for pair, row in every.items()
        if since <= newest[row.session].day <= until
    }


def _days(since: datetime.date, until: datetime.date) -> list[datetime.date]:
    return [
        since + datetime.timedelta(days=offset)
        for offset in range((until - since).days + 1)
    ]


# --- the model of one table ---------------------------------------------------------------------


@dataclass(frozen=True)
class FolderDays:
    """One folder's days of the window that read not measured: `no_data` holds them all, the
    days before its first session record and `uncovered`, the days after its last one
    that no finished sweep of the folder covered."""

    label: str
    no_data: tuple[datetime.date, ...]
    uncovered: tuple[datetime.date, ...]
    status: SweepStatus | None


@dataclass
class Model:
    """Everything the seven parts print, computed once."""

    since: datetime.date
    until: datetime.date
    registry: Registry
    folders: list[Folder]
    rows: dict[tuple[str, str], Row] = field(default_factory=lambda: {})
    rows_until: dict[tuple[str, str], Row] = field(default_factory=lambda: {})
    sessions: dict[str, Row] = field(default_factory=lambda: {})
    with_task: set[str] = field(default_factory=lambda: set[str]())
    not_measured: set[str] = field(default_factory=lambda: set[str]())
    totals: dict[Key, Use] = field(default_factory=lambda: {})
    tasks: dict[Key, dict[str, int]] = field(default_factory=lambda: {})
    lesson_tasks: dict[str, set[str]] = field(default_factory=lambda: {})
    lessons_in_window: int = 0
    lessons_none_derived: int = 0
    # The days not measured in every folder that takes part (`_no_data`): all of the window means
    # no day was measured.
    no_data: list[datetime.date] = field(default_factory=lambda: [])
    folder_days: list[FolderDays] = field(default_factory=lambda: [])
    # The table's team sources with the figures of their Coverage lines (None: none was read).
    team: TeamSources | None = None


def _add_task(model: Model, row: Row) -> None:
    if row.slug == UNATTRIBUTED:
        return
    for key, use in row.uses.items():
        if use.total:
            per_task = model.tasks.setdefault(key, {})
            per_task[row.slug] = per_task.get(row.slug, 0) + use.total


def _count_once(model: Model) -> None:
    """Each session's newest row is its one entry in every total."""
    for row in model.rows.values():
        held = model.sessions.get(row.session)
        if held is None or (row.at, row.order) >= (held.at, held.order):
            model.sessions[row.session] = row
        if row.slug != UNATTRIBUTED:
            model.with_task.add(row.session)
        _add_task(model, row)
    for row in model.sessions.values():
        for key, use in row.uses.items():
            model.totals.setdefault(key, Use()).add(use)


def _newest_days(folders: Sequence[Folder]) -> dict[str, datetime.date]:
    """Each session's newest dated `session` record over every ledger, measured or not, in the
    order of the rows (`_rows`): the later `at`, then the later folder, then the later place in
    the ledger, as that record's day. A record whose `date` names no day is left out, as the rows
    leave it out: Coverage counts it under "of an unknown shape"."""
    newest: dict[str, tuple[tuple[str, int], datetime.date]] = {}
    for index, folder in enumerate(folders):
        records = folder.read.records if folder.read is not None else ()
        for line, record in enumerate(records):
            day = _day(record.get("date"))
            if record.get("type") != SESSION_TYPE or day is None:
                continue
            session = _text(record, "session")
            key = (_text(record, "at"), index * 1_000_000_000 + line)
            held = newest.get(session)
            if held is None or key >= held[0]:
                newest[session] = (key, day)
    return {session: day for session, (_, day) in newest.items()}


def _not_measured(
    model: Model, newest: Mapping[str, datetime.date], measured: set[str]
) -> None:
    """The sessions with no measured row of any date (`measured`), each counted in the one window
    that holds the day of its newest dated record (`newest`, `_newest_days`). A session measured
    anywhere is never counted here: it is counted in its own window."""
    for session, day in newest.items():
        if session not in measured and model.since <= day <= model.until:
            model.not_measured.add(session)


def _lessons(model: Model) -> None:
    """Lesson-tasks per entity, from the lesson records (which outlive drains) and the
    buffer entries no record holds yet; and the `none (derived)` share of the window's lessons."""
    recorded: set[str] = set()
    found: list[tuple[str, tuple[str, ...], datetime.date | None]] = []
    for folder in model.folders:
        for record in folder.read.records if folder.read is not None else ():
            if record.get("type") != LESSON_TYPE:
                continue
            recorded.add(_text(record, "key"))
            entities = record.get("entities")
            items = cast(list[str], entities) if isinstance(entities, list) else []
            found.append(
                (_text(record, "slug"), tuple(items), _day(record.get("entryDate")))
            )
    for folder in model.folders:
        for entry in folder.entries:
            if entry_key(entry.date, entry.heading) in recorded:
                continue
            entities, _ = lesson_entities(entry, model.registry)
            slug = lesson_slug(entry.context, folder.known_slugs)
            found.append((slug, entities, _day(entry.date)))
    for slug, entities, day in found:
        if slug != UNATTRIBUTED:
            for entity in entities:
                model.lesson_tasks.setdefault(entity, set()).add(slug)
        if day is not None and model.since <= day <= model.until:
            model.lessons_in_window += 1
            model.lessons_none_derived += entities == (NONE_DERIVED,)


def _record_days(folder: Folder) -> list[datetime.date]:
    """The `date` of each `session` record of `folder`'s read that names a calendar day."""
    return [
        day
        for record in (folder.read.records if folder.read is not None else ())
        if record.get("type") == SESSION_TYPE
        and (day := _day(record.get("date"))) is not None
    ]


def _session_days(folder: Folder) -> list[datetime.date]:
    """The session-record days Coverage describes `folder` by: a team source's from every record
    its team files hold (`Folder.held_days`), since an equal copy left out of its read is still
    one of its records; this machine's from its ledger."""
    if folder.held_days is not None:
        return list(folder.held_days)
    return _record_days(folder)


def _folder_days(
    folder: Folder, window: Sequence[datetime.date], dated: Sequence[datetime.date]
) -> FolderDays:
    """The days before its first `session` record, and the days after its last one that no
    finished sweep of this folder covered (a failed sweep covers none), its session records
    dated `dated`. A sweep that found no session store covers every day of its window: there is
    nothing to count there. Its days before the first record are left out too, unless the
    folder's ledger holds a session record dated in the window (`_dated_in`): then it takes
    part, and those days are named as any folder's are."""
    first, last = (min(dated), max(dated)) if dated else (None, None)
    status = folder.status
    recorded = _dated_in(folder, window[0], window[-1])
    before = [
        day
        for day in window
        if (first is None or day < first)
        and (recorded or not _no_store_over(folder, day))
    ]
    uncovered = [
        day
        for day in window
        if last is not None
        and day > last
        and not (status is not None and status.covers(day))
    ]
    return FolderDays(folder.label, (*before, *uncovered), tuple(uncovered), status)


def _no_data(model: Model) -> None:
    """A day reads not measured for the project when every folder that takes part on that day
    names it. A folder whose last sweep found no store and whose ledger holds no session record
    dated in the window is left out of that day, since it has nothing to measure; one whose
    ledger holds such a record takes part with its own days. A day no folder is left for has no
    measured folder at all.

    A folder's days here are those of the records the table counts. A team source's own
    Coverage line names other days (`_no_data_lines`): those of every session record it holds,
    the equal copies and conflicts the table does not count included. So a day can read not
    measured for the project though a team source's printed line does not name it."""
    window = _days(model.since, model.until)
    model.folder_days = [
        _folder_days(folder, window, _record_days(folder)) for folder in model.folders
    ]
    unmeasured = [
        (folder, set(days.no_data), _dated_in(folder, model.since, model.until))
        for folder, days in zip(model.folders, model.folder_days, strict=True)
    ]
    model.no_data = [
        day
        for day in window
        if all(
            day in days
            for folder, days, recorded in unmeasured
            if recorded or not _no_store_over(folder, day)
        )
    ]


def _dated_in(folder: Folder, since: datetime.date, until: datetime.date) -> bool:
    """`folder`'s ledger holds a `session` record dated from `since` to `until`."""
    return any(
        record.get("type") == SESSION_TYPE
        and (day := _day(record.get("date"))) is not None
        and since <= day <= until
        for record in (folder.read.records if folder.read is not None else ())
    )


def build_model(
    folders: list[Folder],
    since: datetime.date,
    until: datetime.date,
    registry: Registry,
) -> Model:
    model = Model(since=since, until=until, registry=registry, folders=folders)
    every = _rows(folders, None, datetime.date.max, registry)
    model.rows = _window_rows(every, since, until)
    # The tasks whose sessions, whenever they ran up to --until, loaded a skill.
    model.rows_until = _rows(folders, None, until, registry)
    _count_once(model)
    _not_measured(model, _newest_days(folders), {row.session for row in every.values()})
    _lessons(model)
    _no_data(model)
    return model


# --- the team source ----------------------------------------------------------------------------
#
# Each folder of the table that opts in (`usage_team.read_opt_in`) adds its team files, of every
# month, as one more source: the table reads by folder, whatever team repository that folder's
# own runs share to. Every record counts once across this machine's ledgers and the team sources
# (`_merged`), and the records left join the model as one more folder per source, after this
# machine's, marked as no session store (`Folder.store`).


@dataclass
class TeamSource:
    """One team source: its label, what its read found, and its folder of records for the model.

    `problem` says why its team folder could not be listed: its line then reads not measured,
    and it has no folder. `records` counts the records read but a session record whose `date`
    names no calendar day, which is kept out of the model and counted among the lines of an
    unknown shape, as the table counts one of a ledger. `copies`, `lesson_copies` and
    `conflicts` are among `records`, each left out of the folder."""

    label: str
    problem: str = ""
    files: int = 0
    unread: int = 0
    other_names: int = 0
    records: int = 0
    copies: int = 0
    lesson_copies: int = 0
    conflicts: int = 0
    malformed: int = 0
    unknown_version: int = 0
    unknown_shape: int = 0
    folder: Folder | None = None


@dataclass(frozen=True)
class TeamSources:
    """The table's team sources, in the order of its folders, and what every team folder holds:
    each record's equality key (`_equality_key`) and each lesson record's key."""

    sources: tuple[TeamSource, ...] = ()
    held: frozenset[str] = frozenset()
    held_lessons: frozenset[str] = frozenset()

    @property
    def folders(self) -> list[Folder]:
        """The folder of each source that could be listed, in order: the model reads them after
        this machine's folders."""
        return [source.folder for source in self.sources if source.folder is not None]


def _equality_key(record: Mapping[str, object]) -> str:
    """A text two records share exactly when `usage_team.records_equal` takes them for equal:
    their JSON with its keys sorted and no spaces, so key order, spaces and escapes do not count,
    and a boolean (`true`) is never a number (`1`). The two could part only over a float, which
    `records_equal` compares by value (`1.0` equals `1`): the ledger's gate lets none through, a
    count and `v` being integers, and only records it accepted are read here."""
    return json.dumps(record, sort_keys=True, separators=(",", ":"))


def _team_label(label: str) -> str:
    """A source's label: its folder's label, then `/.ai/team-usage`; `.ai/team-usage` alone for
    the project itself. Never a path of this machine."""
    return (
        TEAM_FOLDER_RELATIVE_PATH
        if label == "."
        else f"{label}/{TEAM_FOLDER_RELATIVE_PATH}"
    )


def read_team_sources(
    paths: Sequence[Path], project: Path, local: Sequence[Folder]
) -> TeamSources:
    """The team source of each folder of `paths` (the table's folders, whose reads are `local`)
    that opts in: its team folder read whole, every month, and merged with every record read
    before it (`_merged`). A team folder that cannot be listed gives a source with its reason and
    no folder (the read's `problem`, which follows no link), from the one listing that read
    made; the table then prints from the others."""
    reads: list[tuple[TeamSource, TeamFolderRead | None]] = []
    for path in paths:
        if not read_opt_in(path).opts_in:
            continue
        source = TeamSource(_team_label(folder_label(path, project)))
        read = read_team_folder(path)
        source.problem = read.problem
        reads.append((source, None if read.problem else read))
    return _merged(reads, local)


def _tally(source: TeamSource, read: TeamFolderRead) -> None:
    """What the team folder's read counted: its files, entries and skipped lines."""
    source.files, source.unread = read.files, read.unread
    source.other_names = read.other_names
    source.malformed = read.malformed_lines
    source.unknown_version = read.unknown_version
    source.unknown_shape = read.unknown_shape


def _merged(
    reads: Sequence[tuple[TeamSource, TeamFolderRead | None]], local: Sequence[Folder]
) -> TeamSources:
    """Every record once across `local`, this machine's ledgers, and the team reads.

    Team records are taken in the order of `at`, then file name, then line (then source), the
    order of each source's folder too, as the model reads a ledger's records. A team record
    equal to one read before it (this machine's, or a team copy earlier in that order) is a copy,
    counted once: this machine's copy first. The rest go to `_left_out` for the lessons and the
    conflicts, and what is left of each source's records is its folder."""
    seen: set[str] = set()
    identities: set[tuple[str, ...] | None] = set()
    lessons: set[str] = set()
    for folder in local:
        for record in folder.read.records if folder.read is not None else ():
            seen.add(_equality_key(record))
            if record.get("type") == LESSON_TYPE:
                lessons.add(_text(record, "key"))
            else:
                identities.add(record_identity(record))
    entries: list[tuple[TeamRecord, int]] = []
    for index, (source, read) in enumerate(reads):
        if read is not None:
            _tally(source, read)
            entries += [(team, index) for team in read.records]
    entries.sort(
        key=lambda entry: (
            _text(entry[0].record, "at"),
            entry[0].path,
            entry[0].line,
            entry[1],
        )
    )
    sources = [source for source, _ in reads]
    held: set[str] = set()
    held_lessons: set[str] = set()
    kept: list[tuple[TeamRecord, int]] = []
    # Each source's session-record days, read before any copy is left out (`Folder.held_days`).
    days: list[list[datetime.date]] = [[] for _ in reads]
    for team, index in entries:
        key = _equality_key(team.record)
        held.add(key)
        day = _day(team.record.get("date"))
        if team.record.get("type") == LESSON_TYPE:
            held_lessons.add(_text(team.record, "key"))
        elif day is None:
            # No window holds its record: a ledger's is counted the same way (`_not_counted_lines`).
            sources[index].unknown_shape += 1
            continue
        elif team.record.get("type") == SESSION_TYPE:
            days[index].append(day)
        sources[index].records += 1
        if key in seen:
            sources[index].copies += 1
            continue
        seen.add(key)
        kept.append((team, index))
    left = _left_out(kept, identities, lessons, sources)
    for index, (source, read) in enumerate(reads):
        if read is not None:
            source.folder = _source_folder(
                source,
                [
                    team.record
                    for place, (team, home) in enumerate(kept)
                    if home == index and place not in left
                ],
                days[index],
            )
    return TeamSources(tuple(sources), frozenset(held), frozenset(held_lessons))


def _left_out(
    kept: Sequence[tuple[TeamRecord, int]],
    identities: set[tuple[str, ...] | None],
    lessons: set[str],
    sources: Sequence[TeamSource],
) -> set[int]:
    """The places in `kept` (team records equal to none read before them, in the merge's order)
    that are left out, each counted on its source's line.

    A lesson counts once per key: this machine's record when it holds one, else the first team
    record in that order (the earliest `at`, then file name, then line), and every other record
    of its key is left out. Session records of one identity (`session`, `slug`, `event`, `at`)
    that are not equal are a conflict: a team copy of an identity this machine holds (it equals
    no copy of this machine's) is left out, and so is every team copy of an identity that team
    files alone hold in two forms or more. A conflict is shown, never resolved."""
    by_identity: dict[tuple[str, ...] | None, list[int]] = {}
    by_key: dict[str, list[int]] = {}
    for place, (team, _) in enumerate(kept):
        if team.record.get("type") == LESSON_TYPE:
            by_key.setdefault(_text(team.record, "key"), []).append(place)
        else:
            by_identity.setdefault(record_identity(team.record), []).append(place)
    left: set[int] = set()
    for identity, places in by_identity.items():
        if identity in identities or len(places) > 1:
            left.update(places)
            for place in places:
                sources[kept[place][1]].conflicts += 1
    for key, places in by_key.items():
        others = places if key in lessons else places[1:]
        left.update(others)
        for place in others:
            sources[kept[place][1]].lesson_copies += 1
    return left


def _source_folder(
    source: TeamSource,
    records: Sequence[LedgerRecord],
    days: Sequence[datetime.date],
) -> Folder:
    """A team source as one more folder of the model: its records, in the merge's order, the
    days of every session record it holds, and no buffer, sweep output or skipped line of its
    own (its line counts those)."""
    return Folder(
        label=source.label,
        read=LedgerRead(
            records=tuple(records),
            malformed_lines=(),
            unknown_version=0,
            unknown_shape=0,
            exists=True,
        ),
        problem="",
        entries=(),
        known_slugs=frozenset(),
        transcripts=None,
        store=False,
        held_days=tuple(days),
    )


# --- cells --------------------------------------------------------------------------------------


def _cell(text: str) -> str:
    return text.replace("|", "/")


def _table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join("---" for _ in header) + "|",
    ]
    lines.extend("| " + " | ".join(_cell(cell) for cell in row) + " |" for row in rows)
    return lines


def tasks_cell(per_task: Mapping[str, int]) -> str:
    """The count, then up to 10 slugs sorted, each with its uses, then `and N more`."""
    if not per_task:
        return "none"
    slugs = sorted(per_task)
    shown = ", ".join(f"{slug} ({per_task[slug]})" for slug in slugs[:TASKS_SHOWN])
    more = len(slugs) - TASKS_SHOWN
    return f"{len(slugs)}: {shown}" + (f", and {more} more" if more > 0 else "")


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else f"{value:.1f}"


def median_span(spans: Sequence[tuple[int, int, int]]) -> str:
    """The median of the calls and the median of the minutes, one decimal, over every span."""
    if not spans:
        return NOT_MEASURED
    calls = statistics.median(span[0] for span in spans)
    minutes = statistics.median(span[1] / 60 for span in spans)
    return f"{_number(calls)} calls, {minutes:.1f} min"


def lesson_cell(lesson_tasks: int, tasks: int) -> str:
    """`x of y tasks`, with a percentage only from 5 tasks on."""
    if tasks == 0:
        return "no task to rate"
    if tasks < LESSON_RATE_MIN_TASKS:
        return f"{lesson_tasks} of {tasks} tasks, too few for a rate"
    return f"{lesson_tasks} of {tasks} tasks ({round(100 * lesson_tasks / tasks)}%)"


def _share(part: int, whole: int, noun: str = "uses") -> str:
    return f"{round(100 * part / whole)}%" if whole else f"no {noun}"


def _day_ranges(days: Sequence[datetime.date]) -> str:
    """Consecutive days as `first to last`, the runs joined by commas."""
    runs: list[list[datetime.date]] = []
    for day in sorted(days):
        if runs and day - runs[-1][-1] == datetime.timedelta(days=1):
            runs[-1].append(day)
        else:
            runs.append([day])
    return ", ".join(
        run[0].isoformat()
        if len(run) == 1
        else f"{run[0].isoformat()} to {run[-1].isoformat()}"
        for run in runs
    )


def _names(registry: Registry) -> dict[str, str]:
    names = {retired.id: retired.name for retired in registry.retired}
    names.update({skill.id: skill.name for skill in registry.skills})
    names.update({command.id: command.name for command in registry.commands})
    return names


def _whole_window_unmeasured(model: Model) -> bool:
    return len(model.no_data) == len(_days(model.since, model.until))


# --- 1. kit entities ----------------------------------------------------------------------------


def _entity_row(model: Model, key: Key, names: Mapping[str, str]) -> list[str]:
    kind, entity, target = key
    use = model.totals[key]
    per_task = model.tasks.get(key, {})
    name = names.get(entity, "(not in this registry)")
    if kind == TARGET:
        return [
            "",
            f"{name}: {target}",
            str(use.main),
            str(use.agent),
            str(use.workflow),
            str(use.errors),
            "n/a",
            tasks_cell(per_task),
            "",
        ]
    lessons = len(model.lesson_tasks.get(entity, set()) & set(per_task))
    return [
        entity,
        name,
        str(use.main),
        str(use.agent),
        str(use.workflow),
        str(use.errors),
        median_span(use.spans) if kind == SKILL else "n/a",
        tasks_cell(per_task),
        lesson_cell(lessons, len(per_task)),
    ]


def part_entities(model: Model) -> list[str]:
    """Kit skills and commands with a use in the window, by id (no rank); `lint` has a
    sub-row per target."""
    lines = ["### Kit entities", ""]
    if _whole_window_unmeasured(model):
        return [*lines, f"{NOT_MEASURED}: no ledger data for any day of the window"]
    names = _names(model.registry)
    keys = sorted(
        key
        for key, use in model.totals.items()
        if key[0] in (SKILL, COMMAND) and use.total
    )
    if not keys:
        return [*lines, "No kit skill or command was used in the window."]
    rows: list[list[str]] = []
    for key in keys:
        rows.append(_entity_row(model, key, names))
        rows.extend(
            _entity_row(model, target, names)
            for target in sorted(
                k
                for k, use in model.totals.items()
                if k[0] == TARGET and k[1] == key[1] and use.total
            )
        )
    header = (
        "id",
        "name",
        "main",
        "agent",
        "workflow",
        "errors",
        "median span",
        "tasks (uses)",
        "lesson-tasks",
    )
    return [*lines, *_table(header, rows)]


# --- 2. mandated skills -------------------------------------------------------------------------


@dataclass(frozen=True)
class Mandated:
    """The mandated list and where it came from, or why it could not be read."""

    names: tuple[str, ...]
    source: str
    problem: str


def read_mandated(project: Path) -> Mandated:
    """`mandated = [...]` of `<project>/.ai/kit-usage.toml`, or the default when the file is
    absent or names no `mandated` key (a team may write it only to share). A file that does not
    parse, or whose `mandated` is no list of strings, is a problem: the default is never used in
    its place.

    Only a regular file is read, a link to one followed, as `usage_team.read_opt_in` reads the
    same file. A folder in its place is opened, which never waits, so that the system refuses it
    in its own words ("Is a directory"). Anything else (a FIFO, a device) is a file that cannot
    be read, never opened, since opening a FIFO waits for a writer and a device can be read for
    ever."""
    path = project.joinpath(*KIT_USAGE_FILE)
    try:
        mode = path.stat().st_mode
        if not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
            return Mandated(
                (), "", f"{KIT_USAGE_SHOWN} could not be read: {_NOT_A_REGULAR_FILE}"
            )
        raw = path.read_bytes()
    except FileNotFoundError:
        return Mandated(
            DEFAULT_MANDATED, f"the kit's default (no {KIT_USAGE_SHOWN})", ""
        )
    except OSError as error:
        return Mandated(
            (), "", f"{KIT_USAGE_SHOWN} could not be read: {os_reason(error)}"
        )
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError, RecursionError):
        # `tomllib` reads nested values by recursion: a file nested deeper than the recursion
        # limit does not parse either, never a traceback.
        return Mandated((), "", f"{KIT_USAGE_SHOWN} could not be read: not valid TOML")
    if MANDATED_KEY not in data:
        # The default's own words, "no .ai/kit-usage.toml", would be false here.
        return Mandated(
            DEFAULT_MANDATED,
            f"the kit's default ({KIT_USAGE_SHOWN} names no `{MANDATED_KEY}` list)",
            "",
        )
    value = data.get(MANDATED_KEY)
    if not isinstance(value, list) or not all(
        isinstance(item, str) for item in cast(list[object], value)
    ):
        return Mandated(
            (), "", f"{KIT_USAGE_SHOWN} holds no `mandated` list of strings"
        )
    return Mandated(tuple(cast(list[str], value)), KIT_USAGE_SHOWN, "")


def _skill_id(name: str, registry: Registry) -> str | None:
    if any(skill.id == name for skill in registry.skills):
        return name
    hit = registry.lookup(name, "skill")
    return hit.id if hit is not None else None


@dataclass(frozen=True)
class Closure:
    """The tasks of the window: closed ones, and the ones with records and no close record."""

    closed: frozenset[str]
    unclosed: dict[str, int]  # slug: days from its newest record to --until


def closure(model: Model) -> Closure:
    """A task is closed in the window when a `close` record of it was written in the window: on
    the day of the run that wrote it, the day part of its `at`, since its `date` is the day of
    the session it counts (a record whose `at` names no day falls back to its `date`). A task
    with session records dated in the window and no close record written up to `--until` is
    unclosed."""
    closed: set[str] = set()
    closed_ever: set[str] = set()
    newest: dict[str, datetime.date] = {}
    in_window: set[str] = set()
    for _, record in _session_records(model.folders):
        slug, day = _text(record, "slug"), _day(record.get("date"))
        if slug == UNATTRIBUTED:
            continue
        ran = _day(record.get("at")) or day
        if record.get("event") == "close" and ran is not None and ran <= model.until:
            closed_ever.add(slug)
            if ran >= model.since:
                closed.add(slug)
        if day is None or day > model.until:
            continue
        newest[slug] = max(day, newest.get(slug, day))
        if day >= model.since:
            in_window.add(slug)
    unclosed = {
        slug: (model.until - newest[slug]).days
        for slug in sorted(in_window - closed_ever)
    }
    return Closure(frozenset(closed), unclosed)


def _loaded_by(model: Model, skill: str) -> set[str]:
    """The slugs whose rows up to `--until`, of any date (a task's sessions, whenever they ran),
    loaded `skill` from any source, in any thread."""
    return {
        row.slug
        for row in model.rows_until.values()
        if (use := row.uses.get((SKILL, skill, ""))) is not None and use.total
    }


def _mandated_cell(
    model: Model, skill: str | None, closed: frozenset[str], by_construction: str | None
) -> str:
    if skill is None:
        return f"{NOT_MEASURED}: no kit skill has this name or id"
    if skill == by_construction:
        return "recorded by construction"
    if not closed:
        return f"{NOT_MEASURED}: no task closed in the window"
    loaded = len(_loaded_by(model, skill) & closed)
    return f"{loaded} of {len(closed)} closed tasks"


def _shown_name(name: str) -> str:
    return (
        name if _NAME_SHAPE.fullmatch(name) else f"(an item of {len(name)} characters)"
    )


def part_mandated(model: Model, mandated: Mandated) -> list[str]:
    """A compliance rate with no rank, and the tasks with no close record."""
    lines = ["### Mandated skills", ""]
    tasks = closure(model)
    if mandated.problem:
        lines.append(
            f"{NOT_MEASURED}: {mandated.problem}; no default list is used in its place."
        )
    else:
        names = _names(model.registry)
        by_construction = _skill_id(BY_CONSTRUCTION, model.registry)
        rows: list[list[str]] = []
        for item in mandated.names:
            skill = _skill_id(item, model.registry)
            rows.append(
                [
                    skill or "",
                    names.get(skill, "") if skill else _shown_name(item),
                    _mandated_cell(model, skill, tasks.closed, by_construction),
                ]
            )
        lines.append(f"List: {mandated.source}.")
        lines.append("")
        lines.extend(
            _table(("id", "name", "closed tasks whose sessions loaded it"), rows)
            if rows
            else ["The list names no skill."]
        )
    lines.append("")
    lines.append(
        "Tasks with session records in the window and no close record: "
        + (
            NOT_MEASURED
            if _whole_window_unmeasured(model)
            else str(len(tasks.unclosed))
        )
    )
    if tasks.unclosed:
        lines.append("")
        lines.extend(
            _table(
                ("task", "days since its newest record"),
                ([slug, str(days)] for slug, days in tasks.unclosed.items()),
            )
        )
    return lines


# --- 3. never used ------------------------------------------------------------------------------


def _exposure(model: Model) -> dict[str, int] | None:
    """Per skill id, the sessions of the window that listed it; None when no session recorded a
    skill listing at all (not measured, never 0)."""
    listed: dict[str, int] = {}
    for row in model.sessions.values():
        for skill in set(row.exposure):
            listed[skill] = listed.get(skill, 0) + 1
    return listed or None


def part_never_used(model: Model) -> list[str]:
    """Kit skills with no load in the window, each with its exposure."""
    lines = ["### Never used", ""]
    if _whole_window_unmeasured(model):
        return [*lines, f"{NOT_MEASURED}: no ledger data for any day of the window"]
    exposure = _exposure(model)
    rows = [
        [
            skill.id,
            skill.name,
            f"listed in {exposure.get(skill.id, 0)} sessions"
            if exposure is not None
            else f"{NOT_MEASURED} (no session of the window recorded a skill listing)",
        ]
        for skill in sorted(model.registry.skills, key=lambda s: s.id)
        if not model.totals.get((SKILL, skill.id, ""), Use()).total
    ]
    body = (
        _table(("id", "name", "exposure"), rows)
        if rows
        else ["Every kit skill was used."]
    )
    return [*lines, *body, "", NO_RETIREMENT]


# --- 4. unregistered names ----------------------------------------------------------------------


def part_unregistered(model: Model) -> list[str]:
    """A skill or command name outside the registry, with its uses over every thread."""
    lines = ["### Unregistered names", ""]
    kinds = {UNREGISTERED_SKILL: "skill", UNREGISTERED_COMMAND: "command"}
    rows = [
        [kinds[key[0]], key[1], str(use.total)]
        for key, use in sorted(model.totals.items())
        if key[0] in kinds and use.total
    ]
    if _whole_window_unmeasured(model):
        return [*lines, f"{NOT_MEASURED}: no ledger data for any day of the window"]
    return [*lines, *(_table(("kind", "name", "uses"), rows) if rows else ["None."])]


# --- 5. context tables --------------------------------------------------------------------------

# (kind, title, first column, whether its leaf counts errors)
_CONTEXT: tuple[tuple[str, str, str, bool], ...] = (
    (TOOL, "Claude Code tools", "tool", False),
    (WORKFLOW, "Workflow runs by kind", "kind", False),
    (PROGRAM, "Shell programs", "program", True),
)


def _context_row(
    name: str, use: Use, per_task: Mapping[str, int], errors: bool
) -> list[str]:
    cells = [name, str(use.main), str(use.agent), str(use.workflow)]
    if errors:
        cells.append(str(use.errors))
    return [*cells, tasks_cell(per_task)]


def _context_table(model: Model, kind: str, column: str, errors: bool) -> list[str]:
    """The top `CONTEXT_ROWS` names by uses, then one row summing the rest."""
    keys = sorted(
        (key for key, use in model.totals.items() if key[0] == kind and use.total),
        key=lambda key: (-model.totals[key].total, key[1]),
    )
    rows = [
        _context_row(key[1], model.totals[key], model.tasks.get(key, {}), errors)
        for key in keys[:CONTEXT_ROWS]
    ]
    rest = keys[CONTEXT_ROWS:]
    if rest:
        summed = Use()
        per_task: dict[str, int] = {}
        for key in rest:
            summed.add(model.totals[key])
            for slug, number in model.tasks.get(key, {}).items():
                per_task[slug] = per_task.get(slug, 0) + number
        rows.append(
            _context_row(f"the other {len(rest)}, summed", summed, per_task, errors)
        )
    header = [column, "main", "agent", "workflow", *(["errors"] if errors else [])]
    return _table([*header, "tasks (uses)"], rows) if rows else ["None."]


def part_context(model: Model) -> list[str]:
    """Things with no id, by name: tools, Workflow kinds, shell programs."""
    lines = ["### Context tables"]
    if _whole_window_unmeasured(model):
        return [*lines, "", f"{NOT_MEASURED}: no ledger data for any day of the window"]
    for kind, title, column, errors in _CONTEXT:
        lines.extend(
            ["", f"**{title}**", "", *_context_table(model, kind, column, errors)]
        )
    return lines


# --- 6. tokens ----------------------------------------------------------------------------------


def _token_row(row: Row) -> TokenRow:
    runs = {key[1]: use.total for key, use in row.uses.items() if key[0] == WORKFLOW}
    return TokenRow(session=row.session, slug=row.slug, counts=row.counts, runs=runs)


def part_tokens(model: Model) -> list[str]:
    """The Tokens part, read and printed by `usage_tokens` from the rows of the window."""
    return render_part(
        TokenWindow(
            newest=tuple(_token_row(row) for row in model.sessions.values()),
            rows=tuple(_token_row(row) for row in model.rows.values()),
            with_task=frozenset(model.with_task),
            not_measured=len(model.not_measured),
            no_data=_whole_window_unmeasured(model),
            unreadable=tuple(f.label for f in model.folders if f.read is None),
        ),
        model.registry,
    )


# --- 7. coverage --------------------------------------------------------------------------------

# The uses the coverage splits by task: (title, kinds counted).
_USE_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("kit", (SKILL, COMMAND)),
    ("tools", (TOOL,)),
    ("programs", (PROGRAM,)),
    ("Workflow runs", (WORKFLOW,)),
)


def _split_uses(model: Model) -> dict[tuple[str, bool], Use]:
    """Per (group, with a task), the uses of the sessions, each session once."""
    split = {
        (group, linked): Use() for group, _ in _USE_GROUPS for linked in (True, False)
    }
    for row in model.sessions.values():
        linked = row.session in model.with_task
        for key, use in row.uses.items():
            for group, kinds in _USE_GROUPS:
                if key[0] in kinds:
                    split[(group, linked)].add(
                        Use(main=use.main, agent=use.agent, workflow=use.workflow)
                    )
    return split


def _uses_table(model: Model) -> list[str]:
    """Uses with a task and the unattributed row, main thread and sub-agents apart."""
    split = _split_uses(model)
    header = [""]
    linked_row = ["with a task"]
    unlinked_row = [UNATTRIBUTED]
    share_row = ["share with a task"]
    for group, _ in _USE_GROUPS:
        linked, unlinked = split[(group, True)], split[(group, False)]
        header.extend([f"{group} main", f"{group} sub-agents"])
        linked_row.extend([str(linked.main), str(linked.sub_agents)])
        unlinked_row.extend([str(unlinked.main), str(unlinked.sub_agents)])
        share_row.extend(
            [
                _share(linked.main, linked.main + unlinked.main),
                _share(linked.sub_agents, linked.sub_agents + unlinked.sub_agents),
            ]
        )
    return _table(header, [linked_row, unlinked_row, share_row])


def _unread_keys(model: Model) -> int:
    """How many keys read as 0 for their shape in the records the table reads uses from: those of
    the window, and those up to `--until` of a task closed in it, whose loads Mandated skills
    reads (`_loaded_by`). A record that is both counts once."""
    closed = closure(model).closed
    mandated = (row for row in model.rows_until.values() if row.slug in closed)
    unread = {row.order: row.unread for row in (*model.rows.values(), *mandated)}
    return sum(unread.values())


def _not_counted_lines(model: Model) -> list[str]:
    """The figures the sessions' counting left out, the keys that could not be read (no line when
    there are none), and the ledger lines skipped."""
    figures: dict[str, int] = {}
    read = _Reader()
    for row in model.sessions.values():
        for name, value in row.not_counted.items():
            # `unknownTypes` is an object of counts by type; every other figure is a count.
            figures[name] = figures.get(name, 0) + read.total(value)
    unread = read.unread + _unread_keys(model)
    unmapped = figures.pop("unmappedNames", 0)
    shown = ", ".join(
        f"{name} {figures[name]}" for name in sorted(figures) if figures[name]
    )
    malformed = sum(len(f.read.malformed_lines) for f in model.folders if f.read)
    version = sum(f.read.unknown_version for f in model.folders if f.read)
    # A `date` of the ledger's shape that names no calendar day (`2026-13-45`) puts its record
    # in no window: it is counted here, with the records the ledger's reader skipped.
    undated = sum(
        1
        for _, record in _session_records(model.folders)
        if _day(record.get("date")) is None
    )
    shape = sum(f.read.unknown_shape for f in model.folders if f.read) + undated
    return [
        f"- records not counted in the sessions' transcripts: {shown or 'none'}",
        f"- names unmapped: {unmapped}",
        *(
            [
                "- keys that could not be read in the sessions' records, each counted as 0: "
                f"{unread}"
            ]
            if unread
            else []
        ),
        f"- ledger lines not counted: malformed {malformed}, of an unknown version "
        f"{version}, of an unknown shape {shape}",
    ]


def _no_store_over(folder: Folder, day: datetime.date) -> bool:
    """`folder`'s last sweep found it has no session store, and that sweep's window holds `day`."""
    status = folder.status
    return (
        status is not None and status.state is RunState.NO_STORE and status.covers(day)
    )


def _first_seen(
    folder: Folder, day: datetime.date
) -> tuple[bool, datetime.date | None]:
    """Whether `folder`'s last sweep finished over `day` with its output read, and the first
    session day that output holds (None: none)."""
    status, seen = folder.status, folder.transcripts
    looked = (
        status is not None
        and status.state is RunState.SWEPT
        and status.covers(day)
        and seen is not None
        and seen.since <= day <= seen.until
    )
    return looked, seen.first if looked and seen is not None else None


def _transcript_line(model: Model) -> str:
    """The days before the first transcript every folder's finished sweep found. A day
    that one folder's last sweep did not finish over is never named, since that folder's
    transcripts of the day may be there; a folder with no session store holds none."""
    days = _days(model.since, model.until)
    if not any(_first_seen(f, day)[0] for f in model.folders for day in days):
        return (
            f"- days with no transcript left: {NOT_MEASURED} "
            "(no usage sweep output covers the window)"
        )
    gone: list[datetime.date] = []
    unseen: list[datetime.date] = []
    for day in days:
        views = [
            _first_seen(folder, day)
            for folder in model.folders
            if not _no_store_over(folder, day)
        ]
        if not all(looked for looked, _ in views):
            unseen.append(day)
        elif views and all(first is None or day < first for _, first in views):
            gone.append(day)
    lines = [
        "- days with no transcript left (counted from ledger records only): "
        + (_day_ranges(gone) if gone else "none")
    ]
    if unseen:
        lines.append(
            f"; days a folder's last sweep did not look at: {_day_ranges(unseen)}"
        )
    return "".join(lines)


def _last_good_day(read: LedgerRead) -> str:
    for record in reversed(read.records):
        day = _day(record.get("date")) or _day(record.get("at"))
        if day is not None:
            return day.isoformat()
    return "its first record"


def _ledger_lines(model: Model) -> list[str]:
    """Per folder: a blocked ledger, and the `ledger: none before <date>` line."""
    lines: list[str] = []
    after = (model.until + datetime.timedelta(days=1)).isoformat()
    for folder in model.folders:
        where = f"(folder {folder.label})"
        if folder.read is None:
            lines.append(f"- ledger could not be read {where}: {folder.problem}")
            continue
        if folder.read.malformed_lines:
            lines.append(
                f"- ledger blocked at line {folder.read.malformed_lines[0]}; appends stopped "
                f"since {_last_good_day(folder.read)} {where}"
            )
        days = _session_days(folder)
        if not folder.read.exists:
            lines.append(f"- ledger: none before {after} {where[:-1]}: no ledger file)")
        elif not days:
            lines.append(
                f"- ledger: none before {after} {where[:-1]}: no session record)"
            )
        elif min(days) > model.since:
            lines.append(f"- ledger: none before {min(days).isoformat()} {where}")
    return lines


def _sessions_line(model: Model) -> str:
    if _whole_window_unmeasured(model):
        return f"- sessions measured: {NOT_MEASURED}; not measured: {NOT_MEASURED}"
    return (
        f"- sessions measured: {len(model.sessions)}; not measured: "
        f"{len(model.not_measured)}"
    )


_STORE_ARM = "store folder"
_TEAM_ARM = "team source"


@dataclass(frozen=True)
class _Arms:
    """The sessions by the folder they were counted from, each folder by the name the
    diagnostics print it under: sessions with a task, sessions without one. `unit` says what
    those folders are."""

    figures: dict[str, tuple[int, int]]
    unit: str


def _arms(model: Model) -> _Arms:
    """Per folder the sessions were counted from, by label: this machine's store folders, and
    each team source (`Folder.store` False) named as one, since its sessions are the team's and
    it is no session store of this machine."""
    team = {folder.label for folder in model.folders if not folder.store}
    counts: dict[str, tuple[int, int]] = {}
    for row in model.sessions.values():
        linked, unlinked = counts.get(row.folder, (0, 0))
        if row.session in model.with_task:
            linked += 1
        else:
            unlinked += 1
        counts[row.folder] = (linked, unlinked)
    figures = {
        f"{_TEAM_ARM} {label}" if label in team else label: counted
        for label, counted in sorted(counts.items())
    }
    unit = f"{_STORE_ARM} or {_TEAM_ARM}" if team & counts.keys() else _STORE_ARM
    return _Arms(figures, unit)


def _diagnostics(model: Model) -> list[str]:
    """The seven join diagnostics of metric-validity-check, for the session-task join."""
    sessions = len(model.sessions)
    linked = len(model.with_task & set(model.sessions))
    slugs_of: dict[str, set[str]] = {}
    for session, slug in model.rows:
        if slug != UNATTRIBUTED:
            slugs_of.setdefault(session, set()).add(slug)
    several = sum(1 for slugs in slugs_of.values() if len(slugs) > 1)
    closed = closure(model).closed
    measured_tasks = {row.slug for row in model.rows_until.values()}
    closed_measured = len(closed & measured_tasks)
    arms = _arms(model)
    split = _split_uses(model)
    by_folder = "; ".join(
        f"{label} with a task {a}, without {b}"
        for label, (a, b) in arms.figures.items()
    )
    kit = (split[("kit", True)], split[("kit", False)])
    per_arm = ", ".join(
        f"{label} {_share(a, a + b, 'sessions')}"
        for label, (a, b) in arms.figures.items()
    )
    texts = (
        f"sessions with a task {linked} of {sessions} ({_share(linked, sessions, 'sessions')}); closed "
        f"tasks with a measured session of any window up to --until {closed_measured} of "
        f"{len(closed)}",
        NO_TIME_WINDOW,
        f"{several} of {sessions} sessions are named by more than one task; each counts once "
        "in every total and under each of its tasks in the per-task cells",
        f"sessions without a task {sessions - linked}; closed tasks with no measured session "
        f"{len(closed) - closed_measured}; the spot-read of their causes is left to the "
        "person reading",
        f"compared by {arms.unit} and by thread, the only covariates the ledger holds: "
        f"{by_folder or 'no session'}; kit uses with a task main {kit[0].main}, sub-agents "
        f"{kit[0].sub_agents}, without main {kit[1].main}, sub-agents {kit[1].sub_agents}",
        NO_TIME_WINDOW,
        f"share of sessions with a task per {arms.unit}: {per_arm or 'no session'}",
    )
    return [
        f"  {number}. {name}: {text}"
        for number, (name, text) in enumerate(
            zip(JOIN_DIAGNOSTICS, texts, strict=True), 1
        )
    ]


def _measured_lines(model: Model) -> list[str]:
    """The uses by task and the not-counted figures; with no data for any day of the window,
    each reads not measured, never 0. The keys that could not be read, which a record from before
    the window can hold, and the ledger lines skipped are counted either way."""
    not_counted = _not_counted_lines(model)
    if _whole_window_unmeasured(model):
        return [
            f"- uses with and without a task: {NOT_MEASURED}",
            f"- records not counted in the sessions' transcripts: {NOT_MEASURED}",
            f"- names unmapped: {NOT_MEASURED}",
            *not_counted[2:],
        ]
    return [
        "- uses with and without a task, each session counted once:",
        "",
        *_uses_table(model),
        "",
        *not_counted,
    ]


def _no_data_lines(model: Model) -> list[str]:
    """The days not measured, per folder; with one folder, for the project as a whole. A team
    source's are those of every record it holds, its equal copies included (`_session_days`);
    the project's, which the other parts read, stay those of the records the model counts."""

    def ranges(days: Sequence[datetime.date]) -> str:
        return _day_ranges(days) if days else "none"

    if len(model.folder_days) == 1:
        return [f"- days with no data ({NOT_MEASURED}): {ranges(model.no_data)}"]
    window = _days(model.since, model.until)
    shown = [
        days
        if folder.held_days is None
        else _folder_days(folder, window, _session_days(folder))
        for folder, days in zip(model.folders, model.folder_days, strict=True)
    ]
    return [
        f"- days with no data ({NOT_MEASURED}), folder {days.label}: "
        f"{ranges(days.no_data)}"
        for days in shown
    ]


def _sweep_lines(model: Model) -> list[str]:
    """Per folder: a last sweep of the window that failed, with its reason; else the
    days after the last record that no finished sweep covered; and a folder with no store."""
    lines: list[str] = []
    for days in model.folder_days:
        where = f"(folder {days.label})"
        status = days.status
        current = status is not None and status.overlaps(model.since, model.until)
        if status is not None and current and status.state is RunState.FAILED:
            lines.append(f"- {NOT_MEASURED} {where}: {status.reason.value}")
        elif days.uncovered:
            lines.append(
                f"- {NOT_MEASURED} {where}: the sweep did not cover "
                f"{_day_ranges(days.uncovered)}"
            )
        if status is not None and current and status.state is RunState.NO_STORE:
            lines.append(f"- {status.reason.value} {where}")
    return lines


def _store_view(model: Model) -> Model:
    """`model` as the lines that describe this machine's session stores read it: only its folders
    that are one (`Folder.store`), with their days. A team source takes no part there."""
    stores = [place for place, folder in enumerate(model.folders) if folder.store]
    if len(stores) == len(model.folders):
        return model
    return replace(
        model,
        folders=[model.folders[place] for place in stores],
        folder_days=[model.folder_days[place] for place in stores],
    )


def _team_line(source: TeamSource) -> str:
    """A team source's figures, or not measured with the reason when its folder could not be
    listed: never a 0 for what was not read."""
    where = f"(folder {source.label})"
    if source.problem:
        return f"- team files {where}: {NOT_MEASURED} ({source.problem})"
    return (
        f"- team files {where}: read {source.files}, could not be read {source.unread}, "
        f"of another name {source.other_names}; records {source.records}, of which equal "
        f"copies counted once {source.copies}, lesson records of a key already counted "
        f"{source.lesson_copies}, conflicts left out {source.conflicts}; lines not counted: "
        f"malformed {source.malformed}, of an unknown version {source.unknown_version}, "
        f"of an unknown shape {source.unknown_shape}"
    )


# `_row` and `_newest_days` give a record of the model the order of its folder's index times
# this, plus its place among that folder's records.
_FOLDER_ORDER = 1_000_000_000


def _placed(folders: Sequence[Folder], order: int) -> tuple[Folder, LedgerRecord]:
    """The folder and the record of the model that `order` names."""
    folder = folders[order // _FOLDER_ORDER]
    records = folder.read.records if folder.read is not None else ()
    return folder, records[order % _FOLDER_ORDER]


def _newest_orders(folders: Sequence[Folder]) -> dict[str, int]:
    """Each session's newest `session` record, measured or not, in the order `_newest_days`
    takes (the later `at`, then the later folder, then the later place), by its order."""
    newest: dict[str, tuple[str, int]] = {}
    for index, folder in enumerate(folders):
        records = folder.read.records if folder.read is not None else ()
        for line, record in enumerate(records):
            if record.get("type") != SESSION_TYPE:
                continue
            session = _text(record, "session")
            key = (_text(record, "at"), index * _FOLDER_ORDER + line)
            held = newest.get(session)
            if held is None or key >= held:
                newest[session] = key
    return {session: order for session, (_, order) in newest.items()}


def _counted_records(model: Model) -> list[tuple[Folder, LedgerRecord]]:
    """The records the window's table counts, each with its folder, placed as the table places
    them, by `date` and the one-window rule and never by `at`: the record behind each session
    row, the newest record of each session the window counts as not measured, and the lesson
    records of the window (by their `entryDate`, as the window's lessons are counted)."""
    found = [_placed(model.folders, row.order) for row in model.rows.values()]
    newest = _newest_orders(model.folders)
    found += [_placed(model.folders, newest[session]) for session in model.not_measured]
    found += [
        (folder, record)
        for folder in model.folders
        for record in (folder.read.records if folder.read is not None else ())
        if record.get("type") == LESSON_TYPE
        and _in(_day(record.get("entryDate")), model.since, model.until)
    ]
    return found


def _held(record: LedgerRecord, team: TeamSources) -> bool:
    """Whether a team folder holds `record`: an equal record, or for a lesson any record of its
    key, since a lesson is one learnings entry whoever recorded it."""
    if record.get("type") == LESSON_TYPE:
        return _text(record, "key") in team.held_lessons
    return _equality_key(record) in team.held


def _unshared_line(model: Model, team: TeamSources) -> str:
    """This machine's records that the window's table counts and that no team folder of the
    table holds, one figure for the table. Not measured, with the reason, when a team folder
    could not be listed or an entry of one could not be read: a record held there cannot be told
    from one that no team folder holds."""
    start = "- this machine's records the table counts that no team folder holds: "
    reasons: list[str] = []
    if any(source.problem for source in team.sources):
        reasons.append("a team folder could not be listed")
    unread = sum(source.unread for source in team.sources)
    if unread:
        reasons.append(f"team files that could not be read {unread}")
    if reasons:
        return f"{start}{NOT_MEASURED} ({'; '.join(reasons)})"
    unshared = sum(
        1
        for folder, record in _counted_records(model)
        if folder.store and not _held(record, team)
    )
    return f"{start}{unshared}"


def _team_lines(model: Model) -> list[str]:
    """One line per team source, then once the line of this machine's unshared records; none
    when the table has no team source."""
    team = model.team
    if team is None or not team.sources:
        return []
    return [*map(_team_line, team.sources), _unshared_line(model, team)]


def _folder_labels(model: Model) -> str:
    """The folders line: this machine's folders, then every team source, one whose team folder
    could not be listed included, though it brings no folder (its own line reads not
    measured)."""
    if model.team is None:
        return ", ".join(folder.label for folder in model.folders)
    local = [folder.label for folder in model.folders if folder.store]
    return ", ".join([*local, *(source.label for source in model.team.sources)])


def part_coverage(model: Model) -> list[str]:
    """What the table could and could not see, with its denominators."""
    labels = _folder_labels(model)
    versions = sorted({row.kit for row in model.rows.values() if row.kit})
    none_derived = (
        f"{model.lessons_none_derived} of {model.lessons_in_window} lessons of the window"
        if model.lessons_in_window
        else "no lesson of the window"
    )
    stores = _store_view(model)
    return [
        "### Coverage",
        "",
        f"- window: {model.since.isoformat()} to {model.until.isoformat()}; folders: {labels}",
        _sessions_line(model),
        *_measured_lines(model),
        *_no_data_lines(model),
        *_sweep_lines(stores),
        _transcript_line(stores),
        *_ledger_lines(model),
        *_team_lines(model),
        f"- lessons counted under {NONE_DERIVED}: {none_derived}",
        f"- kit versions that counted: {', '.join(versions) or 'none'}",
        "- join diagnostics (metric-validity-check, references/join-diagnostics.md):",
        *(
            [
                f"  {n}. {name}: {NOT_MEASURED}"
                for n, name in enumerate(JOIN_DIAGNOSTICS, 1)
            ]
            if _whole_window_unmeasured(model)
            else _diagnostics(model)
        ),
        "- Workflow kinds are a heuristic over run names.",
        "- A use with a compound command counts for each kit command in it.",
    ]


# --- the command --------------------------------------------------------------------------------


def _kept_elsewhere(root: Path) -> list[str]:
    """The line that names `root`'s kit project when that is another folder, so its empty parts
    are not read as no use, and the blank line after it; else nothing."""
    try:
        kit = usage_project(root) or root
    except CouldNotMeasure:
        return [
            f"{PREFIX}this folder's kit project could not be measured, so its records may be "
            "in another folder's ledger",
            "",
        ]
    if kit == root:
        return []
    return [
        f"{PREFIX}this folder's records are kept in its kit project, {_label(kit, root)}, whose "
        "ledger is not read here: run the table with --project on that folder",
        "",
    ]


def _table_lines(project: str, since: datetime.date, until: datetime.date) -> list[str]:
    # A relative path would resolve against the CLI's own working folder, not the caller's.
    if _relative_path_refusal("--project", project) is not None:
        return [f"{PREFIX}--project must be an absolute path"]
    root = Path(project).resolve()
    if not root.is_dir():
        return [f"{PREFIX}{NOT_MEASURED}: --project is not a folder"]
    try:
        registry = load_manifest().registry
    except (ManifestError, tomllib.TOMLDecodeError) as error:
        return [
            f"{PREFIX}{NOT_MEASURED}: the registry could not be read: {_short(error)}"
        ]
    paths = usage_folders(root)
    folders = [_folder(path, folder_label(path, root)) for path in paths]
    team = read_team_sources(paths, root, folders)
    model = build_model([*folders, *team.folders], since, until, registry)
    model.team = team
    return [
        *_kept_elsewhere(root),
        *part_entities(model),
        "",
        *part_mandated(model, read_mandated(root)),
        "",
        *part_never_used(model),
        "",
        *part_unregistered(model),
        "",
        *part_context(model),
        "",
        *part_tokens(model),
        "",
        *part_coverage(model),
    ]


def usage_table(
    *, project: str, since: datetime.date, until: datetime.date
) -> list[str]:
    """The Markdown lines `usage table` prints. A failure is a printed reason, never an
    exception: the retrospective's other sections go on."""
    try:
        return _table_lines(project, since, until)
    except OSError as error:
        return [f"{PREFIX}{NOT_MEASURED}: {os_reason(error)}"]
