"""Find a program in the absolute PATH folders only, never in the current folder.

On Windows a program started by a bare name is looked up in the starting process's current folder
before PATH, whatever `cwd=` says, and the kit's scripts and CLI run from the analysed
repository's root, so a `git.exe` that repository holds would start in place of git.
`shutil.which` searches the current folder first on Windows too (always before Python 3.12, and
from 3.12 unless NoDefaultCurrentDirectoryInExePath is set), and follows an empty or relative
PATH entry everywhere. Each start therefore passes the path `find_program` returns.

On Windows the lookup looks for the one file a bare start would run: CreateProcess appends `.exe`
to a name with no extension and tries no other ending, so a `git.cmd` or `git.bat` in an earlier
folder, which would run under `cmd.exe` and read its arguments without Python's escaping, is never
chosen.

This module is the reference. Each skill script that starts git holds a copy of these three
names, except `validate_register.py`, which imports `flow_support.py`'s, and so does the hook
`remind_readme_reads.py`; `code_index.py` and `launch_session.py` resolve through their own
`find_uv` and `find_cli`. A skill script or a hook imports only the standard library and a pack
is copied alone; tests/test_program_lookup.py keeps every
copy equal to this one and fails on a start it cannot prove resolved.
"""

from __future__ import annotations

import errno
import ntpath
import os
import posixpath


def program_file(name: str, windows: bool) -> str:
    """The file a bare start of `name` runs: on Windows `name` with `.exe` appended when it has
    no extension, as CreateProcess does, else `name` as given; never a PATHEXT ending."""
    if windows and ntpath.splitext(name)[1] == "":
        return f"{name}.exe"
    return name


def searchable_folder(entry: str, windows: bool) -> bool:
    """Whether a PATH entry is a folder the lookup may search: absolute, and on Windows with a
    drive or a UNC share, since `\\tools` is rooted on whichever drive is current. Spaces and
    one pair of double quotes around the entry are ignored."""
    folder = entry.strip()
    if len(folder) > 1 and folder[0] == folder[-1] == '"':
        folder = folder[1:-1]
    if windows:
        return bool(ntpath.splitdrive(folder)[0]) and ntpath.isabs(folder)
    return posixpath.isabs(folder)


def find_program(name: str) -> str:
    """The path of the file `program_file` names for `name` in the first PATH folder
    `searchable_folder` accepts. With no PATH in the environment, the folders of `os.defpath`
    are read instead, as a bare start on POSIX reads them; an empty PATH is not replaced.
    Raises FileNotFoundError, as a failed start of a bare name does on POSIX, when no such
    folder holds it."""
    windows = os.name == "nt"
    file_name = program_file(name, windows)
    for entry in os.environ.get("PATH", os.defpath).split(os.pathsep):
        if not searchable_folder(entry, windows):
            continue
        folder = entry.strip()
        if len(folder) > 1 and folder[0] == folder[-1] == '"':
            folder = folder[1:-1]
        candidate = os.path.join(folder, file_name)
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT), name)
