"""The other names under which this system knows a folder, for a test of code that compares, refuses or writes a path.

    for kind, project in other_names(made, tmp_path / "names").items():
        assert refused(project / "out.json"), kind

A check that compares the text of two paths holds for the one spelling its author tried. Each name given here leads to
the same folder by the disk's own word, and is left out where the system has none of its kind, so a test that runs over
all of them has at least the two links everywhere.

Not here: a name with a `..` in it, and the two Unicode forms of one letter, which macOS takes for one.
"""

from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

A_LINK = "a link to it"
A_LINK_ABOVE = "a link above it"
OTHER_LETTERS = "other letters"  # on a disk that ignores letter case
ITS_SHORT_NAME = "its short name"  # on Windows: SOMEPR~1


def other_names(folder: Path, beside: Path) -> dict[str, Path]:
    """`folder` under each of its other names, by kind. The links are made in `beside`, which lies outside `folder`."""
    beside.mkdir(parents=True, exist_ok=True)
    link_to(beside / "link", folder)
    link_to(beside / "above", folder.parent)
    names = {
        A_LINK: beside / "link",
        A_LINK_ABOVE: beside / "above" / folder.name,
        OTHER_LETTERS: folder.with_name(folder.name.swapcase()),
        ITS_SHORT_NAME: _short_name(folder),
    }
    return {
        kind: name
        for kind, name in names.items()
        if str(name) != str(folder) and name.exists() and os.path.samefile(name, folder)
    }


def link_to(link: Path, target: Path) -> None:
    """Make `link` lead to the folder `target`: a symbolic link, or a junction where Windows gives no right to one."""
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        if sys.platform != "win32":
            raise
        import _winapi  # only Windows has it

        _winapi.CreateJunction(str(target.absolute()), str(link))


def _short_name(folder: Path) -> Path:
    """What Windows made of the names for old programs; the folder itself where there is no such name."""
    if sys.platform != "win32":
        return folder
    given = ctypes.create_unicode_buffer(32768)
    size = ctypes.windll.kernel32.GetShortPathNameW(str(folder), given, len(given))
    return Path(given.value) if size else folder
