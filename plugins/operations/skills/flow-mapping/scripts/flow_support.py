"""Isolated, disposable project for the flow tools' exact certification probes."""

from __future__ import annotations

import argparse
import errno
import ntpath
import os
import posixpath
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path


class Once(argparse.Action):
    """Stores an option's value and refuses the option given twice: argparse keeps the
    last value silently, so a second --project-root would decide, unseen, which project is answered for."""

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        if getattr(namespace, self.dest, None) is not None:
            parser.error(f"{option_string} is given twice")
        setattr(namespace, self.dest, values)


def core_script(core_root: str | None, place: str) -> Path:
    """A script of the Core plugin that the probes start: in the folder that `--core-root` names, else in the
    folder `core` beside this pack, as the kit's own repository has it. An empty `--core-root`, as an unset
    variable in the printed command gives it, is refused: as a path it is the current folder."""
    if core_root is not None and not core_root.strip():
        print(
            "Not run: the probes. --core-root is empty: name the installed folder of the plugin "
            "lemmi-ai-kit-core.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    core = (
        Path(core_root) if core_root else Path(__file__).resolve().parents[4] / "core"
    )
    # resolved: the probes start it from a temporary folder
    path = (core / "skills" / place).resolve()
    if path.is_file():
        return path
    print(
        "Not run: the probes. They start a script of the plugin lemmi-ai-kit-core: name its "
        f"installed folder with --core-root. Looked for {path}",
        file=sys.stderr,
    )
    raise SystemExit(2)


# Set in a hook: with one of them, git reads the same repository or index whatever folder it runs in.
PINNED = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


# A copy of the support CLI's lemmi_ai_kit.programs (its docstring says why), kept equal to it
# by the kit's own tests: a skill script imports only the standard library.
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


def git_environment() -> dict[str, str]:
    """This process's environment without the variables in `PINNED`, for a git that is to read, or
    write, the repository of the folder it runs in."""
    return {k: v for k, v in os.environ.items() if k not in PINNED}


def unused_git_dir() -> str:
    """What an answer adds when a `GIT_DIR` was left out: it may name the project's own git folder,
    which cannot be told from a hook of another repository."""
    return "; GIT_DIR is set and is not used" if "GIT_DIR" in os.environ else ""


def another_git_dir(root: Path) -> bool:
    """Whether a yes for `root` may be another project's: `GIT_DIR`, which was left out, names another
    git folder than the repository around `root`, and may name the project's own. No in a hook of
    that repository, where both are one folder, and no for a `root` at the top of one."""
    given = os.environ.get("GIT_DIR")
    if given is None:
        return False
    kept = git_environment()
    question = ("rev-parse", "--show-prefix", "--absolute-git-dir", "--show-toplevel")

    def answer(folder: str | Path | None, env: dict[str, str]) -> list[str]:
        return subprocess.run(
            [find_program("git"), *question],
            cwd=folder,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="surrogateescape",
        ).stdout.split("\n")

    try:
        own = answer(root, kept)
        if own[0] == "":
            return False
        theirs = {**kept, "GIT_DIR": given}
        # A relative `GIT_DIR` counts from the folder this process runs in. Git also hands a hook
        # one that counts from the top of the work tree, which names nothing once the hook has
        # gone into a subfolder: then it is asked from that top.
        named = answer(None, theirs)
        if len(named) == 1 and not os.path.isabs(given):
            named = answer(own[2], theirs)
        return not os.path.samefile(own[1], named[1])
    except (OSError, IndexError):
        return True  # `GIT_DIR` names no git folder


@contextmanager
def probe_project():
    """Never initialize git or write probe output inside a plugin installation, nor in the
    repository whose hook started the run: its variables would lead `add` and `commit` there."""
    source = Path(__file__).resolve().parent.parent / "assets/probe-project"
    with tempfile.TemporaryDirectory(prefix="flow-mapping-probes-") as directory:
        project = Path(directory)
        shutil.copytree(source, project, dirs_exist_ok=True)
        for args in (
            ["init", "-q"],
            ["add", "--", "."],
            [
                "-c",
                "user.name=Flow probe",
                "-c",
                "user.email=probe@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qm",
                "Synthetic flow fixture",
            ],
        ):
            subprocess.run(
                [find_program("git"), *args],
                cwd=project,
                env=git_environment(),
                check=True,
                capture_output=True,
            )
        yield project
