"""The environment and the folder names the tests of this folder start with, and the count at the end of a run."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

# The git settings go through the environment, so that they hold for the git a test starts and for the git a script
# under test starts. They do not reach a test that drops the GIT_* variables, nor the repository that receives a push:
# git does not hand them on there.
# - `maintenance.auto`: git starts `git maintenance run --auto` in the background after a commit, a merge or a fetch,
#   and its lock file (`.git/objects/maintenance.lock`) then appears between two snapshots of a test that compares a
#   repository before and after.
# - `user.useConfigOnly`, an empty global file, no system file and no identity variables: a machine of the pipeline
#   has no name and address for commits, so a test that forgets to set them would pass here and fail there. The
#   system file counts too: some builds of git ship one, and on some machines anyone may write it.
_SETTINGS = {"maintenance.auto": "false", "user.useConfigOnly": "true"}
_COUNT = int(os.environ.get("GIT_CONFIG_COUNT") or 0)
for _number, (_key, _value) in enumerate(_SETTINGS.items(), _COUNT):
    os.environ[f"GIT_CONFIG_KEY_{_number}"] = _key
    os.environ[f"GIT_CONFIG_VALUE_{_number}"] = _value
os.environ["GIT_CONFIG_COUNT"] = str(_COUNT + len(_SETTINGS))
os.environ["GIT_CONFIG_GLOBAL"] = os.devnull
os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
for _role in ("AUTHOR", "COMMITTER"):
    for _part in ("NAME", "EMAIL"):
        os.environ.pop(f"GIT_{_role}_{_part}", None)
# Where a person moved Claude Code's configuration folder to: a script under test follows the variable past the home
# folder that a test plants, and would read that person's own sessions.
os.environ.pop("CLAUDE_CONFIG_DIR", None)

_COUNT_PLUGIN = "collected-tests-count"


class _ResultCount:
    """The tests that were collected, against those that have a result.

    Registered as a plugin and not written as hooks of this file: pytest calls a hook of a conftest only for the
    tests below its folder, so a run that names a test inside a pack beside one of `tests/` would lose its result.
    """

    def __init__(self) -> None:
        self.collected: set[str] = set()
        self.finished: set[str] = set()

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        self.collected.update(item.nodeid for item in session.items)

    @pytest.hookimpl(optionalhook=True)
    def pytest_xdist_node_collection_finished(
        self, node: object, ids: list[str]
    ) -> None:
        """Side by side the starting process collects nothing itself: each worker sends its list."""
        self.collected.update(ids)

    def pytest_runtest_logreport(self, report: pytest.TestReport) -> None:
        if report.when == "teardown":
            self.finished.add(report.nodeid)

    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        """A run that lost a collected test turns red."""
        lost = not session.config.option.collectonly and self.collected - self.finished
        if lost and exitstatus == 0 and not hasattr(session.config, "workerinput"):
            session.exitstatus = pytest.ExitCode.TESTS_FAILED

    def pytest_terminal_summary(
        self, terminalreporter: pytest.TerminalReporter, config: pytest.Config
    ) -> None:
        if config.option.collectonly:
            return
        terminalreporter.write_line(
            f"{len(self.finished)} of {len(self.collected)} collected tests have a result"
        )
        for name in sorted(self.collected - self.finished)[:20]:
            terminalreporter.write_line(f"NO RESULT: {name}", red=True)


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    """Start the count, and rename the folder of a side-by-side process: `popen-gw0` holds "open", which a script
    under test reads in a path."""
    if not config.pluginmanager.has_plugin(_COUNT_PLUGIN):
        config.pluginmanager.register(_ResultCount(), _COUNT_PLUGIN)
    if hasattr(config, "workerinput") and config.option.basetemp:
        folder = Path(config.option.basetemp)
        config.option.basetemp = str(
            folder.with_name(folder.name.removeprefix("popen-"))
        )
