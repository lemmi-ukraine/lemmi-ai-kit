"""The `usage` subcommands: `usage append` and `usage lessons`.

task-learnings runs both inside its own step (at a hand-off, at a task's close, after it appended
its lessons), so neither may stop that step. Each function here returns the lines to print and
never raises for what a run can meet: a relative path, a missing, older or empty aggregate, a slug
that is no slug, a ledger git would track, a malformed ledger line, a held lock, an unreadable
file or registry, a writer that refuses a record. Each of those prints
`usage not recorded: <reason>` and writes nothing, and the command exits 0 whatever the outcome;
only a usage error (argparse) and a defect of the kit exit 2.

Every path is absolute: a skill runs these commands under `uv --directory <plugin>/src`, where a
relative `--project .` would be the plugin's `src/`, so a relative `--project` or `--aggregate`
is refused rather than read against a folder the caller did not mean.

Both read and record in the kit project of `--project` (`workspace.kit_project`): a session in
a service the team map lists, which holds no `.ai/` of its own, records in its team project's
ledger and reads that project's learnings, and nothing is written in the service. The one
exception is `usage append` in a repository that no team map lists and that holds no `.ai/`: its
sessions are recorded in that repository, never in a folder above it (`workspace.usage_project`),
so a personal repository inside a team folder shares nothing. A kit
project that cannot be resolved (a team project beside the service that cannot be read, two
team maps that list it) prints `usage not recorded:` naming why, and nothing is recorded or
shared. Where git would track the ledger, the refusal names the team project and
the fix, its `.ai/usage/.gitignore`.

The ledger module (`usage_ledger`) is the only writer. This module reads the aggregate the
extractor wrote, builds the records, and lets `append_records` decide what is new under its lock.
Each candidate record first passes the ledger's own gate (`record_problem` and the writer's own
encoding); one that fails is skipped and counted, so one odd session never blocks the others.

`usage append` records one `session` record per `sessions[]` entry that has a `kitUsage`, and one
`measured: false` record per item of the aggregate's `unmeasured` list; a session twice in one
list counts once, by its last entry. It prints how many of the records are new (appended),
supersede a measured record of the same (session, slug) (already present) and are not measured,
then the denominators. An entry that cannot become a record (no `kitUsage`, no usable session id,
a `kitUsage` of an unknown shape or one the gate refuses) is counted on a line of its own, never
as 0; a session with no `kitUsage` that `unmeasured` lists is counted once, as not measured. Each
record's `date` is its session's own day (`session_own_day`), as the sweep dates it, so that a
session is recorded in the window that holds its last day; its `at` is the run's clock.

`usage lessons` records each learnings buffer and store entry whose key the ledger lacks. A hand-off
or a ledger it cannot read is skipped and counted, never named. Its entries are the lint's (a
`### [` heading outside a fence, read in the store's one line model), less four that its records
cannot hold, because a record is keyed by the entry's date and heading (`entry_key`, which ledgers
already hold): it records no entry whose title has no real `[YYYY-MM-DD]` date, or no text after
the date and whitespace (text glued to its `]` is none), none above its file's first `## ` heading, and one
record for one date and heading that two files hold, the first in the listing's order, counting
the other as already recorded. So its count can be below `lint learnings --list-entries`' by
exactly those entries.

Both end with the share, whatever their own outcome, when `--project` is an absolute folder: if
a team repository opts in for it, the records that repository lacks are copied there
(`usage_share`), and its `usage share:` line follows the run's own lines.
"""

from __future__ import annotations

import json
import re
import tomllib
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path
from typing import NoReturn, cast

from lemmi_ai_kit import __version__
from lemmi_ai_kit.manifest import ManifestError, Registry, load_manifest
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.usage_ledger import (
    LESSON_TYPE,
    SESSION_TYPE,
    AppendOutcome,
    AppendStatus,
    LearningEntry,
    LedgerRead,
    LedgerRecord,
    append_records,
    entry_key,
    lesson_record,
    newest_session_records,
    parse_learning_entries,
    read_ledger,
    record_problem,
    require_regular_file,
    session_record,
    slug_is_valid,
)
from lemmi_ai_kit.usage_share import LESSONS_EVENT, share_lines
from lemmi_ai_kit.workspace import kit_project, usage_project

# What `usage append --event` takes: the events a task-learnings step records. The ledger's own
# `sweep` event is the sweep's.
APPEND_EVENTS: tuple[str, ...] = ("handoff", "close")

NOT_RECORDED = "usage not recorded: "
_SLUG_RULE = (
    "2 to 5 words of lowercase letters and digits joined by '-', at most 40 characters"
)
_NO_KIT_USAGE = (
    "the aggregate holds no sessions[].kitUsage (an older extractor wrote it?)"
)
_NO_SESSION = "the aggregate holds no session"
_SHORT_REASON = 200
# The first aggregate schema whose extractor counts kit usage: an aggregate of this schema or a
# later one that holds no session is empty, not old.
_KIT_USAGE_SCHEMA = 10

_SCHEMA_VERSION = "schemaVersion"
_SESSIONS = "sessions"
_UNMEASURED = "unmeasured"
_SESSION_ID = "sessionId"
_KIT_USAGE = "kitUsage"
_CC_VERSIONS = "ccVersions"
_NOT_COUNTED = "notCounted"
_UNKNOWN_TYPES = "unknownTypes"
_UNMAPPED_NAMES = "unmappedNames"
_END_TIME = "endTime"
_START_TIME = "startTime"
_DAY_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

LEARNINGS_RELATIVE_PATH = (".ai", "learnings.md")
HANDOFFS_RELATIVE_PATH = (".ai", "handoffs")
_TASK_LINE = "Task:"


# --- shared pieces ------------------------------------------------------------------------------


def _short(error: object) -> str:
    """One line of an error's text, cut: a reason is printed, never a traceback."""
    return " ".join(str(error).split())[:_SHORT_REASON]


def _clock() -> tuple[str, str]:
    """The UTC date and timestamp of one reading of the clock, so a run's two never disagree."""
    now = datetime.now(UTC)
    return now.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%dT%H:%M:%SZ")


def _day_of(value: object) -> date | None:
    if not isinstance(value, str) or _DAY_RE.match(value) is None:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def session_timestamp_day(entry: object) -> date | None:
    """The day an aggregate's session gives itself: its last day (`endTime`), else its first
    (`startTime`); None when it holds neither as a timestamp."""
    fields = cast(dict[str, object], entry) if isinstance(entry, dict) else {}
    return _day_of(fields.get(_END_TIME)) or _day_of(fields.get(_START_TIME))


def session_own_day(entry: object, today: date) -> date:
    """The day an aggregate's session belongs to: its own day (`session_timestamp_day`), else
    `today`, the day of the run. `usage append` dates a session's record by it as it is; `usage
    sweep` records a session by it only when that day is not after its `--until`. So both date
    one session alike, and the session is recorded in the window that holds its last day."""
    return session_timestamp_day(entry) or today


def _refused(outcome: AppendOutcome) -> list[str]:
    """What a run prints when `append_records` wrote nothing for a reason: the reason. For a
    ledger git would track the ledger's reason already names the line to add and the file to add
    it to, so nothing is added to it here."""
    return [f"{NOT_RECORDED}{outcome.reason}"]


def _writer_refused(error: Exception) -> list[str]:
    """What a run prints when the ledger writer raised instead of returning an outcome: only the
    kind of the error, because the text of a `ValueError` can hold the offending value."""
    return [
        f"{NOT_RECORDED}the ledger writer refused the records ({type(error).__name__})"
    ]


def _relative_path_refusal(flag: str, raw: str) -> list[str] | None:
    """The refusal of a relative path, or None when `raw` is absolute. The value is not echoed."""
    if Path(raw).is_absolute():
        return None
    return [f"{NOT_RECORDED}{flag} must be an absolute path"]


def _gated(make: Callable[[], LedgerRecord]) -> LedgerRecord | None:
    """The record `make` builds, when the ledger would write it, else None (the caller skips that
    one candidate and the others go on).

    The ledger's own gate judges it (`make` is a ledger builder, which raises `RecordError`, and
    `record_problem` is run again on what it returned), then the writer's own encoding is tried:
    `json.dumps` with no NaN or infinity, then UTF-8, which a lone surrogate fails. No input
    reaches that second check today, because both builders already raise first; it stays as
    defence in depth, so a builder that one day returns what the writer refuses costs only its
    own candidate."""
    try:
        record = make()
        if record_problem(record) is not None:
            return None
        json.dumps(record, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, RecursionError):
        return None
    return record


def _project_folder(
    raw: str, project_of: Callable[[Path], Path | None] = kit_project
) -> Path | None:
    """The folder a run at `--project` reads and records in, or None when `--project` names no
    folder: the kit project of that folder (`workspace.kit_project`; `usage append` gives
    `workspace.usage_project`), so a session in a service
    the team map lists records in its team project, else the folder itself when no folder from
    it up holds `.ai/` or `.git`. Could not measure when the kit project cannot be resolved
    (`workspace.listing_team_project`): the caller records nothing, in the service or
    anywhere."""
    folder = Path(raw).resolve()
    if not folder.is_dir():
        return None
    return project_of(folder) or folder


def _unresolved(problem: CouldNotMeasure) -> list[str]:
    """The refusal of a run whose kit project could not be resolved: the file that decides it,
    named in its folder, and why it could not be read."""
    folder = problem.path.parent
    return [
        f"{NOT_RECORDED}the kit project could not be resolved: in {folder}, "
        f"{problem.render(folder)}"
    ]


def _no_folder(raw: str) -> list[str]:
    return [f"{NOT_RECORDED}--project is not a folder: {Path(raw).resolve()}"]


# --- usage append -------------------------------------------------------------------------------


def _reject_constant(name: str) -> NoReturn:
    """`NaN` and `Infinity` are not JSON; Python's parser reads them unless told not to."""
    raise ValueError(name)


def _read_aggregate(path: Path) -> tuple[dict[str, object] | None, str]:
    """The aggregate's top-level object, or None and the reason it cannot be used."""
    try:
        require_regular_file(path)
        raw = path.read_bytes()
    except FileNotFoundError:
        return None, "the aggregate file does not exist"
    except OSError as error:
        return None, f"the aggregate file could not be read: {error.strerror or error}"
    try:
        parsed: object = json.loads(
            raw.decode("utf-8"), parse_constant=_reject_constant
        )
    except (ValueError, RecursionError):
        return None, "the aggregate file is not JSON"
    if not isinstance(parsed, dict):
        return None, _NO_KIT_USAGE
    return cast(dict[str, object], parsed), ""


def _items(aggregate: dict[str, object], key: str) -> list[object]:
    value = aggregate.get(key)
    return list(cast(list[object], value)) if isinstance(value, list) else []


def _count(value: object) -> int | None:
    """A counter: a whole number that is no bool and no less than 0."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _not_counted_figures(value: object) -> tuple[int, int] | None:
    """(records not counted, names unmapped) of a `notCounted` object; None when its shape is
    not the extractor's. The records are every figure but `unmappedNames`, `unknownTypes` summed
    over its types."""
    if not isinstance(value, dict):
        return None
    records = 0
    unmapped = 0
    for name, figure in cast(dict[str, object], value).items():
        if name == _UNKNOWN_TYPES:
            if not isinstance(figure, dict):
                return None
            parts = [_count(part) for part in cast(dict[str, object], figure).values()]
            if any(part is None for part in parts):
                return None
            records += sum(part for part in parts if part is not None)
            continue
        number = _count(figure)
        if number is None:
            return None
        if name == _UNMAPPED_NAMES:
            unmapped += number
        else:
            records += number
    return records, unmapped


def _string_list(value: object) -> list[str] | None:
    if not isinstance(value, list):
        return None
    items = cast(list[object], value)
    strings = [item for item in items if isinstance(item, str)]
    return strings if len(strings) == len(items) else None


@dataclass(frozen=True)
class _Candidate:
    """One record `usage append` offers the ledger, with what its line of figures needs."""

    record: LedgerRecord
    session: str
    measured: bool
    uncounted: int
    unmapped: int


@dataclass(frozen=True)
class _Stamp:
    """What a record of one run carries besides its counts: the run's slug, event and clock
    (`at`), and the record's `date`."""

    slug: str
    event: str
    date: str
    at: str


def _dated(stamp: _Stamp, entry: object) -> _Stamp:
    """`stamp`, whose `date` is the day of the run, dated by the day of `entry`'s session."""
    day = session_own_day(entry, date.fromisoformat(stamp.date))
    return replace(stamp, date=day.isoformat())


@dataclass
class _Tally:
    """The classes `decide` finds under the lock: the figures of the two printed lines."""

    appended: int = 0
    already_present: int = 0
    not_measured: int = 0
    measured: int = 0
    uncounted: int = 0
    unmapped: int = 0


def _measured_candidate(entry: object, stamp: _Stamp) -> _Candidate | None:
    """The `session` record of one `sessions[]` entry, or None when it cannot be one."""
    if not isinstance(entry, dict):
        return None
    fields = cast(dict[str, object], entry)
    session = fields.get(_SESSION_ID)
    usage = fields.get(_KIT_USAGE)
    if not isinstance(session, str) or not isinstance(usage, dict):
        return None
    kit = cast(dict[str, object], usage)
    versions = _string_list(kit.get(_CC_VERSIONS, []))
    not_counted = kit.get(_NOT_COUNTED, {})
    figures = _not_counted_figures(not_counted)
    if versions is None or figures is None:
        return None
    counts = {
        name: value
        for name, value in kit.items()
        if name not in (_CC_VERSIONS, _NOT_COUNTED)
    }
    record = _gated(
        lambda: session_record(
            session=session,
            slug=stamp.slug,
            event=stamp.event,
            date=stamp.date,
            at=stamp.at,
            measured=True,
            kit=__version__,
            cc=sorted(versions),
            counts=counts,
            not_counted=cast(dict[str, object], not_counted),
        )
    )
    if record is None:
        return None
    return _Candidate(record, session, True, figures[0], figures[1])


def _unmeasured_candidate(item: object, stamp: _Stamp) -> _Candidate | None:
    """The `measured: false` record of one `unmeasured` item, or None when it names no usable
    session id."""
    if not isinstance(item, dict):
        return None
    session = cast(dict[str, object], item).get(_SESSION_ID)
    if not isinstance(session, str):
        return None
    record = _gated(
        lambda: session_record(
            session=session,
            slug=stamp.slug,
            event=stamp.event,
            date=stamp.date,
            at=stamp.at,
            measured=False,
            kit=__version__,
            cc=[],
            counts={},
            not_counted={},
        )
    )
    if record is None:
        return None
    return _Candidate(record, session, False, 0, 0)


def _holds_kit_usage(aggregate: dict[str, object]) -> bool:
    """Some `sessions[]` entry carries a `kitUsage` key: the aggregate is from an extractor that
    counts kit usage, whether or not every entry can be recorded."""
    return any(
        isinstance(entry, dict) and _KIT_USAGE in cast(dict[str, object], entry)
        for entry in _items(aggregate, _SESSIONS)
    )


def _session_id(item: object) -> str | None:
    """The `sessionId` of an aggregate item when it is a string, else None."""
    if not isinstance(item, dict):
        return None
    session = cast(dict[str, object], item).get(_SESSION_ID)
    return session if isinstance(session, str) else None


def _is_unmeasured_entry(entry: object, listed: set[str]) -> bool:
    """`entry` is a `sessions[]` entry with no `kitUsage` key whose session id is in `listed`."""
    if not isinstance(entry, dict):
        return False
    fields = cast(dict[str, object], entry)
    return _KIT_USAGE not in fields and _session_id(fields) in listed


def _candidates(
    aggregate: dict[str, object], stamp: _Stamp
) -> tuple[list[_Candidate], int]:
    """The records the aggregate yields, measured sessions first, and how many of its entries
    could not become one. A session twice in one list is kept once, by its last entry, so the
    denominators count distinct sessions. A `sessions[]` entry with no `kitUsage` whose session
    `unmeasured` lists (its kit-usage pass failed) is not skipped: its `measured: false` record
    is its one record. Each record is dated by its entry's session (`_dated`)."""
    measured: dict[str, _Candidate] = {}
    not_measured: dict[str, _Candidate] = {}
    skipped = 0
    unmeasured = map(_session_id, _items(aggregate, _UNMEASURED))
    listed = {session for session in unmeasured if session is not None}
    for entry in _items(aggregate, _SESSIONS):
        candidate = _measured_candidate(entry, _dated(stamp, entry))
        if candidate is not None:
            measured[candidate.session] = candidate
        elif not _is_unmeasured_entry(entry, listed):
            skipped += 1
    for item in _items(aggregate, _UNMEASURED):
        candidate = _unmeasured_candidate(item, _dated(stamp, item))
        if candidate is None:
            skipped += 1
        else:
            not_measured[candidate.session] = candidate
    return [*measured.values(), *not_measured.values()], skipped


def _classify(
    read: LedgerRead, candidates: list[_Candidate], slug: str, tally: _Tally
) -> None:
    """Sort the candidates into the append classes, against what the ledger holds now.

    A (session, slug) the ledger already has a measured record for is `already present`: the new
    record supersedes it (readers take the newest), and nothing is rewritten. `candidates` holds
    each session once (`_candidates`)."""
    present = {
        session
        for (session, recorded_slug) in newest_session_records(read.records)
        if recorded_slug == slug
    }
    for candidate in candidates:
        if not candidate.measured:
            tally.not_measured += 1
            continue
        if candidate.session in present:
            tally.already_present += 1
        else:
            tally.appended += 1
        tally.measured += 1
        tally.uncounted += candidate.uncounted
        tally.unmapped += candidate.unmapped


def _append_lines(tally: _Tally, skipped: int, unused: str) -> list[str]:
    lines = [
        f"usage: appended {tally.appended}, already present {tally.already_present}, "
        f"not measured {tally.not_measured}{unused}",
        f"usage: sessions measured {tally.measured}, not measured {tally.not_measured}; "
        f"records not counted {tally.uncounted}; names unmapped {tally.unmapped}",
    ]
    if skipped:
        lines.append(
            f"usage: skipped {skipped} aggregate entr{'y' if skipped == 1 else 'ies'} that "
            "cannot be recorded (no kitUsage, no usable session id, a kitUsage of an "
            "unknown shape, or one the ledger's gate refuses)"
        )
    return lines


def _unusable_reason(data: dict[str, object]) -> str:
    """Why an aggregate with no `kitUsage` and no unmeasured item cannot be recorded: it holds no
    session at all (the schema of an extractor that counts kit usage, nothing to count), or an
    older extractor wrote it."""
    version = data.get(_SCHEMA_VERSION)
    if (
        type(version) is int
        and version >= _KIT_USAGE_SCHEMA
        and not _items(data, _SESSIONS)
    ):
        return _NO_SESSION
    return _NO_KIT_USAGE


def _append(aggregate: str, project: str, slug: str, event: str) -> list[str]:
    for flag, raw in (("--project", project), ("--aggregate", aggregate)):
        refusal = _relative_path_refusal(flag, raw)
        if refusal is not None:
            return refusal
    try:
        folder = _project_folder(project, usage_project)
    except CouldNotMeasure as problem:
        return _unresolved(problem)
    if folder is None:
        return _no_folder(project)
    if not slug_is_valid(slug):
        # The refused value is never echoed: only its length.
        return [
            f"{NOT_RECORDED}--slug of {len(slug)} characters is not a task slug "
            f"({_SLUG_RULE})"
        ]
    data, reason = _read_aggregate(Path(aggregate))
    if data is None:
        return [f"{NOT_RECORDED}{reason}"]
    if not _holds_kit_usage(data) and not _items(data, _UNMEASURED):
        return [f"{NOT_RECORDED}{_unusable_reason(data)}"]
    today, at = _clock()
    candidates, skipped = _candidates(
        data, _Stamp(slug=slug, event=event, date=today, at=at)
    )
    if not candidates:
        return [
            f"{NOT_RECORDED}the aggregate holds no session that can be recorded "
            f"({skipped} entr{'y' if skipped == 1 else 'ies'} skipped)"
        ]
    tally = _Tally()

    def decide(read: LedgerRead) -> Sequence[LedgerRecord]:
        _classify(read, candidates, slug, tally)
        return [candidate.record for candidate in candidates]

    try:
        outcome = append_records(folder, decide)
    except (ValueError, RecursionError) as error:
        return _writer_refused(error)
    if outcome.status is not AppendStatus.WRITTEN:
        return _refused(outcome)
    return _append_lines(tally, skipped, outcome.unused)


def _shared(
    project: str, event: str, project_of: Callable[[Path], Path | None] = kit_project
) -> list[str]:
    """The share's lines at the end of a run at `project`, whatever the run's own outcome
    (`usage_share`), from the folder the run records in (`_project_folder`): none when
    `--project` is not an absolute folder or that folder could not be resolved, since that run
    records nothing, and none when no folder opts in."""
    if _relative_path_refusal("--project", project) is not None:
        return []
    try:
        folder = _project_folder(project, project_of)
    except (OSError, CouldNotMeasure):
        return []
    return [] if folder is None else share_lines(folder, [folder], event)


def append_usage(*, aggregate: str, project: str, slug: str, event: str) -> list[str]:
    """The lines `usage append` prints, then the share's. A reading or writing failure is a
    printed reason, never an exception: the step this runs in goes on."""
    try:
        lines = _append(aggregate, project, slug, event)
    except OSError as error:
        lines = [f"{NOT_RECORDED}{_short(error)}"]
    return [*lines, *_shared(project, event, usage_project)]


# --- usage lessons ------------------------------------------------------------------------------

# The learnings store: one file per task beside the legacy buffer, `.ai/learnings.md`.
LEARNINGS_STORE_RELATIVE_PATH = (".ai", "learnings")
_STORE_FILE_SUFFIX = ".md"
# The store's README says what the store is; its example headings are no lessons.
_STORE_README = "README.md"
_BUFFER_NOT_UTF_8 = "the learnings buffer is not valid UTF-8"
_STORE_FILE_NOT_UTF_8 = "a learnings store file is not valid UTF-8"


@dataclass(frozen=True)
class LearningsRead:
    """What `read_learnings` found in one folder: whether the legacy buffer or anything at the
    store's path is there at all (`found`), the entries of every file it could read, in the
    listing's order, how many sources it could not read, and the reason of the first file whose
    bytes are not UTF-8 (else "")."""

    found: bool
    entries: tuple[LearningEntry, ...]
    unreadable: int
    not_utf_8: str


def _store_listing(folder: Path) -> tuple[list[Path], bool, int]:
    """The store's files, sorted by name: every `*.md` directly in `<folder>/.ai/learnings/` but
    `README.md`, a `*.md` in a subfolder being no store file. Then whether anything stands
    at the store's path, and 1 when it is no folder that can be listed (a file where the folder
    belongs, a link that names nothing, or a folder this user may not list: a store that cannot
    be read, never no store), else 0."""
    store = folder.joinpath(*LEARNINGS_STORE_RELATIVE_PATH)
    try:
        # Listed with iterdir, not glob: glob swallows a listing it may not read.
        names = sorted(child.name for child in store.iterdir())
    except FileNotFoundError:
        # A link that names nothing is there for `lstat`, and listing through it fails.
        return ([], True, 1) if store.is_symlink() else ([], False, 0)
    except OSError:
        return [], True, 1
    files = [
        store / name
        for name in names
        if name.endswith(_STORE_FILE_SUFFIX) and name != _STORE_README
    ]
    return files, True, 0


def read_learnings(folder: Path) -> LearningsRead:
    """Every lesson of `folder`, read in the one order every reader of the store lists its files
    in: `.ai/learnings.md` if present, then the store's files (`_store_listing`), each file's
    entries as `parse_learning_entries` reads them. A file is read in the store's one line
    model, the lint's: one leading byte order mark dropped, a CRLF and a lone CR each the end
    of a line, then lines split on the newline alone. A file that cannot be read (an `OSError`,
    a folder or a FIFO where the file belongs or a link that names nothing among them) adds no
    entry and is counted, as is a store that cannot be listed; a file whose bytes are not UTF-8 adds no
    entry and gives `not_utf_8`, the reason `usage lessons` refuses with, as for the buffer
    before the store.

    `parse_learning_entries` keeps three rules of its own beside the lint's entry (a `### [`
    heading outside a fence), because a lesson record is keyed by its date and heading
    (`entry_key`): it reads no entry whose title has no real `[YYYY-MM-DD]` date, or no text
    after the date and whitespace (text glued to its `]` is none), and none above its file's first `## `
    heading. `usage lessons` then records one date and heading once, whichever files hold it:
    the fourth rule."""
    files, found, unreadable = _store_listing(folder)
    buffer = folder.joinpath(*LEARNINGS_RELATIVE_PATH)
    entries: list[LearningEntry] = []
    not_utf_8 = ""
    sources = [(buffer, _BUFFER_NOT_UTF_8)]
    sources.extend((path, _STORE_FILE_NOT_UTF_8) for path in files)
    for path, reason in sources:
        try:
            require_regular_file(path)
            text = path.read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            # No legacy buffer is a project without one, but a link at its path that names
            # nothing is a buffer that cannot be read. A store file listed and gone before it
            # was read (a drain deleted it, a dangling link) could not be read.
            if path != buffer or path.is_symlink():
                unreadable += 1
                found = True
            continue
        except UnicodeDecodeError:
            not_utf_8 = not_utf_8 or reason
        except OSError:
            unreadable += 1
        else:
            entries.extend(parse_learning_entries(text))
        found = True
    return LearningsRead(found, tuple(entries), unreadable, not_utf_8)


def _handoff_slugs(folder: Path) -> tuple[set[str], int]:
    """The value of every `Task:` line of `<folder>/.ai/handoffs/*.md` that is a task's slug, and
    how many sources (a note, or the folder's listing) could not be read: each is skipped."""
    handoffs = folder.joinpath(*HANDOFFS_RELATIVE_PATH)
    slugs: set[str] = set()
    unreadable = 0
    try:
        # Listed with iterdir, not glob: glob swallows a listing it may not read.
        listing = handoffs.iterdir() if handoffs.is_dir() else ()
        notes = sorted(note for note in listing if note.match("*.md"))
    except OSError:
        return slugs, 1
    for note in notes:
        try:
            if not note.is_file():
                continue
            # `utf-8-sig`: a note saved with a byte order mark keeps its first line, as the
            # sweep's `handoff_attribution` reads it.
            text = note.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            unreadable += 1
            continue
        for line in text.splitlines():
            if line.startswith(_TASK_LINE):
                value = line[len(_TASK_LINE) :].strip()
                if slug_is_valid(value):
                    slugs.add(value)
    return slugs, unreadable


def _ledger_slugs(folder: Path) -> tuple[set[str], int]:
    """The slug of every `session` record of `<folder>`'s ledger that is a task's slug, and 1
    when the ledger could not be read (that source is skipped), else 0."""
    slugs: set[str] = set()
    try:
        records = read_ledger(folder).records
    except OSError:
        return slugs, 1
    for record in records:
        slug = record.get("slug")
        if (
            record.get("type") == SESSION_TYPE
            and isinstance(slug, str)
            and slug_is_valid(slug)
        ):
            slugs.add(slug)
    return slugs, 0


def _source_folders(project: Path) -> tuple[list[Path], int]:
    """`project` and each folder directly inside it that holds an `.ai/` folder (a workspace
    holds repositories), and how many folders could not be listed or tested."""
    folders = [project]
    unreadable = 0
    try:
        children = sorted(project.iterdir())
    except OSError:
        return folders, 1
    for child in children:
        try:
            if child.is_dir() and child.joinpath(".ai").is_dir():
                folders.append(child)
        except OSError:
            unreadable += 1
    return folders, unreadable


def _known_slugs(project: Path) -> tuple[set[str], int]:
    """The slugs a lesson's Context may name: the two sources of each of `_source_folders`, and
    how many sources could not be read. An unreadable source is skipped and counted, never named."""
    folders, unreadable = _source_folders(project)
    known: set[str] = set()
    for folder in folders:
        ledger, ledger_unreadable = _ledger_slugs(folder)
        handoffs, handoffs_unreadable = _handoff_slugs(folder)
        known |= ledger | handoffs
        unreadable += ledger_unreadable + handoffs_unreadable
    return known, unreadable


def _lesson_lines(
    recorded: int, already: int, skipped: int, unreadable: int, unused: str = ""
) -> list[str]:
    lines = [f"usage lessons: recorded {recorded}, already recorded {already}{unused}"]
    if skipped:
        lines.append(
            f"usage lessons: skipped {skipped} entr{'y' if skipped == 1 else 'ies'} "
            "that cannot be recorded (an Entity or Home the ledger does not take)"
        )
    if unreadable:
        lines.append(f"usage lessons: skipped {unreadable} unreadable source(s)")
    return lines


def _lessons(project: str) -> list[str]:
    refusal = _relative_path_refusal("--project", project)
    if refusal is not None:
        return refusal
    try:
        folder = _project_folder(project)
    except CouldNotMeasure as problem:
        return _unresolved(problem)
    if folder is None:
        return _no_folder(project)
    # The legacy buffer, then the store's files: a source it cannot read is counted with the
    # slug sources below, never dropped in silence.
    learnings = read_learnings(folder)
    if not learnings.found:
        return ["usage lessons: no learnings buffer or store"]
    if learnings.not_utf_8:
        return [f"{NOT_RECORDED}{learnings.not_utf_8}"]
    entries = learnings.entries
    if not entries:
        return _lesson_lines(0, 0, 0, learnings.unreadable)
    try:
        registry: Registry = load_manifest().registry
    except (ManifestError, tomllib.TOMLDecodeError) as error:
        return [f"{NOT_RECORDED}the registry could not be read: {_short(error)}"]
    known, unreadable = _known_slugs(folder)
    unreadable += learnings.unreadable
    _, at = _clock()
    recorded = 0
    already = 0
    skipped = 0

    def decide(read: LedgerRead) -> Sequence[LedgerRecord]:
        nonlocal recorded, already, skipped
        held: set[str] = set()
        for record in read.records:
            held_key = record.get("key")
            if record.get("type") == LESSON_TYPE and isinstance(held_key, str):
                held.add(held_key)
        already = 0
        skipped = 0
        new: list[LedgerRecord] = []
        for entry in entries:
            # The key is the entry's date and heading only, never the file that holds it: an
            # entry recorded from the legacy buffer is already recorded when a store file holds
            # the same date and heading, and ledgers keep the keys they hold.
            key = entry_key(entry.date, entry.heading)
            if key in held:
                already += 1
                continue
            record = _gated(partial(lesson_record, entry, registry, known, at))
            if record is None:
                skipped += 1
                continue
            # Two entries of one key: the first recorded is the only one.
            held.add(key)
            new.append(record)
        recorded = len(new)
        return new

    try:
        outcome = append_records(folder, decide)
    except (ValueError, RecursionError) as error:
        return _writer_refused(error)
    if outcome.status not in (AppendStatus.WRITTEN, AppendStatus.NOTHING_TO_WRITE):
        return _refused(outcome)
    return _lesson_lines(recorded, already, skipped, unreadable, outcome.unused)


def record_lessons(*, project: str) -> list[str]:
    """The lines `usage lessons` prints, then the share's. A failure is a printed reason, never
    an exception."""
    try:
        lines = _lessons(project)
    except (ManifestError, OSError) as error:
        lines = [f"{NOT_RECORDED}{_short(error)}"]
    return [*lines, *_shared(project, LESSONS_EVENT)]
