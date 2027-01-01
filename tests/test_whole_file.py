"""`whole_file.write_whole`: a file is replaced whole or not at all (team-progress-and-docs,
design 3). The scaffold writes every file through it, so tests/test_scaffold_links.py holds the
rest: a refused replace, an interrupt, a link at the temporary name, the mode, a read-only file.

The swap of the new file for the old one is tried again while another program holds the old one,
in every writer of the kit that swaps a file in.

A file that is no longer as the caller read it stays as it is. tests/test_saved_meanwhile.py holds that
for each command that rewrites a person's file.
"""

from __future__ import annotations

import ast
import contextlib
import datetime
import errno
import importlib.util
import io
import os
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Generator
from pathlib import Path
from typing import NamedTuple, cast

import pytest

from lemmi_ai_kit import usage_sweep
from lemmi_ai_kit.usage_sweep import (
    STATUS_NAME,
    ExtractorRun,
    RunState,
    StatusReason,
    SweepPlace,
    run_extractor,
    write_status,
)
from lemmi_ai_kit.whole_file import ChangedMeanwhile, write_whole

OLD = b"the old page\n"
NEW = b"a line of the new page\n" * 100

PACK = Path(__file__).resolve().parents[1] / "plugins" / "core"
ORIGINAL = PACK / "src" / "lemmi_ai_kit" / "whole_file.py"
# The script that runs on its own, so it holds a copy of the swap.
REVIEW_WEIGHT = PACK / "skills" / "post-task-review" / "scripts" / "review_weight.py"

# The writer is named on the command line: the one under test, or a write in place, which is the
# control. The exit code is the error's number.
LIMITED_DRIVER = """\
import resource
import signal
import sys
from pathlib import Path

from lemmi_ai_kit.whole_file import write_whole

path, size, writer = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
# Process state: no file of this process may grow past the limit, and growing past it is an error
# of the write, not a signal that ends the process.
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]
resource.setrlimit(resource.RLIMIT_FSIZE, (size // 2, hard))
write = write_whole if writer == "whole" else Path.write_bytes
try:
    write(path, sys.stdin.buffer.read())
except OSError as error:
    sys.exit(error.errno)
"""


def test_a_write_makes_the_file_and_replaces_it_and_leaves_nothing_beside_it(
    tmp_path: Path,
) -> None:
    path = tmp_path / "page.md"
    for content in (OLD, NEW):
        write_whole(path, content)
        assert path.read_bytes() == content
        assert os.listdir(tmp_path) == ["page.md"]


def test_the_new_file_has_the_old_ones_rights_before_it_has_a_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is made for its owner alone, so nobody who may not read the old file can open it at any moment.
    A new page is made with what the umask leaves, which it keeps. On Windows the mode says only whether a
    file may be written, so there the test holds what is asked for, and the order."""
    path = tmp_path / "page.md"
    steps: list[tuple[str, int, int]] = []
    make, set_rights, swap = os.open, os.chmod, os.replace

    def made(file: str | os.PathLike[str], flags: int, mode: int) -> int:
        steps.append(("made", 0, mode))
        return make(file, flags, mode)

    def noted(step: str, file: str | os.PathLike[str]) -> None:
        status = os.stat(file)
        steps.append((step, status.st_size, stat.S_IMODE(status.st_mode)))

    def rights(file: str | os.PathLike[str], mode: int) -> None:
        noted("rights", file)
        set_rights(file, mode)

    def swapped(file: str | os.PathLike[str], onto: str | os.PathLike[str]) -> None:
        noted("swapped", file)
        swap(file, onto)

    old_umask = os.umask(0o022)
    # Replaces functions to note the new file at each step (AGENTS.md, Testing model): each passes its
    # call on.
    with monkeypatch.context() as patched:
        patched.setattr(os, "open", made)
        patched.setattr(os, "chmod", rights)
        patched.setattr(os, "replace", swapped)
        try:
            write_whole(path, OLD)
            first = [*steps]
            set_rights(path, 0o640)
            steps.clear()
            write_whole(path, NEW)
        finally:
            os.umask(old_umask)

    posix = sys.platform != "win32"
    assert first == [
        ("made", 0, 0o666),
        ("swapped", len(OLD), 0o644 if posix else 0o666),
    ]
    assert steps == [
        ("made", 0, 0o600),
        ("rights", 0, 0o600 if posix else 0o666),
        ("swapped", len(NEW), 0o640 if posix else 0o666),
    ]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such bits")
@pytest.mark.parametrize("mode", [0o4755, 0o2755], ids=oct)
def test_a_file_keeps_the_bits_that_a_write_takes_away(
    tmp_path: Path, mode: int
) -> None:
    """Linux and macOS take them from a file that an ordinary user writes into; root keeps them."""
    path = tmp_path / "page.md"
    path.write_bytes(OLD)
    path.chmod(mode)
    write_whole(path, NEW, was=OLD)
    assert stat.S_IMODE(path.stat().st_mode) == mode


@pytest.mark.skipif(sys.platform == "win32", reason="the size limit is POSIX")
@pytest.mark.parametrize(
    ("writer", "left"),
    [("whole", OLD), ("in place", NEW[: len(NEW) // 2])],
)
def test_a_write_that_stops_half_way_leaves_the_old_file_whole(
    tmp_path: Path, writer: str, left: bytes
) -> None:
    """In a process whose files may not grow past half of the new bytes. The write in place shows
    that the limit stops a write half way."""
    folder = tmp_path / "project"
    folder.mkdir()
    path = folder / "page.md"
    path.write_bytes(OLD)
    driver = tmp_path / "driver.py"
    driver.write_text(LIMITED_DRIVER, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-B", str(driver), str(path), str(len(NEW)), writer],
        input=NEW,
        capture_output=True,
        timeout=120,
        check=False,
    )
    assert (done.returncode, done.stderr) == (errno.EFBIG, b"")
    assert path.read_bytes() == left
    assert os.listdir(folder) == ["page.md"]


# --- a file that changed since the caller read it ---------------------------------------------


@pytest.mark.parametrize("was", [OLD, None], ids=["the old page", "no page"])
def test_a_file_that_is_as_the_caller_read_it_is_written(
    tmp_path: Path, was: bytes | None
) -> None:
    path = tmp_path / "page.md"
    if was is not None:
        path.write_bytes(was)
    write_whole(path, NEW, was=was)
    assert path.read_bytes() == NEW and os.listdir(tmp_path) == ["page.md"]


def _saved(path: Path) -> None:
    path.write_bytes(SAVED.encode())


def _saved_as_long(path: Path) -> None:
    """One letter for another, as in a name that somebody corrects."""
    path.write_bytes(OLD.replace(b"old", b"odd"))


def _a_folder(path: Path) -> None:
    path.unlink()
    path.mkdir()


def _a_link(path: Path) -> None:
    """The file moved, and a link that leads to it: the text behind the name is the same."""
    moved = path.rename(path.with_name("moved.md"))
    try:
        path.symlink_to(moved.name)
    except OSError as error:
        pytest.skip(f"no symlink here ({type(error).__name__})")


@pytest.mark.parametrize(
    ("was", "change"),
    [
        pytest.param(OLD, _saved, id="saved"),
        pytest.param(OLD, _saved_as_long, id="saved, as many bytes"),
        pytest.param(OLD, Path.unlink, id="deleted"),
        pytest.param(None, _saved, id="made"),
        pytest.param(OLD, _a_link, id="a link now"),
        pytest.param(OLD, _a_folder, id="a folder now"),
    ],
)
def test_a_file_that_changed_since_the_caller_read_it_stays_as_it_is(
    tmp_path: Path, was: bytes | None, change: Callable[[Path], None]
) -> None:
    """A deletion is somebody's act too: the caller's text was made from a file that is gone."""
    path = tmp_path / "page.md"
    if was is not None:
        path.write_bytes(was)
    change(path)
    held = {
        each.name: (stat.S_IFMT(os.lstat(each).st_mode), each.stat().st_mtime_ns)
        for each in tmp_path.iterdir()
    }

    with pytest.raises(ChangedMeanwhile) as raised:
        write_whole(path, NEW, was=was)

    assert raised.value.path == path and str(path) in str(raised.value)
    assert held == {
        each.name: (stat.S_IFMT(os.lstat(each).st_mode), each.stat().st_mtime_ns)
        for each in tmp_path.iterdir()
    }


def test_a_file_saved_while_the_swap_waits_is_told_as_changed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An editor that holds the file as it saves it has the swap refused first. What the person needs to
    know is that the file changed, not that the system refused something."""
    path = tmp_path / "page.md"
    path.write_bytes(OLD)
    refused = _refuse(monkeypatch, path, times=2, save=SAVED)
    with pytest.raises(ChangedMeanwhile):
        write_whole(path, NEW, was=OLD)
    assert len(refused) == 1 and path.read_text(encoding="utf-8") == SAVED
    assert os.listdir(tmp_path) == ["page.md"]


def test_a_swap_that_stays_refused_is_told_as_the_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file is as the caller read it, so nothing but the refusal is to be said."""
    path = tmp_path / "page.md"
    path.write_bytes(OLD)
    _refuse(monkeypatch, path, times=1000)
    with pytest.raises(PermissionError, match="the test refuses the call"):
        write_whole(path, NEW, was=OLD)
    assert path.read_bytes() == OLD and os.listdir(tmp_path) == ["page.md"]


def test_a_file_that_nobody_can_read_for_a_moment_is_compared_once_it_is_free(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Another program can lock a file's bytes on Windows. The look at the file waits for it as the swap
    does. The lock goes at the first pause, so no computer is too slow for this."""
    if sys.platform != "win32":
        pytest.skip("only Windows keeps a reader out of a locked file")
    import msvcrt

    path = tmp_path / "page.md"
    path.write_bytes(OLD)
    held = os.open(path, os.O_RDWR)
    msvcrt.locking(held, msvcrt.LK_NBLCK, len(OLD))
    pauses: list[float] = []

    def let_go(wait: float) -> None:
        if not pauses:
            os.close(held)
        pauses.append(wait)

    with monkeypatch.context() as patched:
        patched.setattr(time, "sleep", let_go)
        write_whole(path, NEW, was=OLD)
    assert path.read_bytes() == NEW and len(pauses) == 1


# --- a swap another program blocks ------------------------------------------------------------

# A second process that holds a file as an editor or a virus scanner can: on Windows a file opened
# this way cannot be replaced. A line on its input says how many seconds later it lets go, and may
# give a text that it first saves into the file, which it reports. The end of its input lets go at
# once.
HOLDER = """\
import sys
import time

with open(sys.argv[1], "rb"):
    print("held", flush=True)
    wait, _, text = sys.stdin.readline().rstrip().partition(" ")
    if text:
        with open(sys.argv[1], "w", encoding="utf-8") as page:
            page.write(text)
        print("saved", flush=True)
    if wait:
        time.sleep(float(wait))
"""
# What another program saves while a swap waits.
SAVED = "a line saved meanwhile"

_WINDOWS_ONLY = pytest.mark.skipif(
    sys.platform != "win32", reason="only Windows refuses a swap onto a held file"
)


class _Writer(NamedTuple):
    """One writer of the kit, with its old file in place."""

    target: Path  # the file its swap replaces
    write: Callable[[], str | None]  # None when it wrote, else what it says stopped it


def _page_writer(root: Path, monkeypatch: pytest.MonkeyPatch) -> _Writer:
    path = root / "page.md"
    path.write_bytes(OLD)

    def write() -> str | None:
        try:
            write_whole(path, NEW)
        except PermissionError as error:
            return str(error)
        return None

    return _Writer(path, write)


def _status_writer(root: Path, monkeypatch: pytest.MonkeyPatch) -> _Writer:
    """The usage sweep's status file, written once before."""
    output = root / "output"
    first = datetime.date(2026, 12, 1)
    swept = (RunState.SWEPT, StatusReason.SWEPT)
    assert write_status(output, first, first, *swept) is None

    def write() -> str | None:
        return write_status(output, first, first + datetime.timedelta(days=1), *swept)

    return _Writer(output / STATUS_NAME, write)


def _record_writer(root: Path, monkeypatch: pytest.MonkeyPatch) -> _Writer:
    """`review_weight.py start --force` over a start record that shows no change, the script
    loaded from its file and run in a repository of its own."""
    spec = importlib.util.spec_from_file_location("review_weight", REVIEW_WEIGHT)
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    main = cast(Callable[[list[str]], int], script.main)
    repo = root / "repo"
    repo.mkdir()
    for words in (
        ["init", "-q"],
        ["config", "user.name", "fixture"],
        ["config", "user.email", "fixture@example.invalid"],
        ["commit", "-q", "--allow-empty", "-m", "base"],
    ):
        git = ["git", "-c", "commit.gpgsign=false", *words]
        subprocess.run(git, cwd=repo, check=True, capture_output=True)
    monkeypatch.chdir(repo)
    assert main(["start", "--slug", "swap"]) == 0

    def write() -> str | None:
        told = io.StringIO()
        with contextlib.redirect_stderr(told):
            code = main(["start", "--slug", "swap", "--force"])
        return None if code == 0 else told.getvalue()

    return _Writer(repo / ".ai" / "tmp" / "review-starts" / "swap.json", write)


WRITERS = {"page": _page_writer, "status": _status_writer, "record": _record_writer}


@contextlib.contextmanager
def _held(
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
    let_go_after: float | None,
    save: str = "",
    call: str = "replace",
) -> Generator[list[PermissionError]]:
    """`path` held by another process while the block runs, or, with `let_go_after`, until that
    many seconds after the first `os.<call>` on it that the system refused. At that refusal the
    holder first saves `save` into the file, when one is given. Yields the refusals."""
    holder = subprocess.Popen(
        [sys.executable, "-B", "-c", HOLDER, str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert holder.stdin is not None and holder.stdout is not None
    to_holder, from_holder = holder.stdin, holder.stdout
    real = cast(Callable[..., None], getattr(os, call))
    refused: list[PermissionError] = []

    def noted(first: str | os.PathLike[str], *args: object, **kwargs: object) -> None:
        try:
            real(first, *args, **kwargs)
        except PermissionError as error:
            refused.append(error)
            if let_go_after is not None and len(refused) == 1:
                to_holder.write(f"{let_go_after} {save}\n")
                to_holder.flush()
                assert not save or from_holder.readline() == "saved\n"
            raise

    try:
        assert holder.stdout.readline() == "held\n"
        with monkeypatch.context() as patched:
            # Replaces a function to prove a guard bites (AGENTS.md, Testing model): it passes
            # every call on and notes the refused ones, so a run in which the holder was not in
            # the way cannot pass.
            patched.setattr(os, call, noted)
            yield refused
    finally:
        to_holder.close()
        holder.wait(timeout=60)
        holder.stdout.close()


def _refuse(
    monkeypatch: pytest.MonkeyPatch,
    target: Path,
    times: int,
    error: type[OSError] = PermissionError,
    save: str = "",
    call: str = "replace",
) -> list[OSError]:
    """`os.<call>` on `target` (a swap onto it, or its removal) is refused the first `times`
    times and goes through after. At the first refusal `save` is written into the target, as by
    another program, when one is given. Returns the refusals, which fill as they happen."""
    real = cast(Callable[..., None], getattr(os, call))
    refused: list[OSError] = []

    def refusing(first: str | os.PathLike[str], *args: str, **kwargs: object) -> None:
        onto = args[-1] if args else first
        if Path(onto).name == target.name and len(refused) < times:
            if save and not refused:
                target.write_text(save, encoding="utf-8")
            refused.append(error(errno.EACCES, "the test refuses the call"))
            raise refused[-1]
        real(first, *args, **kwargs)

    # Replaces a function to prove a guard bites (AGENTS.md, Testing model): no deterministic
    # setup refuses a call a chosen number of times on every system.
    monkeypatch.setattr(os, call, refusing)
    return refused


@_WINDOWS_ONLY
@pytest.mark.parametrize("writer", WRITERS)
def test_a_swap_a_holder_blocks_for_a_moment_goes_through(
    writer: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = WRITERS[writer](tmp_path, monkeypatch)
    before = case.target.read_bytes()
    with _held(case.target, monkeypatch, let_go_after=0.1) as refused:
        assert case.write() is None
    assert refused and case.target.read_bytes() != before
    assert os.listdir(case.target.parent) == [case.target.name]


@_WINDOWS_ONLY
@pytest.mark.parametrize("writer", WRITERS)
def test_a_swap_a_holder_blocks_for_longer_ends_in_the_same_error(
    writer: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = WRITERS[writer](tmp_path, monkeypatch)
    before = case.target.read_bytes()
    with _held(case.target, monkeypatch, let_go_after=None) as refused:
        said = case.write()
    assert said is not None and str(refused[-1].strerror) in said
    assert case.target.read_bytes() == before
    assert os.listdir(case.target.parent) == [case.target.name]


@pytest.mark.parametrize("writer", WRITERS)
def test_a_swap_refused_twice_goes_through(
    writer: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = WRITERS[writer](tmp_path, monkeypatch)
    before = case.target.read_bytes()
    refused = _refuse(monkeypatch, case.target, times=2)
    assert case.write() is None
    assert len(refused) == 2 and case.target.read_bytes() != before


@_WINDOWS_ONLY
@pytest.mark.parametrize("writer", WRITERS)
def test_a_file_its_holder_saves_is_left_as_saved(
    writer: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = WRITERS[writer](tmp_path, monkeypatch)
    with _held(case.target, monkeypatch, let_go_after=0.1, save=SAVED) as refused:
        said = case.write()
    assert said is not None and str(refused[-1].strerror) in said
    assert case.target.read_text(encoding="utf-8") == SAVED
    assert os.listdir(case.target.parent) == [case.target.name]


@pytest.mark.parametrize("writer", WRITERS)
def test_a_file_saved_while_the_swap_waits_is_left_as_saved(
    writer: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = WRITERS[writer](tmp_path, monkeypatch)
    refused = _refuse(monkeypatch, case.target, times=2, save=SAVED)
    assert case.write() is not None and len(refused) == 1
    assert case.target.read_text(encoding="utf-8") == SAVED
    assert os.listdir(case.target.parent) == [case.target.name]


@pytest.mark.skipif(
    hasattr(os, "geteuid") and os.geteuid() == 0, reason="root writes a read-only file"
)
def test_a_read_only_file_is_refused_without_a_pause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "page.md"
    path.write_bytes(OLD)
    path.chmod(0o444)
    waits: list[float] = []
    # Replaces a function to note the pauses: a file that may not be written is told at once.
    monkeypatch.setattr(time, "sleep", waits.append)
    try:
        with pytest.raises(PermissionError):
            write_whole(path, NEW)
    finally:
        path.chmod(0o644)
    assert waits == [] and path.read_bytes() == OLD


@pytest.mark.parametrize(
    ("error", "tried_again"), [(PermissionError, True), (FileNotFoundError, False)]
)
def test_only_a_permission_error_is_tried_again_and_never_for_long(
    error: type[OSError],
    tried_again: bool,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "page.md"
    path.write_bytes(OLD)
    refused = _refuse(monkeypatch, path, times=1000, error=error)
    waits: list[float] = []
    # Replaces a function to add up the pauses, which the loop may not stretch.
    monkeypatch.setattr(time, "sleep", waits.append)
    with pytest.raises(error):
        write_whole(path, NEW)
    assert (len(refused) > 1) is tried_again
    assert len(waits) == len(refused) - 1 and sum(waits) <= 1 / 3
    assert path.read_bytes() == OLD and os.listdir(tmp_path) == ["page.md"]


@pytest.mark.parametrize(
    "held",
    [
        pytest.param(True, marks=_WINDOWS_ONLY, id="second-process"),
        pytest.param(False, id="planted"),
    ],
)
def test_a_sweep_waits_out_a_hold_on_its_old_status(
    held: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Before the extractor runs, the old status file is removed, and a hold of a moment there is
    waited out as at the swap. The extractor is a stand-in that does nothing and exits 0."""
    extractor = tmp_path / "extractor.py"
    extractor.write_text("", encoding="utf-8")
    monkeypatch.setattr(usage_sweep, "EXTRACTOR", extractor)
    place = SweepPlace(tmp_path, tmp_path / "output", tmp_path, ".")
    place.output.mkdir()
    status = place.output / STATUS_NAME
    status.write_bytes(OLD)
    hold = (
        _held(status, monkeypatch, let_go_after=0.1, call="unlink")
        if held
        else contextlib.nullcontext(_refuse(monkeypatch, status, 2, call="unlink"))
    )
    with hold as refused:
        ran = run_extractor(tmp_path, place, [])
    assert refused and ran == ExtractorRun(RunState.SWEPT) and not status.exists()


@pytest.mark.parametrize("writer", WRITERS)
def test_a_ctrl_c_in_a_pause_leaves_no_temporary_file(
    writer: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = WRITERS[writer](tmp_path, monkeypatch)
    refused = _refuse(monkeypatch, case.target, times=1000)
    pause = time.sleep

    def interrupt(first: float, *args: object, **kwargs: object) -> None:
        if refused:
            raise KeyboardInterrupt
        pause(first)

    # Replaces a function to put a Ctrl-C into the pause: no setup delivers one there.
    monkeypatch.setattr(time, "sleep", interrupt)
    with pytest.raises(KeyboardInterrupt):
        case.write()
    assert os.listdir(case.target.parent) == [case.target.name]


def test_force_leaves_a_record_it_may_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A record held so that it cannot be read cannot be checked for changes, so `--force` does
    not replace it, even once the hold has ended."""
    case = _record_writer(tmp_path, monkeypatch)
    before = case.target.read_bytes()
    read = Path.read_text

    def refuse(first: Path, *args: str | None, **kwargs: str | None) -> str:
        if first.name == case.target.name:
            raise PermissionError(errno.EACCES, "the test refuses the read")
        return read(first, *args, **kwargs)

    # Replaces a function to prove a guard bites (AGENTS.md, Testing model): no setup refuses a
    # read on every system.
    monkeypatch.setattr(Path, "read_text", refuse)
    said = case.write()
    assert said is not None and "the test refuses the read" in said
    assert case.target.read_bytes() == before


def _definition(script: Path, name: str) -> str:
    """The one top-level definition of `name` in `script`, as its syntax tree prints."""
    found = [
        node
        for node in ast.parse(script.read_text(encoding="utf-8")).body
        if (isinstance(node, ast.FunctionDef) and node.name == name)
        or (isinstance(node, ast.Assign) and ast.unparse(node.targets[0]) == name)
    ]
    assert len(found) == 1, (script.name, name)
    return ast.dump(found[0])


@pytest.mark.parametrize("name", ["SWAP_WAITS", "_last_write", "swap_in"])
def test_the_copy_in_the_standalone_script_is_the_original(name: str) -> None:
    assert _definition(REVIEW_WEIGHT, name) == _definition(ORIGINAL, name)
