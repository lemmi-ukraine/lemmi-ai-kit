"""`whole_file.write_whole`: a file is replaced whole or not at all (team-progress-and-docs,
design 3). The scaffold writes every file through it, so tests/test_scaffold_links.py holds the
rest: a refused replace, an interrupt, a link at the temporary name, the mode, a read-only file.

The swap of the new file for the old one is tried again while another program holds the old one,
in every writer of the kit that swaps a file in.
"""

from __future__ import annotations

import contextlib
import errno
import os
import subprocess
import sys
import time
from collections.abc import Callable, Generator
from pathlib import Path
from typing import NamedTuple

import pytest

from lemmi_ai_kit.whole_file import write_whole

OLD = b"the old page\n"
NEW = b"a line of the new page\n" * 100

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


WRITERS = {"page": _page_writer}


@contextlib.contextmanager
def _held(
    path: Path,
    monkeypatch: pytest.MonkeyPatch,
    let_go_after: float | None,
    save: str = "",
) -> Generator[list[PermissionError]]:
    """`path` held by another process while the block runs, or, with `let_go_after`, until that
    many seconds after the first swap the system refused. At that refusal the holder first saves
    `save` into the file, when one is given. Yields the refusals."""
    holder = subprocess.Popen(
        [sys.executable, "-B", "-c", HOLDER, str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    assert holder.stdin is not None and holder.stdout is not None
    to_holder, from_holder = holder.stdin, holder.stdout
    real = os.replace
    refused: list[PermissionError] = []

    def replace(source: str | os.PathLike[str], target: str | os.PathLike[str]) -> None:
        try:
            real(source, target)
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
            # every swap on and notes the refused ones, so a run in which the holder was not in
            # the way cannot pass.
            patched.setattr(os, "replace", replace)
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
) -> list[OSError]:
    """Swaps onto `target` are refused the first `times` times and go through after. At the first
    refusal `save` is written into the target, as by another program, when one is given. Returns
    the list of refusals, which fills as they happen."""
    real = os.replace
    refused: list[OSError] = []

    def replace(source: str | os.PathLike[str], to: str | os.PathLike[str]) -> None:
        if Path(to).name == target.name and len(refused) < times:
            if save and not refused:
                target.write_text(save, encoding="utf-8")
            refused.append(error(errno.EACCES, "the test refuses the swap"))
            raise refused[-1]
        real(source, to)

    # Replaces a function to prove a guard bites (AGENTS.md, Testing model): no deterministic
    # setup refuses a swap a chosen number of times on every system.
    monkeypatch.setattr(os, "replace", replace)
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
