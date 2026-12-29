"""Write a file whole or not at all: to a temporary file beside it, which then takes its place."""

from __future__ import annotations

import errno
import os
import stat
import sys
import time
from pathlib import Path

# The temporary file is named `.<name>.<process id>` plus this suffix, so two runs never share one.
_TEMPORARY_SUFFIX = ".lemmi-tmp"
# The pauses before a refused swap is asked again, in seconds: under a third of a second in all.
SWAP_WAITS = (0.02, 0.04, 0.08, 0.16)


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


def write_whole(dest: Path, content: bytes) -> None:
    """Make `content` the bytes of the file `dest`, in a folder that exists. A link at `dest` is
    replaced, not followed: a caller that must keep it asks first.

    The bytes go to a temporary file beside the destination, created exclusively, so nothing
    already at that name, a link included, is written through; it then replaces the
    destination (`swap_in`), so a write that fails leaves the old bytes and no half-written
    file. An existing destination the user may not write still stops the run with
    `PermissionError`, as an in-place write did, and an overwritten file keeps its permission
    bits. A folder that refuses the temporary file stops the run with an error that names the
    destination. On any error after the temporary file was made, a Ctrl-C included, it is
    removed and the error raised again; nothing this run did not make is removed.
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
        handle = os.open(temporary, flags, 0o666)
    except FileExistsError:
        raise  # what sits at the temporary file's name is what the user must look at
    except OSError as error:
        # Nothing was created: name the file being written, not a name that never existed.
        raise type(error)(error.errno, error.strerror, str(dest)) from error
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(content)
        if mode is not None:
            os.chmod(temporary, mode)
        swap_in(temporary, dest)
    except BaseException:
        # A Ctrl-C too: the name holds the process id, so no later run would remove the file.
        temporary.unlink(missing_ok=True)
        raise
