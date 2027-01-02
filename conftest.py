"""The removal of a run's `--basetemp` folder, for every test run started in this repository."""

from __future__ import annotations

import contextlib
import os
import shutil
import stat
from collections.abc import Callable
from pathlib import Path

import pytest

_LEFT = pytest.StashKey[str]()


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session: pytest.Session) -> None:
    """Remove a given `--basetemp` folder that this run made: after a green run, or always under `none`.

    pytest removes a basetemp it chose itself, never one the command names, and the folders a module or
    session shares stay under every policy. A red run keeps them, beside the folders of failed, skipped and xfail tests.
    """
    config = session.config
    if hasattr(config, "workerinput") or config.option.basetemp is None:
        return
    # Set only once pytest has emptied and re-made the folder in THIS run, so all it holds is this run's.
    made = getattr(getattr(config, "_tmp_path_factory", None), "_basetemp", None)
    if made is None:
        return
    policy = config.getini("tmp_path_retention_policy")
    if policy == "none" or (policy == "failed" and session.exitstatus == 0):
        shutil.rmtree(made, onerror=_once_more)
        if made.exists():
            config.stash[_LEFT] = _what_is_left(made)


def pytest_terminal_summary(
    terminalreporter: pytest.TerminalReporter, config: pytest.Config
) -> None:
    """A folder that would not go says so: on Windows a program that still runs in it or holds a file open keeps it,
    and the next run that is given the same folder then fails at its start."""
    if left := config.stash.get(_LEFT, ""):
        terminalreporter.write_line(left, yellow=True)


def _once_more(remove: Callable[[str], object], path: str, _: object) -> None:
    """Windows deletes nothing that is read-only, and git makes its object files so. What fails twice stays."""
    if os.name == "nt" and remove in (os.unlink, os.rmdir):
        with contextlib.suppress(OSError):
            os.chmod(path, stat.S_IWRITE)
            remove(path)


def _what_is_left(folder: Path) -> str:
    files = sorted(path for path in folder.rglob("*") if not path.is_dir())
    named = ", ".join(path.relative_to(folder).as_posix() for path in files[:3])
    count = f"{len(files)} file{'s' if len(files) != 1 else ''}"
    held = f"{count} left in it, such as {named}" if files else "it holds folders alone"
    return f"could not remove {folder}: {held}. A program may still run there or hold a file open."
