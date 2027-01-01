"""Write a file whole or not at all: to a temporary file beside it, which then takes its place. A file
that changed since the caller read it is not written (`ChangedMeanwhile`)."""

from __future__ import annotations

import errno
import os
import stat
import sys
import time
from pathlib import Path
from types import EllipsisType

# The temporary file is named `.<name>.<process id>` plus this suffix, so two runs never share one.
_TEMPORARY_SUFFIX = ".lemmi-tmp"
# The pauses before a refused swap is asked again, in seconds: under a third of a second in all.
SWAP_WAITS = (0.02, 0.04, 0.08, 0.16)
# What a command says of a file that it leaves alone for this reason: saved, made and deleted alike, since
# each is somebody's act, and the next run goes by it.
CHANGED = (
    "it changed while this command was at work, so it stays as it is now; run the command "
    "again"
)


class ChangedMeanwhile(Exception):
    """The file at `path` is not as the caller read it, and nothing was written to it. No `OSError`: the
    system refused nothing, and a command says something else of it (`CHANGED`), with exit 2."""

    def __init__(self, path: Path) -> None:
        super().__init__(f"{path}: {CHANGED}")
        self.path = path


def _is_as_read(path: Path, was: bytes | None) -> bool:
    """Whether a plain file with the bytes `was` is at `path`, or nothing where `was` is None."""
    try:
        return stat.S_ISREG(os.lstat(path).st_mode) and path.read_bytes() == was
    except FileNotFoundError:
        return was is None


def stop_if_changed(path: Path, was: bytes | None) -> None:
    """Raise `ChangedMeanwhile` unless the file at `path` is still as the caller read it: a plain file
    that holds the bytes `was`, or no file where `was` is None. On Windows another program can hold the
    file so that nobody reads it, so a `PermissionError` is tried again after each pause in `SWAP_WAITS`,
    as in `swap_in`, and raised as it is after the last try."""
    for wait in SWAP_WAITS:
        try:
            same = _is_as_read(path, was)
            break
        except PermissionError:
            time.sleep(wait)
    else:
        same = _is_as_read(path, was)
    if not same:
        raise ChangedMeanwhile(path)


def _last_write(path: str | os.PathLike[str]) -> tuple[int, int] | None:
    """The size and the time of the last write of the file at `path`; None where they cannot be
    asked, as for a file that is not there."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return info.st_size, info.st_mtime_ns


def swap_in(temporary: str | os.PathLike[str], dest: str | os.PathLike[str]) -> None:
    """Put the finished file `temporary` in the place of `dest` with `os.replace`.

    Windows refuses that while another program, an editor or a virus scanner for one, holds the
    old file open, and such a hold is often over in a moment. So a `PermissionError` is tried again
    after each pause in `SWAP_WAITS`, unless the old file was written to meanwhile: what another
    program saved stays, and the refusal is raised as it is, as it is after the last try. Any other
    error is raised at once.
    """
    before = _last_write(dest)
    for wait in SWAP_WAITS:
        try:
            os.replace(temporary, dest)
            return
        except PermissionError:
            time.sleep(wait)
            if _last_write(dest) != before:
                raise
    os.replace(temporary, dest)


def remove_held(path: Path) -> None:
    """Remove the file at `path` if there is one. A `PermissionError`, as Windows raises while
    another program holds the file, is tried again after each pause in `SWAP_WAITS` and raised as
    it is after the last try."""
    for wait in SWAP_WAITS:
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            time.sleep(wait)
    path.unlink(missing_ok=True)


def write_whole(
    dest: Path, content: bytes, was: bytes | None | EllipsisType = ...
) -> None:
    """Make `content` the bytes of the file `dest`, in a folder that exists. A link at `dest` is
    replaced, not followed: a caller that must keep it asks first.

    A command that rewrites a person's file gives the bytes it read there as `was`, None where there
    was no file. A file that is not so any more, as after a save, stays as it is, and
    `ChangedMeanwhile` is raised (`stop_if_changed`). That is asked last, when the new file is
    complete. What is saved in the instant between the answer and the swap is lost all the same, since
    a swap does not compare. Without `was`, for a file of the kit's own, nothing is asked.

    The bytes go to a temporary file beside the destination, created exclusively, so nothing
    already at that name, a link included, is written through; it then replaces the
    destination (`swap_in`), so a write that fails leaves the old bytes and no half-written
    file. An existing destination the user may not write still stops the run with
    `PermissionError`, as an in-place write did, and an overwritten file keeps its permission
    bits. A folder that refuses the temporary file stops the run with an error that names the
    destination. On any error after the temporary file was made, a Ctrl-C included, it is
    removed and the error raised again; nothing this run did not make is removed.

    The new copy of an existing file is made for its owner alone and gets the old file's permission
    bits before its first byte, so it is never open to more than those bits say. It belongs to whoever
    runs the command, and to the group that a new file gets there: where the old file had another group,
    the bits for the group hold for the new one, while it is written and after the swap. Windows keeps who
    may read a file in an access list, which no permission bit changes: there the new file has the list of
    its folder from the start, and one that the old file had of its own is lost with the swap.
    """
    mode: int | None = None
    if dest.exists():
        if not os.access(dest, os.W_OK):
            raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(dest))
        mode = stat.S_IMODE(os.stat(dest).st_mode)
    temporary = dest.with_name(f".{dest.name}.{os.getpid()}{_TEMPORARY_SUFFIX}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if sys.platform == "win32":
        flags |= os.O_BINARY  # else the C runtime writes each LF as CRLF
    try:
        # A file that was not there keeps what the umask leaves it, so it is made with that.
        handle = os.open(temporary, flags, 0o666 if mode is None else 0o600)
    except FileExistsError:
        raise  # what sits at the temporary file's name is what the user must look at
    except OSError as error:
        # Nothing was created: name the file being written, not a name that never existed.
        raise type(error)(error.errno, error.strerror, str(dest)) from error
    try:
        with os.fdopen(handle, "wb") as stream:
            if mode is not None:
                os.chmod(temporary, mode)
            stream.write(content)
        if mode is not None and mode & (stat.S_ISUID | stat.S_ISGID):
            # The write of an ordinary user took these two bits away.
            os.chmod(temporary, mode)
        if not isinstance(was, EllipsisType):
            stop_if_changed(dest, was)
        try:
            swap_in(temporary, dest)
        except PermissionError:
            # An editor can hold the file as it saves it. Then the change is what stopped the swap.
            if not isinstance(was, EllipsisType):
                stop_if_changed(dest, was)
            raise
    except BaseException:
        # A Ctrl-C too: the name holds the process id, so no later run would remove the file.
        temporary.unlink(missing_ok=True)
        raise
