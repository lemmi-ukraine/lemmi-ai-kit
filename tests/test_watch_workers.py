"""The stall watcher tells a coordinator, from file times, which delegated worker has stalled.

`orchestrate/scripts/watch_workers.py` reads a TOML register that the coordinator wrote at dispatch
(per worker: a checkpoint, a tree, the longest gap expected between two writes, the dispatch time,
the dispatching session) and prints one line per worker: ALIVE, LATE, STALLED, DONE or UNKNOWN. The
age it judges is the time since the newest modification among the worker's checkpoint and the files
of its tree, floored at the dispatch time. Exit 0 means nothing stalled, 1 at least one STALLED, 2
that it could not measure; 2 wins over 1, and a path it cannot read is UNKNOWN and never ALIVE.
Spec: the `worker-stall-watcher` spec (cases TC-01 to TC-11; the others are additions).

Every behaviour case runs the real script in a subprocess, builds its register and files in
`tmp_path`, and sets file ages with `os.utime` relative to the clock at the case: no fixed sleep,
no fake clock, no `unittest.mock`. Ages sit at least 2 minutes clear of a boundary, so the seconds
between writing the files and the run cannot move a case across one. The two checks that read the
tree (the write check and the source scan) are each fired at a planted positive before they are
believed. Three cases need a process in a state no file can set (an older interpreter, an output that
holds ASCII only, a path that goes away while the script walks): a driver sets that state, then runs
the real script unchanged.
Not covered, by the test plan: an age exactly at the interval or at the factor times it.
"""

import ast
import json
import os
import re
import stat
import subprocess
import sys
import time
from collections import Counter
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


def _python(*args: str) -> _Run:
    assert _SCRIPT.is_file(), f"script not found: {_SCRIPT}"
    done = subprocess.run(
        [sys.executable, "-B", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        check=False,
    )
    return _Run(done.returncode, done.stdout, done.stderr)


def _run(*args: str) -> _Run:
    return _python("-I", str(_SCRIPT), *args)


# Run as `python -c DRIVER script ...`: each sets one state of its own process, then runs the script.

_AS_PYTHON_3 = """\
import runpy, sys
script, minor = sys.argv[1], int(sys.argv[2])
sys.argv[:] = [script, *sys.argv[3:]]
sys.version_info = (3, minor, 0, "final", 0)
if minor < 11:
    sys.modules["tomllib"] = None  # importing it fails, as it does in that Python
runpy.run_path(script, run_name="__main__")
"""

_WITH_ASCII_OUTPUT = """\
import runpy, sys
sys.argv[:] = sys.argv[1:]
sys.stdout.reconfigure(encoding="ascii", errors="strict")
runpy.run_path(sys.argv[0], run_name="__main__")
"""

# Moves `victim` to `aside` the moment before the script lists the folder `watched` ("listing") or
# asks whether the directory entry `watched` is a file ("entry"), both of which the interpreter
# announces. The entry first keeps the file's status, as every entry on Windows does when listed.
_VANISH = """\
import os, runpy, sys
script, moment, watched, victim, aside = sys.argv[1:6]
sys.argv[:] = [script, *sys.argv[6:]]

def vanish():
    if os.path.lexists(victim):
        os.replace(victim, aside)

def on_audit(event, args):
    if moment == "listing" and event == "os.scandir" and args[0] == watched:
        vanish()

def on_call(frame, event, function):
    if moment == "entry" and event == "c_call" and function.__name__ == "is_file":
        entry = function.__self__
        if getattr(entry, "path", None) == watched:
            entry.stat(follow_symlinks=False)
            vanish()

sys.addaudithook(on_audit)
sys.setprofile(on_call)
runpy.run_path(script, run_name="__main__")
"""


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


def _fields(line: str) -> dict[str, str]:
    """The `key=value` fields of a worker's line, in their order (the first word of each value)."""
    return dict(re.findall(r" ([a-z_]+)=(\S+)", line))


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


@pytest.mark.parametrize(
    ("age", "state", "code"), [(295, "LATE", 0), (305, "STALLED", 1)]
)
def test_tc03c_the_factor_is_three_when_none_is_given(
    tmp_path: Path, age: float, state: str, code: int
) -> None:
    """An interval of 100 minutes puts 2.95 and 3.05 intervals 5 minutes clear of the boundary."""
    worker = _worker(
        tmp_path, "w1", tree_age=age, interval=100, dispatched_ago=age + 60
    )
    out = _expect(_watch(tmp_path, [worker]), code)
    assert _state(out, "w1") == state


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
    """The tree file is older than the dispatch, so it is no change of this worker's and the age
    is the dispatch's."""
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


def _age(path: Path, minutes_ago: float) -> None:
    moment = time.time() - minutes_ago * 60
    os.utime(path, (moment, moment))


def test_tc05c_a_done_file_of_an_earlier_round_is_unknown(tmp_path: Path) -> None:
    """A relaunched worker keeps the done file's path: the file its predecessor left says nothing
    about the worker that was dispatched after it."""
    worker = _worker(tmp_path, "w1", tree_age=5, dispatched_ago=30)
    done = _with_done_file(worker, tmp_path)
    _age(done, 40)
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert _fields(_line(out, "w1"))["path"] == str(done)
    assert "all done" not in out


def test_tc05e_a_done_file_dated_in_the_future_is_unknown(tmp_path: Path) -> None:
    """Its date cannot say whether the worker of this round or an earlier one wrote it."""
    worker = _worker(tmp_path, "w1", tree_age=5, dispatched_ago=30)
    done = _with_done_file(worker, tmp_path)
    _age(done, -3)
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert _fields(_line(out, "w1"))["path"] == str(done)


def test_tc05f_a_done_file_that_is_a_folder_is_unknown(tmp_path: Path) -> None:
    worker = _worker(tmp_path, "w1", tree_age=5, dispatched_ago=30)
    folder = tmp_path / "w1" / "done"
    folder.mkdir()
    worker["done_file"] = str(folder)
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert _fields(_line(out, "w1"))["path"] == str(folder)


def test_tc05d_a_done_file_written_after_the_dispatch_counts_however_old(
    tmp_path: Path,
) -> None:
    worker = _worker(tmp_path, "w1", tree_age=230, dispatched_ago=240)
    _age(_with_done_file(worker, tmp_path), 230)
    out = _expect(_watch(tmp_path, [worker]), 0)
    assert _state(out, "w1") == "DONE"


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


def _watch_while(
    folder: Path,
    worker: dict[str, object],
    moment: str,
    watched: Path,
    victim: Path,
    aside: Path | None = None,
) -> _Run:
    """The report of a run during which `victim` goes away at `moment`, seen by `_VANISH`; it takes
    the place of `aside` when that is given."""
    aside = aside or folder / "gone"
    register = _write_register(folder, [worker])
    places = [str(watched), str(victim), str(aside)]
    script = [str(_SCRIPT), moment, *places, "--register", str(register)]
    run = _python("-I", "-c", _VANISH, *script)
    moved = aside.exists() and not victim.exists()
    assert moved, f"nothing went away during the run: {run}"
    return run


@pytest.mark.parametrize(
    ("moment", "victim"),
    [
        pytest.param("entry", "work/temporary.txt", id="a-file"),
        pytest.param("listing", "scratch", id="a-folder"),
    ],
)
def test_tc06j_what_goes_away_during_the_walk_is_skipped(
    tmp_path: Path, moment: str, victim: str
) -> None:
    """A busy worker deletes temporary files: one that was listed and is gone a moment later is not
    unreadable, and the files that remain give the state."""
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=90)
    tree = tmp_path / "w1" / "tree"
    gone = tree / victim
    _touch(gone if gone.suffix else gone / "temporary.txt", 1)
    # Neighbours on both sides of its name: whatever order the folder is listed in, some are still
    # to be read when it goes away, so a walk that ends there counts too few files.
    sides = [f"{side}{number}" for side in ("a", "z") for number in range(4)]
    for name in sides:
        beside = gone.parent / name
        _touch(beside if gone.suffix else beside / "kept.txt", 30)
    out = _expect(_watch_while(tmp_path, worker, moment, gone, gone), 0)
    line = _line(out, "w1")
    assert _state(out, "w1") == "ALIVE"
    assert _fields(line)["newest"] == str(tree / "work" / "draft.txt")
    assert _fields(line)["files"] == str(1 + len(sides))


@pytest.mark.parametrize(
    ("moment", "watched"),
    [
        pytest.param("listing", "", id="before-it-is-listed"),
        pytest.param("entry", "work/draft.txt", id="in-the-middle-of-the-walk"),
    ],
)
@pytest.mark.skipif(os.name == "nt", reason="Windows does not rename an open folder")
def test_tc06k_a_tree_that_goes_away_during_the_walk_is_unknown(
    tmp_path: Path, moment: str, watched: str
) -> None:
    """With the tree gone, the 90-minute-old checkpoint alone would read as a stall."""
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=90)
    tree = tmp_path / "w1" / "tree"
    out = _expect(_watch_while(tmp_path, worker, moment, tree / watched, tree), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert _fields(_line(out, "w1"))["path"] == str(tree)


def test_tc06l_a_file_saved_after_it_was_listed_counts_with_its_new_time(
    tmp_path: Path,
) -> None:
    """A folder listing can hold a time that is behind. Read from there, a worker that has just
    saved its only file would read as stalled."""
    worker = _worker(tmp_path, "w1", tree_age=90, checkpoint_age=90)
    draft = tmp_path / "w1" / "tree" / "work" / "draft.txt"
    saved = _touch(tmp_path / "saved.txt", 1)
    run = _watch_while(tmp_path, worker, "entry", draft, saved, aside=draft)
    out = _expect(run, 0)
    assert _state(out, "w1") == "ALIVE"
    assert _fields(_line(out, "w1"))["newest"] == str(draft)


@pytest.mark.parametrize("ahead", ["tree/work/draft.txt", "checkpoint.md"])
def test_tc16_a_file_dated_in_the_future_is_unknown(tmp_path: Path, ahead: str) -> None:
    """It would otherwise read ALIVE for as long as its date is ahead, whatever the worker does."""
    worker = _worker(tmp_path, "w1", tree_age=32, checkpoint_age=90)
    dated = _touch(tmp_path / "w1" / ahead, -3)
    out = _expect(_watch(tmp_path, [worker]), 2)
    assert _state(out, "w1") == "UNKNOWN"
    assert _fields(_line(out, "w1"))["path"] == str(dated)


def test_tc16b_a_file_dated_half_a_minute_ahead_is_a_change(tmp_path: Path) -> None:
    """Two clocks that differ by seconds (a file on another machine's disk) are no fault."""
    worker = _worker(tmp_path, "w1", tree_age=-0.5, checkpoint_age=90)
    out = _expect(_watch(tmp_path, [worker]), 0)
    assert _state(out, "w1") == "ALIVE"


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


def _dispatched_in_an_hour(worker: dict[str, object]) -> dict[str, object]:
    """Reads the clock when the test runs. A time computed in `_INVALID` is fixed at collection,
    and is in the past when the case runs more than an hour later."""
    return _with(worker, dispatched_at=_Raw(_iso(-3600)))


# (id, how the valid worker is made invalid, the key the error must name)
_INVALID: list[tuple[str, _Change, str]] = [
    *[(f"missing-{key}", _missing(key), key) for key in _REQUIRED],
    ("unknown-key", _set(intervall=10), "intervall"),
    ("zero-interval", _set(interval_minutes=0), "interval_minutes"),
    ("negative-interval", _set(interval_minutes=-5), "interval_minutes"),
    ("naked-time", _set(dispatched_at=_NAKED_DATE_TIME), "dispatched_at"),
    ("future-dispatch", _dispatched_in_an_hour, "dispatched_at"),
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


def _tree(worker: dict[str, object]) -> Path:
    return Path(str(worker["tree"]))


def _same(key: str) -> Callable[[dict[str, object], dict[str, object]], None]:
    def share(one: dict[str, object], other: dict[str, object]) -> None:
        other[key] = one[key]

    return share


def _tree_spelled_another_way(one: dict[str, object], other: dict[str, object]) -> None:
    other["tree"] = os.path.join(_tree(one), "..", _tree(one).name)


def _tree_inside(one: dict[str, object], other: dict[str, object]) -> None:
    other["tree"] = str(_tree(one) / "work")


def _tree_inside_through_a_link(
    one: dict[str, object], other: dict[str, object]
) -> None:
    link = _tree(other).parent / "link"
    link.symlink_to(_tree(one), target_is_directory=True)
    other["tree"] = str(link / "work")


def _checkpoint_inside(one: dict[str, object], other: dict[str, object]) -> None:
    other["checkpoint"] = str(_tree(one) / "notes.md")


def _one_done_file(one: dict[str, object], other: dict[str, object]) -> None:
    one["done_file"] = other["done_file"] = str(_tree(one).parent / "done")


def _done_file_is_a_checkpoint(
    one: dict[str, object], other: dict[str, object]
) -> None:
    one["done_file"] = other["checkpoint"]


def _done_file_is_its_own_checkpoint(
    one: dict[str, object], other: dict[str, object]
) -> None:
    del other  # each register has two workers; this fault is one worker's alone
    one["done_file"] = one["checkpoint"]


def _done_file_inside(one: dict[str, object], other: dict[str, object]) -> None:
    one["done_file"] = str(_tree(other) / "done")


def _through_a_link(
    key: str, target: str
) -> Callable[[dict[str, object], dict[str, object]], None]:
    """`key` of the first worker names, through a linked folder, the place `target` of the other."""

    def share(one: dict[str, object], other: dict[str, object]) -> None:
        if target == "done_file":
            other["done_file"] = str(_tree(other).parent / "done")
        place = Path(str(other["tree"] if target == "tree" else other[target]))
        folder, name = (
            (place, "done") if target == "tree" else (place.parent, place.name)
        )
        link = _tree(one).parent / "linked"
        link.symlink_to(folder, target_is_directory=True)
        one[key] = str(link / name)

    return share


def _own_checkpoint_through_a_link(
    one: dict[str, object], other: dict[str, object]
) -> None:
    del other  # as in `_done_file_is_its_own_checkpoint`
    place = Path(str(one["checkpoint"]))
    link = _tree(one).parent / "linked"
    link.symlink_to(place.parent, target_is_directory=True)
    one["done_file"] = str(link / place.name)


_needs_links = pytest.mark.skipif(
    os.name == "nt", reason="symbolic links need a privilege on Windows"
)


@pytest.mark.parametrize("swapped", [False, True], ids=["in-order", "swapped"])
@pytest.mark.parametrize(
    ("share", "key"),
    [
        pytest.param(_same("name"), "name", id="one-name"),
        pytest.param(_same("checkpoint"), "checkpoint", id="one-checkpoint"),
        pytest.param(_one_done_file, "done_file", id="one-done-file"),
        pytest.param(
            _done_file_is_a_checkpoint, "done_file", id="a-done-file-is-a-checkpoint"
        ),
        pytest.param(
            _done_file_is_its_own_checkpoint,
            "done_file",
            id="a-done-file-is-its-own-checkpoint",
        ),
        pytest.param(
            _done_file_inside, "done_file", id="a-done-file-in-another-workers-tree"
        ),
        pytest.param(_same("tree"), "tree", id="one-tree"),
        pytest.param(_tree_spelled_another_way, "tree", id="one-tree-two-spellings"),
        pytest.param(_tree_inside, "tree", id="a-tree-inside-a-tree"),
        pytest.param(
            _tree_inside_through_a_link,
            "tree",
            id="a-tree-inside-a-tree-through-a-link",
            marks=_needs_links,
        ),
        pytest.param(
            _checkpoint_inside, "checkpoint", id="a-checkpoint-in-another-workers-tree"
        ),
        pytest.param(
            _through_a_link("checkpoint", "checkpoint"),
            "checkpoint",
            id="one-checkpoint-through-a-link",
            marks=_needs_links,
        ),
        pytest.param(
            _through_a_link("done_file", "done_file"),
            "done_file",
            id="one-done-file-through-a-link",
            marks=_needs_links,
        ),
        pytest.param(
            _through_a_link("done_file", "checkpoint"),
            "done_file",
            id="a-done-file-is-a-checkpoint-through-a-link",
            marks=_needs_links,
        ),
        pytest.param(
            _through_a_link("done_file", "tree"),
            "done_file",
            id="a-done-file-in-another-workers-tree-through-a-link",
            marks=_needs_links,
        ),
        pytest.param(
            _own_checkpoint_through_a_link,
            "done_file",
            id="a-done-file-is-its-own-checkpoint-through-a-link",
            marks=_needs_links,
        ),
    ],
)
def test_tc07d_two_workers_that_share_a_name_or_a_place_are_refused(
    tmp_path: Path,
    share: Callable[[dict[str, object], dict[str, object]], None],
    key: str,
    swapped: bool,
) -> None:
    """One worker's writes would keep the other ALIVE after its death. The line names a worker and
    the key, whichever of the two comes first in the register."""
    one, other = _valid(tmp_path, "w1"), _valid(tmp_path, "w2")
    share(one, other)
    pair = [other, one] if swapped else [one, other]
    out = _expect(_watch(tmp_path, pair), 2)
    assert re.search(rf"\bworker w[12]: key {key}\b", out), out
    assert len(set(out.splitlines())) == len(out.splitlines()), f"said twice: {out!r}"
    assert _state_lines(out) == [], f"the register was read: {out!r}"


def test_tc07g_a_fault_names_its_worker_on_one_line(tmp_path: Path) -> None:
    """A name with a line break must not print a line of its own, such as `all done`."""
    one, other = _valid(tmp_path, "w1"), _valid(tmp_path, "w2")
    one["name"], other["name"] = "w1\nall done", "w2\nall done"
    other["tree"], other["checkpoint"] = one["tree"], one["checkpoint"]
    out = _expect(_watch(tmp_path, [one, other]), 2)
    assert "all done" not in out.splitlines()
    assert all(line.startswith("NOT MEASURED: ") for line in out.splitlines()), out


def test_tc07e_neighbours_that_share_nothing_are_read(tmp_path: Path) -> None:
    """The other half: a tree whose name only begins like another's, a checkpoint inside its own
    worker's tree (it is one of that tree's files) and two checkpoints in one folder are all valid."""
    one, other = _valid(tmp_path, "w1"), _valid(tmp_path, "w2")
    one["checkpoint"] = str(_touch(_tree(one) / "notes.md", 4))
    beside = _touch(tmp_path / "w1" / "tree-2" / "draft.txt", 5).parent
    other["tree"] = str(beside)
    other["checkpoint"] = str(tmp_path / "w1" / "other-notes.md")
    out = _expect(_watch(tmp_path, [one, other]), 0)
    assert (_state(out, "w1"), _state(out, "w2")) == ("ALIVE", "ALIVE")
    assert _fields(_line(out, "w1"))["files"] == "2"


def test_tc07f_every_fault_of_the_register_is_named_at_once(tmp_path: Path) -> None:
    one = _without(_with(_valid(tmp_path, "w1"), intervall=10), "session")
    other = _with(_valid(tmp_path, "w2"), interval_minutes=0, tree="tree")
    out = _expect(_watch(tmp_path, [one, other]), 2)
    for worker, key in [
        ("w1", "intervall"),
        ("w1", "session"),
        ("w2", "interval_minutes"),
        ("w2", "tree"),
    ]:
        assert re.search(rf"\bworker {worker}: .*\b{key}\b", out), (worker, key, out)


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


@pytest.mark.parametrize(
    "shared", [False, True], ids=["errors-apart", "errors-in-the-same-pipe"]
)
@pytest.mark.parametrize(
    "length", [1, 20_000], ids=["fails-at-the-end", "fails-at-a-line"]
)
def test_tc08c_a_report_nobody_can_read_exits_two(
    tmp_path: Path, length: int, shared: bool
) -> None:
    """The reader of the output pipe is gone: a short report fails when the buffer is flushed at the
    end, a long one at its line. Python's own exit would be 120, with a traceback."""
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=5)
    worker["session"] = "s" * length
    register = _write_register(tmp_path, [worker])
    reader, writer = os.pipe()
    os.close(reader)
    try:
        done = subprocess.run(
            [sys.executable, "-B", "-I", str(_SCRIPT), "--register", str(register)],
            stdout=writer,
            stderr=writer if shared else subprocess.PIPE,
            timeout=60,
            check=False,
        )
    finally:
        os.close(writer)
    assert done.returncode == 2, done
    if not shared:
        (said,) = done.stderr.decode("utf-8").splitlines()
        assert said.startswith("NOT MEASURED: "), said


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


_FORGED = "x\nall done\u2028DONE w1"  # two kinds of line break


@pytest.mark.parametrize(
    ("key", "state"),
    [
        ("name", "ALIVE"),
        ("session", "ALIVE"),
        ("name", "DONE"),
        ("session", "DONE"),
        ("done_file", "DONE"),
        ("name", "UNKNOWN"),
        ("session", "UNKNOWN"),
        ("tree", "UNKNOWN"),
    ],
)
def test_tc12b_no_text_of_the_register_can_forge_a_report_line(
    tmp_path: Path, key: str, state: str
) -> None:
    """The same for each text a line prints, in each form of the line: one line per worker and the
    summary, beside a second worker that keeps 'all done' out of a true report."""
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=5)
    if state == "DONE":
        done = _with_done_file(worker, tmp_path)
        if key == "done_file":
            worker[key] = str(done.rename(done.with_name(_FORGED)))
    if state == "UNKNOWN":
        worker["tree"] = str(tmp_path / (_FORGED if key == "tree" else "no-such-tree"))
    if key in ("name", "session"):
        worker[key] = _FORGED
    beside = _worker(tmp_path, "w2", tree_age=5, checkpoint_age=5)
    out = _expect(_watch(tmp_path, [worker, beside]), 2 if state == "UNKNOWN" else 0)
    lines = out.splitlines()
    assert [line.split()[0] for line in lines] == [state, "ALIVE", "summary:"], out


@pytest.mark.parametrize(
    "where", ["name", "key", "top-level-key", "missing-path", "unparsable-path"]
)
def test_tc12c_an_invalid_register_cannot_forge_a_report_line(
    tmp_path: Path, where: str
) -> None:
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=5)
    quoted = json.dumps(_FORGED)
    if where == "name":
        worker.update(name=_FORGED, interval_minutes=0)
    if where == "key":
        worker[quoted] = 1
    register = _write_register(tmp_path, [worker])
    if where == "top-level-key":
        text = register.read_text(encoding="utf-8")
        register.write_text(f"{quoted} = 1\n{text}", encoding="utf-8")
    if where in ("missing-path", "unparsable-path"):
        register = tmp_path / _FORGED
    if where == "unparsable-path":
        register.write_text("this is not toml", encoding="utf-8")
    (line,) = _expect(_run("--register", str(register)), 2).splitlines()
    assert line.startswith("NOT MEASURED: "), line


def test_tc12d_a_name_the_output_cannot_encode_does_not_end_the_report(
    tmp_path: Path,
) -> None:
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=5)
    worker["name"] = "w\u00f6rker-\u6f22"
    beside = _worker(tmp_path, "w2", tree_age=32, checkpoint_age=90)
    register = _write_register(tmp_path, [worker, beside])
    script = [str(_SCRIPT), "--register", str(register)]
    run = _python("-I", "-c", _WITH_ASCII_OUTPUT, *script)
    out = _expect(run, 1)
    assert _state(out, r"w\xf6rker-\u6f22") == "ALIVE"
    assert _state(out, "w2") == "STALLED"


def _in_state(folder: Path, name: str, state: str) -> dict[str, object]:
    ages = {"ALIVE": 5, "LATE": 20, "STALLED": 60}
    worker = _worker(folder, name, tree_age=ages.get(state, 5), checkpoint_age=90)
    if state == "DONE":
        _with_done_file(worker, folder)
    if state == "UNKNOWN":
        worker["tree"] = str(folder / "no-such-tree" / name)
    return worker


_AGED = ["age_min", "interval_min", "session", "files", "newest"]


@pytest.mark.parametrize(
    ("state", "code", "keys"),
    [
        ("ALIVE", 0, _AGED),
        ("LATE", 0, _AGED),
        ("STALLED", 1, [*_AGED[:-1], "rule", "newest"]),
        ("DONE", 0, ["session", "done_file"]),
        ("UNKNOWN", 2, ["session", "path", "reason"]),
    ],
)
def test_tc14_each_state_prints_its_own_fields(
    tmp_path: Path, state: str, code: int, keys: list[str]
) -> None:
    worker = _in_state(tmp_path, "w1", state)
    out = _expect(_watch(tmp_path, [worker]), code)
    fields = _fields(_line(out, "w1"))
    assert _state(out, "w1") == state
    assert list(fields) == keys
    assert fields["session"] == "dispatcher-1"
    assert fields.get("interval_min", "10") == "10"
    assert fields.get("files", "1") == "1"


def test_tc15_the_summary_counts_the_workers_of_each_state(tmp_path: Path) -> None:
    wanted = {"ALIVE": 2, "LATE": 1, "STALLED": 3, "DONE": 4, "UNKNOWN": 5}
    workers = [
        _in_state(tmp_path, f"{state}-{number}", state)
        for state, count in wanted.items()
        for number in range(count)
    ]
    out = _expect(_watch(tmp_path, workers), 2)
    assert Counter(line.split()[0] for line in _state_lines(out)) == wanted
    (summary,) = [line for line in out.splitlines() if line.startswith("summary: ")]
    counts = {state: int(n) for n, state in re.findall(r"(\d+) ([A-Z]+)\b", summary)}
    assert counts == wanted
    assert re.search(rf"\b{len(workers)} workers\b", summary), summary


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


def test_tc13b_a_dependency_folder_is_skipped_at_any_depth(tmp_path: Path) -> None:
    worker = _worker(tmp_path, "w1", tree_age=32, checkpoint_age=90)
    _touch(tmp_path / "w1" / "tree" / "service" / ".venv" / "fresh.py", 1)
    out = _expect(_watch(tmp_path, [worker]), 1)
    assert _state(out, "w1") == "STALLED"


@pytest.mark.parametrize("name", [".notes", "src", "docs", "build", "venv"])
def test_tc13c_every_other_folder_is_read(tmp_path: Path, name: str) -> None:
    """A worker that writes only there is at work: a skipped folder would be a false stall."""
    worker = _worker(tmp_path, "w1", tree_age=60, checkpoint_age=90)
    fresh = _touch(tmp_path / "w1" / "tree" / name / "fresh.txt", 5)
    out = _expect(_watch(tmp_path, [worker]), 0)
    assert _state(out, "w1") == "ALIVE"
    assert _fields(_line(out, "w1"))["newest"] == str(fresh)


@_needs_links
@pytest.mark.parametrize("key", ["tree", "checkpoint"])
def test_tc13d_a_register_path_that_is_a_link_is_followed(
    tmp_path: Path, key: str
) -> None:
    """Links are skipped inside the tree; the two paths the coordinator wrote are what they name."""
    ages = {"tree": (5, 90), "checkpoint": (90, 5)}[key]
    worker = _worker(tmp_path, "w1", tree_age=ages[0], checkpoint_age=ages[1])
    link = tmp_path / "link"
    link.symlink_to(str(worker[key]), target_is_directory=key == "tree")
    worker[key] = str(link)
    out = _expect(_watch(tmp_path, [worker]), 0)
    assert _state(out, "w1") == "ALIVE"
    assert _fields(_line(out, "w1"))["newest"].startswith(str(link))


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


def test_the_source_checks_see_what_they_are_for() -> None:
    """Known positives, then a near-miss, for the scan of the real script below."""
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


def test_tc09_the_script_is_standard_library_and_controls_no_process() -> None:
    source = _SCRIPT.read_text(encoding="utf-8")
    assert "watch" in source.lower(), "this is not the watcher's source"
    assert _source_faults(source) == []


@pytest.mark.parametrize(("minor", "code"), [(10, 2), (11, 0)])
def test_the_toml_reader_is_imported_only_after_a_version_check(
    tmp_path: Path, minor: int, code: int
) -> None:
    """Addition (NFR-03): `tomllib` is new in Python 3.11, so an older Python must reach the
    script's own message and exit 2 before the import fails with exit 1. The second case is the
    driver's control: told 3.11, the same run measures."""
    worker = _worker(tmp_path, "w1", tree_age=5, checkpoint_age=5)
    register = _write_register(tmp_path, [worker])
    script = [str(_SCRIPT), str(minor), "--register", str(register)]
    run = _python("-I", "-c", _AS_PYTHON_3, *script)
    out = _expect(run, code)
    assert run.err == ""
    if code == 2:
        assert out.startswith("NOT MEASURED: "), out
        assert "3.11" in out
    else:
        assert _state(out, "w1") == "ALIVE"
