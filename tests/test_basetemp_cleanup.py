"""What a pytest run leaves in its `--basetemp` folder, with the kit's root `conftest.py` beside it."""

from __future__ import annotations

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


def run(project: Path, *args: str) -> Path:
    """Run the little suite and return its `--basetemp` folder."""
    project.mkdir(exist_ok=True)
    (project / "pytest.ini").write_text(
        "[pytest]\ntmp_path_retention_policy = failed\n", "utf-8"
    )
    (project / "conftest.py").write_text(CONFTEST.read_text("utf-8"), "utf-8")
    (project / "test_little.py").write_text(SUITE, "utf-8")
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


def test_the_kit_keeps_the_retention_line() -> None:
    """The hook does nothing without it, and the little projects above write their own."""
    settings = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    ini = settings["tool"]["pytest"]["ini_options"]
    assert ini.get("tmp_path_retention_policy") == "failed"
