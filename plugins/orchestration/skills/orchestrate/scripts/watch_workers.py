"""Tell a coordinator, from file times, which delegated worker has stalled.

This is a reader, not a controller: it reads a register and the file system, writes no file, and
starts or stops no process. Stopping a worker and launching its replacement stay with the session
that dispatched it (the relaunch rule in `references/limit-recovery.md`).

    uv tool run --python "~=3.11" python -B -E "${CLAUDE_SKILL_DIR}/scripts/watch_workers.py" --register WORKERS_TOML [--stall-factor 3]

THE REGISTER is a TOML file the coordinator writes at dispatch, one `[[worker]]` table per worker.
Every key but `done_file` is required, a key not listed here is an error, and every path is absolute:

    [[worker]]
    name = "fix-round-2"                         # how the report names the worker
    checkpoint = "/abs/path/to/checkpoint.md"    # the file the worker's brief tells it to keep
    tree = "/abs/path/to/worktree-or-output"     # its worktree or export, or a read-only
                                                 # worker's output folder (draft report, findings)
    interval_minutes = 10                        # the longest gap expected between two writes,
                                                 # the first included
    dispatched_at = 2026-12-15T22:00:00+01:00    # ISO 8601 with a time zone, not in the future
    session = "dispatching-session"              # the one session that may act on a stall
    done_file = "/abs/path/to/done.txt"          # optional; when it exists the worker is DONE

Two workers never share a name, a checkpoint or a done file, no tree, checkpoint or done file lies in
another worker's tree (symbolic links resolved), and no done file is a checkpoint: one worker's
writes would keep the other ALIVE after its death, or make it DONE. Two spellings of one path that
differ only in letter case are not recognised as one place.

THE STATE of a worker comes from its newest change: the newest modification time among the
checkpoint (when it exists) and every regular file under `tree` (folders named `.venv` or
`node_modules`, and symbolic links, are skipped), never earlier than `dispatched_at`. Its age is the
clock now minus that time:

    DONE      the done file exists, dated neither before `dispatched_at` nor ahead, whatever the age
    ALIVE     age is at most the interval
    LATE      age is over the interval and under the factor times the interval
    STALLED   age is at least the factor times the interval (`--stall-factor`, 3 by default)
    UNKNOWN   a tree, or the folder of a checkpoint or done file, does not exist; a folder or a file
              cannot be read; the done file is older than `dispatched_at` (an earlier round left it);
              or it, or the newest file, is dated over a minute ahead: the line names path and reason

UNKNOWN is never ALIVE: a path this script cannot read is reported, never skipped. Only what is gone
from inside the tree when the walk reaches it is skipped: a busy worker deletes temporary files.
One exception: on Windows with long paths switched off, a file whose path is over 259 characters looks
like one that is gone, so it is left out of the report.

THE REPORT is one line per worker, a summary line, and, when every worker is DONE, a last line
`all done`. A worker's line is its state word, its name, and these `key=value` fields:

    ALIVE, LATE, STALLED    age_min, interval_min, session, files, rule (STALLED only), newest
    DONE                    session, done_file
    UNKNOWN                 session, path, reason

`files` counts the tree's files whose time was read (a checkpoint is one of them only when it lies in
the tree), `rule` is where the relaunch rule is written, and `newest` is the file that set the age,
or the dispatch time when nothing is newer. A control character, or one the output's encoding does
not have, is printed as an escape, so no name or path can start a line of its own or end the report.

Exit codes: 0 = nothing stalled; 1 = at least one STALLED worker; 2 = it could not measure (an
invalid register, an UNKNOWN worker, a usage error, a report nobody can read, or any unexpected
error: the error is printed, never left to Python's own exit 1 or 120). 2 wins over 1. CANNOT
MEASURE is never a pass.
"""

from __future__ import annotations

import argparse
import contextlib
import math
import os
import stat
import sys
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from itertools import permutations
from pathlib import Path
from typing import NamedTuple, cast

# `tomllib` is new in Python 3.11: an older Python reaches this message and exit 2, not an
# ImportError whose exit status is 1, which a waiting Monitor would read as a stall. ruff's UP036
# reads the repository's own floor (3.11) and calls the else branch dead; a run under an older
# interpreter that uv picked is exactly what the branch is for.
if sys.version_info >= (3, 11):  # noqa: UP036
    import tomllib
else:
    print("NOT MEASURED: this script needs Python 3.11 or later (tomllib)")
    raise SystemExit(2)

EXIT_OK = 0
EXIT_STALLED = 1
EXIT_UNKNOWN = 2

ALIVE = "ALIVE"
LATE = "LATE"
STALLED = "STALLED"
DONE = "DONE"
UNKNOWN = "UNKNOWN"
STATES = (ALIVE, LATE, STALLED, DONE, UNKNOWN)

DEFAULT_FACTOR = 3.0
# How far ahead of the clock a file may be dated: two clocks differ by seconds.
CLOCK_SLACK_MINUTES = 1.0
SKIPPED_FOLDERS = frozenset({".venv", "node_modules"})
RELAUNCH_RULE = "references/limit-recovery.md"
DISPATCH_TIME = "(dispatch time)"
ALL_DONE = "all done"
NOTICE = (
    "worker stall watcher: reads file times and a register; it writes nothing and "
    "never stops or starts a worker."
)

REQUIRED_KEYS = (
    "name",
    "checkpoint",
    "tree",
    "interval_minutes",
    "dispatched_at",
    "session",
)
OPTIONAL_KEYS = ("done_file",)
PATH_KEYS = ("checkpoint", "tree", "done_file")


@dataclass(frozen=True)
class Worker:
    """One `[[worker]]` table of the register, checked."""

    name: str
    checkpoint: str
    tree: str
    interval_minutes: float
    dispatched_at: float
    session: str
    done_file: str | None


class Reading(NamedTuple):
    """One worker's state and the report line that says it."""

    state: str
    line: str


class RegisterError(Exception):
    """The register is unusable; `problems` holds one line per fault."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


class Unreadable(Exception):
    """A path that could not be read, or whose time says nothing: which one, and why."""

    def __init__(self, path: str, reason: str) -> None:
        super().__init__(f"{path}: {reason}")
        self.path = path
        self.reason = reason


def plain(text: str) -> str:
    """The text with every control or unprintable character written as an escape, so that a
    name or a path never breaks the one-line-per-worker report."""
    return "".join(
        char if char.isprintable() else char.encode("unicode_escape").decode("ascii")
        for char in text
    )


def _table(value: object) -> dict[str, object] | None:
    """The value as a TOML table, or None when it is anything else."""
    return cast("dict[str, object]", value) if isinstance(value, dict) else None


def _items(value: object) -> list[object] | None:
    """The value as a TOML array, or None when it is anything else."""
    return cast("list[object]", value) if isinstance(value, list) else None


def _dispatch_time(value: object, now: float) -> tuple[float | None, str]:
    """The dispatch time as epoch seconds, or None and what is wrong with it."""
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value)
        except ValueError:
            return None, "is not an ISO 8601 date and time"
    else:
        return None, "must be an ISO 8601 date and time with a time zone"
    if moment.tzinfo is None or moment.utcoffset() is None:
        return None, "has no time zone"
    stamp = moment.timestamp()
    if stamp > now:
        return None, "is in the future"
    return stamp, ""


def _check_text(raw: dict[str, object], key: str, problems: list[str], who: str) -> str:
    value = raw.get(key)
    if isinstance(value, str) and value.strip():
        return value
    problems.append(f"{who}: key {plain(key)} must be a non-empty string")
    return ""


def _check_path(raw: dict[str, object], key: str, problems: list[str], who: str) -> str:
    text = _check_text(raw, key, problems, who)
    if text and not os.path.isabs(text):
        problems.append(f"{who}: key {key} must be an absolute path")
    return text


def _check_interval(raw: dict[str, object], problems: list[str], who: str) -> float:
    value = raw.get("interval_minutes")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        number = float(value)
        if math.isfinite(number) and number > 0:
            return number
    problems.append(f"{who}: key interval_minutes must be a positive number")
    return 0.0


def _read_worker(
    index: int, raw: dict[str, object], now: float, problems: list[str]
) -> Worker | None:
    """The worker of one table, or None with its faults added to `problems`."""
    name = raw.get("name")
    who = (
        f"worker {plain(name)}"
        if isinstance(name, str) and name.strip()
        else f"worker #{index}"
    )
    before = len(problems)
    allowed = (*REQUIRED_KEYS, *OPTIONAL_KEYS)
    problems.extend(
        f"{who}: unknown key {plain(key)}" for key in raw if key not in allowed
    )
    problems.extend(
        f"{who}: key {key} is missing" for key in REQUIRED_KEYS if key not in raw
    )
    if len(problems) > before:
        return None
    paths = {
        key: _check_path(raw, key, problems, who) for key in PATH_KEYS if key in raw
    }
    interval = _check_interval(raw, problems, who)
    dispatched, why = _dispatch_time(raw["dispatched_at"], now)
    if dispatched is None:
        problems.append(f"{who}: key dispatched_at {why}")
    text_name = _check_text(raw, "name", problems, who)
    session = _check_text(raw, "session", problems, who)
    if "done_file" in paths and _real(paths["done_file"]) == _real(paths["checkpoint"]):
        problems.append(f"{who}: key done_file is its own checkpoint")
    if len(problems) > before or dispatched is None:
        return None
    return Worker(
        name=text_name,
        checkpoint=paths["checkpoint"],
        tree=paths["tree"],
        interval_minutes=interval,
        dispatched_at=dispatched,
        session=session,
        done_file=paths.get("done_file"),
    )


@cache
def _real(path: str) -> Path:
    """The path with symbolic links resolved, so that two spellings of one place are equal."""
    return Path(os.path.realpath(path))


def _shared(workers: list[Worker]) -> list[str]:
    """One line per name or place a worker shares with another, where one's writes would hide the
    other's silence. Places are compared by path parts: `tree-2` does not lie in `tree`."""
    problems: list[str] = []
    for one, other in permutations(workers, 2):
        who, whose = f"worker {plain(one.name)}", f"of worker {plain(other.name)}"
        checkpoint, tree = _real(one.checkpoint), _real(other.tree)
        if one.name == other.name:
            problems.append(f"{who}: key name is the name of two workers")
        if _real(one.tree).is_relative_to(tree):
            problems.append(f"{who}: key tree is, or lies in, the tree {whose}")
        if checkpoint == _real(other.checkpoint):
            problems.append(f"{who}: key checkpoint is the checkpoint {whose}")
        elif checkpoint.is_relative_to(tree):
            problems.append(f"{who}: key checkpoint lies in the tree {whose}")
        done, others = one.done_file, other.done_file
        if done and others and _real(done) == _real(others):
            problems.append(f"{who}: key done_file is the done file {whose}")
        if done and _real(done) == _real(other.checkpoint):
            problems.append(f"{who}: key done_file is the checkpoint {whose}")
        elif done and _real(done).is_relative_to(tree):
            problems.append(f"{who}: key done_file lies in the tree {whose}")
    return list(dict.fromkeys(problems))


def load_register(path: str, now: float) -> list[Worker]:
    """The workers of the register at `path`; RegisterError when it cannot be used whole."""
    try:
        with open(path, "rb") as handle:
            document = tomllib.load(handle)
    except OSError as error:
        raise RegisterError(
            [f"register {plain(path)} cannot be read: {_reason(error)}"]
        ) from error
    except tomllib.TOMLDecodeError as error:
        raise RegisterError(
            [f"register {plain(path)} does not parse: {error}"]
        ) from error
    root = _table(cast("object", document)) or {}
    problems = [
        f"register: unknown key {plain(key)}" for key in root if key != "worker"
    ]
    tables = _items(root.get("worker"))
    if tables is None or not tables:
        problems.append("register: it holds no [[worker]] table")
        raise RegisterError(problems)
    workers: list[Worker] = []
    for index, entry in enumerate(tables, 1):
        raw = _table(entry)
        if raw is None:
            problems.append(f"worker #{index}: it is not a table")
            continue
        worker = _read_worker(index, raw, now, problems)
        if worker is not None:
            workers.append(worker)
    problems += _shared(workers)
    if problems:
        raise RegisterError(problems)
    return workers


def _reason(error: OSError) -> str:
    return error.strerror or type(error).__name__


def _stat(path: str) -> os.stat_result | None:
    """The file's status, None when it is not there; Unreadable for any other failure, so a
    path that cannot be read is never taken for one that is absent."""
    try:
        return os.stat(path)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise Unreadable(path, _reason(error)) from error


def _require_folder(path: str, what: str) -> None:
    """Unreadable unless `path` is a folder that can be examined."""
    found = _stat(path)
    if found is None:
        raise Unreadable(path, f"the {what} does not exist")
    if not stat.S_ISDIR(found.st_mode):
        raise Unreadable(path, f"the {what} is not a folder")


def _newest_in_tree(tree: str) -> tuple[float, str, int]:
    """The newest modification time under `tree`, the file that has it, and how many files were
    read; (0.0, "", n) when the tree holds no file. What is gone when its turn comes is skipped,
    unless it is the tree itself; any other OSError is Unreadable."""
    newest, where, count = 0.0, "", 0
    pending = [tree]
    while pending:
        folder = pending.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    # follow_symlinks=False makes a symbolic link neither a folder nor a file
                    # here, so it is skipped and its target is never read.
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name not in SKIPPED_FOLDERS:
                            pending.append(entry.path)
                    elif entry.is_file(follow_symlinks=False):
                        try:
                            # Not entry.stat: on Windows it gives the time in the folder listing,
                            # which can be behind, and gives it for a deleted file too.
                            found = os.stat(entry.path, follow_symlinks=False)
                        except FileNotFoundError:
                            continue
                        except OSError as error:
                            raise Unreadable(entry.path, _reason(error)) from error
                        count += 1
                        if found.st_mtime > newest:
                            newest, where = found.st_mtime, entry.path
        except FileNotFoundError:
            continue
        except OSError as error:
            raise Unreadable(folder, _reason(error)) from error
    _require_folder(tree, "tree")
    return newest, where, count


def _state_of(age_minutes: float, interval: float, factor: float) -> str:
    if age_minutes <= interval:
        return ALIVE
    if age_minutes < factor * interval:
        return LATE
    return STALLED


def _measure(worker: Worker, factor: float) -> Reading:
    _require_folder(worker.tree, "tree")
    _require_folder(os.path.dirname(worker.checkpoint), "folder of the checkpoint")
    if worker.done_file is not None:
        _require_folder(os.path.dirname(worker.done_file), "folder of the done file")
        done = _stat(worker.done_file)
        if done is not None:
            if not stat.S_ISREG(done.st_mode):
                raise Unreadable(worker.done_file, "the done file is not a file")
            if done.st_mtime < worker.dispatched_at:
                why = "the done file is older than dispatched_at: an earlier round's"
                raise Unreadable(worker.done_file, why)
            if done.st_mtime > time.time() + 60 * CLOCK_SLACK_MINUTES:
                raise Unreadable(worker.done_file, "it is dated in the future")
            fields = (
                f"session={plain(worker.session)} done_file={plain(worker.done_file)}"
            )
            return Reading(DONE, f"{DONE} {plain(worker.name)} {fields}")
    newest_time, newest = worker.dispatched_at, DISPATCH_TIME
    found = _stat(worker.checkpoint)
    if found is not None:
        if not stat.S_ISREG(found.st_mode):
            raise Unreadable(worker.checkpoint, "the checkpoint is not a file")
        if found.st_mtime > newest_time:
            newest_time, newest = found.st_mtime, worker.checkpoint
    tree_time, tree_file, files = _newest_in_tree(worker.tree)
    if tree_file and tree_time > newest_time:
        newest_time, newest = tree_time, tree_file
    age = (time.time() - newest_time) / 60
    if age < -CLOCK_SLACK_MINUTES:
        raise Unreadable(newest, f"it is dated {-age:.1f} minutes in the future")
    state = _state_of(age, worker.interval_minutes, factor)
    fields = [
        f"age_min={age:.1f}",
        f"interval_min={worker.interval_minutes:g}",
        f"session={plain(worker.session)}",
        f"files={files}",
    ]
    if state == STALLED:
        fields.append(f"rule={RELAUNCH_RULE}")
    fields.append(f"newest={plain(newest)}")
    return Reading(state, f"{state} {plain(worker.name)} {' '.join(fields)}")


def measure(worker: Worker, factor: float) -> Reading:
    """The worker's reading; a path that cannot be read makes it UNKNOWN, never ALIVE."""
    try:
        return _measure(worker, factor)
    except Unreadable as problem:
        fields = (
            f"session={plain(worker.session)} path={plain(problem.path)} "
            f"reason={plain(problem.reason)}"
        )
        return Reading(UNKNOWN, f"{UNKNOWN} {plain(worker.name)} {fields}")


def _exit_code(counts: Counter[str]) -> int:
    if counts[UNKNOWN]:
        return EXIT_UNKNOWN
    if counts[STALLED]:
        return EXIT_STALLED
    return EXIT_OK


def watch(register: str, factor: float) -> int:
    """Print the report for the register and return the exit code."""
    try:
        workers = load_register(register, time.time())
    except RegisterError as error:
        for problem in error.problems:
            print(f"NOT MEASURED: {problem}")
        return EXIT_UNKNOWN
    readings = [measure(worker, factor) for worker in workers]
    for reading in readings:
        print(reading.line)
    counts = Counter(reading.state for reading in readings)
    tally = ", ".join(f"{counts[state]} {state}" for state in STATES)
    print(f"summary: {len(readings)} workers: {tally}")
    if counts[DONE] == len(readings):
        print(ALL_DONE)
    return _exit_code(counts)


def _factor(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None
    if not math.isfinite(value) or value <= 1:
        raise argparse.ArgumentTypeError(
            f"{text!r} must be a finite number above 1, or no worker could be LATE"
        )
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=NOTICE)
    parser.add_argument("--register", required=True, metavar="WORKERS_TOML")
    parser.add_argument(
        "--stall-factor",
        type=_factor,
        default=DEFAULT_FACTOR,
        metavar="FACTOR",
        help="STALLED from this many intervals of silence (default 3, uncalibrated)",
    )
    args = parser.parse_args(argv)
    reconfigure = getattr(sys.stdout, "reconfigure", None)
    if callable(reconfigure):
        reconfigure(errors="backslashreplace")
    try:
        code = watch(cast("str", args.register), cast("float", args.stall_factor))
        sys.stdout.flush()  # inside the guard: at exit, a closed pipe is Python's exit 120
        return code
    except Exception as error:
        # Any unexpected error is exit 2: left alone, Python would exit 1, which reads as STALLED.
        said = f"NOT MEASURED: unexpected {type(error).__name__}: {plain(str(error))}"
    try:
        print(said, flush=True)
    except OSError:
        # Nobody reads the output: say it on the error stream, if that is open, and leave without
        # Python's flush at exit, which would fail again and make the code 120.
        with contextlib.suppress(OSError):
            print(said, file=sys.stderr, flush=True)
        os._exit(EXIT_UNKNOWN)
    return EXIT_UNKNOWN


if __name__ == "__main__":
    sys.exit(main())
