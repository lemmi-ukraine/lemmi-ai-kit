"""The `usage` subcommands: `usage append` and `usage lessons`.

task-learnings runs both inside its own step (at a hand-off, at a task's close, after it appended
its lessons), so neither may stop that step. Each function here returns the lines to print and
never raises for what a run can meet: a missing or older aggregate, a slug that is no slug, a
ledger git would track, a malformed ledger line, a held lock, an unreadable file or registry. Each
of those prints `usage not recorded: <reason>` and writes nothing, and the command exits 0
whatever the outcome; only a usage error (argparse) and a defect of the kit exit 2.

The ledger module (`usage_ledger`) is the only writer. This module reads the aggregate the
extractor wrote, builds the records, and lets `append_records` decide what is new under its lock.

`usage append` records one `session` record per `sessions[]` entry that has a `kitUsage`, and one
`measured: false` record per item of the aggregate's `unmeasured` list. It prints how many of the
records are new (appended), supersede a measured record of the same (session, slug) (already
present) and are not measured, then the denominators. An entry that cannot become a record (no
`kitUsage`, no usable session id, a `kitUsage` of an unknown shape) is counted on a line of its
own, never as 0.

`usage lessons` records each learnings-buffer entry whose key the ledger does not hold.
"""

from __future__ import annotations

import json
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn, cast

from lemmi_ai_kit import __version__
from lemmi_ai_kit.manifest import ManifestError, Registry, load_manifest
from lemmi_ai_kit.usage_ledger import (
    IGNORE_LINE,
    LESSON_TYPE,
    SESSION_TYPE,
    AppendOutcome,
    AppendStatus,
    LedgerRead,
    LedgerRecord,
    RecordError,
    append_records,
    entry_key,
    lesson_record,
    newest_session_records,
    parse_learning_entries,
    read_ledger,
    session_record,
    slug_is_valid,
)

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
_SHORT_REASON = 200

_SESSIONS = "sessions"
_UNMEASURED = "unmeasured"
_SESSION_ID = "sessionId"
_KIT_USAGE = "kitUsage"
_CC_VERSIONS = "ccVersions"
_NOT_COUNTED = "notCounted"
_UNKNOWN_TYPES = "unknownTypes"
_UNMAPPED_NAMES = "unmappedNames"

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


def _refused(outcome: AppendOutcome, project: Path) -> list[str]:
    """What a run prints when `append_records` wrote nothing for a reason: the reason, and for a
    ledger git would track the line to add and the file to add it to (UC-02 E5)."""
    lines = [f"{NOT_RECORDED}{outcome.reason}"]
    if outcome.status is AppendStatus.REFUSED_TRACKABLE:
        lines.append(
            f"usage: to record usage here, add the line '{IGNORE_LINE}' to "
            f"{project / '.gitignore'}"
        )
    return lines


def _project_folder(raw: str) -> Path | None:
    """The folder `--project` names, or None when it is no folder."""
    folder = Path(raw).resolve()
    return folder if folder.is_dir() else None


def _no_folder(raw: str) -> list[str]:
    return [f"{NOT_RECORDED}--project is not a folder: {Path(raw).resolve()}"]


# --- usage append -------------------------------------------------------------------------------


def _reject_constant(name: str) -> NoReturn:
    """`NaN` and `Infinity` are not JSON; Python's parser reads them unless told not to."""
    raise ValueError(name)


def _read_aggregate(path: Path) -> tuple[dict[str, object] | None, str]:
    """The aggregate's top-level object, or None and the reason it cannot be used."""
    try:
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
    """What every record of one run shares."""

    slug: str
    event: str
    date: str
    at: str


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
    try:
        record = session_record(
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
    except RecordError:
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
    try:
        record = session_record(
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
    except RecordError:
        return None
    return _Candidate(record, session, False, 0, 0)


def _holds_kit_usage(aggregate: dict[str, object]) -> bool:
    """Some `sessions[]` entry carries a `kitUsage` key: the aggregate is from an extractor that
    counts kit usage, whether or not every entry can be recorded."""
    return any(
        isinstance(entry, dict) and _KIT_USAGE in cast(dict[str, object], entry)
        for entry in _items(aggregate, _SESSIONS)
    )


def _candidates(
    aggregate: dict[str, object], stamp: _Stamp
) -> tuple[list[_Candidate], int]:
    """The records the aggregate yields, measured sessions first, and how many of its entries
    could not become one."""
    found: list[_Candidate] = []
    skipped = 0
    for entry in _items(aggregate, _SESSIONS):
        candidate = _measured_candidate(entry, stamp)
        if candidate is None:
            skipped += 1
        else:
            found.append(candidate)
    for item in _items(aggregate, _UNMEASURED):
        candidate = _unmeasured_candidate(item, stamp)
        if candidate is None:
            skipped += 1
        else:
            found.append(candidate)
    return found, skipped


def _classify(
    read: LedgerRead, candidates: list[_Candidate], slug: str, tally: _Tally
) -> None:
    """Sort the candidates into the classes of UC-02 step 6, against what the ledger holds now.

    A (session, slug) the ledger already has a measured record for is `already present`: the new
    record supersedes it (readers take the newest), and nothing is rewritten. A session twice in
    one aggregate is new once and already present after."""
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
            present.add(candidate.session)
        tally.measured += 1
        tally.uncounted += candidate.uncounted
        tally.unmapped += candidate.unmapped


def _append_lines(tally: _Tally, skipped: int) -> list[str]:
    lines = [
        f"usage: appended {tally.appended}, already present {tally.already_present}, "
        f"not measured {tally.not_measured}",
        f"usage: sessions measured {tally.measured}, not measured {tally.not_measured}; "
        f"records not counted {tally.uncounted}; names unmapped {tally.unmapped}",
    ]
    if skipped:
        lines.append(
            f"usage: skipped {skipped} aggregate entr{'y' if skipped == 1 else 'ies'} that "
            "cannot be recorded (no kitUsage, no usable session id, or a kitUsage of an "
            "unknown shape)"
        )
    return lines


def _append(aggregate: str, project: str, slug: str, event: str) -> list[str]:
    folder = _project_folder(project)
    if folder is None:
        return _no_folder(project)
    if not slug_is_valid(slug):
        # The refused value is never echoed: only its length (NFR-02 b).
        return [
            f"{NOT_RECORDED}--slug of {len(slug)} characters is not a task slug "
            f"({_SLUG_RULE})"
        ]
    path = Path(aggregate)
    data, reason = _read_aggregate(path if path.is_absolute() else folder / path)
    if data is None:
        return [f"{NOT_RECORDED}{reason}"]
    if not _holds_kit_usage(data) and not _items(data, _UNMEASURED):
        return [f"{NOT_RECORDED}{_NO_KIT_USAGE}"]
    date, at = _clock()
    candidates, skipped = _candidates(
        data, _Stamp(slug=slug, event=event, date=date, at=at)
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

    outcome = append_records(folder, decide)
    if outcome.status is not AppendStatus.WRITTEN:
        return _refused(outcome, folder)
    return _append_lines(tally, skipped)


def append_usage(*, aggregate: str, project: str, slug: str, event: str) -> list[str]:
    """The lines `usage append` prints. A reading or writing failure is a printed reason, never
    an exception: the step this runs in goes on."""
    try:
        return _append(aggregate, project, slug, event)
    except OSError as error:
        return [f"{NOT_RECORDED}{_short(error)}"]


# --- usage lessons ------------------------------------------------------------------------------


def _handoff_slugs(folder: Path) -> set[str]:
    """The value of every `Task:` line of `<folder>/.ai/handoffs/*.md` that is a task's slug."""
    handoffs = folder.joinpath(*HANDOFFS_RELATIVE_PATH)
    slugs: set[str] = set()
    if not handoffs.is_dir():
        return slugs
    for note in sorted(handoffs.glob("*.md")):
        if not note.is_file():
            continue
        for line in note.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith(_TASK_LINE):
                value = line[len(_TASK_LINE) :].strip()
                if slug_is_valid(value):
                    slugs.add(value)
    return slugs


def _ledger_slugs(folder: Path) -> set[str]:
    """The slug of every `session` record of `<folder>`'s ledger that is a task's slug."""
    slugs: set[str] = set()
    for record in read_ledger(folder).records:
        slug = record.get("slug")
        if (
            record.get("type") == SESSION_TYPE
            and isinstance(slug, str)
            and slug_is_valid(slug)
        ):
            slugs.add(slug)
    return slugs


def _known_slugs(project: Path) -> set[str]:
    """The slugs a lesson's Context may name: the two sources of `project`, and of each folder
    directly inside it that holds an `.ai/` folder (a workspace holds repositories, D-09)."""
    folders = [project]
    folders.extend(
        child
        for child in sorted(project.iterdir())
        if child.is_dir() and child.joinpath(".ai").is_dir()
    )
    known: set[str] = set()
    for folder in folders:
        known |= _ledger_slugs(folder) | _handoff_slugs(folder)
    return known


def _lessons(project: str) -> list[str]:
    folder = _project_folder(project)
    if folder is None:
        return _no_folder(project)
    buffer = folder.joinpath(*LEARNINGS_RELATIVE_PATH)
    try:
        text = buffer.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ["usage lessons: no learnings buffer"]
    except UnicodeDecodeError:
        return [f"{NOT_RECORDED}the learnings buffer is not valid UTF-8"]
    entries = parse_learning_entries(text)
    if not entries:
        return ["usage lessons: recorded 0, already recorded 0"]
    try:
        registry: Registry = load_manifest().registry
    except (ManifestError, tomllib.TOMLDecodeError) as error:
        return [f"{NOT_RECORDED}the registry could not be read: {_short(error)}"]
    known = _known_slugs(folder)
    _, at = _clock()
    recorded = 0
    already = 0

    def decide(read: LedgerRead) -> Sequence[LedgerRecord]:
        nonlocal recorded, already
        held: set[str] = set()
        for record in read.records:
            held_key = record.get("key")
            if record.get("type") == LESSON_TYPE and isinstance(held_key, str):
                held.add(held_key)
        already = 0
        new: list[LedgerRecord] = []
        for entry in entries:
            key = entry_key(entry.date, entry.heading)
            if key in held:
                already += 1
                continue
            held.add(
                key
            )  # two entries of one key: the first is recorded, the second is not
            new.append(lesson_record(entry, registry, known, at))
        recorded = len(new)
        return new

    outcome = append_records(folder, decide)
    if outcome.status not in (AppendStatus.WRITTEN, AppendStatus.NOTHING_TO_WRITE):
        return _refused(outcome, folder)
    return [f"usage lessons: recorded {recorded}, already recorded {already}"]


def record_lessons(*, project: str) -> list[str]:
    """The lines `usage lessons` prints. A failure is a printed reason, never an exception."""
    try:
        return _lessons(project)
    except (ManifestError, OSError) as error:
        return [f"{NOT_RECORDED}{_short(error)}"]
