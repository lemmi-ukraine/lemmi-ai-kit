"""`usage sweep`: record the sessions of a window that no hand-off or close recorded (the
sweep's four steps).

session-retrospective runs it every two weeks, before `usage table`. The folders are `--project`
and each directory directly inside it that holds a `.git` entry. Per folder it runs the
session extractor over the window on that folder's own session store, then appends to the ledger
of the folder's kit project (`sweep_place`: a team's service writes in its team project and gains
no `.ai/`, and a repository no team map lists keeps its records in itself), under the ledger's lock, one `sweep` record per (session, slug) for each session the
ledger still holds no measured record of: the slugs are the `Task:` values of every hand-off,
in any of the folders, whose `Sessions:` line names the session, and a session no hand-off
names goes under `unattributed`. A listed session the extractor could not measure gets one `measured: false`
record under `unattributed`.

A folder with no session store of its own is named and skipped. An extractor that fails or runs
past its time, or an aggregate whose `generatedFor` window is not the sweep's, marks that folder
not measured, with the reason, and nothing is appended for it; so does a kit project that cannot
be measured, for which the extractor is not run and no status is written, and so does a folder
whose output folder an earlier folder of the run took. Every outcome is a
printed line and the command exits 0: only a usage error exits 2. Nothing printed holds text
from a session or a path: slugs, folder labels, counts and dates only.

After each folder's run, swept, skipped or failed alike, the sweep writes that folder's
`status.json` beside its extractor output, in `.ai/tmp/usage-sweep/` of its kit project (under
`folders/<folder name>/` there when the kit project is another folder): the window, the state
and a reason from `StatusReason`.
`usage table` reads it to tell a day the sweep covered from one it did not. What the extractor took
out of the sessions has no other reader, so it goes with the folder's run, also when that run is
interrupted (`_forget_words`): the text is deleted, and the aggregate, which quotes people too, is cut
to its window and the start of each session, all that `usage table` reads of it.

After its last folder, the sweep shares every ledger its folders' records went to, each into its
folder's team repository when one opts in (`usage_share`); its `usage share:`
lines come last.

A sweep record's `date` is the day the session belongs to (`session_own_day`: its last day,
else its first, else the day of the run), as `usage append` dates it, raised to `--since` when it
is earlier. A session whose own timestamps put that day after `--until` still ran after the
window: the sweep records nothing for it and, unless the ledger already holds a measured record
of it, counts it on a line of its own. A session with no measured record yet is recorded by the
next window's sweep or by its task's close; one a hand-off measured keeps that record until the
close updates it, since a sweep skips a session that has a measured record. A session with no
timestamp has the run's day, kept within the window. A record's `at` is one reading of the
clock for the run.
"""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import cast

from lemmi_ai_kit import checks, whole_file
from lemmi_ai_kit.spec_tables import CouldNotMeasure
from lemmi_ai_kit.usage_commands import (
    _START_TIME,  # pyright: ignore[reportPrivateUsage]
    HANDOFFS_RELATIVE_PATH,
    NOT_RECORDED,
    _Candidate,  # pyright: ignore[reportPrivateUsage]
    _clock,  # pyright: ignore[reportPrivateUsage]
    _holds_kit_usage,  # pyright: ignore[reportPrivateUsage]
    _items,  # pyright: ignore[reportPrivateUsage]
    _measured_candidate,  # pyright: ignore[reportPrivateUsage]
    _read_aggregate,  # pyright: ignore[reportPrivateUsage]
    _refused,  # pyright: ignore[reportPrivateUsage]
    _relative_path_refusal,  # pyright: ignore[reportPrivateUsage]
    _short,  # pyright: ignore[reportPrivateUsage]
    _Stamp,  # pyright: ignore[reportPrivateUsage]
    _unmeasured_candidate,  # pyright: ignore[reportPrivateUsage]
    _writer_refused,  # pyright: ignore[reportPrivateUsage]
    session_own_day,
    session_timestamp_day,
)
from lemmi_ai_kit.usage_ledger import (
    UNATTRIBUTED,
    AppendStatus,
    LedgerRead,
    LedgerRecord,
    append_records,
    read_ledger,
    require_regular_file,
    sessions_with_measured_record,
    slug_is_valid,
)
from lemmi_ai_kit.usage_share import SWEEP_EVENT, share_lines
from lemmi_ai_kit.whole_file import remove_held, swap_in
from lemmi_ai_kit.workspace import kit_project, usage_project

# The extractor ships in Core's payload beside this package: the plugin root holds `src/`, this
# package's parent, and `skills/`, in a checkout (`plugins/core/`) and in an installed plugin alike.
EXTRACTOR = (
    Path(__file__).resolve().parents[2]
    / "skills"
    / "task-learnings"
    / "scripts"
    / "extract_sessions.py"
)
EXTRACTOR_TIMEOUT_SECONDS = 600.0
# Passed relative and run with `cwd=<folder>`: the extractor refuses an output path that starts
# with /tmp, and a path relative to the CLI's own working folder would land in the plugin. The
# extractor resolves a relative output under the folder's kit project, where `sweep_place` puts it.
SWEEP_OUTPUT = ".ai/tmp/usage-sweep/"
AGGREGATE_NAME = "aggregate.json"
STATUS_NAME = "status.json"
# The extractor's folder of extracted text, beside the aggregate: every session's own words.
EXTRACTS_NAME = "sessions"
# What the extractor says when the folder has no session store of its own (`_derive_session_dir`
# raises SystemExit with it): the one refusal that is a skip, not a failure. The marker decides,
# whatever the non-zero exit code.
NO_STORE_MARKER = "could not derive the Claude session dir"

PREFIX = "usage sweep: "
_TASK_KEY = "Task"
_SESSIONS_KEY = "Sessions"
_ID_SEPARATORS = re.compile(r"[\s,]+")
_SESSION_ID = "sessionId"
_KIT_USAGE = "kitUsage"
_SESSIONS = "sessions"
_UNMEASURED = "unmeasured"
# The aggregate's `generatedFor` object and the two keys of the window it holds.
_GENERATED_FOR = "generatedFor"
_SINCE = "since"
_UNTIL = "until"


# --- folders and hand-offs ----------------------------------------------------------------------


def usage_folders(project: Path) -> list[Path]:
    """`project`, then each directory directly inside it that holds a `.git` entry, by name.

    A child that is a symbolic link is skipped: it can point at a repository outside `project`,
    whose ledger the sweep would then write to."""
    children = sorted(
        child
        for child in project.iterdir()
        if not child.is_symlink() and child.is_dir() and os.path.lexists(child / ".git")
    )
    return [project, *children]


def folder_label(folder: Path, project: Path) -> str:
    """`.` for the project itself, else the repository's directory name: never a full path."""
    return "." if folder == project else folder.name


@dataclass(frozen=True)
class SweepPlace:
    """Where one folder's sweep writes: its kit project; the folder of the extractor output and
    the status file, under the kit project; the folder whose ledger takes the records, the kit
    project unless `workspace.usage_project` keeps them in the folder's own repository; and that
    ledger folder's label (the folder's own when it is the folder, else its name)."""

    kit: Path
    output: Path
    ledger: Path
    ledger_label: str


# The folder, in a kit project's sweep output, of the outputs of the folders whose kit project it
# is: a name neither the extractor nor the sweep writes there (`sessions/`, `aggregate.json`,
# `interaction-digest.md`, `status.json`), so no folder's name meets the project's own output.
FOLDERS_OUTPUT = "folders"


def sweep_place(folder: Path, label: str) -> SweepPlace:
    """`folder`'s kit project (`workspace.kit_project`, the folder itself when no folder from it
    up holds `.ai/` or `.git`) and its output folder there: `.ai/tmp/usage-sweep/` when the kit
    project is the folder, `label` being the folder's label; else
    `.ai/tmp/usage-sweep/folders/<folder name>/`, named by the folder's own name whatever its
    label (a `--project` folder's `.` names no folder), so that a service of a team gains no
    `.ai/`, every sweep of one folder writes in one place, and no folder's output meets its kit
    project's own. `usage table` reads a folder's output and status here too. The records of a
    repository no team map lists stay in it (`workspace.usage_project`), wherever its output
    lies. Could not measure as `kit_project`."""
    kit = kit_project(folder) or folder
    ledger = usage_project(folder) or folder
    output = kit / SWEEP_OUTPUT
    if kit != folder:
        output = output / FOLDERS_OUTPUT / folder.name
    return SweepPlace(kit, output, ledger, label if ledger == folder else ledger.name)


@dataclass(frozen=True)
class HandoffLines:
    """A hand-off's `Task:` value (None when absent or written twice) and its session ids."""

    task: str | None
    sessions: tuple[str, ...]


def read_handoff(text: str) -> HandoffLines:
    """The `Task:` value and the ids of the `Sessions:` line of a hand-off's header block.

    The two lines are read as the hand-off lint reads them (`checks.parse_handoff_ledger`, which
    the extractor's `read_handoff_ledger` mirrors): a line inside a comment or a fence, or below
    the first `## ` heading, is no line, and a line written twice is none. The ids are separated
    by commas and/or whitespace, each kept once, in order.
    """
    values = checks.parse_handoff_ledger(text)
    sessions = values.get(_SESSIONS_KEY)
    ids = (
        ()
        if sessions is None
        else tuple(dict.fromkeys(i for i in _ID_SEPARATORS.split(sessions) if i))
    )
    return HandoffLines(values.get(_TASK_KEY), ids)


@dataclass
class Attribution:
    """The task slugs each session id is named under, from every hand-off of the folders, and
    what could not be used: the lengths of `Task:` values that are no slug, unreadable notes."""

    slugs: dict[str, set[str]] = field(default_factory=lambda: {})
    refused_lengths: list[int] = field(default_factory=lambda: [])
    unreadable: int = 0


def handoff_attribution(folders: Sequence[Path]) -> Attribution:
    """Read `<folder>/.ai/handoffs/*.md` of every folder. A `Task:` value that fails the slug
    rule is skipped as if the hand-off named no task; only its length is kept. A hand-offs folder
    that cannot be listed is skipped and counted as unreadable, as a note that cannot be read is."""
    found = Attribution()
    for folder in folders:
        notes = folder.joinpath(*HANDOFFS_RELATIVE_PATH)
        try:
            # Listed with iterdir, not glob: glob swallows a listing it may not read.
            listing = notes.iterdir() if notes.is_dir() else ()
            names = sorted(note for note in listing if note.match("*.md"))
        except OSError:
            found.unreadable += 1
            continue
        for note in names:
            try:
                require_regular_file(note)
                # `utf-8-sig`: a note saved with a byte order mark keeps its first line.
                lines = read_handoff(
                    note.read_text(encoding="utf-8-sig", errors="replace")
                )
            except OSError:
                found.unreadable += 1
                continue
            if lines.task is None:
                continue
            if not slug_is_valid(lines.task):
                found.refused_lengths.append(len(lines.task))
                continue
            for session in lines.sessions:
                found.slugs.setdefault(session, set()).add(lines.task)
    return found


# --- the extractor run --------------------------------------------------------------------------


class RunState(Enum):
    """How one folder's sweep ended: the `state` of its status file."""

    SWEPT = "swept"
    NO_STORE = "no_store"
    FAILED = "failed"


class StatusReason(Enum):
    """The `reason` of a folder's status file: the fixed list of phrases, never a message or a
    path, so that `usage table` prints only these words."""

    SWEPT = "swept"
    NO_STORE = "no session store"
    EXITED = "the extractor exited with an error"
    TIMED_OUT = "the extractor ran past its time limit"
    NOT_RUN = "the extractor could not be run"
    NO_OUTPUT = "the extractor left no usable output"
    LEDGER = "the ledger did not take the records"


@dataclass(frozen=True)
class ExtractorRun:
    state: RunState
    reason: str = ""
    cause: StatusReason = StatusReason.SWEPT


def os_reason(error: OSError) -> str:
    """An OS error as its description alone: `str(error)` names the file, a machine path."""
    return _short(error.strerror or type(error).__name__)


def run_extractor(
    folder: Path, place: SweepPlace, scope: Sequence[str], store: Path | None = None
) -> ExtractorRun:
    """Run the extractor over `scope` (a window, or one session) on `store`, `folder`'s own when
    none is given, its output in `place.output`, passed relative to the kit project, under which
    the extractor resolves it.

    A stale aggregate is removed first, so an older run's is never read as this one's, and so is
    a stale status, so that one this run cannot write is missing rather than an older run's. The
    reason of a failure is the exit code or the time limit, never the extractor's own text,
    which can quote a path or a session."""
    output = place.output
    try:
        remove_held(output / STATUS_NAME)
        remove_held(output / AGGREGATE_NAME)
        done = subprocess.run(
            [
                sys.executable,
                "-B",
                str(EXTRACTOR),
                *([] if store is None else [str(store)]),
                f"{output.relative_to(place.kit).as_posix()}/",
                *scope,
            ],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=EXTRACTOR_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return ExtractorRun(
            RunState.FAILED,
            f"the extractor did not finish within {EXTRACTOR_TIMEOUT_SECONDS:g} s",
            StatusReason.TIMED_OUT,
        )
    except OSError as error:
        return ExtractorRun(
            RunState.FAILED,
            f"the extractor could not be run: {os_reason(error)}",
            StatusReason.NOT_RUN,
        )
    if done.returncode == 0:
        return ExtractorRun(RunState.SWEPT)
    if NO_STORE_MARKER in done.stderr:
        return ExtractorRun(RunState.NO_STORE, cause=StatusReason.NO_STORE)
    return ExtractorRun(
        RunState.FAILED, f"the extractor exited {done.returncode}", StatusReason.EXITED
    )


def write_status(
    output: Path,
    since: datetime.date,
    until: datetime.date,
    state: RunState,
    cause: StatusReason,
) -> str | None:
    """Write a folder's status file whole in its output folder `output`: a temporary file, then
    a rename, so a reader never sees half of one. None when written, else the OS's reason."""
    status = {
        "since": since.isoformat(),
        "until": until.isoformat(),
        "state": state.value,
        "reason": cause.value,
    }
    temporary = output / f".{STATUS_NAME}.{os.getpid()}.tmp"
    try:
        output.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(status) + "\n", encoding="utf-8")
        swap_in(temporary, output / STATUS_NAME)
    except OSError as error:
        return os_reason(error)
    finally:
        # After a Ctrl-C in a pause of the swap too: the name holds the process id, so no later
        # run would remove the file.
        with contextlib.suppress(OSError):
            temporary.unlink(missing_ok=True)
    return None


def _dates_of(aggregate: dict[str, object]) -> dict[str, object]:
    """The three fields of an aggregate that `usage table` reads: the two days of its window and
    the start of each session."""
    generated = aggregate.get(_GENERATED_FOR)
    window = cast(dict[str, object], generated) if isinstance(generated, dict) else {}
    return {
        _GENERATED_FOR: {key: window.get(key) for key in (_SINCE, _UNTIL)},
        _SESSIONS: [
            {_START_TIME: cast(dict[str, object], entry).get(_START_TIME)}
            for entry in _items(aggregate, _SESSIONS)
            if isinstance(entry, dict)
        ],
    }


def _forget_words(output: Path) -> list[str]:
    """Leave no word of a session in a folder's sweep output, and name what could not be taken out.

    The extracted text goes. The aggregate stays with its dates alone, because its titles, commands,
    questions and errors are people's words too; one that cannot be read goes whole."""
    extracts, aggregate = output / EXTRACTS_NAME, output / AGGREGATE_NAME
    shutil.rmtree(extracts, ignore_errors=True)
    left = [f"{EXTRACTS_NAME}/"] if os.path.lexists(extracts) else []
    try:
        data, _ = _read_aggregate(aggregate)
        if data is None:
            aggregate.unlink(missing_ok=True)
        else:
            dates = json.dumps(_dates_of(data)) + "\n"
            whole_file.write_whole(aggregate, dates.encode())
    except OSError:
        if os.path.lexists(aggregate):
            left.append(AGGREGATE_NAME)
    return left


# --- the records --------------------------------------------------------------------------------


def session_day(
    entry: object, since: datetime.date, until: datetime.date, today: datetime.date
) -> str:
    """The `date` of a sweep record: the session's own day as `usage append` gives it (its last
    day, else its first, else the day of the run), raised to `--since` when it is earlier. Only
    the run's own day, for a session with no timestamp, is lowered to `--until`: a session whose
    timestamps put its day after `--until` is never offered (`_left_for_later`)."""
    day = session_own_day(entry, today)
    return min(max(day, since), until).isoformat()


def _left_for_later(entry: object, window: _Window, later: set[str]) -> bool:
    """Whether `entry`'s session still ran after `--until`: its own timestamps put its day after
    it. This sweep does not record it: with no record yet, the next window's sweep or its task's
    close does, dated by its last day; its id joins `later`. An entry with no usable session id
    is never left for later: it is counted as unusable."""
    day = session_timestamp_day(entry)
    session = _session_of(entry)
    if day is None or day <= window.until or not isinstance(session, str):
        return False
    later.add(session)
    return True


def _session_of(entry: object) -> object:
    """The `sessionId` of an aggregate entry or item, whatever it holds (None for no object)."""
    return (
        cast(dict[str, object], entry).get(_SESSION_ID)
        if isinstance(entry, dict)
        else None
    )


@dataclass(frozen=True)
class _Offer:
    """What the sweep may append for one session: its records, one per slug, and whether the
    session was measured (a `measured: false` record is the only record otherwise)."""

    session: str
    candidates: tuple[_Candidate, ...]
    measured: bool
    attributed: bool


@dataclass(frozen=True)
class _Window:
    since: datetime.date
    until: datetime.date
    today: datetime.date
    at: str


def _stamp(slug: str, day: str, window: _Window) -> _Stamp:
    return _Stamp(slug=slug, event="sweep", date=day, at=window.at)


def _measured_offer(
    entry: object, attribution: Attribution, window: _Window
) -> _Offer | None:
    """The records of one `sessions[]` entry with a usable `kitUsage`: one per slug."""
    fields = cast(dict[str, object], entry) if isinstance(entry, dict) else {}
    session = fields.get(_SESSION_ID)
    if not isinstance(session, str) or _KIT_USAGE not in fields:
        return None
    day = session_day(fields, window.since, window.until, window.today)
    slugs = sorted(attribution.slugs.get(session, ())) or [UNATTRIBUTED]
    candidates: list[_Candidate] = []
    for slug in slugs:
        candidate = _measured_candidate(fields, _stamp(slug, day, window))
        if candidate is None:
            return None
        candidates.append(candidate)
    return _Offer(session, tuple(candidates), True, slugs != [UNATTRIBUTED])


def _unmeasured_offer(item: object, window: _Window) -> _Offer | None:
    """The `measured: false` record of a session the run named and could not measure."""
    day = session_day(item, window.since, window.until, window.today)
    candidate = _unmeasured_candidate(item, _stamp(UNATTRIBUTED, day, window))
    if candidate is None:
        return None
    return _Offer(candidate.session, (candidate,), False, False)


def _offers(
    aggregate: dict[str, object], attribution: Attribution, window: _Window
) -> tuple[list[_Offer], int, set[str]]:
    """Every session the aggregate names, once, as offers, how many entries name no usable id,
    and the sessions left for a later window (`_left_for_later`).

    An entry whose `kitUsage` is missing or of an unknown shape is a session the run could not
    measure: it is offered as `measured: false`, as an `unmeasured` item is. A session named
    twice is kept by its last entry, as `usage append` keeps it, and a measured entry wins over a
    not-measured one, so that the figures count distinct sessions. A session left for later is
    offered by none of its entries or items."""
    measured: dict[str, _Offer] = {}
    not_measured: dict[str, _Offer] = {}
    unusable = 0
    later: set[str] = set()
    entries: list[_Offer | None] = [
        _measured_offer(entry, attribution, window) or _unmeasured_offer(entry, window)
        for entry in _items(aggregate, _SESSIONS)
        if not _left_for_later(entry, window, later)
    ]
    entries.extend(
        _unmeasured_offer(item, window)
        for item in _items(aggregate, _UNMEASURED)
        if not _left_for_later(item, window, later) and _session_of(item) not in later
    )
    for offer in entries:
        if offer is None:
            unusable += 1
        else:
            (measured if offer.measured else not_measured)[offer.session] = offer
    kept = [offer for session, offer in not_measured.items() if session not in measured]
    return [*measured.values(), *kept], unusable, later


@dataclass
class SweepTally:
    """The figures of one folder's line, or of the total line."""

    found: int = 0
    attributed: int = 0
    unattributed: int = 0
    covered: int = 0
    not_measured: int = 0
    uncounted: int = 0
    unmapped: int = 0
    unusable: int = 0

    def add(self, other: SweepTally) -> None:
        self.found += other.found
        self.attributed += other.attributed
        self.unattributed += other.unattributed
        self.covered += other.covered
        self.not_measured += other.not_measured
        self.uncounted += other.uncounted
        self.unmapped += other.unmapped
        self.unusable += other.unusable


def _unmeasured_held(read: LedgerRead) -> set[str]:
    """The sessions that already have a `measured: false` record under `unattributed`."""
    return {
        session
        for record in read.records
        if record.get("measured") is False
        and record.get("slug") == UNATTRIBUTED
        and isinstance(session := record.get("session"), str)
    }


def _decide(
    read: LedgerRead, offers: Sequence[_Offer], tally: SweepTally
) -> list[LedgerRecord]:
    """Under the lock: what the ledger read now still lacks.

    A session with a measured record under any slug is already covered: a close that landed
    while the extractor ran keeps the session out. One recorded under no task only
    (`usage_recorder` counts a session before a later hand-off can name it) is covered until a
    hand-off names it: then it gets its record under that task. A session with only
    `measured: false` records is still swept. A session the run could not measure gets its
    `measured: false` record once.
    """
    with_task = sessions_with_measured_record(
        record for record in read.records if record.get("slug") != UNATTRIBUTED
    )
    covered = sessions_with_measured_record(read.records) - {
        offer.session
        for offer in offers
        if offer.attributed and offer.session not in with_task
    }
    unmeasured = _unmeasured_held(read)
    records: list[LedgerRecord] = []
    for offer in offers:
        if offer.session in covered:
            tally.covered += 1
            continue
        if not offer.measured:
            tally.not_measured += 1
            if offer.session not in unmeasured:
                unmeasured.add(offer.session)
                records.extend(candidate.record for candidate in offer.candidates)
            continue
        covered.add(offer.session)
        records.extend(candidate.record for candidate in offer.candidates)
        written = len(offer.candidates)
        if offer.attributed:
            tally.attributed += written
        else:
            tally.unattributed += written
        tally.uncounted += offer.candidates[0].uncounted
        tally.unmapped += offer.candidates[0].unmapped
    return records


# --- one folder, and the whole sweep ------------------------------------------------------------


def _figures(tally: SweepTally) -> str:
    measured = tally.found - tally.not_measured
    return (
        f"sessions found {tally.found} (measured {measured}, not measured "
        f"{tally.not_measured}); appended {tally.attributed + tally.unattributed} record(s) "
        f"(attributed {tally.attributed}, unattributed {tally.unattributed}); already covered "
        f"{tally.covered}; records not counted {tally.uncounted}; names unmapped "
        f"{tally.unmapped}"
    )


@dataclass
class _Outcome:
    """One folder's state for the total line and its status file."""

    state: RunState
    tally: SweepTally
    lines: list[str]
    cause: StatusReason = StatusReason.SWEPT


def _without_paths(text: str, folder: Path, label: str) -> str:
    """The ledger's reason with `folder`'s path replaced by its label: the ledger names the files
    it could not write, and every one of them lies under `folder`."""
    return text.replace(str(folder), label)


def _of_window(aggregate: dict[str, object], window: _Window) -> bool:
    """The aggregate's `generatedFor` names this sweep's window: the `--since` and `--until` the
    extractor was given, as it writes them back."""
    generated = aggregate.get(_GENERATED_FOR)
    if not isinstance(generated, dict):
        return False
    fields = cast(dict[str, object], generated)
    return (
        fields.get(_SINCE) == window.since.isoformat()
        and fields.get(_UNTIL) == window.until.isoformat()
    )


def _record_folder(
    place: SweepPlace, label: str, attribution: Attribution, window: _Window
) -> _Outcome:
    """Read a folder's fresh aggregate and append what its ledger (`place.ledger`) lacks."""
    data, reason = _read_aggregate(place.output / AGGREGATE_NAME)
    if data is None:
        return _failed(label, reason, StatusReason.NO_OUTPUT)
    if not _of_window(data, window):
        # Two sweeps of one folder share its output folder: one with another window may have
        # written this aggregate after this run's extractor did.
        return _failed(
            label, "the aggregate is of another window", StatusReason.NO_OUTPUT
        )
    sessions = _items(data, _SESSIONS)
    if sessions and not _holds_kit_usage(data) and not _items(data, _UNMEASURED):
        return _failed(
            label, "the aggregate holds no sessions[].kitUsage", StatusReason.NO_OUTPUT
        )
    # Read once, without the lock, for the printed figure below and nothing else: a session left
    # for a later window that a hand-off or a close already measured is not waiting for anything.
    # The parser reads a line it cannot parse as malformed and never raises.
    try:
        recorded = sessions_with_measured_record(read_ledger(place.ledger).records)
    except OSError:
        recorded = set[str]()  # unreadable: none counts as recorded, as before the read
    offers, unusable, left = _offers(data, attribution, window)
    later = len(left - recorded)
    tally = SweepTally(found=len(offers), unusable=unusable)
    unused = ""
    if offers:  # with nothing to offer, the ledger is not touched at all
        try:
            outcome = append_records(
                place.ledger, lambda read: _decide(read, offers, tally)
            )
        except (ValueError, RecursionError) as error:
            # A record the ledger gate refuses is the sweep's own outcome, never an exit 2.
            lines = [f"{PREFIX}{label}: {line}" for line in _writer_refused(error)]
            return _Outcome(
                RunState.FAILED,
                SweepTally(found=len(offers)),
                lines,
                StatusReason.LEDGER,
            )
        if outcome.status not in (
            AppendStatus.WRITTEN,
            AppendStatus.NOTHING_TO_WRITE,
        ):
            lines = [
                f"{PREFIX}{label}: {_without_paths(line, place.ledger, place.ledger_label)}"
                for line in _refused(outcome)
            ]
            return _Outcome(
                RunState.FAILED,
                SweepTally(found=len(offers)),
                lines,
                StatusReason.LEDGER,
            )
        unused = outcome.unused
    lines = [f"{PREFIX}{label}: {_figures(tally)}{unused}"]
    if later:
        lines.append(
            f"{PREFIX}{label}: sessions that last past --until, left to the next window: "
            f"{later}"
        )
    if unusable:
        lines.append(
            f"{PREFIX}{label}: aggregate entries with no usable session id: {unusable}"
        )
    return _Outcome(RunState.SWEPT, tally, lines)


def _failed(label: str, reason: str, cause: StatusReason) -> _Outcome:
    return _Outcome(
        RunState.FAILED,
        SweepTally(),
        [f"{PREFIX}{label}: not measured: {reason}; nothing appended"],
        cause,
    )


def _sweep_folder(
    folder: Path,
    place: SweepPlace,
    label: str,
    attribution: Attribution,
    window: _Window,
) -> _Outcome:
    scope = ("--since", window.since.isoformat(), "--until", window.until.isoformat())
    run = run_extractor(folder, place, scope)
    if run.state is RunState.NO_STORE:
        return _Outcome(
            RunState.NO_STORE,
            SweepTally(),
            [f"{PREFIX}{label}: skipped: no session store of its own"],
            StatusReason.NO_STORE,
        )
    if run.state is RunState.FAILED:
        return _failed(label, run.reason, run.cause)
    try:
        return _record_folder(place, label, attribution, window)
    except OSError as error:
        return _failed(label, os_reason(error), StatusReason.LEDGER)


def _swept_and_stated(
    folder: Path,
    project: Path,
    attribution: Attribution,
    window: _Window,
    taken: set[Path],
) -> tuple[_Outcome, Path | None]:
    """Sweep one folder in its kit project (`sweep_place`), then write its status file there,
    whatever the outcome; with the folder whose ledger took its records. A folder whose kit
    project cannot be measured is not measured, and its extractor is not run: where its output,
    records and status belong is unknown. Nor is a folder whose output folder an earlier folder
    of this run took (`taken`: a nested repository named like the `--project` folder, of one kit
    project), so no two folders share an output or a status."""
    label = folder_label(folder, project)
    try:
        place = sweep_place(folder, label)
    except CouldNotMeasure:
        reason = "its kit project could not be measured"
        return _failed(label, reason, StatusReason.NOT_RUN), None
    if place.output in taken:
        reason = "its output folder is another folder's"
        return _failed(label, reason, StatusReason.NOT_RUN), None
    taken.add(place.output)
    try:
        outcome = _sweep_folder(folder, place, label, attribution, window)
    finally:
        # Whatever the outcome, Ctrl-C too: an extractor that fails or is stopped can have written
        # some of its output.
        left = _forget_words(place.output)
    if left:
        outcome.lines.append(
            f"{PREFIX}{label}: the extracted text of its sessions could not be deleted: "
            f"delete {' and '.join(left)} in the folder's sweep output by hand"
        )
    problem = write_status(
        place.output, window.since, window.until, outcome.state, outcome.cause
    )
    if problem is not None:
        outcome.lines.append(f"{PREFIX}{label}: sweep status not written: {problem}")
    return outcome, place.ledger


def _attribution_lines(attribution: Attribution) -> list[str]:
    lines: list[str] = []
    if attribution.refused_lengths:
        lengths = ", ".join(str(length) for length in attribution.refused_lengths)
        lines.append(
            f"{PREFIX}hand-off Task: values that are no task slug, skipped: "
            f"{len(attribution.refused_lengths)} (lengths {lengths})"
        )
    if attribution.unreadable:
        lines.append(
            f"{PREFIX}hand-offs that could not be read: {attribution.unreadable}"
        )
    return lines


def _total_line(outcomes: Sequence[_Outcome]) -> str:
    total = SweepTally()
    for outcome in outcomes:
        total.add(outcome.tally)
    states = [outcome.state for outcome in outcomes]
    return (
        f"{PREFIX}total: folders swept {states.count(RunState.SWEPT)}, skipped "
        f"{states.count(RunState.NO_STORE)}, not measured {states.count(RunState.FAILED)}; "
        f"{_figures(total)}"
    )


def _sweep(project: str, since: datetime.date, until: datetime.date) -> list[str]:
    # A relative path would resolve against the CLI's own working folder, not the caller's.
    refusal = _relative_path_refusal("--project", project)
    if refusal is not None:
        return [f"{PREFIX}{line}" for line in refusal]
    root = Path(project).resolve()
    if not root.is_dir():
        return [f"{PREFIX}{NOT_RECORDED}--project is not a folder"]
    folders = usage_folders(root)
    attribution = handoff_attribution(folders)
    today, at = _clock()
    window = _Window(since, until, datetime.date.fromisoformat(today), at)
    taken: set[Path] = set()
    swept = [
        _swept_and_stated(folder, root, attribution, window, taken)
        for folder in folders
    ]
    outcomes = [outcome for outcome, _ in swept]
    lines = _attribution_lines(attribution)
    for outcome in outcomes:
        lines.extend(outcome.lines)
    lines.append(_total_line(outcomes))
    # Every ledger a folder's records go to, swept, skipped or failed alike, is shared: a
    # service's records are in its team project's ledger, not its own.
    ledgers = list(dict.fromkeys(held for _, held in swept if held is not None))
    return [*lines, *share_lines(root, ledgers, SWEEP_EVENT)]


def sweep_usage(
    *, project: str, since: datetime.date, until: datetime.date
) -> list[str]:
    """The lines `usage sweep` prints. A failure is a printed reason, never an exception."""
    try:
        return _sweep(project, since, until)
    except OSError as error:
        return [f"{PREFIX}{NOT_RECORDED}{os_reason(error)}"]
