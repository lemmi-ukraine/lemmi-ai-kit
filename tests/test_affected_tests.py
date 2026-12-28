"""Tests of the small count and the git settings in `tests/conftest.py`.

The count and the settings run in a child pytest over a planted suite that gets a copy of the real
`tests/conftest.py`, once in one process and once side by side with `-n 2 --dist loadfile`, and the
test reads what the child prints. No real test of the kit runs inside, and nothing reaches the network.
"""

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CONFTEST = _REPO_ROOT / "tests" / "conftest.py"

# A limit that guards a hang, not speed: each planted run takes a few seconds.
_TIMEOUT_SECONDS = 180
_TAIL_LINES = 40
_SIDE_BY_SIDE = ("-n", "2", "--dist", "loadfile")
_COUNT_LINE = re.compile(r"^(\d+) of (\d+) collected tests have a result$")
_RECORD = "PLANTED_RECORD"

# Each planted test writes the process it ran in, so a test can tell which tests shared one.
_RECORDING_TEST = """\
import os
from pathlib import Path


def _record(name: str) -> None:
    folder = Path(os.environ["PLANTED_RECORD"])
    (folder / f"{{__name__}}.{{name}}").write_text(str(os.getpid()), encoding="utf-8")


{tests}
"""


def _recording_file(count: int) -> str:
    tests = "\n\n".join(
        f"def test_{number}() -> None:\n    _record('{number}')"
        for number in range(count)
    )
    return _RECORDING_TEST.format(tests=tests)


@dataclass(frozen=True)
class _Run:
    returncode: int
    lines: list[str]

    def tail(self) -> str:
        return "\n".join(self.lines[-_TAIL_LINES:])

    def counts(self) -> list[tuple[int, int]]:
        return [
            (int(match[1]), int(match[2]))
            for line in self.lines
            if (match := _COUNT_LINE.match(line.strip()))
        ]


def _child_env(home: Path | None = None) -> dict[str, str]:
    """The environment of the child, without what the conftest of this run has set already."""
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GIT_CONFIG", "PYTEST_", "PLANTED_"))
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if home is not None:
        env["HOME"] = str(home)
        env["GIT_CONFIG_NOSYSTEM"] = "1"
    return env


def _plant(workdir: Path, files: dict[str, str]) -> Path:
    suite = workdir / "suite"
    suite.mkdir()
    # An empty configuration of its own: neither the kit's pyproject.toml nor a file above the folder applies.
    (suite / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    shutil.copyfile(_CONFTEST, suite / "conftest.py")
    for name, text in files.items():
        (suite / name).parent.mkdir(parents=True, exist_ok=True)
        (suite / name).write_text(text, encoding="utf-8")
    return suite


def _run(
    suite: Path, *arguments: str, env: dict[str, str] | None = None, basetemp: Path
) -> _Run:
    command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-p",
        "no:cacheprovider",
        "--rootdir",
        str(suite),
        "--basetemp",
        str(basetemp),
        "--color=no",
        "-q",
        "-s",
        *arguments,
    ]
    done = subprocess.run(
        command,
        cwd=suite,
        env=env if env is not None else _child_env(),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=_TIMEOUT_SECONDS,
        check=False,
    )
    return _Run(done.returncode, (done.stdout + done.stderr).splitlines())


@pytest.mark.parametrize("side_by_side", [False, True], ids=["plain", "side-by-side"])
def test_a_green_run_counts_every_collected_test_and_keeps_a_file_in_one_process(
    tmp_path: Path, side_by_side: bool
) -> None:
    suite = _plant(
        tmp_path, {"test_one.py": _recording_file(3), "test_two.py": _recording_file(3)}
    )
    record = tmp_path / "record"
    record.mkdir()
    env = _child_env() | {_RECORD: str(record)}

    run = _run(
        suite,
        *(_SIDE_BY_SIDE if side_by_side else ()),
        env=env,
        basetemp=tmp_path / "pt",
    )

    assert run.returncode == 0, run.tail()
    assert run.counts() == [(6, 6)], run.tail()
    processes: dict[str, set[str]] = {}
    for path in record.iterdir():
        processes.setdefault(path.name.split(".")[0], set()).add(path.read_text())
    assert sorted(processes) == ["test_one", "test_two"], sorted(processes)
    assert all(len(pids) == 1 for pids in processes.values()), processes


_DROPPER = """\
import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    # Ends the test's turn with no report at all, as a lost test does.
    return True if item.name == "test_dropped" else None
"""


@pytest.mark.parametrize("side_by_side", [False, True], ids=["plain", "side-by-side"])
def test_a_collected_test_without_a_result_turns_the_run_red(
    tmp_path: Path, side_by_side: bool
) -> None:
    suite = _plant(
        tmp_path,
        {
            "test_kept.py": "def test_kept() -> None:\n    pass\n",
            "lost/conftest.py": _DROPPER,
            "lost/test_lost.py": "def test_dropped() -> None:\n    pass\n",
        },
    )

    run = _run(
        suite, *(_SIDE_BY_SIDE if side_by_side else ()), basetemp=tmp_path / "pt"
    )

    assert run.returncode == 1, run.tail()
    assert run.counts() == [(1, 2)], run.tail()
    assert "NO RESULT: lost/test_lost.py::test_dropped" in run.lines, run.tail()


def test_a_test_that_kills_its_process_turns_a_side_by_side_run_red(
    tmp_path: Path,
) -> None:
    suite = _plant(
        tmp_path,
        {
            "test_kept.py": "def test_kept() -> None:\n    pass\n",
            "test_killer.py": (
                # Ends the process at once, with no report and no clean-up: Windows has no SIGKILL.
                "import os\n\n\ndef test_killer() -> None:\n    os._exit(9)\n"
            ),
        },
    )

    run = _run(suite, *_SIDE_BY_SIDE, basetemp=tmp_path / "pt")

    assert run.returncode == 1, run.tail()
    assert any("test_killer.py::test_killer" in line for line in run.lines), run.tail()


def test_collect_only_prints_no_count(tmp_path: Path) -> None:
    suite = _plant(tmp_path, {"test_kept.py": "def test_kept() -> None:\n    pass\n"})

    run = _run(suite, "--collect-only", basetemp=tmp_path / "pt")

    assert run.returncode == 0, run.tail()
    assert run.counts() == [], run.tail()
    assert not any("NO RESULT" in line for line in run.lines), run.tail()


def test_the_folder_of_a_side_by_side_process_does_not_say_popen(
    tmp_path: Path,
) -> None:
    # A process side by side does not show what a test prints, so the test writes the path to a file.
    suite = _plant(
        tmp_path,
        {
            "test_folder.py": (
                "import os\nfrom pathlib import Path\n\n\ndef test_folder(tmp_path) -> None:\n"
                "    Path(os.environ['PLANTED_RECORD']).write_text(str(tmp_path), encoding='utf-8')\n"
            )
        },
    )
    record = tmp_path / "folder.txt"

    run = _run(
        suite,
        *_SIDE_BY_SIDE,
        env=_child_env() | {_RECORD: str(record)},
        basetemp=tmp_path / "pt",
    )

    assert run.returncode == 0, run.tail()
    folder = record.read_text(encoding="utf-8")
    assert folder.startswith(str(tmp_path / "pt")), folder
    assert "gw0" in folder or "gw1" in folder, folder
    assert "popen" not in folder, folder


def test_the_tests_read_no_git_settings_of_the_user(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text(
        "[user]\n\tname = Planted Name\n\temail = planted@example.invalid\n",
        encoding="utf-8",
    )
    suite = _plant(
        tmp_path,
        {
            "test_git.py": (
                "import subprocess\n\n\ndef test_git() -> None:\n"
                "    done = subprocess.run(['git', 'config', '--get-regexp', '.'],"
                " capture_output=True, text=True, check=False)\n"
                "    print('SETTINGS', sorted(done.stdout.splitlines()))\n"
            )
        },
    )

    run = _run(suite, env=_child_env(home), basetemp=tmp_path / "pt")

    settings = [line for line in run.lines if line.startswith("SETTINGS ")]
    assert run.returncode == 0, run.tail()
    assert settings == [
        "SETTINGS ['maintenance.auto false', 'user.useconfigonly true']"
    ], run.tail()
