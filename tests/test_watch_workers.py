"""The stall watcher tells a coordinator, from file times, which delegated worker has stalled.

`orchestrate/scripts/watch_workers.py` reads a TOML register that the coordinator wrote at dispatch
(per worker: a checkpoint, a tree, an expected first-change interval, the dispatch time, the
dispatching session) and prints one line per worker: ALIVE, LATE, STALLED, DONE or UNKNOWN. The
age it judges is the time since the newest modification among the worker's checkpoint and the files
of its tree, floored at the dispatch time. Exit 0 means nothing stalled, 1 at least one STALLED, 2
that it could not measure; 2 wins over 1, and a path it cannot read is UNKNOWN and never ALIVE.
Spec: the `worker-stall-watcher` spec (cases TC-01 to TC-11, plus the additions marked below).

Every behaviour case runs the real script in a subprocess, builds its register and files in
`tmp_path`, and sets file ages with `os.utime` relative to the clock at the case: no fixed sleep,
no fake clock, no `unittest.mock`. Ages sit at least 2 minutes clear of a boundary, so the seconds
between writing the files and the run cannot move a case across one. The two checks that read the
tree (the write check and the source scan) are each fired at a planted positive before they are
believed. Not covered, by the test plan: an age exactly at the interval or at the factor times it.
"""

import ast
import json
import os
import re
import stat
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_ORCHESTRATE = _REPO_ROOT / "plugins" / "orchestration" / "skills" / "orchestrate"
_SCRIPT = _ORCHESTRATE / "scripts" / "watch_workers.py"
_RULE_FILE = _ORCHESTRATE / "references" / "limit-recovery.md"

_STATES = ("ALIVE", "LATE", "STALLED", "DONE", "UNKNOWN")
_INTERVAL = 10  # minutes; the factor is 3 unless a case says otherwise
_LONG_AGO = 240  # minutes: a dispatch far older than any age a case sets


class _Run(NamedTuple):
    code: int
    out: str
    err: str


class _Raw(NamedTuple):
    """A TOML literal written as it is (a date-time, a float such as `nan`)."""

    text: str


@pytest.fixture(autouse=True)
def _scratch_working_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every run starts in the test's own folder, so a script that wrote to its working
    folder could never write into the repository."""
    monkeypatch.chdir(tmp_path)


def _run(*args: str) -> _Run:
    assert _SCRIPT.is_file(), f"script not found: {_SCRIPT}"
    done = subprocess.run(
        [sys.executable, "-B", "-I", str(_SCRIPT), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    return _Run(done.returncode, done.stdout, done.stderr)


# --- building a register and a worker's files ------------------------------------------------


def _iso(seconds_ago: float) -> str:
    moment = datetime.fromtimestamp(time.time() - seconds_ago, UTC)
    return moment.isoformat()


def _touch(path: Path, minutes_ago: float) -> Path:
    """A file whose modification time is `minutes_ago` before the clock now."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x", encoding="utf-8")
    moment = time.time() - minutes_ago * 60
    os.utime(path, (moment, moment))
    return path


def _toml_value(value: object) -> str:
    if isinstance(value, _Raw):
        return value.text
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return repr(value)
    return json.dumps(value, ensure_ascii=False)


def _register_text(workers: list[dict[str, object]]) -> str:
    blocks = [
        "[[worker]]\n"
        + "".join(f"{key} = {_toml_value(value)}\n" for key, value in fields.items())
        for fields in workers
    ]
    return "\n".join(blocks)


def _write_register(folder: Path, workers: list[dict[str, object]]) -> Path:
    path = folder / "workers.toml"
    path.write_text(_register_text(workers), encoding="utf-8")
    return path


def _worker(
    folder: Path,
    name: str,
    *,
    tree_age: float | None = None,
    checkpoint_age: float | None = None,
    interval: float = _INTERVAL,
    dispatched_ago: float = _LONG_AGO,
) -> dict[str, object]:
    """A worker's folder under `folder` and its register fields. `tree_age` puts one file
    (`work/draft.txt`) in the tree, `checkpoint_age` writes the checkpoint; `None` leaves each
    out, the checkpoint's folder and the tree folder always existing."""
    root = folder / name
    tree = root / "tree"
    tree.mkdir(parents=True)
    checkpoint = root / "checkpoint.md"
    if tree_age is not None:
        _touch(tree / "work" / "draft.txt", tree_age)
    if checkpoint_age is not None:
        _touch(checkpoint, checkpoint_age)
    return {
        "name": name,
        "checkpoint": str(checkpoint),
        "tree": str(tree),
        "interval_minutes": interval,
        "dispatched_at": _Raw(_iso(dispatched_ago * 60)),
        "session": "dispatcher-1",
    }


def _watch(folder: Path, workers: list[dict[str, object]], *args: str) -> _Run:
    return _run("--register", str(_write_register(folder, workers)), *args)


# --- reading a report -------------------------------------------------------------------------


def _line(out: str, name: str) -> str:
    """The report line of the worker `name`: a state word, then the name."""
    for line in out.splitlines():
        words = line.split()
        if len(words) >= 2 and words[0] in _STATES and words[1] == name:
            return line
    raise AssertionError(f"no report line for {name!r} in {out!r}")


def _state(out: str, name: str) -> str:
    return _line(out, name).split()[0]


def _state_lines(out: str) -> list[str]:
    return [
        line
        for line in out.splitlines()
        if line.split()[:1] and line.split()[0] in _STATES
    ]


def _age_minutes(line: str) -> float:
    found = re.search(r"\bage_min=(-?[0-9.]+)", line)
    assert found, f"no age in {line!r}"
    return float(found.group(1))


def _expect(run: _Run, code: int) -> str:
    assert run.code == code, f"exit {run.code}; stdout {run.out!r}; stderr {run.err!r}"
    return run.out


# --- C-01: state by age (AC-01, AC-02, AC-03) -------------------------------------------------


def test_tc01_a_worker_that_changed_a_file_within_its_interval_is_alive(
    tmp_path: Path,
) -> None:
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=60)
    out = _expect(_watch(tmp_path, [worker]), 0)
    line = _line(out, "w1")
    assert _state(out, "w1") == "ALIVE"
    assert str(tmp_path / "w1" / "tree" / "work" / "draft.txt") in line
    assert 3 < _age_minutes(line) < 7


def test_tc01b_the_checkpoint_is_a_change_too(tmp_path: Path) -> None:
    """Fired the other way round: the checkpoint is the newest file and the tree is old."""
    worker = _worker(tmp_path, "w1", tree_age=40, checkpoint_age=5)
    out = _expect(_watch(tmp_path, [worker]), 0)
    line = _line(out, "w1")
    assert _state(out, "w1") == "ALIVE"
    assert str(tmp_path / "w1" / "checkpoint.md") in line


@pytest.mark.parametrize(
    ("age", "factor", "state", "code"),
    [
        pytest.param(12, None, "LATE", 0, id="tc02a-just-past-the-interval"),
        pytest.param(28, None, "LATE", 0, id="tc02b-just-under-three-intervals"),
        pytest.param(32, None, "STALLED", 1, id="tc03a-just-past-three-intervals"),
        pytest.param(32, "4", "LATE", 0, id="tc03b-the-factor-is-read"),
    ],
)
def test_state_by_age(
    tmp_path: Path, age: float, factor: str | None, state: str, code: int
) -> None:
    worker = _worker(tmp_path, "w1", tree_age=age, checkpoint_age=age + 60)
    args = [] if factor is None else ["--stall-factor", factor]
    out = _expect(_watch(tmp_path, [worker], *args), code)
    line = _line(out, "w1")
    assert _state(out, "w1") == state
    assert age - 2 < _age_minutes(line) < age + 2


def test_tc03a_a_stalled_line_names_its_newest_file_age_and_the_rule(
    tmp_path: Path,
) -> None:
    worker = _worker(tmp_path, "w1", tree_age=32, checkpoint_age=90)
    out = _expect(_watch(tmp_path, [worker]), 1)
    line = _line(out, "w1")
    assert _state(out, "w1") == "STALLED"
    assert str(tmp_path / "w1" / "tree" / "work" / "draft.txt") in line
    assert 30 < _age_minutes(line) < 34
    # the reference is a file that ships, named as the skill's own folder holds it
    assert "references/limit-recovery.md" in line
    assert _RULE_FILE.is_file(), _RULE_FILE


# --- C-02: nothing written yet (AC-04) --------------------------------------------------------


@pytest.mark.parametrize("written", ["offset-date-time", "quoted-string-with-Z"])
def test_tc04a_a_worker_that_wrote_nothing_is_aged_from_its_dispatch(
    tmp_path: Path, written: str
) -> None:
    """The tree file is 20 minutes old and the dispatch 5 minutes ago: without the floor the
    worker would read LATE, and the printed age is 5, not 20."""
    worker = _worker(tmp_path, "w1", tree_age=20, dispatched_ago=5)
    if written == "quoted-string-with-Z":
        worker["dispatched_at"] = _iso(5 * 60).replace("+00:00", "Z")
    out = _expect(_watch(tmp_path, [worker]), 0)
    assert _state(out, "w1") == "ALIVE"
    assert 4 <= _age_minutes(_line(out, "w1")) <= 6


def test_tc04b_a_worker_that_wrote_nothing_since_its_dispatch_stalls(
    tmp_path: Path,
) -> None:
    """The plan's input for this case (a tree file 20 minutes old, dispatched 40 minutes ago)
    holds a file newer than the dispatch, which AC-04's own condition rules out and which reads
    LATE: the file here is older than the dispatch, so the age is the dispatch's."""
    worker = _worker(tmp_path, "w1", tree_age=60, dispatched_ago=40)
    out = _expect(_watch(tmp_path, [worker]), 1)
    assert _state(out, "w1") == "STALLED"
    assert 38 <= _age_minutes(_line(out, "w1")) <= 42


# --- C-03: done (AC-05) -----------------------------------------------------------------------


def _with_done_file(worker: dict[str, object], folder: Path) -> Path:
    done = folder / str(worker["name"]) / "done.txt"
    done.write_text("done", encoding="utf-8")
    worker["done_file"] = str(done)
    return done


def test_tc05a_a_finished_worker_reads_done_whatever_its_age(tmp_path: Path) -> None:
    finished = _worker(tmp_path, "w1", tree_age=60, checkpoint_age=120)
    _with_done_file(finished, tmp_path)
    running = _worker(tmp_path, "w2", tree_age=2, checkpoint_age=3)
    out = _expect(_watch(tmp_path, [finished, running]), 0)
    assert _state(out, "w1") == "DONE"
    assert _state(out, "w2") == "ALIVE"
    assert not [line for line in out.splitlines() if line.startswith("all done")]


def test_tc05b_when_every_worker_is_done_the_last_line_says_so(tmp_path: Path) -> None:
    workers = [_worker(tmp_path, name, tree_age=90) for name in ("w1", "w2")]
    for worker in workers:
        _with_done_file(worker, tmp_path)
    out = _expect(_watch(tmp_path, workers), 0)
    assert _state(out, "w1") == "DONE"
    assert _state(out, "w2") == "DONE"
    assert out.splitlines()[-1] == "all done"


# --- C-04: cannot measure (AC-06) -------------------------------------------------------------


def test_tc06a_a_tree_that_does_not_exist_is_unknown(tmp_path: Path) -> None:
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=5)
    missing = tmp_path / "no-such-tree"
    worker["tree"] = str(missing)
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert str(missing) in _line(out, "w1")


def _is_root() -> bool:
    return os.name != "nt" and os.geteuid() == 0


_CANNOT_RESTRICT = pytest.mark.skipif(
    os.name == "nt" or _is_root(),
    reason="folder permissions are not enforced on Windows or for root",
)


class _Restricted:
    """A folder under a mode that denies something, restored on exit so the test folder can go."""

    def __init__(self, folder: Path, mode: int) -> None:
        self._folder = folder
        self._mode = mode

    def __enter__(self) -> None:
        self._folder.chmod(self._mode)

    def __exit__(self, *_: object) -> None:
        self._folder.chmod(stat.S_IRWXU)


@_CANNOT_RESTRICT
def test_tc06b_a_folder_that_cannot_be_listed_is_unknown(tmp_path: Path) -> None:
    worker = _worker(tmp_path, "w1", tree_age=90, checkpoint_age=90)
    tree = tmp_path / "w1" / "tree"
    hidden = tree / "sealed"
    _touch(hidden / "newest.txt", 1)
    with _Restricted(hidden, 0o000):
        out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert str(hidden) in _line(out, "w1")


@_CANNOT_RESTRICT
def test_tc06e_a_file_that_cannot_be_statted_is_unknown(tmp_path: Path) -> None:
    """Addition: a folder that lists but cannot be searched (mode 444) holds a file whose time
    cannot be read; it is not skipped."""
    worker = _worker(tmp_path, "w1", tree_age=90, checkpoint_age=90)
    tree = tmp_path / "w1" / "tree"
    shut = tree / "shut"
    _touch(shut / "newest.txt", 1)
    with _Restricted(shut, 0o444):
        out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert str(shut) in _line(out, "w1")


def test_tc06c_a_checkpoint_in_a_folder_that_does_not_exist_is_unknown(
    tmp_path: Path,
) -> None:
    worker = _worker(tmp_path, "w1", tree_age=5)
    missing = tmp_path / "no-such-folder"
    worker["checkpoint"] = str(missing / "checkpoint.md")
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert str(missing) in _line(out, "w1")


def test_tc06d_a_done_file_in_a_folder_that_does_not_exist_is_unknown(
    tmp_path: Path,
) -> None:
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=5)
    missing = tmp_path / "no-such-folder"
    worker["done_file"] = str(missing / "done.txt")
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert str(missing) in _line(out, "w1")


def test_tc06f_a_finished_worker_whose_tree_is_gone_is_unknown(tmp_path: Path) -> None:
    """Addition: the tree is checked before the done file, as the spec orders them, so a worker
    that finished and whose tree was removed is reported, not trusted."""
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=5)
    _with_done_file(worker, tmp_path)
    missing = tmp_path / "no-such-tree"
    worker["tree"] = str(missing)
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert str(missing) in _line(out, "w1")
    assert "all done" not in out


@_CANNOT_RESTRICT
@pytest.mark.parametrize("key", ["checkpoint", "done_file"])
def test_tc06g_a_file_in_a_folder_that_cannot_be_searched_is_unknown(
    tmp_path: Path, key: str
) -> None:
    """Addition: the checkpoint, or the done file, sits in a folder that exists but denies
    access to what is in it: not 'absent', which would read as a quiet worker."""
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=90)
    locked = tmp_path / "locked"
    held = _touch(locked / "held.txt", 5)
    worker[key] = str(held)
    with _Restricted(locked, 0o000):
        out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert str(locked) in _line(out, "w1")


def test_tc06i_a_tree_that_is_a_file_is_unknown(tmp_path: Path) -> None:
    """Addition: with a done file beside it, a tree that is a file must not read DONE."""
    worker = _worker(tmp_path, "w1", checkpoint_age=5)
    _with_done_file(worker, tmp_path)
    plain_file = _touch(tmp_path / "w1" / "not-a-folder.txt", 5)
    worker["tree"] = str(plain_file)
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert str(plain_file) in _line(out, "w1")


def test_tc06h_a_checkpoint_that_is_a_folder_is_unknown(tmp_path: Path) -> None:
    """Addition: a folder is not a checkpoint, whatever its modification time says."""
    worker = _worker(tmp_path, "w1", tree_age=5)
    folder = tmp_path / "w1" / "checkpoint.md"
    folder.mkdir()
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert str(folder) in _line(out, "w1")


# --- C-05: invalid register (AC-07) -----------------------------------------------------------


def _valid(folder: Path, name: str = "w1") -> dict[str, object]:
    return _worker(folder, name, tree_age=5, checkpoint_age=5)


def _without(worker: dict[str, object], key: str) -> dict[str, object]:
    return {k: v for k, v in worker.items() if k != key}


def _with(worker: dict[str, object], **changes: object) -> dict[str, object]:
    return {**worker, **changes}


_NAKED_DATE_TIME = _Raw("2026-12-15T22:00:00")  # a local date-time: no zone
_REQUIRED = (
    "name",
    "checkpoint",
    "tree",
    "interval_minutes",
    "dispatched_at",
    "session",
)

_Change = Callable[[dict[str, object]], dict[str, object]]


def _missing(key: str) -> _Change:
    return lambda worker: _without(worker, key)


def _set(**changes: object) -> _Change:
    return lambda worker: _with(worker, **changes)


# (id, how the valid worker is made invalid, the key the error must name)
_INVALID: list[tuple[str, _Change, str]] = [
    *[(f"missing-{key}", _missing(key), key) for key in _REQUIRED],
    ("unknown-key", _set(intervall=10), "intervall"),
    ("zero-interval", _set(interval_minutes=0), "interval_minutes"),
    ("negative-interval", _set(interval_minutes=-5), "interval_minutes"),
    ("naked-time", _set(dispatched_at=_NAKED_DATE_TIME), "dispatched_at"),
    ("future-dispatch", _set(dispatched_at=_Raw(_iso(-3600))), "dispatched_at"),
    # additions: values that would read as a quiet or a busy worker for ever
    ("nan-interval", _set(interval_minutes=_Raw("nan")), "interval_minutes"),
    ("inf-interval", _set(interval_minutes=_Raw("inf")), "interval_minutes"),
    ("text-interval", _set(interval_minutes="10"), "interval_minutes"),
    ("true-interval", _set(interval_minutes=True), "interval_minutes"),
    ("naked-quoted-time", _set(dispatched_at="2026-12-15T22:00:00"), "dispatched_at"),
    ("not-a-time", _set(dispatched_at="soon"), "dispatched_at"),
    ("number-time", _set(dispatched_at=5), "dispatched_at"),
    ("relative-tree", _set(tree="tree"), "tree"),
    ("relative-checkpoint", _set(checkpoint="c.md"), "checkpoint"),
    ("relative-done-file", _set(done_file="done.txt"), "done_file"),
    ("blank-session", _set(session=" "), "session"),
    ("number-name", _set(name=5), "name"),
]


@pytest.mark.parametrize(
    ("make_invalid", "key"),
    [pytest.param(change, key, id=case) for case, change, key in _INVALID],
)
def test_tc07_an_invalid_register_reads_nothing_and_names_the_key(
    tmp_path: Path, make_invalid: _Change, key: str
) -> None:
    """One invalid worker beside a valid one: the report names the invalid worker and the key,
    and no worker at all is read (not even the valid one)."""
    bad = make_invalid(_valid(tmp_path))
    good = _worker(tmp_path, "w-good", tree_age=5, checkpoint_age=5)
    out = _expect(_watch(tmp_path, [bad, good]), 2)
    assert key in out, f"the key {key!r} is not named in {out!r}"
    if bad.get("name") == "w1":
        assert "w1" in out, f"the worker is not named in {out!r}"
    assert _state_lines(out) == [], f"the register was read: {out!r}"


def test_tc07_a_register_that_does_not_parse_names_the_parser_line(
    tmp_path: Path,
) -> None:
    register = tmp_path / "workers.toml"
    register.write_text('[[worker]]\nname = "w1"\nthis is not toml\n', encoding="utf-8")
    out = _expect(_run("--register", str(register)), 2)
    assert re.search(r"\bline 3\b", out), out
    assert _state_lines(out) == []


@pytest.mark.parametrize(
    ("text", "named"),
    [
        pytest.param("extra = 1\n<good>", "extra", id="unknown-top-level-key"),
        pytest.param("worker = [1]\n", "worker", id="worker-is-not-a-table"),
        pytest.param('[worker]\nname = "w1"\n', "worker", id="a-table-not-an-array"),
        pytest.param("worker = []\n", "worker", id="an-empty-array"),
        pytest.param("", "worker", id="an-empty-file"),
    ],
)
def test_tc07c_a_register_of_the_wrong_shape_reads_nothing(
    tmp_path: Path, text: str, named: str
) -> None:
    """Addition: the faults of the register as a whole (the first one beside a valid worker),
    and a register that names no worker, which must never read 'all done'."""
    good = _register_text([_worker(tmp_path, "w-good", tree_age=5, checkpoint_age=5)])
    register = tmp_path / "workers.toml"
    register.write_text(text.replace("<good>", good), encoding="utf-8")
    out = _expect(_run("--register", str(register)), 2)
    assert named in out, out
    assert _state_lines(out) == [], out
    assert "all done" not in out


def test_tc10_a_read_only_worker_is_alive_while_its_output_folder_changes(
    tmp_path: Path,
) -> None:
    """A checkpoint's age alone is not liveness: the draft in the tree, 5 minutes old, counts."""
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=40)
    out = _expect(_watch(tmp_path, [worker]), 0)
    line = _line(out, "w1")
    assert _state(out, "w1") == "ALIVE"
    assert str(tmp_path / "w1" / "tree" / "work" / "draft.txt") in line


def test_tc11_a_register_that_is_a_folder_exits_two_and_names_the_error(
    tmp_path: Path,
) -> None:
    folder = tmp_path / "workers.toml"
    folder.mkdir()
    out = _expect(_run("--register", str(folder)), 2)
    assert str(folder) in out
    assert _state_lines(out) == []


def test_tc11b_a_register_that_is_not_text_exits_two_not_one(tmp_path: Path) -> None:
    """Addition: an error nobody planned for must not leave as Python's own exit 1, which
    reads as STALLED."""
    register = tmp_path / "workers.toml"
    register.write_bytes(b'[[worker]]\nname = "\xff\xfe"\n')
    run = _run("--register", str(register))
    assert run.code == 2, f"exit {run.code}; stdout {run.out!r}; stderr {run.err!r}"
    assert "Traceback" not in run.err
    assert _state_lines(run.out) == []


@pytest.mark.parametrize("factor", ["1", "0", "-3", "nan", "inf", "many"])
def test_a_stall_factor_that_leaves_no_late_band_is_refused(
    tmp_path: Path, factor: str
) -> None:
    """Addition: a factor of 1 or less makes STALLED start before the interval ends, and
    `nan` or `inf` makes it never or always."""
    worker = _worker(tmp_path, "w1", tree_age=32, checkpoint_age=60)
    run = _watch(tmp_path, [worker], "--stall-factor", factor)
    assert run.code == 2, f"exit {run.code}; stdout {run.out!r}; stderr {run.err!r}"
    assert "--stall-factor" in run.err, run.err
    assert _state_lines(run.out) == []


# --- C-06: read-only and exit precedence (NFR-02, NFR-03) -------------------------------------


def _snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    """Every path under `folder` with its size and modification time."""
    return {
        str(p.relative_to(folder)): (p.stat().st_size, p.stat().st_mtime_ns)
        for p in sorted(folder.rglob("*"))
    }


def test_the_write_check_sees_a_planted_write(tmp_path: Path) -> None:
    """Known-positive for `_snapshot`: a stray file, a touched file and a new folder are each a
    difference, and undoing them is none."""
    _worker(tmp_path, "w1", tree_age=5, checkpoint_age=5)
    before = _snapshot(tmp_path)
    stray = tmp_path / "stray.txt"
    stray.write_text("x", encoding="utf-8")
    assert _snapshot(tmp_path) != before
    stray.unlink()
    assert _snapshot(tmp_path) == before
    checkpoint = tmp_path / "w1" / "checkpoint.md"
    os.utime(checkpoint, (time.time(), time.time()))
    assert _snapshot(tmp_path) != before


def test_tc08_stalled_and_unknown_exit_two_and_the_run_writes_nothing(
    tmp_path: Path,
) -> None:
    stalled = _worker(tmp_path, "w1", tree_age=32, checkpoint_age=90)
    unknown = _worker(tmp_path, "w2", tree_age=5, checkpoint_age=5)
    unknown["tree"] = str(tmp_path / "no-such-tree")
    register = _write_register(tmp_path, [stalled, unknown])
    before = _snapshot(tmp_path)
    out = _expect(_run("--register", str(register)), 2)
    assert _state(out, "w1") == "STALLED"
    assert _state(out, "w2") == "UNKNOWN"
    assert _snapshot(tmp_path) == before


def test_tc08b_the_exit_is_one_when_only_a_worker_has_stalled(tmp_path: Path) -> None:
    """The other half of the precedence: with no UNKNOWN beside it, STALLED exits 1."""
    stalled = _worker(tmp_path, "w1", tree_age=32, checkpoint_age=90)
    alive = _worker(tmp_path, "w2", tree_age=5, checkpoint_age=5)
    out = _expect(_watch(tmp_path, [stalled, alive]), 1)
    assert _state(out, "w1") == "STALLED"
    assert _state(out, "w2") == "ALIVE"


# --- the report is one line per worker, whatever the files are called --------------------------


def test_tc12_a_file_name_cannot_forge_a_report_line(tmp_path: Path) -> None:
    """Addition: the newest file's name is printed, and a name holding a line break must not
    start a line a waiting Monitor would read as 'all done'."""
    worker = _worker(tmp_path, "w1", checkpoint_age=90)
    _touch(tmp_path / "w1" / "tree" / "x\nall done\nDONE w1", 32)
    out = _expect(_watch(tmp_path, [worker]), 1)
    assert _state(out, "w1") == "STALLED"
    assert not [line for line in out.splitlines() if line.startswith("all done")]
    assert len(_state_lines(out)) == 1


# --- the walk: what it reads and what it leaves alone (NFR-04) ---------------------------------


@pytest.mark.skipif(
    os.name == "nt", reason="symbolic links need a privilege on Windows"
)
def test_tc13_the_walk_skips_dependency_folders_and_symbolic_links(
    tmp_path: Path,
) -> None:
    """Addition: a fresh file under `.venv`, under `node_modules` at any depth, or behind a
    symbolic link is not the worker's change; the three files that count are 32 minutes old
    or older, so the worker has stalled, and the line says how many files it read."""
    worker = _worker(tmp_path, "w1", checkpoint_age=90)
    tree = tmp_path / "w1" / "tree"
    _touch(tree / "a.txt", 32)
    _touch(tree / "sub" / "b.txt", 40)
    _touch(tree / "sub" / "deeper" / "c.txt", 50)
    _touch(tree / ".venv" / "lib" / "fresh.py", 1)
    _touch(tree / "node_modules" / "pkg" / "fresh.js", 1)
    _touch(tree / "sub" / "node_modules" / "fresh.js", 1)
    outside = tmp_path / "outside"
    _touch(outside / "fresh.txt", 1)
    (tree / "link-dir").symlink_to(outside, target_is_directory=True)
    (tree / "link-file").symlink_to(outside / "fresh.txt")
    out = _expect(_watch(tmp_path, [worker]), 1)
    line = _line(out, "w1")
    assert _state(out, "w1") == "STALLED"
    assert re.search(r"\bfiles=3\b", line), line
    assert str(tree / "a.txt") in line


# --- C-07: the script's own source (NFR-01, NFR-02) ------------------------------------------

_FORBIDDEN_MODULES = frozenset({"subprocess", "signal", "multiprocessing"})
_FORBIDDEN_OS_CALLS = frozenset(
    {"kill", "killpg", "system", "popen", "posix_spawn", "posix_spawnp", "startfile"}
)
_FORBIDDEN_OS_PREFIXES = ("exec", "spawn")


def _import_roots(tree: ast.AST) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def _is_process_control(name: str) -> bool:
    return name in _FORBIDDEN_OS_CALLS or name.startswith(_FORBIDDEN_OS_PREFIXES)


def _os_process_calls(tree: ast.AST) -> list[str]:
    """`os.<name>(...)` calls that start or stop a process, and `from os import <name>`."""
    found: list[str] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "os"
            and _is_process_control(node.func.attr)
        ):
            found.append(f"os.{node.func.attr}")
        elif (
            isinstance(node, ast.ImportFrom) and node.module == "os" and node.level == 0
        ):
            found.extend(
                f"os.{alias.name}"
                for alias in node.names
                if _is_process_control(alias.name)
            )
    return found


def _source_faults(source: str) -> list[str]:
    """What breaks NFR-01 (a module outside the standard library) or NFR-02 (a process started
    or stopped); empty when the source is clean."""
    tree = ast.parse(source)
    roots = _import_roots(tree)
    faults = [f"not standard library: {name}" for name in sorted(roots - _stdlib())]
    faults += [f"process module: {name}" for name in sorted(roots & _FORBIDDEN_MODULES)]
    faults += [f"process call: {name}" for name in _os_process_calls(tree)]
    return faults


def _stdlib() -> frozenset[str]:
    return frozenset(sys.stdlib_module_names)


def _unguarded_tomllib_imports(source: str) -> list[int]:
    """Lines that import `tomllib` outside an `if` whose test reads `sys.version_info`."""
    tree = ast.parse(source)
    guarded: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and "version_info" in ast.unparse(node.test):
            guarded.update(id(child) for child in ast.walk(node))
    return [
        node.lineno
        for node in ast.walk(tree)
        if id(node) not in guarded
        and (
            (
                isinstance(node, ast.Import)
                and any(a.name == "tomllib" for a in node.names)
            )
            or (isinstance(node, ast.ImportFrom) and node.module == "tomllib")
        )
    ]


def test_the_source_checks_see_what_they_are_for() -> None:
    """Known positives, then near-misses, for the two scans on the real script below."""
    assert _source_faults("import yaml\n") == ["not standard library: yaml"]
    assert _source_faults("from yaml import safe_load\n") == [
        "not standard library: yaml"
    ]
    assert _source_faults("import subprocess\n") == ["process module: subprocess"]
    assert _source_faults("from multiprocessing import Pool\n") == [
        "process module: multiprocessing"
    ]
    assert _source_faults("import os\nos.kill(1, 9)\n") == ["process call: os.kill"]
    assert _source_faults("import os\nos.execv('x', [])\n") == [
        "process call: os.execv"
    ]
    assert _source_faults("from os import system\n") == ["process call: os.system"]
    assert (
        _source_faults(
            "import argparse\nimport os\nfrom pathlib import Path\nos.scandir('.')\n"
        )
        == []
    )
    assert _unguarded_tomllib_imports("import tomllib\n") == [1]
    assert _unguarded_tomllib_imports("from tomllib import loads\n") == [1]
    guarded = "import sys\nif sys.version_info >= (3, 11):\n    import tomllib\n"
    assert _unguarded_tomllib_imports(guarded) == []


def test_tc09_the_script_is_standard_library_and_controls_no_process() -> None:
    source = _SCRIPT.read_text(encoding="utf-8")
    assert "watch" in source.lower(), "this is not the watcher's source"
    assert _source_faults(source) == []


def test_the_toml_reader_is_imported_only_after_a_version_check() -> None:
    """Addition (NFR-03): `tomllib` is new in Python 3.11, so an older Python must reach the
    script's own message and exit 2 before the import fails."""
    source = _SCRIPT.read_text(encoding="utf-8")
    assert "tomllib" in source
    assert _unguarded_tomllib_imports(source) == []
