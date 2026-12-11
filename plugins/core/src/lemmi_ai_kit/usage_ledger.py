"""The usage ledger: per-task kit usage counts and lesson links that outlive their sources.

One JSON object per line, UTF-8, LF, at `<folder>/.ai/usage/ledger.jsonl`. Transcripts are swept
after 30 days and the learnings buffer is drained, so the counts and the lesson-to-entity links
are kept here, where no kit step clears files.

The rules this module owns, each a returned value and never a print or an exit:

- **Never tracked.** Before any write, `git check-ignore -q` must say the path is ignored, or no
  `.git` may sit in the folder or above it. Git saying it would track the path, any other git
  answer, and no `git` at all write nothing: cannot-measure is never a pass.
- **Append-only.** A record is never changed or removed. The writer opens the file for append
  only, so a torn file is never truncated. A newer measured `session` record for one (session,
  slug) supersedes the older one for every reader; a `measured: false` record never does.
- **One writer at a time.** `append_records` is the only writer. It takes an OS lock on
  `ledger.jsonl.lock` (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows), retrying for
  `LOCK_TIMEOUT_SECONDS`, reads the ledger under it, lets its caller decide what to append from
  that read, and appends in one `write`, then flushes and `fsync`s. The OS drops the lock when its
  process ends, so a crashed writer leaves no lock to take over.
- **Malformed lines stop appends.** A line that does not parse as one JSON object, a last line
  without its newline included, stops every append until someone fixes it; readers skip it.
- **Only the listed fields.** A record holds the keys of `SESSION_FIELDS` or `LESSON_FIELDS` and
  nothing else, so it can never carry message text, command arguments, a path or a user name.

The module reads no clock for what it stores: every `at` is passed in by its caller.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import cast

from lemmi_ai_kit.checks import (
    LEARNING_TITLE_RE,
    entity_values,
    fields_of,
    parse_blocks,
)
from lemmi_ai_kit.manifest import KINDS, Registry

# --- where the ledger lives ---------------------------------------------------------------------

LEDGER_RELATIVE_PATH = ".ai/usage/ledger.jsonl"
LOCK_SUFFIX = ".lock"
# The line that makes git ignore the ledger and its lock, added to `<folder>/.gitignore`.
IGNORE_LINE = ".ai/usage/"
RECORD_VERSION = 1

LOCK_TIMEOUT_SECONDS = 5.0
LOCK_RETRY_SECONDS = 0.05
GIT_TIMEOUT_SECONDS = 10.0
# How much of git's own error a reason quotes: enough to read "dubious ownership".
_GIT_STDERR_SHOWN = 200


def ledger_path(folder: Path) -> Path:
    """`<folder>/.ai/usage/ledger.jsonl`."""
    return folder.joinpath(*LEDGER_RELATIVE_PATH.split("/"))


def lock_path(folder: Path) -> Path:
    """`<folder>/.ai/usage/ledger.jsonl.lock`, the file the writers lock."""
    path = ledger_path(folder)
    return path.with_name(path.name + LOCK_SUFFIX)


# --- the ignore check ---------------------------------------------------------------------------


class IgnoreVerdict(Enum):
    """What git says of the ledger's path. `ignored` and `no_git` let a write go on."""

    IGNORED = "ignored"
    TRACKABLE = "trackable"
    NO_GIT = "no_git"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class IgnoreCheck:
    """The verdict and a short printable reason for it."""

    verdict: IgnoreVerdict
    detail: str

    @property
    def allows_write(self) -> bool:
        return self.verdict in (IgnoreVerdict.IGNORED, IgnoreVerdict.NO_GIT)


def _git_marker_above(folder: Path) -> Path | None:
    """The first `.git` (folder, file or link) in `folder` or one of its parents, if any."""
    start = folder.resolve()
    for candidate in (start, *start.parents):
        marker = candidate / ".git"
        if os.path.lexists(marker):
            return marker
    return None


def check_ignore(folder: Path) -> IgnoreCheck:
    """Ask git whether it would track the ledger's path under `folder`.

    Exit 0 is `ignored` and exit 1 `trackable`. A folder with no `.git` in it or above it is
    `no_git`: nothing can track the file there. Every other answer is `unknown`, and its detail
    tells git's exit code (128 includes "dubious ownership") from git not being found.
    """
    if not folder.is_dir():
        return IgnoreCheck(IgnoreVerdict.UNKNOWN, f"{folder} is not a folder")
    if _git_marker_above(folder) is None:
        return IgnoreCheck(
            IgnoreVerdict.NO_GIT, f"no .git in {folder} or any folder above it"
        )
    try:
        done = subprocess.run(
            ["git", "check-ignore", "-q", "--", LEDGER_RELATIVE_PATH],
            cwd=folder,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT_SECONDS,
            check=False,
        )
    except FileNotFoundError:
        return IgnoreCheck(IgnoreVerdict.UNKNOWN, "git was not found")
    except subprocess.TimeoutExpired:
        return IgnoreCheck(
            IgnoreVerdict.UNKNOWN,
            f"git check-ignore gave no answer within {GIT_TIMEOUT_SECONDS:g} s",
        )
    except OSError as error:
        return IgnoreCheck(
            IgnoreVerdict.UNKNOWN, f"git could not be run: {error.strerror or error}"
        )
    if done.returncode == 0:
        return IgnoreCheck(
            IgnoreVerdict.IGNORED, f"git ignores {LEDGER_RELATIVE_PATH} in {folder}"
        )
    if done.returncode == 1:
        return IgnoreCheck(
            IgnoreVerdict.TRACKABLE,
            f"git would track {LEDGER_RELATIVE_PATH} in {folder}; add the line "
            f"'{IGNORE_LINE}' to {folder / '.gitignore'}",
        )
    said = " ".join(done.stderr.split())[:_GIT_STDERR_SHOWN]
    return IgnoreCheck(
        IgnoreVerdict.UNKNOWN,
        f"git exited {done.returncode}" + (f": {said}" if said else ""),
    )


# --- slugs and lesson keys ----------------------------------------------------------------------

# The kit's slug rule, as `lint handoffs` checks a `Task:` line (`_task_slug_is_valid` in
# checks.py, which keeps it private): 2 to 5 words of lowercase letters and digits joined by one
# hyphen, at most 40 characters. tests/test_usage_ledger.py compares the two on a table.
_SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+){1,4}")
_SLUG_MAX_LENGTH = 40
# A slug-shaped token inside free text: not glued to a letter, digit, underscore or hyphen.
_SLUG_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_-])[a-z0-9]+(?:-[a-z0-9]+)+(?![A-Za-z0-9_-])"
)
UNATTRIBUTED = "unattributed"


def slug_is_valid(slug: str) -> bool:
    """The value is a task's slug in shape and length (the rule `lint handoffs` applies)."""
    return _SLUG_RE.fullmatch(slug) is not None and len(slug) <= _SLUG_MAX_LENGTH


def entry_key(date: str, heading: str) -> str:
    """The lesson's key: 16 lowercase hex digits of SHA-256 over its date and heading line,
    joined by a newline. Nothing else of the entry goes in, so an edited body keeps its key."""
    digest = hashlib.sha256(f"{date}\n{heading}".encode())
    return digest.hexdigest()[:16]


# --- records ------------------------------------------------------------------------------------

LedgerRecord = dict[str, object]

SESSION_TYPE = "session"
LESSON_TYPE = "lesson"
SESSION_FIELDS: tuple[str, ...] = (
    "v",
    "type",
    "session",
    "slug",
    "event",
    "date",
    "at",
    "measured",
    "kit",
    "cc",
    "counts",
    "notCounted",
)
LESSON_FIELDS: tuple[str, ...] = (
    "v",
    "type",
    "key",
    "slug",
    "entryDate",
    "entities",
    "derived",
    "at",
)
SESSION_EVENTS: tuple[str, ...] = ("handoff", "close", "sweep")

# A session id as the hand-off lint reads one: 8 or more letters, digits, '-' or '_'.
_SESSION_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{7,127}")
_DAY_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_AT_RE = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,9})?(?:Z|\+00:00)"
)
_KEY_RE = re.compile(r"[0-9a-f]{16}")


class RecordError(ValueError):
    """A record that may not be written: a caller's mistake, never an operational outcome.

    The message names the field and, for a refused value, its length only, never its text."""


def _require(ok: bool, field: str, value: str) -> None:
    if not ok:
        raise RecordError(
            f"field {field!r} refused: a value of {len(value)} characters does not fit"
        )


def _slug_or_unattributed(slug: str) -> bool:
    return slug == UNATTRIBUTED or slug_is_valid(slug)


def session_record(
    *,
    session: str,
    slug: str,
    event: str,
    date: str,
    at: str,
    measured: bool,
    kit: str,
    cc: Sequence[str],
    counts: Mapping[str, object],
    not_counted: Mapping[str, object],
) -> LedgerRecord:
    """A `session` record holding exactly `SESSION_FIELDS`.

    `counts` and `not_counted` are copied as given. The ids, the slug, the event and the two
    dates must have their shapes, so no free text can ride in them; a value that does not fit
    raises `RecordError`.
    """
    _require(_SESSION_ID_RE.fullmatch(session) is not None, "session", session)
    _require(_slug_or_unattributed(slug), "slug", slug)
    _require(event in SESSION_EVENTS, "event", event)
    _require(_DAY_RE.fullmatch(date) is not None, "date", date)
    _require(_AT_RE.fullmatch(at) is not None, "at", at)
    return {
        "v": RECORD_VERSION,
        "type": SESSION_TYPE,
        "session": session,
        "slug": slug,
        "event": event,
        "date": date,
        "at": at,
        "measured": measured,
        "kit": kit,
        "cc": list(cc),
        "counts": dict(counts),
        "notCounted": dict(not_counted),
    }


def _lesson_fields(
    *,
    key: str,
    slug: str,
    entry_date: str,
    entities: Sequence[str],
    derived: bool,
    at: str,
) -> LedgerRecord:
    _require(_KEY_RE.fullmatch(key) is not None, "key", key)
    _require(_slug_or_unattributed(slug), "slug", slug)
    _require(_DAY_RE.fullmatch(entry_date) is not None, "entryDate", entry_date)
    _require(_AT_RE.fullmatch(at) is not None, "at", at)
    return {
        "v": RECORD_VERSION,
        "type": LESSON_TYPE,
        "key": key,
        "slug": slug,
        "entryDate": entry_date,
        "entities": list(entities),
        "derived": derived,
        "at": at,
    }


def _is_str_list(value: object) -> bool:
    return isinstance(value, list) and all(
        isinstance(item, str) for item in cast(list[object], value)
    )


# What each field of a record must hold, by record type.
_FIELD_CHECKS: dict[str, dict[str, Callable[[object], bool]]] = {
    SESSION_TYPE: {
        "session": lambda value: isinstance(value, str),
        "slug": lambda value: isinstance(value, str),
        "event": lambda value: isinstance(value, str),
        "date": lambda value: isinstance(value, str),
        "at": lambda value: isinstance(value, str),
        "measured": lambda value: isinstance(value, bool),
        "kit": lambda value: isinstance(value, str),
        "cc": _is_str_list,
        "counts": lambda value: isinstance(value, dict),
        "notCounted": lambda value: isinstance(value, dict),
    },
    LESSON_TYPE: {
        "key": lambda value: isinstance(value, str),
        "slug": lambda value: isinstance(value, str),
        "entryDate": lambda value: isinstance(value, str),
        "entities": _is_str_list,
        "derived": lambda value: isinstance(value, bool),
        "at": lambda value: isinstance(value, str),
    },
}
_FIELDS_BY_TYPE: dict[str, tuple[str, ...]] = {
    SESSION_TYPE: SESSION_FIELDS,
    LESSON_TYPE: LESSON_FIELDS,
}


def _is_current_version(value: object) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value == RECORD_VERSION
    )


def record_problem(record: Mapping[str, object]) -> str | None:
    """What keeps `record` from being a version-`RECORD_VERSION` record of a known type, or
    None. The keys must be exactly the type's fields, each holding its kind of value."""
    if not _is_current_version(record.get("v")):
        return f"'v' is not {RECORD_VERSION}"
    kind = record.get("type")
    if not isinstance(kind, str) or kind not in _FIELDS_BY_TYPE:
        return "'type' is neither 'session' nor 'lesson'"
    expected = set(_FIELDS_BY_TYPE[kind])
    extra = sorted(set(record) - expected)
    missing = sorted(expected - set(record))
    if extra or missing:
        return f"a {kind} record with keys {extra} not allowed and {missing} missing"
    for field, fits in _FIELD_CHECKS[kind].items():
        if not fits(record[field]):
            return f"a {kind} record whose {field!r} has the wrong kind of value"
    return None


# --- reading ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class LedgerRead:
    """What one read of the ledger found.

    `records` are the version-1 records of a known shape, in file order (which is time order).
    `malformed_lines` are the 1-based numbers of lines that are not one JSON object, a last line
    without its newline included. `unknown_version` counts records whose `v` is not
    `RECORD_VERSION`, and `unknown_shape` the version-1 objects that are not a known record
    shape; neither kind is in `records`. `exists` is False when there is no ledger file yet.
    """

    records: tuple[LedgerRecord, ...]
    malformed_lines: tuple[int, ...]
    unknown_version: int
    unknown_shape: int
    exists: bool


def _parse_line(raw: bytes) -> LedgerRecord | None:
    """The JSON object a line holds, or None when it holds anything else."""
    try:
        parsed: object = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    # A JSON object's keys are always strings.
    return cast(LedgerRecord, parsed) if isinstance(parsed, dict) else None


def parse_ledger(data: bytes) -> LedgerRead:
    """Read ledger bytes. Lines split on LF only: a record's text may hold other line breaks."""
    if not data:
        return LedgerRead((), (), 0, 0, exists=True)
    lines = data.split(b"\n")
    torn_last = not data.endswith(b"\n")
    if not torn_last:
        lines.pop()  # the empty piece after the final newline
    records: list[LedgerRecord] = []
    malformed: list[int] = []
    unknown_version = 0
    unknown_shape = 0
    for number, raw in enumerate(lines, start=1):
        record = None if torn_last and number == len(lines) else _parse_line(raw)
        if record is None:
            malformed.append(number)
            continue
        if not _is_current_version(record.get("v")):
            unknown_version += 1
        elif record_problem(record) is not None:
            unknown_shape += 1
        else:
            records.append(record)
    return LedgerRead(
        tuple(records), tuple(malformed), unknown_version, unknown_shape, exists=True
    )


def read_ledger(folder: Path) -> LedgerRead:
    """Read `<folder>`'s ledger without the lock. A missing file reads as empty with
    `exists` False; any other `OSError` reading it is raised to the caller."""
    try:
        data = ledger_path(folder).read_bytes()
    except FileNotFoundError:
        return LedgerRead((), (), 0, 0, exists=False)
    return parse_ledger(data)


def _text(record: Mapping[str, object], field: str) -> str:
    value = record.get(field)
    return value if isinstance(value, str) else ""


def _is_measured_session(record: Mapping[str, object]) -> bool:
    return record.get("type") == SESSION_TYPE and record.get("measured") is True


def newest_session_records(
    records: Iterable[LedgerRecord],
) -> dict[tuple[str, str], LedgerRecord]:
    """Per (session, slug), the newest `session` record with `measured` true: a "row".

    File order is time order, so a later measured record supersedes an earlier one. A
    `measured: false` record never supersedes, and a pair with only such records has no row.
    """
    newest: dict[tuple[str, str], LedgerRecord] = {}
    for record in records:
        if _is_measured_session(record):
            newest[(_text(record, "session"), _text(record, "slug"))] = record
    return newest


def sessions_with_measured_record(records: Iterable[LedgerRecord]) -> set[str]:
    """The session ids that have a measured `session` record under any slug."""
    return {
        _text(record, "session") for record in records if _is_measured_session(record)
    }


# --- the lock -----------------------------------------------------------------------------------


# Each platform's lock is defined beside its own import, so each import is bound where it is used.
# `_try_lock` takes the lock without waiting: True when taken, False when another writer holds it.
if sys.platform == "win32":
    import msvcrt

    def _open_lock(path: Path) -> int:
        """Open (creating) the lock file; Windows' byte-range lock wants a writable one."""
        return os.open(path, os.O_CREAT | os.O_RDWR, 0o666)

    def _try_lock(fd: int) -> bool:
        os.lseek(fd, 0, os.SEEK_SET)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            return False
        return True

    def _unlock(fd: int) -> None:
        os.lseek(fd, 0, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _open_lock(path: Path) -> int:
        """Open (creating) the lock file. `flock` locks a read-only descriptor, so a lock file
        nobody may write still serves."""
        return os.open(path, os.O_CREAT | os.O_RDONLY, 0o666)

    def _try_lock(fd: int) -> bool:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        return True

    def _unlock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_UN)


def _lock_within(fd: int, seconds: float) -> bool:
    """Retry the lock every `LOCK_RETRY_SECONDS` until it is taken or `seconds` have passed."""
    deadline = time.monotonic() + seconds
    while not _try_lock(fd):
        if time.monotonic() >= deadline:
            return False
        time.sleep(LOCK_RETRY_SECONDS)
    return True


# --- appending ----------------------------------------------------------------------------------


class AppendStatus(Enum):
    """How one `append_records` call ended. Only `written` changed the file."""

    WRITTEN = "written"
    NOTHING_TO_WRITE = "nothing_to_write"
    REFUSED_TRACKABLE = "refused_trackable"
    REFUSED_UNKNOWN_IGNORE = "refused_unknown_ignore"
    REFUSED_MALFORMED = "refused_malformed"
    REFUSED_LOCK = "refused_lock"
    REFUSED_IO = "refused_io"


@dataclass(frozen=True)
class AppendOutcome:
    """The status, the records written, a printable sentence, and the first malformed line."""

    status: AppendStatus
    written: int
    reason: str
    malformed_line: int | None = None


def _encode(records: Sequence[Mapping[str, object]]) -> bytes:
    """One line per record; a record that is not a writable record raises `RecordError`."""
    lines: list[str] = []
    for record in records:
        problem = record_problem(record)
        if problem is not None:
            raise RecordError(f"record refused: {problem}")
        lines.append(
            json.dumps(
                record, ensure_ascii=False, separators=(",", ":"), allow_nan=False
            )
            + "\n"
        )
    return "".join(lines).encode("utf-8")


def _append_under_lock(
    folder: Path, decide: Callable[[LedgerRead], Sequence[Mapping[str, object]]]
) -> AppendOutcome:
    path = ledger_path(folder)
    try:
        read = read_ledger(folder)
    except OSError as error:
        return AppendOutcome(
            AppendStatus.REFUSED_IO,
            0,
            f"could not read {path}: {error}; nothing written",
        )
    if read.malformed_lines:
        line = read.malformed_lines[0]
        return AppendOutcome(
            AppendStatus.REFUSED_MALFORMED,
            0,
            f"{path} line {line} is not one JSON record, so nothing was written; "
            "fix or remove that line and run again",
            line,
        )
    records = decide(read)
    if not records:
        return AppendOutcome(
            AppendStatus.NOTHING_TO_WRITE, 0, f"nothing new to append to {path}"
        )
    data = _encode(records)
    try:
        # Append only, never "w": a torn file is left as it is, for its owner to fix.
        with path.open("ab") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError as error:
        return AppendOutcome(
            AppendStatus.REFUSED_IO,
            0,
            f"could not append to {path}: {error}; a partial last line may remain",
        )
    return AppendOutcome(
        AppendStatus.WRITTEN,
        len(records),
        f"appended {len(records)} record(s) to {path}",
    )


def append_records(
    folder: Path, decide: Callable[[LedgerRead], Sequence[Mapping[str, object]]]
) -> AppendOutcome:
    """The ledger's only writer.

    Checks the ignore verdict first and writes nothing on `trackable` or `unknown`. Then it
    creates `.ai/usage/`, takes the lock (retrying for `LOCK_TIMEOUT_SECONDS`), reads the ledger
    under it, refuses when any line is malformed, calls `decide(read)` under the lock, and
    appends what `decide` returns in one `write`, then flushes and `fsync`s. Every outcome is a
    returned value; a record `decide` returns that is not a writable record raises
    `RecordError` before anything is written, because that is the caller's mistake.
    """
    verdict = check_ignore(folder)
    if verdict.verdict is IgnoreVerdict.TRACKABLE:
        return AppendOutcome(
            AppendStatus.REFUSED_TRACKABLE, 0, f"{verdict.detail}; nothing written"
        )
    if verdict.verdict is IgnoreVerdict.UNKNOWN:
        return AppendOutcome(
            AppendStatus.REFUSED_UNKNOWN_IGNORE,
            0,
            f"could not tell whether git ignores {LEDGER_RELATIVE_PATH} "
            f"({verdict.detail}); nothing written",
        )
    lock = lock_path(folder)
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
        fd = _open_lock(lock)
    except OSError as error:
        return AppendOutcome(
            AppendStatus.REFUSED_IO,
            0,
            f"could not create or open the ledger lock {lock}: {error}; nothing written",
        )
    try:
        try:
            taken = _lock_within(fd, LOCK_TIMEOUT_SECONDS)
        except OSError as error:
            return AppendOutcome(
                AppendStatus.REFUSED_LOCK,
                0,
                f"could not take the ledger lock {lock}: {error}; nothing written",
            )
        if not taken:
            return AppendOutcome(
                AppendStatus.REFUSED_LOCK,
                0,
                f"another writer held the ledger lock {lock} for "
                f"{LOCK_TIMEOUT_SECONDS:g} s; nothing written",
            )
        try:
            return _append_under_lock(folder, decide)
        finally:
            _unlock(fd)
    finally:
        os.close(fd)


# --- lessons ------------------------------------------------------------------------------------

NONE_ENTITY = "none"
NONE_DERIVED = "none (derived)"
CC_PREFIX = "cc:"
# The tools Claude Code ships, by the name its transcripts give them. A lesson names one as
# `cc:<Tool>`; a derived entity is found by this name, case-sensitive, as a whole word.
CLAUDE_CODE_TOOLS: tuple[str, ...] = (
    "Agent",
    "AskUserQuestion",
    "Bash",
    "BashOutput",
    "Edit",
    "EnterPlanMode",
    "EnterWorktree",
    "ExitPlanMode",
    "ExitWorktree",
    "Glob",
    "Grep",
    "KillShell",
    "LS",
    "LSP",
    "ListMcpResourcesTool",
    "Monitor",
    "MultiEdit",
    "NotebookEdit",
    "NotebookRead",
    "Read",
    "ReadMcpResourceTool",
    "SendMessage",
    "Skill",
    "SlashCommand",
    "Task",
    "TaskCreate",
    "TaskGet",
    "TaskList",
    "TaskOutput",
    "TaskStop",
    "TaskUpdate",
    "TodoWrite",
    "ToolSearch",
    "WebFetch",
    "WebSearch",
    "Workflow",
    "Write",
)
# A word boundary for entity names: not preceded or followed by a letter, digit, underscore or
# hyphen, so `task-learnings` is no whole word in `task-learnings-v2`.
_BEFORE = r"(?<![A-Za-z0-9_-])"
_AFTER = r"(?![A-Za-z0-9_-])"
# A written Entity item: an id, `cc:<Tool>`, a (plugin-prefixed) name or `none`. Anything else
# (a path, a sentence) is not an entity and is not stored.
_ENTITY_ITEM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
_HOME_SKILL_RE = re.compile(_BEFORE + r"skill:([A-Za-z0-9][A-Za-z0-9_:-]*[A-Za-z0-9_])")
# A skill folder in a path, either separator: `.../skills/<name>/...` or `skills\<name>`.
_SKILL_PATH_RE = re.compile(
    _BEFORE + r"skills[\\/]([A-Za-z0-9][A-Za-z0-9_-]*)(?=[\\/]|$|[\s`'\",;)])"
)


@dataclass(frozen=True)
class LearningEntry:
    """One learnings-buffer entry as `lint learnings` reads it: its date (the title's
    `[YYYY-MM-DD]`), its heading line (the title after `### `) and its raw field values, each
    `""` when the entry has no such field."""

    date: str
    heading: str
    context: str
    finding: str
    impact: str
    home: str
    verify_at: str
    entity: str


def _entry_date(title: str) -> str | None:
    match = LEARNING_TITLE_RE.match(title)
    if match is None:
        return None
    text = "-".join(match.groups()[:3])
    if _DAY_RE.fullmatch(text) is None:
        return None
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return None
    return text


def parse_learning_entries(text: str) -> list[LearningEntry]:
    """The buffer's entries, in file order, parsed as `lint learnings` parses them.

    A `### ` block whose title does not start with a real `[YYYY-MM-DD]` date is not an entry
    and is skipped, and so is a block above the first `## ` heading or inside a fence.
    """
    entries: list[LearningEntry] = []
    for block in parse_blocks(text):
        for entry in block.entries:
            day = _entry_date(entry.title)
            if day is None:
                continue
            fields = fields_of(entry.body)
            entries.append(
                LearningEntry(
                    date=day,
                    heading=entry.title,
                    context=fields.get("Context", ""),
                    finding=fields.get("Finding", ""),
                    impact=fields.get("Impact", ""),
                    home=fields.get("Home", ""),
                    verify_at=fields.get("Verify-at", ""),
                    # The Entity lines are read as `lint learnings` reads them: every unfenced
                    # line, in order, never a fenced example (`fields_of` keeps the first line
                    # only and does not skip a fence).
                    entity=", ".join(entity_values(entry.body)),
                )
            )
    return entries


def _written_entities(value: str) -> tuple[str, ...]:
    """The items of an Entity line in order, backticks dropped, each one entity-shaped."""
    items = (item.strip().strip("`").strip() for item in value.split(","))
    return tuple(item for item in items if _ENTITY_ITEM_RE.fullmatch(item))


def _registry_names(registry: Registry) -> dict[str, str]:
    """Every id, name and alias of every registry row, and every Claude Code tool name,
    mapped to the entity id a lesson records for it. Names map through `Registry.lookup`."""
    names: dict[str, str] = {tool: f"{CC_PREFIX}{tool}" for tool in CLAUDE_CODE_TOOLS}
    words: list[str] = []
    for skill in registry.skills:
        names[skill.id] = skill.id
        words.extend((skill.name, *skill.aliases))
    for command in registry.commands:
        names[command.id] = command.id
        words.extend((command.name, *command.aliases))
    for retired in registry.retired:
        names[retired.id] = retired.id
        words.append(retired.name)
    for word in words:
        hit = next(
            (h for kind in KINDS if (h := registry.lookup(word, kind)) is not None),
            None,
        )
        if hit is not None:
            names[word] = hit.id
    return names


def _skill_entity(name: str, registry: Registry) -> str:
    """A skill's id when the registry lists the name, else the name as written."""
    hit = registry.lookup(name, "skill")
    return hit.id if hit is not None else name


def lesson_entities(
    entry: LearningEntry, registry: Registry
) -> tuple[tuple[str, ...], bool]:
    """The entry's entities, the first being the cause, and whether they were derived.

    Written: the items of the `Entity` line, in order. With no Entity item, derived: every
    registry id, name or alias and every Claude Code tool name found as a whole word in the
    heading, Context, Finding and Impact (in that order, then by position), then the skill of a
    `Home: skill:<name>` line and the skill folder of a `Verify-at` path; each entity once.
    With none, `none (derived)`.
    """
    written = _written_entities(entry.entity)
    if written:
        return written, False
    names = _registry_names(registry)
    pattern = re.compile(
        _BEFORE
        + "(?:"
        + "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
        + ")"
        + _AFTER
    )
    found: list[str] = []
    for text in (entry.heading, entry.context, entry.finding, entry.impact):
        found.extend(names[match.group(0)] for match in pattern.finditer(text))
    found.extend(
        _skill_entity(match.group(1), registry)
        for match in _HOME_SKILL_RE.finditer(entry.home)
    )
    found.extend(
        _skill_entity(match.group(1), registry)
        for match in _SKILL_PATH_RE.finditer(entry.verify_at)
    )
    unique = tuple(dict.fromkeys(found))
    return (unique, True) if unique else ((NONE_DERIVED,), True)


def lesson_slug(context: str, known_slugs: Collection[str]) -> str:
    """The first slug-shaped token of `context` that `known_slugs` holds (the slugs of the
    folders' ledger session records and hand-off `Task:` lines), else `unattributed`.

    A slug-shaped token alone is not enough: a skill's name such as `post-task-review` has
    the same shape.
    """
    for match in _SLUG_TOKEN_RE.finditer(context):
        token = match.group(0)
        if slug_is_valid(token) and token in known_slugs:
            return token
    return UNATTRIBUTED


def lesson_record(
    entry: LearningEntry, registry: Registry, known_slugs: Collection[str], at: str
) -> LedgerRecord:
    """The `lesson` record of one entry: exactly `LESSON_FIELDS`, keyed by `entry_key`."""
    entities, derived = lesson_entities(entry, registry)
    return _lesson_fields(
        key=entry_key(entry.date, entry.heading),
        slug=lesson_slug(entry.context, known_slugs),
        entry_date=entry.date,
        entities=entities,
        derived=derived,
        at=at,
    )
