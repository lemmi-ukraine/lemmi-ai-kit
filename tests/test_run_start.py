"""How a run of the kit's tests starts and ends: a home folder of its own, no repository above its folder, a limit for
each test, and in CI no skip that nobody expected.

Each case runs a child pytest over a planted suite that holds a copy of both `conftest.py` files where the kit has them,
once in one process and once side by side. No real test of the kit runs inside. The limits themselves are read from
`pyproject.toml`; a planted hang gets a limit of its own, because nobody waits twenty minutes for it.
"""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import pytest
from spellings import link_to
from stand_in import stand_in

_ROOT = Path(__file__).resolve().parents[1]
_SIDE_BY_SIDE = ("-n", "2", "--dist", "loadfile")
_BOTH_WAYS = pytest.mark.parametrize(
    "way", [(), _SIDE_BY_SIDE], ids=["one process", "side by side"]
)
# What the start of this run has set already, and what would change the child's.
_OF_THIS_RUN = ("UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR", "PERSONS_HOME", "GITHUB_JOB")


@dataclass(frozen=True)
class _Run:
    code: int
    lines: list[str]

    def holding(self, *parts: str) -> list[str]:
        return [line for line in self.lines if all(part in line for part in parts)]

    def tail(self) -> str:
        return "\n".join(self.lines[-40:])


def _environment(given: Mapping[str, str]) -> dict[str, str]:
    kept = {
        name: value
        for name, value in os.environ.items()
        if name not in _OF_THIS_RUN and not name.startswith("PYTEST_")
    }
    return {**kept, "PYTHONDONTWRITEBYTECODE": "1", **given}


def _run(
    folder: Path,
    files: Mapping[str, str],
    *arguments: str,
    env: Mapping[str, str] | None = None,
    basetemp: Path | None = None,
    given: bool = True,
) -> _Run:
    """Run the suite `files` in `folder`, each file below `tests/` as the kit's are. Its own folder is `basetemp`, or
    `pt` beside the suite; without `given` nobody names one."""
    suite = folder / "suite"
    (suite / "tests").mkdir(parents=True)
    (suite / "pytest.ini").write_text("[pytest]\naddopts = -rfEs\n", encoding="utf-8")
    for place in ("conftest.py", "tests/conftest.py"):
        shutil.copyfile(_ROOT / place, suite / place)
    for name, text in files.items():
        (suite / "tests" / name).write_text(text, encoding="utf-8")
    place = ("--basetemp", str(basetemp or folder / "pt")) if given else ()
    command = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    done = subprocess.run(
        [*command, "--color=no", *place, *arguments],
        cwd=suite,
        env=_environment(env or {}),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        check=False,
    )
    return _Run(done.returncode, (done.stdout + done.stderr).splitlines())


# --- a home of the run's own ----------------------------------------------------------------

_AT_HOME = """\
import os
import subprocess
import sys
from pathlib import Path

AT_THE_START = Path.home()


def test_home(tmp_path) -> None:
    assert Path.home() == AT_THE_START, "the file was loaded with another home"
    assert list(Path.home().iterdir()) == []
    assert Path.home().parent == tmp_path.parent, (Path.home(), tmp_path)
    told = subprocess.run(
        [sys.executable, "-c", "from pathlib import Path; print(Path.home())"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    assert Path(told) == Path.home()
    assert os.environ["PERSONS_HOME"] == os.environ["GIVEN"]
    for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME"):
        assert os.environ.get(name) is None, name
"""


def _person(folder: Path) -> dict[str, str]:
    """A person's home with settings in it, and each variable that leads past a home."""
    home = folder / "person"
    home.mkdir()
    (home / ".lemmi-ai-kit.toml").write_text('[settings]\nsmall-tasks = "full"\n')
    moved = ("CLAUDE_CONFIG_DIR", "CODEX_HOME", "XDG_CONFIG_HOME")
    return {
        **dict.fromkeys(("HOME", "USERPROFILE", "GIVEN"), str(home)),
        **dict.fromkeys(moved, str(home / "moved")),
    }


@_BOTH_WAYS
def test_every_test_starts_with_an_empty_home_of_the_runs_own(
    tmp_path: Path, way: tuple[str, ...]
) -> None:
    files = {"test_one.py": _AT_HOME, "test_two.py": _AT_HOME}

    run = _run(tmp_path, files, *way, env=_person(tmp_path))

    assert run.code == 0, run.tail()
    assert run.holding("2 passed"), run.tail()


_ASKS_UV = """\
import os
import subprocess


def test_uv() -> None:
    for name, asked in (("UV_CACHE_DIR", "cache"), ("UV_PYTHON_INSTALL_DIR", "python")):
        said = subprocess.run(["uv", asked, "dir"], capture_output=True, text=True, check=True)
        assert said.stdout.strip() == os.environ[f"GIVEN_{name}"], name
"""


@_BOTH_WAYS
def test_uv_keeps_the_folders_it_has_under_the_persons_home(
    tmp_path: Path, way: tuple[str, ...]
) -> None:
    """uv looks for its files and its Pythons below the home on Linux and macOS: under a new home each test that
    starts it would fetch a Python, or skip."""
    person = {name: os.environ["PERSONS_HOME"] for name in ("HOME", "USERPROFILE")}
    given = {
        f"GIVEN_{name}": subprocess.run(
            ["uv", asked, "dir"],
            env=_environment(person),
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        ).stdout.strip()
        for name, asked in (
            ("UV_CACHE_DIR", "cache"),
            ("UV_PYTHON_INSTALL_DIR", "python"),
        )
    }

    run = _run(tmp_path, {"test_uv.py": _ASKS_UV}, *way, env={**person, **given})

    assert run.code == 0, run.tail()


def test_a_uv_that_fails_stops_no_run_and_sets_nothing(tmp_path: Path) -> None:
    asked = tmp_path / "asked"
    fails = f"open({str(asked)!r}, 'w').close()\nraise SystemExit(2)\n"
    broken = stand_in(tmp_path / "broken", "uv", fails).parent
    test = (
        "import os\n\n\ndef test_it() -> None:\n"
        "    assert not os.environ.keys() & {'UV_CACHE_DIR', 'UV_PYTHON_INSTALL_DIR'}\n"
    )
    path = f"{broken}{os.pathsep}{os.environ['PATH']}"

    run = _run(tmp_path, {"test_it.py": test}, env={"PATH": path})

    assert run.code == 0, run.tail()
    # On Windows uv's folders do not move with the home, so nobody asks.
    assert asked.exists() is (os.name != "nt")


# --- what a test leaves behind --------------------------------------------------------------

_LEAVES = """\
import os

import pytest


@pytest.fixture(scope="module")
def shared():
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("OF_THE_MODULE", "1")
        yield


def test_leaves(shared) -> None:
    os.environ["NEW"] = "left"
    os.environ["CHANGED"] = "left"
    del os.environ["TAKEN"]


def test_finds_nothing_of_it() -> None:
    assert os.environ.get("NEW") is None
    assert os.environ["CHANGED"] == os.environ["TAKEN"] == "as given"
    assert os.environ["OF_THE_MODULE"] == "1", "a fixture of the module lasts until it ends"
"""


@_BOTH_WAYS
def test_each_test_finds_the_environment_as_the_one_before_it_did(
    tmp_path: Path, way: tuple[str, ...]
) -> None:
    given: dict[str, str] = dict.fromkeys(("CHANGED", "TAKEN"), "as given")

    run = _run(tmp_path, {"test_it.py": _LEAVES}, *way, env=given)

    assert run.code == 0, run.tail()


# --- where the run's folder lies ------------------------------------------------------------

_EMPTY_TEST = "def test_it() -> None:\n    pass\n"


@_BOTH_WAYS
@pytest.mark.parametrize("marker", ["folder", "file", "through a link"])
def test_a_run_whose_folder_lies_in_a_repository_stops_before_it_makes_anything(
    tmp_path: Path, way: tuple[str, ...], marker: str
) -> None:
    repository = tmp_path / "checkout"
    (repository / "deep").mkdir(parents=True)
    given = repository / "deep" / "pt"
    if marker == "file":  # a linked worktree, or a submodule
        (repository / ".git").write_text("gitdir: elsewhere\n", encoding="utf-8")
    else:
        (repository / ".git").mkdir()
    if marker == "through a link":
        link_to(tmp_path / "way", repository / "deep")
        given = tmp_path / "way" / "pt"

    run = _run(tmp_path, {"test_it.py": _EMPTY_TEST}, *way, basetemp=given)

    assert run.code == pytest.ExitCode.USAGE_ERROR, run.tail()
    assert run.holding("ERROR: ", f"{repository}, ", "--basetemp"), run.tail()
    assert not given.exists()


def test_the_systems_own_temporary_folder_counts_too(tmp_path: Path) -> None:
    (tmp_path / "checkout" / ".git").mkdir(parents=True)
    (tmp_path / "checkout" / "tmp").mkdir()
    place = str(tmp_path / "checkout" / "tmp")
    temporary: dict[str, str] = dict.fromkeys(("TMPDIR", "TEMP", "TMP"), place)

    run = _run(tmp_path, {"test_it.py": _EMPTY_TEST}, env=temporary, given=False)

    assert run.code == pytest.ExitCode.USAGE_ERROR, run.tail()
    assert run.holding(str(tmp_path / "checkout")), run.tail()


@pytest.mark.parametrize(
    "option",
    [
        "--collect-only",
        "--fixtures",
        "--fixtures-per-test",
        "--setup-plan",
        "--cache-show",
    ],
)
def test_a_list_leaves_the_given_folder_alone(tmp_path: Path, option: str) -> None:
    given = tmp_path / "mine"
    given.mkdir()
    (given / "test_old0").mkdir()

    run = _run(
        tmp_path,
        {"test_it.py": _EMPTY_TEST},
        option,
        "-p",
        "cacheprovider",
        basetemp=given,
    )

    assert run.code == 0, run.tail()
    assert [path.name for path in given.iterdir()] == ["test_old0"]


@pytest.mark.parametrize("name", ["test_it.py", "test_not_there.py"])
def test_a_folder_that_holds_files_of_a_person_stops_the_run_and_keeps_them(
    tmp_path: Path, name: str
) -> None:
    given = tmp_path / "mine"
    (given / "test_old0").mkdir(parents=True)
    (given / "notes.txt").write_text("mine", encoding="utf-8")

    run = _run(tmp_path, {"test_it.py": _EMPTY_TEST}, f"tests/{name}", basetemp=given)

    assert run.code == pytest.ExitCode.USAGE_ERROR, run.tail()
    assert run.holding("ERROR: ", "notes.txt", "--basetemp"), run.tail()
    assert sorted(path.name for path in given.iterdir()) == ["notes.txt", "test_old0"]


def test_a_folder_that_an_earlier_run_left_is_taken(tmp_path: Path) -> None:
    given = tmp_path / "pt"
    for left in ("home0", "homecurrent", "gw1", "test_red0"):
        (given / left).mkdir(parents=True)
    (given / ".DS_Store").touch()

    run = _run(tmp_path, {"test_it.py": _EMPTY_TEST}, basetemp=given)

    assert run.code == 0, run.tail()
    assert not (given / "test_red0").exists(), "the run begins with an empty folder"


# --- a limit for each test ------------------------------------------------------------------

# It starts no program: on Windows one would go on after its test was ended, and hold the run's folder.
_HANGS = """\
import time


def test_before() -> None:
    pass


def test_hangs() -> None:
    time.sleep(170)


def test_after() -> None:
    pass
"""


@_BOTH_WAYS
def test_a_test_that_hangs_ends_and_is_named(
    tmp_path: Path, way: tuple[str, ...]
) -> None:
    files = {"test_hang.py": _HANGS, "test_other.py": _EMPTY_TEST}

    run = _run(tmp_path, files, *way, "-o", "timeout=8")

    assert run.code == 1, run.tail()
    assert run.holding("test_hangs"), run.tail()
    if way:
        # Windows can only end the whole process, and the plug-in for several processes hands the same test to the next
        # one. tests/conftest.py takes it out: it is tried once, and the tests after it still have their turn.
        assert len(run.holding("FAILED ", "test_hang.py::test_hangs")) == 1, run.tail()
        assert run.holding("1 failed", "3 passed"), run.tail()


_SLOW = "import time\n\n\ndef test_slow() -> None:\n    time.sleep(4)\n"


@_BOTH_WAYS
def test_a_slow_test_shows_where_it_stands_and_goes_on(
    tmp_path: Path, way: tuple[str, ...]
) -> None:
    run = _run(tmp_path, {"test_it.py": _SLOW}, *way, "-o", "faulthandler_timeout=1")

    assert run.code == 0, run.tail()
    assert run.holding("test_it.py", "line 5", "test_slow"), run.tail()


def _limits(text: str) -> list[float]:
    """Each `timeout=` of a Python text that is a number, or a name that the text binds to one."""
    tree = ast.parse(text)
    bound = {
        target.id: node.value.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    given = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.keyword) and node.arg == "timeout"
    ]
    values = [
        value.value
        if isinstance(value, ast.Constant)
        else bound.get(value.id)
        if isinstance(value, ast.Name)
        else None
        for value in given
    ]
    return [float(value) for value in values if isinstance(value, int | float)]


def _setting(name: str) -> float:
    settings = tomllib.loads((_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return float(settings["tool"]["pytest"]["ini_options"][name])


def test_the_kit_shows_a_slow_test_long_before_it_ends_it() -> None:
    assert 0 < _setting("faulthandler_timeout") <= _setting("timeout") / 2


@pytest.mark.whole_surface
def test_the_limit_for_each_test_lies_above_every_limit_inside_one() -> None:
    """The inner one has to speak first: it says what the test waited for."""
    assert _limits("LONG = 7\nrun(timeout=LONG)\nrun(timeout=2.5)\nrun(timeout=x)") == [
        7.0,
        2.5,
    ]
    limit = _setting("timeout")

    files = [*(_ROOT / "tests").glob("*.py"), *_ROOT.glob("plugins/**/test_*.py")]
    inside = [
        (value, path.name)
        for path in files
        for value in _limits(path.read_text(encoding="utf-8"))
    ]

    assert len(inside) > 150, "the search for the limits inside the tests found too few"
    assert max(inside)[0] < limit, max(inside)


# --- skips in CI ----------------------------------------------------------------------------

_KNOWN = "this disk tells letter case apart"
_UNKNOWN = "git is not on PATH"


def _skips(reason: str, whole_file: bool = False) -> str:
    if whole_file:
        skips = f"pytest.skip({reason!r}, allow_module_level=True)"
        return f"import pytest\n\n{skips}\n"
    return (
        f"import pytest\n\n\ndef test_skips() -> None:\n    pytest.skip({reason!r})\n"
    )


@_BOTH_WAYS
@pytest.mark.parametrize("whole_file", [False, True], ids=["a test", "a whole file"])
def test_in_checks_a_skip_for_another_reason_turns_the_run_red(
    tmp_path: Path, way: tuple[str, ...], whole_file: bool
) -> None:
    files = {
        "test_known.py": _skips(_KNOWN),
        "test_it.py": _EMPTY_TEST,
        "test_unknown.py": _skips(_UNKNOWN, whole_file),
    }

    run = _run(tmp_path, files, *way, env={"GITHUB_JOB": "checks"})

    assert run.code == pytest.ExitCode.TESTS_FAILED, run.tail()
    named = run.holding("SKIPPED, AND NOT ON THE LIST: ")
    assert len(named) == 1, run.tail()
    assert "test_unknown.py" in named[0] and _UNKNOWN in named[0], named
    assert run.holding("tests/conftest.py"), "the way out is not named"


_EXPECTED_TO_FAIL = """\
import pytest


@pytest.mark.xfail(reason="planted")
def test_it() -> None:
    raise AssertionError
"""


@_BOTH_WAYS
@pytest.mark.parametrize(
    ("job", "skips"),
    [("checks", _KNOWN), ("newest-python", _UNKNOWN), ("", _UNKNOWN)],
    ids=["a known reason", "another job", "no job"],
)
def test_a_skip_that_is_expected_or_outside_checks_changes_nothing(
    tmp_path: Path, way: tuple[str, ...], job: str, skips: str
) -> None:
    files = {"test_skips.py": _skips(skips), "test_x.py": _EXPECTED_TO_FAIL}

    run = _run(tmp_path, files, *way, env={"GITHUB_JOB": job} if job else None)

    assert run.code == 0, run.tail()
    assert not run.holding("NOT ON THE LIST"), run.tail()


def test_each_line_of_the_list_of_skips_still_matches_a_reason_in_the_tests() -> None:
    path = _ROOT / "tests" / "conftest.py"
    spec = importlib.util.spec_from_file_location("conftest_of_the_tests", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    environment = dict(os.environ)
    try:
        spec.loader.exec_module(module)
    finally:
        os.environ.clear()
        os.environ.update(environment)
    # Some reasons name the shell that is missing: the list speaks of zsh alone.
    texts = [
        re.sub(r"\{(name|shell)\}", "zsh", file.read_text(encoding="utf-8"))
        for file in (_ROOT / "tests").glob("test_*.py")
        if file.name != Path(__file__).name
    ]

    gone = [
        line
        for line in module._SKIPS_IN_CHECKS
        if not any(re.search(line, text) for text in texts)
    ]

    assert module._SKIPS_IN_CHECKS and gone == []
