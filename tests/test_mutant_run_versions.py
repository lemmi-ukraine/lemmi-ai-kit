"""`mutant_run.py` and two versions of a file that nobody writes as a fault: the one before the fix, and one that is right too.

After a bug fix the fault that really happened lies in the history. `commit = "HEAD~1"` puts that one file back in the
runner's copy, and today's tests run on it. Only a test that fails at an assertion counts there: an old file often lacks
a name that today's tests use, and a test that trips over it says nothing of the bug. Nothing is fetched, and a commit
that is wrong, or not here, stops the run before any test, because a file that is the same as today's would read as
"the tests do not notice the bug".

A version with `kind = "harmless"` is right too, so it has to leave every test green. A test that fails on it depends on
how the code is written.

The lines of the report stand in the contract of `test_mutant_run.py`. The projects and the runs are made as there, and
the repositories with the real git.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

import pytest
from stand_in import handing_on, older_git, stand_in
from test_mutant_run import (
    ADD_BODY,
    DEFAULT_FILES,
    MOD_SOURCE,
    TEST_ADD,
    Fixture,
    Report,
    TomlValue,
    assert_names,
    assert_nothing_ran,
    build,
    error_line,
    killers,
    line_with,
    mutant,
    plant,
    run_runner,
    snapshot,
    verdict_of,
    word,
)

# The bug: right for `add(0, 0)`, which the tests of that time asked, and wrong for the new one.
FAULTY = MOD_SOURCE.replace(ADD_BODY, "return a - b")
THE_BUG = "assert -1 == 3"
UNFIRED = "new tests no mutant failed: "
FIRST = "first message under before: "
TRIPPED = "not counted under before, failed at no assertion: "
OLDER = "older tests fail under before too, "


@pytest.fixture(autouse=True)
def git_of_the_tests_own(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No setting of this computer reaches git here (its line ends, its hooks, its signing), and no repository that a
    git hook names."""
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)
    settings = tmp_path / "gitconfig"
    settings.write_text(
        "[core]\n\tautocrlf = false\n[user]\n\tname = fixture\n\temail = fixture@example.invalid\n"
        "[commit]\n\tgpgsign = false\n[maintenance]\n\tauto = false\n",
        encoding="utf-8",
        newline="\n",
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, f"git {' '.join(args)}: {done.stderr}"
    return done.stdout.strip()


def old_file(
    commit: str, *, file: str = "mod.py", **more: TomlValue
) -> dict[str, TomlValue]:
    """The table of a fault that the history holds."""
    table = mutant("before", "-", "-", file=file, **more)
    del table["old"], table["new"]
    return {**table, "commit": commit}


def history(
    fx: Fixture, *versions: Mapping[str, str], root: Path | None = None
) -> list[str]:
    """Commit each version of the project's files in turn; the ids of the commits. `root` is the repository's top."""
    top = root or fx.project
    git(top, "init", "-q")
    ids: list[str] = []
    for number, files in enumerate(versions):
        for name, text in files.items():
            (fx.project / name).parent.mkdir(parents=True, exist_ok=True)
            (fx.project / name).write_text(text, encoding="utf-8", newline="\n")
        git(fx.project, "add", "-A", ".")
        git(fx.project, "commit", "-q", "-m", f"version {number}")
        ids.append(git(top, "rev-parse", "HEAD"))
    return ids


def fixed(tmp_path: Path) -> Fixture:
    """A project whose bug was fixed one commit ago, with work since: the faulty file is that of `HEAD~2`."""
    fx = build(tmp_path, [plant(), old_file("HEAD~2")])
    first = {**DEFAULT_FILES, "mod.py": FAULTY}
    history(fx, first, DEFAULT_FILES, {"notes.txt": "later\n"})
    return fx


def unfired(report: Report) -> set[str]:
    return set(line_with(report, UNFIRED)[len(UNFIRED) :].split(", "))


# --- the file as it stood at a commit -------------------------------------------------------------


@pytest.mark.parametrize("below", [False, True], ids=["at the top", "below the top"])
def test_the_file_of_a_commit_comes_back_and_the_tests_stay_todays(
    tmp_path: Path, below: bool
) -> None:
    """The commit holds no `test_add`: a run that took its tests from there would have nothing to fail."""
    fx = build(tmp_path, [plant(), old_file("HEAD~2")])
    ids = history(
        fx,
        {
            "mod.py": FAULTY,
            "test_mod.py": "def test_add_zero():\n    assert not 0\n",
        },
        DEFAULT_FILES,
        {"notes.txt": "later\n"},
        root=tmp_path if below else None,
    )
    before = snapshot(fx.project)

    report = run_runner(fx)

    assert report.returncode == 0, report.stdout + report.stderr
    assert verdict_of(report, "before") == f"killed by {TEST_ADD}"
    assert line_with(report, FIRST) == f"{FIRST}{THE_BUG}"
    version = f"old version before: mod.py as in commit {ids[0][:12]}"
    assert line_with(report, "old version ") == version
    assert line_with(report, "summary:").endswith(" 0 unusable, exit 0")
    assert snapshot(fx.project) == before


def _todays_own(fx: Fixture) -> None:
    history(fx, {**DEFAULT_FILES, "mod.py": FAULTY}, DEFAULT_FILES)


def _with_other_line_ends(fx: Fixture) -> None:
    """A checkout on Windows, as git makes it unless it is told otherwise."""
    _todays_own(fx)
    path = fx.project / "mod.py"
    path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))


def _windows_line_ends_then_and_now(fx: Fixture) -> None:
    """A repository that stores them: the commit and the working copy hold the same bytes."""
    today = {"mod.py": MOD_SOURCE.replace("\n", "\r\n")}
    history(fx, {**DEFAULT_FILES, "mod.py": FAULTY}, today)


def _a_link_then(fx: Fixture) -> None:
    """Git holds the name that a link leads to. Run as a program it ends with an error, which a test of the exit code
    reads as its own."""
    _todays_own(fx)
    (fx.root / "target").write_text("real.py", encoding="utf-8", newline="\n")
    held = git(fx.project, "hash-object", "-w", str(fx.root / "target"))
    git(fx.project, "update-index", "--cacheinfo", f"120000,{held},mod.py")
    git(fx.project, "commit", "-q", "-m", "a link")


def _a_folder_then(fx: Fixture) -> None:
    (fx.project / "mod.py").unlink()
    history(fx, {"mod.py/read.me": "x\n"})
    shutil.rmtree(fx.project / "mod.py")
    (fx.project / "mod.py").write_text(MOD_SOURCE, encoding="utf-8", newline="\n")


def _shallow(fx: Fixture) -> None:
    _todays_own(fx)
    whole = fx.project.rename(fx.root / "whole")
    git(fx.root, "clone", "-q", "--depth", "1", whole.as_uri(), str(fx.project))


def _no_repository(fx: Fixture) -> None:
    assert not (fx.project / ".git").exists()


_SAME = ("is the same in commit", "nothing would be put back", "HEAD~1")
_NOT_HERE = ("names no commit that this repository holds",)


@pytest.mark.parametrize(
    ("made", "commit", "says"),
    [
        pytest.param(_todays_own, "HEAD", _SAME, id="the fix itself"),
        pytest.param(_with_other_line_ends, "HEAD", _SAME, id="other line ends"),
        pytest.param(
            _windows_line_ends_then_and_now, "HEAD", _SAME, id="line ends of Windows"
        ),
        pytest.param(_todays_own, "HEAD~7", (*_NOT_HERE, "git log"), id="no commit"),
        pytest.param(_todays_own, "--all", _NOT_HERE, id="an option"),
        pytest.param(
            _shallow, "HEAD~1", (*_NOT_HERE, "shallow", "--deepen"), id="shallow"
        ),
        pytest.param(
            _a_folder_then, "HEAD", ("mod.py is no file of commit",), id="a folder then"
        ),
        pytest.param(
            _a_link_then, "HEAD", ("mod.py is no file of commit",), id="a link then"
        ),
        pytest.param(
            _no_repository, "HEAD", ("is no git repository",), id="no repository"
        ),
    ],
)
def test_a_commit_that_is_wrong_or_not_here_stops_the_run_before_any_test(
    tmp_path: Path,
    made: Callable[[Fixture], None],
    commit: str,
    says: Sequence[str],
) -> None:
    """Each would else read as a fault that the tests do not notice, or be taken for one that they do."""
    fx = build(tmp_path, [plant(), old_file(commit)])
    made(fx)
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    said = error_line(report)
    assert_names(said, word("before"), word("commit"), *map(re.escape, says))
    assert_nothing_ran(report, fx)


def test_a_file_that_came_later_has_no_old_version(tmp_path: Path) -> None:
    fx = build(tmp_path, [plant(), old_file("HEAD~1", file="new.py")])
    history(fx, DEFAULT_FILES, {"new.py": "x = 1\n"})
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), "new.py is no file of commit", "old and new")
    assert_nothing_ran(report, fx)


def test_without_git_the_run_says_that_nothing_knows_the_old_file(
    tmp_path: Path,
) -> None:
    fx = fixed(tmp_path)
    (tmp_path / "empty").mkdir()
    report = run_runner(fx, env={"PATH": str(tmp_path / "empty")})
    assert report.returncode == 2, report.stdout + report.stderr
    assert_names(error_line(report), word("before"), "git gave no answer")
    assert_nothing_ran(report, fx)


def test_a_repository_that_a_git_hook_names_is_not_asked(tmp_path: Path) -> None:
    """In a hook git names the hook's own repository for every git that is started. An old file out of that one would
    fail today's tests as well, and read as the bug."""
    fx = fixed(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q")
    for number in range(3):
        (other / "mod.py").write_text(f"def add(a, b):\n    return {number}\n")
        git(other, "add", "-A", ".")
        git(other, "commit", "-q", "-m", f"version {number}")
    report = run_runner(fx, env={"GIT_DIR": str(other / ".git")})
    assert report.returncode == 0, report.stdout + report.stderr
    assert line_with(report, FIRST) == f"{FIRST}{THE_BUG}"


@pytest.mark.parametrize("older", [False, True], ids=["this git", "an older git"])
def test_nothing_is_fetched_for_an_old_file_that_the_clone_lacks(
    tmp_path: Path, older: bool
) -> None:
    """A clone can leave out the files of older commits, and git gets one when it is asked for it, through a program that
    the repository's settings can name. The control: the command that the refusal prints starts it."""
    fx = fixed(tmp_path)
    started, program = tmp_path / "started", tmp_path / "planted.sh"
    program.write_text(
        f"#!/bin/sh\necho x >> '{started.as_posix()}'\nexit 1\n",
        encoding="utf-8",
        newline="\n",
    )
    program.chmod(0o755)
    blob = git(fx.project, "rev-parse", "HEAD~2:mod.py")
    for key, value in (
        ("core.repositoryFormatVersion", "1"),
        ("extensions.partialClone", "origin"),
        ("remote.origin.url", "ssh://example.invalid/x"),
        ("remote.origin.promisor", "true"),
        ("core.sshCommand", shlex.quote(program.as_posix())),
    ):
        git(fx.project, "config", key, value)
    held = fx.project / ".git" / "objects" / blob[:2] / blob[2:]
    held.chmod(0o644)  # git makes it read-only, and Windows then deletes none
    held.unlink()
    env = {"GIT_NO_LAZY_FETCH": "0", "GIT_ALLOW_PROTOCOL": "ssh"}
    if older:
        in_front = older_git(tmp_path / "older-git").parent
        env["PATH"] = f"{in_front}{os.pathsep}{os.environ['PATH']}"

    report = run_runner(fx, env=env)

    assert report.returncode == 2, report.stdout + report.stderr
    said = error_line(report)
    assert_names(said, word("before"), "this clone lacks mod.py of commit", "fetched")
    assert_nothing_ran(report, fx)
    assert not started.exists(), "the runner had git fetch"
    subprocess.run(command_in(said), cwd=fx.project, check=False, timeout=60)
    assert started.exists(), "the control: git starts the planted program"


def test_each_question_to_the_history_carries_its_protections(tmp_path: Path) -> None:
    """The two variables cover each other on a current git, so no program that is started shows that one of them is
    gone. A stand-in for git writes down what each call carries, then runs git."""
    fx = fixed(tmp_path)
    seen = tmp_path / "seen"
    writes_down = (
        "carried = [os.environ.get(name, '') for name in ('GIT_NO_LAZY_FETCH', 'GIT_ALLOW_PROTOCOL')]\n"
        f"with open({str(seen)!r}, 'a', encoding='utf-8') as out:\n"
        "    print(*carried, *sys.argv[1:], file=out)\n"
    )
    real = shutil.which("git")
    assert real is not None
    in_front = stand_in(tmp_path / "bin", "git", handing_on(real, writes_down)).parent
    report = run_runner(fx, env={"PATH": f"{in_front}{os.pathsep}{os.environ['PATH']}"})
    assert report.returncode == 0, report.stdout + report.stderr
    asked = [
        line
        for line in seen.read_text(encoding="utf-8").splitlines()
        if re.search(r" (rev-parse --verify --quiet|ls-tree|cat-file) ", line)
    ]
    assert len(asked) == 3, asked
    for line in asked:
        assert line.startswith("1 _ -c core.fsmonitor= -c help.autocorrect=0 "), line


def command_in(said: str) -> list[str]:
    found = re.search(r"`(git [^`]+)`", said)
    assert found is not None, said
    return shlex.split(found[1])


def test_the_command_of_the_refusal_brings_the_old_file(tmp_path: Path) -> None:
    fx = fixed(tmp_path)
    whole = fx.project.rename(tmp_path / "whole")
    git(whole, "config", "uploadpack.allowFilter", "true")
    git(whole, "config", "uploadpack.allowAnySHA1InWant", "true")
    filtered = ("--no-local", "--filter=blob:none", whole.as_uri())
    git(tmp_path, "clone", "-q", *filtered, str(fx.project))
    refused = error_line(run_runner(fx))
    subprocess.run(command_in(refused), cwd=fx.project, check=True, timeout=60)
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert line_with(report, FIRST) == f"{FIRST}{THE_BUG}"


# --- what counts as a failure there ----------------------------------------------------------------

# `twice` came with the fix, so the old file does not have it.
TWICE = f"{MOD_SOURCE}\n\ndef twice(a):\n    return add(a, a)\n"
TEST_TWICE = "test_mod.py::test_twice"
BOTH = (
    "import mod\n\n\ndef test_add():\n    assert mod.add(1, 2) == 3\n"
    "\n\ndef test_twice():\n    assert mod.twice(2) == 4\n"
)
NO_TWICE = "AttributeError: module 'mod' has no attribute 'twice'"


def with_a_new_name(tmp_path: Path, tests: Sequence[str], **more: TomlValue) -> Fixture:
    now = {"mod.py": TWICE, "test_mod.py": BOTH}
    faults = [
        mutant("P", ADD_BODY, "raise SystemExit(99)", kind="plant"),
        {**old_file("HEAD~1"), **more},
    ]
    fx = build(tmp_path, faults, tests=tests, files=now, new_tests=tests)
    history(fx, {"mod.py": FAULTY, "test_mod.py": "x = 1\n"}, now)
    return fx


def test_a_test_that_trips_over_a_name_the_old_file_lacks_is_no_proof(
    tmp_path: Path,
) -> None:
    fx = with_a_new_name(tmp_path, [TEST_ADD, TEST_TWICE])
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert verdict_of(report, "before") == f"killed by {TEST_ADD}"
    assert line_with(report, FIRST) == f"{FIRST}{THE_BUG}"
    assert line_with(report, TRIPPED) == f"{TRIPPED}{TEST_TWICE}"
    assert unfired(report) == {TEST_TWICE}


@pytest.mark.parametrize(
    ("tests", "more"),
    [
        pytest.param([TEST_TWICE], {}, id="alone"),
        pytest.param(
            [TEST_ADD, TEST_TWICE], {"expect_tests": [TEST_TWICE]}, id="the expected"
        ),
    ],
)
def test_an_old_file_that_only_lacks_a_name_is_not_called_noticed(
    tmp_path: Path, tests: Sequence[str], more: Mapping[str, TomlValue]
) -> None:
    fx = with_a_new_name(tmp_path, tests, **more)
    report = run_runner(fx)
    assert report.returncode == 1, report.stdout + report.stderr
    failed = f"(failed: {', '.join(tests)})"
    assert verdict_of(report, "before") == f"killed, not for its reason {failed}"
    assert line_with(report, FIRST) == f"{FIRST}{NO_TWICE}"
    assert unfired(report) == set(tests), "nothing was noticed"
    summary = "summary: 0 killed, 1 survived, 0 unusable, exit 1"
    assert line_with(report, "summary:") == summary


def test_a_persons_own_words_for_the_failure_decide_for_an_old_file_too(
    tmp_path: Path,
) -> None:
    """The bug that was a crash: no assertion fails, and the person knows the words of the crash."""
    fx = with_a_new_name(tmp_path, [TEST_TWICE], expect_message="has no attribute")
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert killers(verdict_of(report, "before")) == {TEST_TWICE}
    # Whoever reads the report sees on what the verdict rests.
    assert line_with(report, FIRST) == f"{FIRST}{NO_TWICE}"


def test_an_older_test_that_fails_too_says_that_the_old_file_no_longer_fits(
    tmp_path: Path,
) -> None:
    """Weeks later the file's neighbours have changed: the old file asks `rates` for a name that is gone. Here the
    script ends with an error, and the new test reads that as an assertion on the exit code, as if it had seen the bug."""
    ask = (
        "import subprocess\nimport sys\n\n\ndef ran(*words):\n"
        "    return subprocess.run([sys.executable, 'bill.py', *words], capture_output=True, text=True)\n\n\n"
        "def test_old():\n    assert ran('1').stdout == '2\\n'\n"
    )
    new = "\n\ndef test_new():\n    assert ran('0').returncode == 0\n"
    bill = "import sys\n\nimport rates\n\nprint(int(sys.argv[1]) * rates.{})\n"
    now = {
        "bill.py": bill.format("DOUBLE"),
        "rates.py": "DOUBLE = 2\n",
        "test_bill.py": ask + new,
    }
    both = ["test_bill.py::test_old", "test_bill.py::test_new"]
    gross = mutant(
        "P", "import rates", "raise SystemExit(9)", file="bill.py", kind="plant"
    )
    fx = build(
        tmp_path,
        [gross, old_file("HEAD~1", file="bill.py")],
        tests=both,
        files=now,
        new_tests=both[1:],
    )
    history(
        fx,
        {
            "bill.py": bill.format("TWICE"),
            "rates.py": "TWICE = 2\n",
            "test_bill.py": ask,
        },
        now,
    )
    report = run_runner(fx)
    assert report.returncode == 1, report.stdout + report.stderr
    failed = f"(failed: {', '.join(both)})"
    assert verdict_of(report, "before") == f"killed, not for its reason {failed}"
    assert line_with(report, OLDER).rpartition(": ")[2] == both[0]
    assert unfired(report) == {both[1]}


def test_each_way_to_assert_counts_and_a_long_message_is_cut(tmp_path: Path) -> None:
    asks = (
        "import unittest\n\nimport pytest\nfrom mod import add\n\n\n"
        "def test_long():\n    assert add(1, 2) == 3, 'm' * 5000\n\n\n"
        "def test_raises():\n    with pytest.raises(TypeError):\n        add(1, None)\n\n\n"
        "class TestUnit(unittest.TestCase):\n"
        "    def test_equal(self):\n        self.assertEqual(add(1, 2), 3)\n\n"
        "    def test_parts(self):\n"
        "        with self.subTest('asserts'):\n            self.assertEqual(add(1, 2), 3)\n"
        "        with self.subTest('breaks'):\n            self.assertEqual({3: 1}[add(1, 2)], 1)\n\n"
        "    def test_turned(self):\n"
        "        with self.subTest('breaks'):\n            self.assertEqual({3: 1}[add(1, 2)], 1)\n"
        "        with self.subTest('asserts'):\n            self.assertEqual(add(1, 2), 3)\n\n\n"
        "def test_quotes():\n    if add(1, 2) != 3:\n        raise RuntimeError('a worker said: assert 0 == 3')\n"
    )
    old = MOD_SOURCE.replace(ADD_BODY, "return 0")
    names = (
        *("test_long", "test_raises", "TestUnit::test_equal"),
        *("TestUnit::test_parts", "TestUnit::test_turned"),
    )
    now = {"mod.py": MOD_SOURCE, "test_mod.py": asks}
    fx = build(
        tmp_path,
        [plant(), old_file("HEAD~1")],
        tests=["test_mod.py"],
        files=now,
        new_tests=["test_mod.py"],
    )
    history(fx, {**now, "mod.py": old}, now)
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    counted = killers(verdict_of(report, "before"))
    assert counted == {f"test_mod.py::{name}" for name in names}
    # One part of a test asserted, the first or the last, and that will do. An error that quotes an assertion is none.
    assert line_with(report, TRIPPED) == f"{TRIPPED}test_mod.py::test_quotes"
    # A test's own message comes first, and behind it stands what was compared, which is what a person has to see.
    own, _, compared = line_with(report, FIRST)[len(FIRST) :].partition(" / ")
    assert own.startswith("AssertionError: mmm")
    assert len(own) == 203 and own.endswith("...")
    assert compared == "assert 0 == 3"


@pytest.mark.parametrize(
    ("body", "shown"),
    [
        pytest.param(
            "    with pytest.raises(ValueError, match='^3$'):\n"
            "        raise ValueError(str(mod.add(1, 2)))\n",
            "AssertionError: / - -1 / + 3",
            id="words that begin on the next line",
        ),
        pytest.param(
            "    with subtests.test('breaks'):\n        assert {3: 1}[mod.add(1, 2)] == 1\n"
            "    for b, both in ((2, 3), (5, 6)):\n        with subtests.test(str(b)):\n"
            "            assert mod.add(1, b) == both, f'part {b}'\n",
            "AssertionError: part 2 / assert -1 == 3",
            id="parts of one test",
        ),
    ],
)
def test_the_first_message_says_what_came_and_stays_with_one_failure(
    tmp_path: Path, body: str, shown: str
) -> None:
    given = "subtests" if "subtests" in body else ""
    asks = f"import mod\nimport pytest\n\n\ndef test_add({given}):\n{body}"
    now = {"mod.py": MOD_SOURCE, "test_mod.py": asks}
    fx = build(tmp_path, [plant(), old_file("HEAD~1")], tests=[TEST_ADD], files=now)
    history(fx, {**now, "mod.py": FAULTY}, now)
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert line_with(report, FIRST) == f"{FIRST}{shown}"


def test_a_message_in_letters_that_the_console_lacks_is_printed(tmp_path: Path) -> None:
    """A test can compare any text. The kit's own form of the call, `python -E`, passes over PYTHONUTF8, so the script
    says itself how it writes; before, the run ended with an error of Python's behind the verdict."""
    hello = "\u043f\u0440\u0438\u0432\u0456\u0442 \u2192"
    source = 'def greet():\n    return "{}"\n'
    ask = "from words import greet\n\n\ndef test_greet():\n    assert greet() == "
    now = {"words.py": source.format(hello), "test_words.py": f'{ask}"{hello}"\n'}
    silent = mutant("P", "return", "return None and", file="words.py", kind="plant")
    fx = build(
        tmp_path,
        [silent, old_file("HEAD~1", file="words.py")],
        tests=["test_words.py::test_greet"],
        files=now,
    )
    history(fx, {**now, "words.py": source.format("hello")}, now)
    # The plainest console that each system has: cp1252 on Windows, ASCII elsewhere.
    plain = {"PYTHONUTF8": "0", "PYTHONCOERCECLOCALE": "0", "LC_ALL": "C"}
    report = run_runner(fx, env=plain)
    assert report.returncode == 0, report.stdout + report.stderr
    message = f"AssertionError: assert 'hello' == '{hello}'"
    assert line_with(report, FIRST) == f"{FIRST}{message}"


# --- a version that is right too --------------------------------------------------------------------

SPLIT = "def _sum(a, b):\n    return a + b\n\n\ndef add(a, b):\n    return _sum(a, b)\n"
TEST_SUM = "test_mod.py::test_sum"
STRICT = BOTH.replace("test_twice", "test_sum").replace(
    "twice(2) == 4", "_sum(1, 2) == 3"
)
CONTROL = mutant("P", "return a + b", "raise SystemExit(99)", kind="plant")
ANOTHER_ORDER = mutant(
    "order", "return _sum(a, b)", "return _sum(b, a)", kind="harmless"
)
ANOTHER_NAME = mutant("name", SPLIT, SPLIT.replace("_sum", "_total"), kind="harmless")


def strict(tmp_path: Path, tables: Sequence[Mapping[str, TomlValue]]) -> Fixture:
    return build(
        tmp_path,
        [CONTROL, *tables],
        tests=[TEST_ADD, TEST_SUM],
        files={"mod.py": SPLIT, "test_mod.py": STRICT},
        new_tests=[TEST_SUM],
    )


def test_a_harmless_version_that_leaves_every_test_green_is_no_survivor(
    tmp_path: Path,
) -> None:
    fault = mutant("M1", "return a + b", "return a - b")
    fx = strict(tmp_path, [fault, ANOTHER_ORDER])
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert verdict_of(report, "order", "harmless") == "green"
    summary = "1 killed, 0 survived, 0 unusable, 1 of 1 harmless green, exit 0"
    assert line_with(report, "summary:") == f"summary: {summary}"


def test_a_test_that_fails_on_a_harmless_version_is_named_and_counted_apart(
    tmp_path: Path,
) -> None:
    fx = strict(tmp_path, [ANOTHER_ORDER, ANOTHER_NAME])
    report = run_runner(fx)
    assert report.returncode == 1, report.stdout + report.stderr
    assert verdict_of(report, "order", "harmless") == "green"
    said = verdict_of(report, "name", "harmless")
    assert said.startswith("red, so a test depends on how the code is written, or ")
    assert said.rpartition(": ")[2] == TEST_SUM
    summary = "0 killed, 0 survived, 0 unusable, 1 of 2 harmless green, exit 1"
    assert line_with(report, "summary:") == f"summary: {summary}"
    assert unfired(report) == {TEST_SUM}, "no fault was noticed by it"


def test_a_harmless_version_that_cannot_be_judged_is_not_green(tmp_path: Path) -> None:
    gone = mutant("gone", "return a * b", "return b * a", kind="harmless")
    report = run_runner(strict(tmp_path, [gone]))
    assert report.returncode == 2, report.stdout + report.stderr
    assert verdict_of(report, "gone", "harmless") == (
        "unusable: old text found 0 times, expected 1"
    )
    summary = "0 killed, 0 survived, 1 unusable, 0 of 1 harmless green, exit 2"
    assert line_with(report, "summary:") == f"summary: {summary}"


def test_the_file_before_a_change_that_only_tidied_up_is_a_harmless_version(
    tmp_path: Path,
) -> None:
    fx = build(tmp_path, [plant(), old_file("HEAD~1", kind="harmless")])
    untidy = MOD_SOURCE.replace(ADD_BODY, "return sum([a, b])")
    history(fx, {**DEFAULT_FILES, "mod.py": untidy}, DEFAULT_FILES)
    report = run_runner(fx)
    assert report.returncode == 0, report.stdout + report.stderr
    assert verdict_of(report, "before", "harmless") == "green"
    assert line_with(report, "old version ").startswith("old version before: mod.py ")


# --- tables that say two things ----------------------------------------------------------------------

_TEXTS = ("return 1", "return 2")
_WHOLE_FILE = "does not go with commit, which puts the whole file back"
_ALL_GREEN = "a harmless version must leave every test green"


@pytest.mark.parametrize(
    ("table", "says"),
    [
        pytest.param({**old_file("HEAD"), "old": "x"}, f"old: {_WHOLE_FILE}", id="old"),
        pytest.param({**old_file("HEAD"), "new": ""}, f"new: {_WHOLE_FILE}", id="new"),
        pytest.param(
            {**old_file("HEAD"), "count": 1}, f"count: {_WHOLE_FILE}", id="count"
        ),
        pytest.param(old_file(""), "commit: must be a non-empty", id="an empty commit"),
        pytest.param(
            {**old_file("HEAD"), "commit": 7},
            "commit: must be a non-empty string",
            id="a number",
        ),
        pytest.param(
            mutant("before", *_TEXTS, kind="harmless", expect_tests=[TEST_ADD]),
            f"expect_tests: {_ALL_GREEN}",
            id="a test that must fail on a harmless version",
        ),
        pytest.param(
            mutant("before", *_TEXTS, kind="harmless", expect_message="x"),
            f"expect_message: {_ALL_GREEN}",
            id="a message of a harmless version",
        ),
        pytest.param(
            mutant("before", *_TEXTS, file="other.py", kind="harmless"),
            "file: the plant stands in mod.py, so nothing shows that a test loads other.py",
            id="a harmless version that no plant stands beside",
        ),
        pytest.param(
            mutant("before", *_TEXTS, kind="right"),
            'kind: must be "plant", "harmless" or absent',
            id="another kind",
        ),
    ],
)
def test_a_table_that_says_two_things_is_refused_naming_the_field(
    tmp_path: Path, table: Mapping[str, TomlValue], says: str
) -> None:
    fx = build(tmp_path, [plant(), table])
    report = run_runner(fx)
    assert report.returncode == 2, report.stdout + report.stderr
    assert f"mutant before: field {says}" in error_line(report)
    assert_nothing_ran(report, fx)
