"""A stand-in for a program that a test puts first on the search path, on every system.

    folder = tmp_path / "bin"
    stand_in(folder, "git", handing_on(find_program("git"), "print('git was asked', file=sys.stderr)\n"))
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")

The program is a Python text that this interpreter runs, with the arguments in `sys.argv[1:]`. On Linux and macOS a
shell line starts it. On Windows a script does not do: the kit's own lookup (`programs.py`) takes `<name>.exe` alone,
as a bare start does, and never a `.cmd`. So there the stand-in is an `.exe` too: the launcher that pip puts in front
of a script, out of the pip wheel that the standard library holds for `ensurepip`, then the line that names this
interpreter, then the program as a zip file, which Python runs.

A program that a setting of git names, such as a hook or `core.fsmonitor`, needs none of this: git starts it with its
own shell on Windows too, so a `#!/bin/sh` script does, its path written with `/`.
"""

from __future__ import annotations

import io
import platform
import shlex
import shutil
import struct
import sys
import zipfile
from pathlib import Path

# Before its version 2.45 git did not know this variable, which keeps it from fetching an object that is missing.
_FORGETS = "os.environ.pop('GIT_NO_LAZY_FETCH', None)\n"


def stand_in(folder: Path, name: str, program: str) -> Path:
    """Write a program called `name` into `folder`, which is made when it is not there, and return its path."""
    folder.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            archive.writestr("__main__.py", program)
        made = folder / f"{name}.exe"
        line = f'#!"{sys.executable}" -B\r\n'.encode()
        made.write_bytes(_launcher() + line + packed.getvalue())
        return made
    script = folder / f"{name}.stand-in.py"
    script.write_text(program, encoding="utf-8")
    made = folder / name
    line = f"exec {shlex.quote(sys.executable)} -B {shlex.quote(str(script))}"
    made.write_text(f'#!/bin/sh\n{line} "$@"\n', encoding="utf-8")
    made.chmod(0o755)
    return made


def handing_on(real: str, first: str = "") -> str:
    """A program that runs the lines `first`, which find `os`, `subprocess` and `sys` imported, and then the program
    `real` with its own arguments, input and output, and that ends as `real` ends."""
    return (
        "import os, subprocess, sys\n"
        f"{first}"
        f"sys.exit(subprocess.run([{real!r}, *sys.argv[1:]], check=False).returncode)\n"
    )


def older_git(folder: Path) -> Path:
    """This computer's git, as one before 2.45: it does not know GIT_NO_LAZY_FETCH."""
    return stand_in(folder, "git", handing_on(str(shutil.which("git")), _FORGETS))


def _launcher() -> bytes:
    """The start of a Windows program that runs the Python file which stands behind it."""
    import ensurepip  # the Python that Debian and Ubuntu bring may lack it, and only Windows needs it

    if platform.machine() == "ARM64":
        kind = "t64-arm.exe"
    else:
        kind = "t64.exe" if struct.calcsize("P") == 8 else "t32.exe"
    [wheel] = Path(ensurepip.__file__).with_name("_bundled").glob("pip-*.whl")
    with zipfile.ZipFile(wheel) as held:
        return held.read(f"pip/_vendor/distlib/{kind}")
