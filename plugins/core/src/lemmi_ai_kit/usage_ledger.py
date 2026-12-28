"""The usage ledger: per-task kit usage counts and lesson links that outlive their sources.

One JSON object per line, UTF-8, LF, at `<folder>/.ai/usage/ledger.jsonl`. Transcripts are swept
after 30 days and the learnings buffer is drained, so the counts and the lesson-to-entity links
are kept here, where no kit step clears files.

The rules this module owns, each a returned value and never a print or an exit:

- **Never tracked.** Before any write, `git check-ignore -q` must say both the ledger and its
  lock file are ignored (two calls), or no `.git` may sit in the folder or above it. Git saying
  it would track either path, any other git answer, and no `git` at all write nothing:
  cannot-measure is never a pass. The repository around the folder answers, whatever one a hook's
  `GIT_DIR` names (`checks.git_environment`). A refusal then says that the variable is not used,
  and so does a write made outside every checkout, or one that `checks.another_git_dir` cannot
  give to the named folder's own.
- **Append-only.** A record is never changed or removed. The writer opens the file for append
  only, so a torn file is never truncated. A newer measured `session` record for one (session,
  slug) supersedes the older one for every reader; a `measured: false` record never does.
- **One writer at a time.** `append_records` is the only writer. It takes an OS lock on
  `ledger.jsonl.lock` (`fcntl.flock` on POSIX, `msvcrt.locking` on Windows), retrying for
  `LOCK_TIMEOUT_SECONDS`, reads the ledger under it, lets its caller decide what to append from
  that read, and appends in one `write`, then flushes and `fsync`s (an `fsync` that fails after
  the write landed is reported as `written`). The OS drops the lock when its process ends, so a
  crashed writer leaves no lock to take over.
- **Malformed lines stop appends.** A line that does not parse as one JSON object, a last line
  without its newline included, stops every append until someone fixes it; readers skip it. A
  line that is empty or only spaces, tabs and carriage returns is neither (a form feed or a
  vertical tab is no whitespace to JSON, so a line of one is malformed), and one leading UTF-8
  BOM is ignored.
- **Only the listed fields, each in its shape.** A record holds the keys of `SESSION_FIELDS` or
  `LESSON_FIELDS` and nothing else, and `record_problem`, which the writer and both builders
  apply, checks every value against its field's shape: ids, slugs, dates and names by pattern,
  and `counts` and `notCounted` by `counts_problem` (counts, ids, names and spans, a string only
  as `registry` or `registryReason`). A sentence, a command line or a message does not fit; a
  single word does, so the gate bounds what a record can carry and does not know which words are
  names. A `counts` key's alphabet needs `/` for a `<skill>/<file>.py` script name and a space
  for a Workflow kind (`2 fix rounds (code)`), so the gate also looks at where the key is: a `/`
  fits only in a key directly under the top-level `scripts` or `workflows`, a space only in one
  directly under the top-level `workflows`, and a drive path (`C:/x`), a leading `/` or `~` and
  `..` fit nowhere. A reason names the root, a depth and the
  top-level key, never a refused value or a key.

The module reads no clock for what it stores: every `at` is passed in by its caller.
"""

from __future__ import annotations

import contextlib
import datetime
import errno
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
from collections.abc import (
    Callable,
    Collection,
    Generator,
    Iterable,
    Mapping,
    Sequence,
)
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import cast

from lemmi_ai_kit.checks import (
    LEARNING_TITLE_RE,
    another_git_dir,
    entity_values,
    fields_of,
    git_environment,
    newline_lines,
    parse_blocks,
    unused_git_dir,
)
from lemmi_ai_kit.manifest import KINDS, Registry
from lemmi_ai_kit.programs import find_program

# --- where the ledger lives ---------------------------------------------------------------------

LEDGER_RELATIVE_PATH = ".ai/usage/ledger.jsonl"
LOCK_SUFFIX = ".lock"
LOCK_RELATIVE_PATH = LEDGER_RELATIVE_PATH + LOCK_SUFFIX
# The line that makes git ignore the ledger and its lock, added to `<folder>/.gitignore`.
IGNORE_LINE = ".ai/usage/"
RECORD_VERSION = 1

LOCK_TIMEOUT_SECONDS = 5.0
LOCK_RETRY_SECONDS = 0.05
# A git hang must not hold a task's close for 10 s plus the lock wait of 5 s.
GIT_TIMEOUT_SECONDS = 3.0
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


def _run_git(folder: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """`git <args>` run in `folder`, its output captured; raises what `subprocess.run` raises.

    A hook runs this at each start of a session, so the project's own git settings must start no
    program: the empty `core.fsmonitor` stops the file monitor, and the two variables stop the
    fetch of an object that a partial clone lacks (the second for a git older than 2.45)."""
    return subprocess.run(
        [find_program("git"), "-c", "core.fsmonitor=", *args],
        cwd=folder,
        env={**git_environment(), "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "_"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=GIT_TIMEOUT_SECONDS,
        check=False,
    )


def _is_tracked(folder: Path, relative: str) -> bool:
    """Whether git's index already holds `relative`. Any failure to ask reads as "no": the
    caller then gives its ordinary advice."""
    try:
        done = _run_git(folder, "ls-files", "--error-unmatch", "--", relative)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def _trackable(folder: Path, relative: str) -> IgnoreCheck:
    """The `trackable` verdict for `relative`; a path git already tracks needs `git rm --cached`,
    because an ignore line cannot untrack it and is usually there already."""
    if _is_tracked(folder, relative):
        detail = (
            f"git already tracks {relative} in {folder}; take it out of the index there "
            f"with 'git rm --cached {relative}'"
        )
    else:
        detail = (
            f"git would track {relative} in {folder}; run the kit's scaffold, which places "
            f"{IGNORE_LINE}.gitignore (with --force where that file already exists, which also "
            f"overwrites other managed files you edited: run it with only --dry-run first to "
            f"list them), or add the line '{IGNORE_LINE}' to {folder / '.gitignore'}"
        )
    return IgnoreCheck(IgnoreVerdict.TRACKABLE, f"{detail}{unused_git_dir()}")


def _check_ignore_path(folder: Path, relative: str) -> IgnoreCheck:
    """Ask `git check-ignore -q` about one path under `folder`."""
    try:
        done = _run_git(folder, "check-ignore", "-q", "--", relative)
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
        return IgnoreCheck(IgnoreVerdict.IGNORED, f"git ignores {relative} in {folder}")
    if done.returncode == 1:
        return _trackable(folder, relative)
    said = " ".join(done.stderr.split())[:_GIT_STDERR_SHOWN]
    return IgnoreCheck(
        IgnoreVerdict.UNKNOWN,
        f"git exited {done.returncode}"
        + (f": {said}" if said else "")
        + unused_git_dir(),
    )


def check_ignore(folder: Path) -> IgnoreCheck:
    """Ask git whether it would track the ledger or its lock file under `folder`.

    Two `git check-ignore -q` calls, one per path: exit 0 for both is `ignored`, and the first
    path that is not ignored decides (exit 1 is `trackable`, naming that path). A folder with no
    `.git` in it or above it is `no_git`: nothing can track the file there. Every other answer is
    `unknown`, and its detail tells git's exit code (128 includes "dubious ownership") from git
    not being found.
    """
    if not folder.is_dir():
        return IgnoreCheck(IgnoreVerdict.UNKNOWN, f"{folder} is not a folder")
    if _git_marker_above(folder) is None:
        return IgnoreCheck(
            IgnoreVerdict.NO_GIT, f"no .git in {folder} or any folder above it"
        )
    for relative in (LEDGER_RELATIVE_PATH, LOCK_RELATIVE_PATH):
        check = _check_ignore_path(folder, relative)
        if check.verdict is not IgnoreVerdict.IGNORED:
            return check
    return IgnoreCheck(
        IgnoreVerdict.IGNORED,
        f"git ignores {LEDGER_RELATIVE_PATH} and {LOCK_RELATIVE_PATH} in {folder}",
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
# A kit version or a Claude Code version: no space, slash or other free-text character.
_NAME_RE = re.compile(r"[0-9A-Za-z][0-9A-Za-z.+_-]{0,63}")
NONE_ENTITY = "none"
NONE_DERIVED = "none (derived)"
CC_PREFIX = "cc:"
# A written Entity item: an id, `cc:<Tool>`, a (plugin-prefixed) name or `none`; the one other item
# a record may hold is `none (derived)`. Anything else (a path, a sentence) is not an entity.
_ENTITY_ITEM_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")


class RecordError(ValueError):
    """A record that may not be written: a caller's mistake, never an operational outcome.

    The message names the field and, for a refused value, its length only, never its text."""


def _slug_or_unattributed(slug: str) -> bool:
    return slug == UNATTRIBUTED or slug_is_valid(slug)


def _checked(record: LedgerRecord) -> LedgerRecord:
    """`record` itself when `record_problem` finds nothing wrong, else `RecordError`."""
    problem = record_problem(record)
    if problem is not None:
        raise RecordError(problem)
    return record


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

    `counts` and `not_counted` are copied as given. Every value must have its field's shape
    (`record_problem` is the one judge, the writer's too), so no free text can ride in any of
    them; a value that does not fit raises `RecordError`.
    """
    return _checked(
        {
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
    )


def _lesson_fields(
    *,
    key: str,
    slug: str,
    entry_date: str,
    entities: Sequence[str],
    derived: bool,
    at: str,
) -> LedgerRecord:
    return _checked(
        {
            "v": RECORD_VERSION,
            "type": LESSON_TYPE,
            "key": key,
            "slug": slug,
            "entryDate": entry_date,
            "entities": list(entities),
            "derived": derived,
            "at": at,
        }
    )


# --- what the values of `counts` and `notCounted` may hold --------------------------------------

# A key names a tool, skill, command, script, program, workflow kind or lint target: 1 to 80
# characters. `/` and a space are in the alphabet because a script is `<skill>/<file>.py` and a
# workflow kind is a phrase (`2 fix rounds (code)`), so the pattern alone cannot tell those from a
# path or a sentence. `_key_fits` adds what it cannot say: no `..`, no drive path (`C:/x`), a `/`
# only in a script's or a workflow kind's own key (depth 2, directly under the top-level key that
# holds them), and a space only in a workflow kind's. A deeper key of the same name, such as
# `tools.workflows`, holds neither. The first character already refuses a leading `/` or `~`.
_COUNTS_KEY_RE = re.compile(r"[A-Za-z0-9_\[.:-][A-Za-z0-9_.:()+/ \[\]@#=,-]{0,79}")
_PARENT_STEP = ".."
_DRIVE_PATH_RE = re.compile(r"[A-Za-z]:[\\/]")
_SCRIPTS_KEY = "scripts"
_WORKFLOWS_KEY = "workflows"
_PHRASE_DEPTH = 2
_SPACE_TOP_KEYS = frozenset((_WORKFLOWS_KEY,))
_SLASH_TOP_KEYS = frozenset((_SCRIPTS_KEY, _WORKFLOWS_KEY))
_EXPOSURE_ID_RE = re.compile(r"LAK-[SC][0-9]{3}")
_REGISTRY_KEY = "registry"
_REGISTRY_REASON_KEY = "registryReason"
_REGISTRY_STATES = ("read", "not read")
_REGISTRY_REASON_RE = re.compile(r"[A-Za-z][A-Za-z ,;()-]{0,59}")
_COUNTS_MAX_DEPTH = 6
_COUNTS_MAX_NODES = 20_000
_SPAN_LENGTH = 3  # [calls, seconds, errors]


@dataclass
class _NodeBudget:
    """What is left of the node allowance, shared by one walk of a whole `counts` object."""

    left: int


def _is_count(value: object) -> bool:
    return type(value) is int and value >= 0  # a bool is not a count


def _is_span(item: object) -> bool:
    return (
        isinstance(item, list)
        and len(cast(list[object], item)) == _SPAN_LENGTH
        and all(_is_count(number) for number in cast(list[object], item))
    )


def _list_fits(items: list[object]) -> bool:
    """A list of counts, of spans or of exposure ids; an empty list is any of them."""
    return (
        all(_is_count(item) for item in items)
        or all(isinstance(i, str) and _EXPOSURE_ID_RE.fullmatch(i) for i in items)
        or all(_is_span(item) for item in items)
    )


def _place(root: str, depth: int, top: str | None) -> str:
    """Where a reason says a problem is: the root, a key's depth and the top-level key above it."""
    under = "" if top is None else f" under {top!r}"
    return f"{root}: key at depth {depth}{under}"


@dataclass(frozen=True)
class _Level:
    """One object of a `counts` walk: the root's name (`counts` or `notCounted`), the depth of its
    keys (1 for the root's own object) and the top-level key it sits under (None for the root's
    own object). A reason names no more than the root, a depth and the top-level key, because a
    key below that may be any name that fits."""

    root: str
    depth: int
    top: str | None = None

    def keys_at(self) -> str:
        """Where the keys of this object are."""
        return _place(self.root, self.depth, self.top)

    def holder_at(self) -> str:
        """Where the key that holds this object is."""
        return _place(self.root, self.depth - 1, self.top)


def _key_fits(key: str, level: _Level) -> bool:
    """`key` is a name among the keys of `level`: it fits the pattern, has no `..` and is no
    drive path, holds a `/` only at depth 2 under the top-level `scripts` or `workflows`, and a
    space only at depth 2 under the top-level `workflows`. Any deeper key follows the strict
    rule, whatever the key above it is called."""
    phrase = level.depth == _PHRASE_DEPTH
    return (
        _COUNTS_KEY_RE.fullmatch(key) is not None
        and _PARENT_STEP not in key
        and _DRIVE_PATH_RE.match(key) is None
        and (" " not in key or (phrase and level.top in _SPACE_TOP_KEYS))
        and ("/" not in key or (phrase and level.top in _SLASH_TOP_KEYS))
    )


def _top_string_problem(key: str, value: object, root: str) -> str | None:
    """The only strings a `counts` object holds, at its top level: `registry` and its reason."""
    if key == _REGISTRY_KEY:
        fits = isinstance(value, str) and value in _REGISTRY_STATES
    else:
        fits = (
            isinstance(value, str) and _REGISTRY_REASON_RE.fullmatch(value) is not None
        )
    return None if fits else f"{_place(root, 1, key)}: not a value this key may hold"


def _node_problem(value: object, level: _Level, budget: _NodeBudget) -> str | None:
    """Why `value`, the one the key above `level` holds, is not a count, a list of counts, spans
    or ids, or an object."""
    if isinstance(value, dict):
        return _dict_problem(cast(dict[object, object], value), level, budget)
    if isinstance(value, list):
        items = cast(list[object], value)
        budget.left -= len(items)
        if budget.left < 0:
            return f"{level.holder_at()}: more than {_COUNTS_MAX_NODES} values in all"
        return (
            None
            if _list_fits(items)
            else f"{level.holder_at()}: a list that is not counts, spans or ids"
        )
    if _is_count(value):
        return None
    return (
        f"{level.holder_at()}: a {type(value).__name__} value is not a count, "
        "a list or an object"
    )


def _dict_problem(
    node: dict[object, object], level: _Level, budget: _NodeBudget
) -> str | None:
    if level.depth > _COUNTS_MAX_DEPTH:
        return f"{level.keys_at()}: nested deeper than {_COUNTS_MAX_DEPTH} levels"
    budget.left -= len(node)
    if budget.left < 0:
        return f"{level.keys_at()}: more than {_COUNTS_MAX_NODES} values in all"
    for key, value in node.items():
        if not isinstance(key, str) or not _key_fits(key, level):
            return (
                f"{level.keys_at()}: a key that is not a name "
                "(1 to 80 name characters) does not fit"
            )
        top = key if level.top is None else level.top
        if level.depth == 1 and key in (_REGISTRY_KEY, _REGISTRY_REASON_KEY):
            problem = _top_string_problem(key, value, level.root)
        else:
            below = _Level(level.root, level.depth + 1, top)
            problem = _node_problem(value, below, budget)
        if problem is not None:
            return problem
    return None


# `usage append` copies every kitUsage key into `counts` and this gate judges each value's shape, so one
# refused value drops the whole session record: run real sessions' records through record_problem
# before adding a key, keep spans at 3 numbers (new per-span figures go in parallel lists), and key
# any name read from a transcript (a model such as `<synthetic>`, a kind) by the extractor's key
# rule: a key holding a `/` passes only directly under `scripts` or `workflows`, and one holding a
# space only directly under `workflows`.
def counts_problem(value: object, root: str = "counts") -> str | None:
    """What keeps `value` from being a `counts` or `notCounted` object, or None.

    Only counts, ids, names and spans fit. Every key is a name (`_key_fits`: 1 to 80 name
    characters, no `..`, no drive path, a `/` only at depth 2 under the top-level `scripts` or
    `workflows`, a space only at depth 2 under the top-level `workflows`). A value is a count (an int, 0 or more), an object (at most
    `_COUNTS_MAX_DEPTH` levels, and at most `_COUNTS_MAX_NODES` values in all), a list of counts,
    a list of spans (three counts each) or a list of `LAK-S` or `LAK-C` ids; a string fits only
    as the top-level `registry` (`read` or `not read`) or `registryReason` (a short phrase of
    letters). The reason names the root, a key's depth and the top-level key above it
    (`counts: key at depth 3 under 'tools'`); it never quotes a refused key or value, and names
    no key below the top level.
    """
    if not isinstance(value, dict):
        return f"{root}: not an object"
    return _dict_problem(
        cast(dict[object, object], value),
        _Level(root, 1),
        _NodeBudget(_COUNTS_MAX_NODES),
    )


# --- what each field of a record must hold ------------------------------------------------------


def _matches(pattern: re.Pattern[str], value: object) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _is_name(item: str) -> bool:
    return _NAME_RE.fullmatch(item) is not None


def _is_entity_item(item: str) -> bool:
    return item == NONE_DERIVED or _ENTITY_ITEM_RE.fullmatch(item) is not None


def _is_list_of(value: object, fits: Callable[[str], bool]) -> bool:
    return isinstance(value, list) and all(
        isinstance(item, str) and fits(item) for item in cast(list[object], value)
    )


# What each field of a record must hold, by record type: the shape, not only the kind.
_FIELD_CHECKS: dict[str, dict[str, Callable[[object], bool]]] = {
    SESSION_TYPE: {
        "session": lambda value: _matches(_SESSION_ID_RE, value),
        "slug": lambda value: isinstance(value, str) and _slug_or_unattributed(value),
        "event": lambda value: isinstance(value, str) and value in SESSION_EVENTS,
        "date": lambda value: _matches(_DAY_RE, value),
        "at": lambda value: _matches(_AT_RE, value),
        "measured": lambda value: isinstance(value, bool),
        "kit": lambda value: _matches(_NAME_RE, value),
        "cc": lambda value: _is_list_of(value, _is_name),
        "counts": lambda value: isinstance(value, dict),
        "notCounted": lambda value: isinstance(value, dict),
    },
    LESSON_TYPE: {
        "key": lambda value: _matches(_KEY_RE, value),
        "slug": lambda value: isinstance(value, str) and _slug_or_unattributed(value),
        "entryDate": lambda value: _matches(_DAY_RE, value),
        "entities": lambda value: _is_list_of(value, _is_entity_item),
        "derived": lambda value: isinstance(value, bool),
        "at": lambda value: _matches(_AT_RE, value),
    },
}
# The fields of a type that `counts_problem` judges after their kind is known.
_COUNTS_FIELDS: dict[str, tuple[str, ...]] = {
    SESSION_TYPE: ("counts", "notCounted"),
    LESSON_TYPE: (),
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
    None. The keys must be exactly the type's fields, each holding a value of its shape: the
    one the builders `session_record` and `lesson_record` give it, `counts` and `notCounted`
    judged by `counts_problem`. The reason names a field and, for a refused text, its length,
    never the text; for keys it does not know it gives their number, never their names."""
    if not _is_current_version(record.get("v")):
        return f"'v' is not {RECORD_VERSION}"
    kind = record.get("type")
    if not isinstance(kind, str) or kind not in _FIELDS_BY_TYPE:
        return "'type' is neither 'session' nor 'lesson'"
    expected = set(_FIELDS_BY_TYPE[kind])
    extra = sorted(set(record) - expected)
    missing = sorted(expected - set(record))
    if extra or missing:
        # The extra keys are the caller's text: only their number is said. The missing ones are
        # the type's own field names.
        return f"a {kind} record with {len(extra)} key(s) not allowed and {missing} missing"
    for field, fits in _FIELD_CHECKS[kind].items():
        value = record[field]
        if not fits(value):
            return _refusal(field, value)
    for field in _COUNTS_FIELDS[kind]:
        problem = counts_problem(record[field], field)
        if problem is not None:
            return f"field {field!r} refused: {problem}"
    return None


def _refusal(field: str, value: object) -> str:
    """Why a field's value is refused, without its text: only its length, or that its kind or
    one of its items does not fit."""
    detail = (
        f"a value of {len(value)} characters does not fit"
        if isinstance(value, str)
        else "a value of the wrong kind, or with an item that does not fit"
    )
    return f"field {field!r} refused: {detail}"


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


_UTF8_BOM = b"\xef\xbb\xbf"
_BOM_TEXT = _UTF8_BOM.decode("utf-8")  # the same mark in a decoded buffer: U+FEFF
# The bytes a blank line may hold: JSON's own whitespace but LF. `bytes.strip()` with no argument
# also strips a vertical tab and a form feed, which JSON does not accept as whitespace.
_BLANK_LINE_BYTES = b" \t\r"


def _parse_line(raw: bytes) -> LedgerRecord | None:
    """The JSON object a line holds, or None when it holds anything else (a value nested deeper
    than the parser's recursion limit included: such a line is malformed, never a traceback)."""
    try:
        parsed: object = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    # A JSON object's keys are always strings.
    return cast(LedgerRecord, parsed) if isinstance(parsed, dict) else None


def parse_ledger(data: bytes) -> LedgerRead:
    """Read ledger bytes. Lines split on LF only: a record's text may hold other line breaks.

    One leading UTF-8 BOM is ignored, and a line that is empty or only spaces, tabs and carriage
    returns is skipped: neither a record nor a malformed line, and it still counts in the line
    numbers. A line that holds any other byte (a form feed or a vertical tab included, which JSON
    does not take as whitespace) is a record or malformed, and a last line without its newline
    that holds anything else is torn, so it is malformed."""
    data = data.removeprefix(_UTF8_BOM)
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
        if not raw.strip(_BLANK_LINE_BYTES):
            continue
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


# Why a reader opens nothing in a file's place: the words of the `OSError` it raises.
_NOT_A_REGULAR_FILE = "not a regular file"


def require_regular_file(path: Path) -> None:
    """Raise an `OSError` unless a regular file, or a link to one, is at `path`, so that a reader
    never opens a FIFO, which waits for a writer for ever, or a device. The words for a folder, a
    FIFO or a device are "not a regular file" and name no path; for a missing file, the system's."""
    if not stat.S_ISREG(os.stat(path).st_mode):
        raise OSError(errno.EINVAL, _NOT_A_REGULAR_FILE)


def read_ledger(folder: Path) -> LedgerRead:
    """Read `<folder>`'s ledger without the lock. A missing file reads as empty with
    `exists` False; any other `OSError` reading it is raised to the caller.

    Only a regular file is opened, a link to one followed. Anything else in its place (a folder,
    a FIFO, a device) is never opened, since opening a FIFO waits for a writer for ever: it
    raises an `OSError` whose words are "not a regular file", and names no path."""
    path = ledger_path(folder)
    try:
        require_regular_file(path)
        data = path.read_bytes()
    except FileNotFoundError:
        return LedgerRead((), (), 0, 0, exists=False)
    return parse_ledger(data)


# --- reading each record with its line ------------------------------------------------------------


@dataclass(frozen=True)
class LedgerLine:
    """One record and the line it was read from: the line's 1-based number and its exact bytes,
    without the LF that ends it. A leading UTF-8 BOM is never part of the first line."""

    number: int
    data: bytes
    record: LedgerRecord


@dataclass(frozen=True)
class LedgerLines:
    """What `parse_ledger` finds, each record with its line: `lines` holds exactly the records
    `LedgerRead.records` holds, in the same order, and the other fields are `LedgerRead`'s."""

    lines: tuple[LedgerLine, ...]
    malformed_lines: tuple[int, ...]
    unknown_version: int
    unknown_shape: int
    exists: bool


def parse_ledger_lines(data: bytes) -> LedgerLines:
    """Read ledger bytes by `parse_ledger`'s rules, each record with its line's number and bytes.

    The same rules, step for step, so that a reader that copies a record's line, byte for byte,
    copies exactly a record `parse_ledger` reads: one leading UTF-8 BOM dropped, lines split on LF
    only (a CR before the LF stays in the line's bytes), a blank line skipped and still counted,
    and a last line without its newline malformed. `parse_ledger` stays the reader every other
    caller uses; this one adds only the lines."""
    data = data.removeprefix(_UTF8_BOM)
    if not data:
        return LedgerLines((), (), 0, 0, exists=True)
    raw_lines = data.split(b"\n")
    torn_last = not data.endswith(b"\n")
    if not torn_last:
        raw_lines.pop()  # the empty piece after the final newline
    lines: list[LedgerLine] = []
    malformed: list[int] = []
    unknown_version = 0
    unknown_shape = 0
    for number, raw in enumerate(raw_lines, start=1):
        if not raw.strip(_BLANK_LINE_BYTES):
            continue
        record = None if torn_last and number == len(raw_lines) else _parse_line(raw)
        if record is None:
            malformed.append(number)
            continue
        if not _is_current_version(record.get("v")):
            unknown_version += 1
        elif record_problem(record) is not None:
            unknown_shape += 1
        else:
            lines.append(LedgerLine(number, raw, record))
    return LedgerLines(
        tuple(lines), tuple(malformed), unknown_version, unknown_shape, exists=True
    )


def read_ledger_lines(folder: Path) -> LedgerLines:
    """Read `<folder>`'s ledger as `read_ledger` does, without the lock, each record with its
    line: a missing file reads as empty with `exists` False; any other `OSError` is raised.

    Only a regular file is opened, a link to one followed as `read_ledger` follows it. Anything
    else in its place (a folder, a FIFO, a device) is never opened, since opening a FIFO waits
    for a writer for ever: it raises an `OSError` whose words are "not a regular file"."""
    path = ledger_path(folder)
    try:
        require_regular_file(path)
        data = path.read_bytes()
    except FileNotFoundError:
        return LedgerLines((), (), 0, 0, exists=False)
    return parse_ledger_lines(data)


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
        nobody may write still serves. `O_NONBLOCK`: a FIFO in its place opens at once, instead of
        waiting for a writer, and is refused as anything but a regular file is."""
        fd = os.open(path, os.O_CREAT | os.O_RDONLY | os.O_NONBLOCK, 0o666)
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            os.close(fd)
            raise OSError(errno.EINVAL, _NOT_A_REGULAR_FILE)
        return fd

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


# --- one recorder at a time ---------------------------------------------------------------------

RECORDER_LOCK = "recorder.lock"


@contextlib.contextmanager
def only_recorder(folder: Path) -> Generator[bool]:
    """True for the one recorder of `folder`, False at once for a second one. Not the ledger's own
    lock: a recorder can work for minutes, and a close waits `LOCK_TIMEOUT_SECONDS` at most."""
    path = ledger_path(folder).with_name(RECORDER_LOCK)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = _open_lock(path)
    try:
        yield _try_lock(fd)
    finally:
        os.close(fd)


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
    """The status, the records written, a printable sentence, and the first malformed line.
    `unused` is what the printed line of a write adds: empty, or that `GIT_DIR` was not used."""

    status: AppendStatus
    written: int
    reason: str
    malformed_line: int | None = None
    unused: str = ""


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
        sync_error = _append_bytes(path, data)
    except OSError as error:
        return AppendOutcome(
            AppendStatus.REFUSED_IO,
            0,
            f"could not append to {path}: {error}; a partial last line may remain",
        )
    if sync_error is not None:
        # The records are in the file: a caller must not report them as not recorded.
        return AppendOutcome(
            AppendStatus.WRITTEN,
            len(records),
            f"appended {len(records)} record(s) to {path}, but they could not be "
            f"synced to disk: {sync_error}",
        )
    return AppendOutcome(
        AppendStatus.WRITTEN,
        len(records),
        f"appended {len(records)} record(s) to {path}",
    )


def _append_bytes(path: Path, data: bytes) -> OSError | None:
    """Append `data` to `path` in one write and flush it. A failed write or flush raises. A
    failed `fsync` comes back as a value instead: by then the bytes have landed in the file."""
    # Append only, never "w": a torn file is left as it is, for its owner to fix.
    with path.open("ab") as handle:
        handle.write(data)
        handle.flush()
        try:
            os.fsync(handle.fileno())
        except OSError as error:
            return error
    return None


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
    # The repository that allowed the write may not be the project's: `GIT_DIR`, which was left
    # out, may name the project's own git folder, which tracks the ledger. Outside every checkout
    # nothing asked that folder either.
    unused = ""
    if verdict.verdict is IgnoreVerdict.NO_GIT or another_git_dir(folder):
        unused = unused_git_dir()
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
            outcome = _append_under_lock(folder, decide)
            if outcome.status is AppendStatus.WRITTEN:
                return replace(outcome, unused=unused)
            return outcome
        finally:
            # A failure to let go is ignored: the OS releases the lock when this process ends.
            with contextlib.suppress(OSError):
                _unlock(fd)
    finally:
        with contextlib.suppress(OSError):
            os.close(fd)


# --- lessons ------------------------------------------------------------------------------------

# The tools Claude Code ships, by the name its transcripts give them. A lesson names one as
# `cc:<Tool>`; a derived entity is found by this name, case-sensitive, in the forms of
# `lesson_entities` (rule d).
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
# The CLI's own name, as a command is run: `lemmi_ai_kit lint`, `python -m lemmi_ai_kit list`.
_CLI_NAME = r"(?:lemmi_ai_kit|lemmi-ai-kit) "
# The one word that may follow a command's name inside backticks: `lint learnings`, `usage append`.
_TICKED_WORD = r"[A-Za-z0-9][A-Za-z0-9_-]*"
# The most characters a derived skill name may have: the length `_ENTITY_ITEM_RE` allows an item.
_DERIVED_NAME_MAX = 64
# A `Home: skill:<name>` item. The name is at most `_DERIVED_NAME_MAX` characters and the token
# must end with it (only `:` or `-` may trail): a longer token is no name, so nothing is derived
# from it and no shorter front of it is taken for one.
_HOME_SKILL_RE = re.compile(
    _BEFORE
    + r"skill:([A-Za-z0-9][A-Za-z0-9_:-]{0,"
    + str(_DERIVED_NAME_MAX - 2)
    + r"}[A-Za-z0-9_])(?![A-Za-z0-9_:-]*[A-Za-z0-9_])"
)
# A skill folder in a path, either separator: `.../skills/<name>/...` or `skills\<name>`. The
# name is at most `_DERIVED_NAME_MAX` characters; the lookahead refuses a longer folder name.
_SKILL_PATH_RE = re.compile(
    _BEFORE
    + r"skills[\\/]([A-Za-z0-9][A-Za-z0-9_-]{0,"
    + str(_DERIVED_NAME_MAX - 1)
    + r"})(?=[\\/]|$|[\s`'\",;)])"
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

    A `### ` block whose title does not start with a real `[YYYY-MM-DD]` date, then whitespace and
    a character that is not whitespace, is not an entry and is skipped (`[2026-12-01]` alone and
    `[2026-12-01]Glued` among them), and so is a block above the first `## ` heading or inside a
    fence. Lines are the learnings store's one line model, `lint learnings`' own: one leading BOM is dropped, a
    CRLF and a lone CR each end a line (as `read_text` reads a file), and the text is then split
    on the newline alone (`newline_lines`), so a line separator, a form feed or any other
    character `str.splitlines` breaks at ends no line here.
    """
    entries: list[LearningEntry] = []
    text = text.removeprefix(_BOM_TEXT).replace("\r\n", "\n").replace("\r", "\n")
    for block in parse_blocks(text, split=newline_lines):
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


def _registry_id(name: str, registry: Registry) -> str | None:
    """The id of the live or retired skill, then command, that `name` names, else None."""
    return next(
        (hit.id for kind in KINDS if (hit := registry.lookup(name, kind)) is not None),
        None,
    )


def _written_entity(item: str, registry: Registry) -> str:
    """A written Entity item as stored: the id of the skill or command it names, so one entity
    never lands under two spellings (an alias, a name and an id are one). `none`, `cc:<Tool>`,
    an id and a name the registry does not hold stay as written."""
    if item == NONE_ENTITY or item.startswith(CC_PREFIX):
        return item
    return _registry_id(item, registry) or item


def _registry_names(registry: Registry) -> tuple[dict[str, str], dict[str, str]]:
    """The registry's words, each mapped to the entity id a lesson records for it, in two maps.

    The first holds every id and every name or alias with a hyphen (`task-learnings`): a
    hyphenated name is no ordinary word, so a whole-word match is evidence of the entity. The
    second holds every name or alias without one (`list`, `lint`): ordinary words, which only
    the written forms of rule c may find. Names map through `Registry.lookup`."""
    whole: dict[str, str] = {}
    bare: dict[str, str] = {}
    words: list[str] = []
    for skill in registry.skills:
        whole[skill.id] = skill.id
        words.extend((skill.name, *skill.aliases))
    for command in registry.commands:
        whole[command.id] = command.id
        words.extend((command.name, *command.aliases))
    for retired in registry.retired:
        whole[retired.id] = retired.id
        words.append(retired.name)
    for word in words:
        entity = _registry_id(word, registry)
        if entity is not None:
            (whole if "-" in word else bare)[word] = entity
    return whole, bare


def _alternation(words: Iterable[str]) -> str:
    """The words as one regular-expression alternative, the longest first."""
    return "|".join(
        re.escape(word) for word in sorted(set(words), key=len, reverse=True)
    )


@dataclass(frozen=True)
class _Derivation:
    """The pattern that finds entities in free text, and what each of its groups maps to."""

    pattern: re.Pattern[str]
    entity_of: dict[str, dict[str, str]]

    def entities_in(self, text: str) -> list[str]:
        """The entities `text` names, in position order, with repeats."""
        found: list[str] = []
        for match in self.pattern.finditer(text):
            group = match.lastgroup
            if group is not None:
                found.append(self.entity_of[group][match.group(group)])
        return found


def _derivation(registry: Registry) -> _Derivation:
    """The pattern of `lesson_entities`' rules a to d, one alternative per written form."""
    whole, bare = _registry_names(registry)
    tools = {tool: f"{CC_PREFIX}{tool}" for tool in CLAUDE_CODE_TOOLS}
    tool_names = _alternation(tools)
    ticked = {**bare, **tools}
    parts: list[str] = []
    entity_of: dict[str, dict[str, str]] = {}
    if whole:  # rules a and b
        parts.append(f"{_BEFORE}(?P<whole>{_alternation(whole)}){_AFTER}")
        entity_of["whole"] = whole
    if bare:  # rule c, behind the CLI's name
        parts.append(f"{_BEFORE}{_CLI_NAME}(?P<cli>{_alternation(bare)}){_AFTER}")
        entity_of["cli"] = bare
    # Rule c in backticks, and rule d in backticks.
    parts.append(f"`(?P<ticked>{_alternation(ticked)})`")
    entity_of["ticked"] = ticked
    if bare:  # rule c as a command and its word in backticks, `lint learnings`
        parts.append(f"`(?P<ticked_word>{_alternation(bare)}) {_TICKED_WORD}`")
        entity_of["ticked_word"] = bare
    # Rule d as `cc:<Tool>`, as the tool's name before ` tool`, ` tools`, ` call` or ` calls`,
    # and as the tool's name directly followed by `(`.
    parts.append(f"{_BEFORE}(?P<cc>{re.escape(CC_PREFIX)}(?:{tool_names})){_AFTER}")
    entity_of["cc"] = {f"{CC_PREFIX}{tool}": entity for tool, entity in tools.items()}
    parts.append(f"{_BEFORE}(?P<tool>{tool_names})(?: (?:tools?|calls?){_AFTER}|\\()")
    entity_of["tool"] = tools
    return _Derivation(re.compile("|".join(parts)), entity_of)


def _skill_entity(name: str, registry: Registry) -> str:
    """A skill's id when the registry lists the name, else the name as written."""
    hit = registry.lookup(name, "skill")
    return hit.id if hit is not None else name


def lesson_entities(
    entry: LearningEntry, registry: Registry
) -> tuple[tuple[str, ...], bool]:
    """The entry's entities, the first being the cause, and whether they were derived.

    Written: the items of the `Entity` line, in order, each a skill's or command's name or alias
    stored as its id; an item the registry does not hold is kept as written, and each entity
    is stored once, however many spellings of it were written. With no Entity item,
    derived: what the heading, Context, Finding and Impact name (in that order, then by
    position), then the skill of a `Home: skill:<name>` line and the skill folder of a
    `Verify-at` path; each entity once. With none, `none (derived)`. A name found in prose must
    be more than an ordinary word, so only these forms count (case-sensitive):

    a. a registry id (`LAK-S012`) as a whole token;
    b. a registry name or alias with a hyphen (`task-learnings`) as a whole word;
    c. a registry name or alias without one (`list`, `lint`, `orchestrate`) in backticks, alone
       or followed by one word (`lint learnings`: the name is the first word), or directly after
       the CLI's name (`lemmi_ai_kit lint`);
    d. a Claude Code tool as `cc:<Tool>`, in backticks, directly before ` tool`, ` tools`,
       ` call` or ` calls`, or directly before `(` (`Write(`).

    A derived item is at most 64 characters (`_ENTITY_ITEM_RE`): a `Home` or `Verify-at` name
    longer than that is dropped, never cut short and never an error.
    """
    written = _written_entities(entry.entity)
    if written:
        stored = (_written_entity(item, registry) for item in written)
        return tuple(dict.fromkeys(stored)), False
    derivation = _derivation(registry)
    found: list[str] = []
    for text in (entry.heading, entry.context, entry.finding, entry.impact):
        found.extend(derivation.entities_in(text))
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
