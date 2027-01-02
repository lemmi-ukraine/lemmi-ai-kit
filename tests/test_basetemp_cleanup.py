"""What a pytest run leaves in its `--basetemp` folder, with the kit's root `conftest.py` beside it."""

from __future__ import annotations

import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
CONFTEST = ROOT / "conftest.py"
SUITE = """\
import pytest


@pytest.fixture(scope="module")
def shared(tmp_path_factory):
    return tmp_path_factory.mktemp("shared")


def test_pass(tmp_path, shared):
    pass


def test_fail(tmp_path, shared):
    assert False


def test_no_folder():
    pass
"""


# Leaves a file that the run cannot remove: an open one on Windows, one in a closed folder elsewhere.
HOLDS = """\
import os

OPEN = []


def test_holds(tmp_path):
    place = tmp_path / "held"
    place.mkdir()
    (place / "file.txt").write_text("x")
    if os.name == "nt":
        OPEN.append((place / "file.txt").open())
    else:
        place.chmod(0o500)
"""


# As git makes its object files. Windows deletes neither of the two at the first try.
READ_ONLY = """\
def test_makes_them(tmp_path):
    (tmp_path / "object").write_text("x")
    (tmp_path / "object").chmod(0o444)
    (tmp_path / "folder").mkdir()
    (tmp_path / "folder").chmod(0o555)
"""


def run(project: Path, *args: str, suite: str = SUITE) -> Path:
    """Run the little suite and return its `--basetemp` folder. What it printed is in `said.txt` beside it."""
    project.mkdir(exist_ok=True)
    (project / "pytest.ini").write_text(
        "[pytest]\ntmp_path_retention_policy = failed\n", "utf-8"
    )
    (project / "conftest.py").write_text(CONFTEST.read_text("utf-8"), "utf-8")
    (project / "test_little.py").write_text(suite, "utf-8")
    base = project / "base"
    command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "--basetemp",
        str(base),
    ]
    done = subprocess.run(
        [*command, *args], cwd=project, check=False, capture_output=True, timeout=120
    )
    assert done.returncode in (0, 1), (done.stdout + done.stderr).decode()
    # A hook that raises also exits 1, so the traceback is what tells it apart from a red run.
    assert b"Traceback (most recent call last)" not in done.stderr, done.stderr.decode()
    (project / "said.txt").write_bytes(done.stdout)
    return base


def kept(base: Path) -> list[str]:
    return (
        sorted(p.name for p in base.iterdir() if not p.is_symlink())
        if base.is_dir()
        else []
    )


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (("-k", "pass"), []),
        ((), ["shared0", "test_fail0"]),
        (("-o", "tmp_path_retention_policy=none"), []),
        (
            ("-k", "pass", "-o", "tmp_path_retention_policy=all"),
            ["shared0", "test_pass0"],
        ),
    ],
    ids=["green", "red", "none", "all"],
)
def test_what_a_run_leaves(
    tmp_path: Path, args: tuple[str, ...], expected: list[str]
) -> None:
    assert kept(run(tmp_path / "p", *args)) == expected


@pytest.mark.parametrize(
    "args",
    [
        ("--collect-only",),
        ("-k", "no_folder"),
        ("-k", "no_folder", "-p", "no:tmpdir"),
    ],
    ids=["collect-only", "no-folder-used", "no-tmpdir-plugin"],
)
def test_a_folder_the_run_did_not_make_stays(
    tmp_path: Path, args: tuple[str, ...]
) -> None:
    project = tmp_path / "p"
    (project / "base").mkdir(parents=True)
    (project / "base" / "notes.txt").write_text("not this run's", "utf-8")
    assert kept(run(project, *args)) == ["notes.txt"]


@pytest.mark.skipif(
    getattr(os, "geteuid", lambda: 1)() == 0, reason="root removes any file"
)
def test_a_folder_that_cannot_be_removed_is_named_with_what_it_holds(
    tmp_path: Path,
) -> None:
    project = tmp_path / "p"
    base = run(project, suite=HOLDS)
    said = (project / "said.txt").read_text("utf-8")
    held = base / "test_holds0" / "held"
    try:
        assert (held / "file.txt").is_file(), "the plant could be removed"
        [line] = [line for line in said.splitlines() if "could not remove" in line]
        # The name alone: pytest writes a path whose letters the output lacks in escapes.
        assert f"{base.name}: " in line and "1 file left" in line, line
        assert "test_holds0/held/file.txt" in line, line
        assert "1 passed" in said
    finally:
        held.chmod(0o755)


def test_what_is_read_only_goes_too_and_a_run_says_nothing_of_a_folder_that_went(
    tmp_path: Path,
) -> None:
    base = run(tmp_path / "p", suite=READ_ONLY)

    assert not base.exists()
    said = (tmp_path / "p" / "said.txt").read_text("utf-8")
    assert "1 passed" in said and "remove" not in said, said


def test_the_kit_keeps_the_retention_line() -> None:
    """The hook does nothing without it, and the little projects above write their own."""
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    ini = settings["tool"]["pytest"]["ini_options"]
    assert ini.get("tmp_path_retention_policy") == "failed"
