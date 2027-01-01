"""The environment, the home folder and the folder names that the tests of this folder start with, and the counts at
the end of a run: each test has a result, and in the pipeline no test was skipped for a reason that nobody expects.

Tests plant a copy of this file alone in a suite of their own, so it imports no other file of this folder.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterator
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
# Where a person moved the settings of a tool to. They are taken out, and not led to a folder of the run: a script under
# test follows each of them past the home folder that a test plants.
for _name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(_name, None)

_COUNT_PLUGIN = "collected-tests-count"
# The options that print something and run no test: --collect-only, --fixtures, --fixtures-per-test, --setup-plan,
# --cache-show.
_LISTS = (
    "collectonly",
    "showfixtures",
    "show_fixtures_per_test",
    "setupplan",
    "cacheshow",
)
# The reasons, each by a part of it, for which the pipeline's job `checks` may skip a test. Its machine runs Linux, whose
# disk tells the letter cases and the Unicode forms of a name apart and takes a name of any bytes; GitHub's list of the
# programs on it names no zsh and no ripgrep (read on 2027-01-01). A skip for any other reason turns the job red, because
# a test that stopped for want of a program that has to be there left it green.
_SKIPS_IN_CHECKS = (
    r"this (disk|file system|system) tells ",
    r"this disk opens no file by a name it does not list",
    r"this git reads the two ways as two names",
    r"this system holds a name in any bytes",
    r"[Oo]nly Windows |a Windows feature|only on Windows|on Windows only",
    r"to a real upstream checkout to run this",
    r"\bno zsh\b|zsh is not installed",
    r"ripgrep is not here",
)


class _ResultCount:
    """The tests that were collected, against those that have a result; and each skip with its reason.

    Registered as a plugin and not written as hooks of this file: pytest calls a hook of a conftest only for the
    tests below its folder, so a run that names a test inside a pack beside one of `tests/` would lose its result.
    """

    def __init__(self) -> None:
        self.collected: set[str] = set()
        self.finished: set[str] = set()
        self.skips: dict[str, str] = {}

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
        self._note_a_skip(report)

    def pytest_collectreport(self, report: pytest.CollectReport) -> None:
        """A file can skip itself as a whole, and then none of its tests is collected."""
        self._note_a_skip(report)

    @pytest.hookimpl(optionalhook=True)
    def pytest_handlecrashitem(
        self, crashitem: str, report: pytest.TestReport, sched: object
    ) -> None:
        """Side by side a process that the limit for a test ended on Windows leaves the same line as one that fell
        over, and no stack of the limit's own."""
        if sys.platform == "win32":
            report.longrepr = (
                f"{report.longrepr}\nThe limit for each test (`timeout` in pyproject.toml) ends a process in this way on "
                "Windows. If this test hung, its stack stands further up, below `Timeout`."
            )
        # A test that ended its process would end the next one too, after the same wait: it is not handed out again.
        # The rest of its file is.
        waiting: dict[str, dict[str, bool]] = getattr(sched, "workqueue", {})
        for scope, tests in list(waiting.items()):
            if crashitem in tests:
                tests[crashitem] = True
                if all(tests.values()):
                    del waiting[scope]

    def _note_a_skip(self, report: pytest.TestReport | pytest.CollectReport) -> None:
        if not report.skipped or hasattr(report, "wasxfail"):
            return
        where = report.longrepr  # the file, the line and the reason
        reason = where[2] if isinstance(where, tuple | list) else where
        self.skips[report.nodeid] = str(reason).removeprefix("Skipped: ")

    def unexpected(self) -> dict[str, str]:
        """The skips that no line of the list explains, in the job that the list is for."""
        if os.environ.get("GITHUB_JOB") != "checks":
            return {}
        return {
            name: reason
            for name, reason in self.skips.items()
            if not any(re.search(known, reason) for known in _SKIPS_IN_CHECKS)
        }

    @pytest.hookimpl(tryfirst=True)
    def pytest_sessionfinish(self, session: pytest.Session, exitstatus: int) -> None:
        """A run that lost a collected test turns red, and so does one with a skip that nobody expects."""
        if session.config.option.collectonly:
            return
        wrong = self.collected - self.finished or self.unexpected()
        if wrong and exitstatus == 0 and not hasattr(session.config, "workerinput"):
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
        unexpected = self.unexpected()
        for name, reason in sorted(unexpected.items()):
            line = f"SKIPPED, AND NOT ON THE LIST: {name} - {reason}"
            terminalreporter.write_line(line, red=True)
        if unexpected:
            terminalreporter.write_line(
                "Each program that a test needs has to be there in the job `checks`. Bring it, or write why the test may "
                "be skipped there into `_SKIPS_IN_CHECKS` in tests/conftest.py."
            )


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


def pytest_sessionstart(session: pytest.Session) -> None:
    """Give the run a home folder of its own, before a test file is loaded and before other processes start.

    Nothing for a list: to make the home, pytest first empties the folder that the run was given.
    """
    config = session.config
    if any(getattr(config.option, name, None) for name in _LISTS):
        return
    # A process side by side has these from the one that started it.
    if not hasattr(config, "workerinput"):
        _stop_inside_a_repository(config)
        _stop_at_files_of_a_person(config)
        os.environ.setdefault("PERSONS_HOME", os.path.expanduser("~"))
        _keep_the_folders_of_uv()
    made: pytest.TempPathFactory = getattr(config, "_tmp_path_factory")  # noqa: B009 - a private name
    home = made.mktemp("home")
    for name in ("HOME", "USERPROFILE"):  # the second is the one that counts on Windows
        os.environ[name] = str(home)


@pytest.fixture(autouse=True)
def _environment_put_back() -> Iterator[None]:  # pyright: ignore[reportUnusedFunction]
    """What a test does to the environment past `monkeypatch`, itself or through the code it calls, ends with it: the
    order of the tests decides nothing. A variable that a fixture of the module or the session sets stays as long as
    that fixture, because pytest builds those first."""
    before = dict(os.environ)
    yield
    for name in os.environ.keys() - before.keys():
        del os.environ[name]
    for name, value in before.items():
        if os.environ.get(name) != value:
            os.environ[name] = value


def _stop_inside_a_repository(config: pytest.Config) -> None:
    given = config.option.basetemp or os.environ.get("PYTEST_DEBUG_TEMPROOT")
    # Where a link leads, because git looks upwards from there.
    folder = Path(given or tempfile.gettempdir()).resolve()
    for above in (folder, *folder.parents):
        if os.path.lexists(above / ".git"):
            raise pytest.UsageError(
                f"the folder of this run, {folder}, lies in the git repository {above}, where tests that expect none "
                "above them fail: give --basetemp a folder outside it"
            )


def _stop_at_files_of_a_person(config: pytest.Config) -> None:
    """What a run makes in its folder has a name that ends with a number or with `current`. Anything else there is not
    a run's, and pytest would delete it without a word, also when the name of the test is wrong. A Mac leaves a
    `.DS_Store` in each folder that somebody looked into."""
    given = Path(config.option.basetemp or "")
    if not config.option.basetemp or not given.is_dir():
        return
    for entry in sorted(given.iterdir()):
        if not re.search(r"(\d|current|^\.DS_Store)$", entry.name):
            raise pytest.UsageError(
                f"the folder of this run, {given}, holds {entry.name}, which no run made, and a run first deletes all "
                "that its folder holds: give --basetemp a folder of its own"
            )


def _keep_the_folders_of_uv() -> None:
    """uv looks for its files and its own Pythons below the home folder, but on Windows: it goes on with those it has."""
    if sys.platform == "win32":
        return
    for name, asked in (("UV_CACHE_DIR", "cache"), ("UV_PYTHON_INSTALL_DIR", "python")):
        if os.environ.get(name):
            continue
        try:
            said = subprocess.run(
                ["uv", asked, "dir"],
                capture_output=True,
                text=True,
                timeout=60,
                check=True,
            )
        except (OSError, subprocess.SubprocessError):
            continue  # the tests that need uv say so themselves
        os.environ[name] = said.stdout.strip()
