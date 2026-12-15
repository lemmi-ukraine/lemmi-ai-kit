"""Guard that a run of the suite's pytest configuration names every skipped test.

CI runs a bare `uv run pytest`, and pytest's default report ends a run with a count such
as "2 skipped" and no names: a test that stops running, because a precondition changed or
a marker was added, leaves the job green and nobody sees which test it was.
`pyproject.toml` therefore sets `addopts = "-rfEs --no-fold-skipped"`, which reaches that
command and every local run alike. `-r` replaces pytest's default `fE`, so `f` and `E`
stay in the value to keep the FAILED and ERROR lines, and `--no-fold-skipped` makes the
report one line per skipped test (`SKIPPED <node id> - <reason>`) instead of folding equal
reasons into `SKIPPED [n] <file>: <reason>`, which carries no node id.

This module runs the real pytest in a child process with the repository's `pyproject.toml`
as its configuration, over a file it writes with two skipped tests and one failing test,
and reads what the child prints. It runs code and reads output; it does not pin a sentence.
"""

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]
_CONFIG = _REPO_ROOT / "pyproject.toml"

# A limit that guards a hang, not speed: the planted file runs in well under a second.
_TIMEOUT_SECONDS = 120
_TAIL_LINES = 40

_PLANTED_FILE = "test_planted.py"
_FAILING_TEST = "test_failing_on_purpose"
# Each skipped test skips from its own body, for a reason of its own, so a line that carries
# only a count, or one reason for two tests, cannot satisfy the assertions below.
_SKIPS = (
    ("test_first_skipped", "planted skip A"),
    ("test_second_skipped", "planted skip B"),
)

_PLANTED_SOURCE = f"""\
import pytest


def {_SKIPS[0][0]}() -> None:
    pytest.skip("{_SKIPS[0][1]}")


def {_SKIPS[1][0]}() -> None:
    pytest.skip("{_SKIPS[1][1]}")


def {_FAILING_TEST}() -> None:
    assert 1 + 1 == 3, "planted failure"
"""


@dataclass(frozen=True)
class _Run:
    returncode: int
    lines: list[str]

    def tail(self) -> str:
        return "\n".join(self.lines[-_TAIL_LINES:])


def _run_planted_file(workdir: Path) -> _Run:
    """Run pytest under this repository's configuration over the planted file.

    Everything the child writes goes under `workdir`. `--rootdir` keeps node ids short
    (`test_planted.py::test_first_skipped`) although the configuration file lives elsewhere.
    """
    planted = workdir / _PLANTED_FILE
    planted.write_text(_PLANTED_SOURCE, encoding="utf-8")
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    # A value here would add to the configuration under test and could hide a missing key.
    env.pop("PYTEST_ADDOPTS", None)
    command = [
        sys.executable,
        "-B",
        "-m",
        "pytest",
        "-c",
        str(_CONFIG),
        "--rootdir",
        str(workdir),
        "-p",
        "no:cacheprovider",
        "--basetemp",
        str(workdir / "basetemp"),
        "--color=no",
        "-q",
        str(planted),
    ]
    done = subprocess.run(
        command,
        cwd=workdir,
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=_TIMEOUT_SECONDS,
        check=False,
    )
    return _Run(done.returncode, (done.stdout + done.stderr).splitlines())


def test_a_run_prints_one_line_per_skipped_test_and_keeps_the_failed_line(
    tmp_path: Path,
) -> None:
    run = _run_planted_file(tmp_path)

    assert run.returncode == 1, (
        f"expected exit code 1 (one failing test), got {run.returncode}:\n{run.tail()}"
    )

    skipped_lines = [line for line in run.lines if line.startswith("SKIPPED ")]
    assert len(skipped_lines) == len(_SKIPS), (
        f"expected {len(_SKIPS)} SKIPPED lines, found {len(skipped_lines)}:\n{run.tail()}"
    )
    for name, reason in _SKIPS:
        wanted = re.compile(
            rf"^SKIPPED {re.escape(_PLANTED_FILE)}::{re.escape(name)} - .*{re.escape(reason)}$"
        )
        found = [line for line in skipped_lines if wanted.match(line)]
        assert len(found) == 1, (
            f"expected one `SKIPPED <node id> - <reason>` line for {name} ({reason!r}), "
            f"found {len(found)}:\n{run.tail()}"
        )

    failed = re.compile(
        rf"^FAILED {re.escape(_PLANTED_FILE)}::{re.escape(_FAILING_TEST)}\b"
    )
    assert any(failed.match(line) for line in run.lines), (
        f"the FAILED line for {_FAILING_TEST} is missing:\n{run.tail()}"
    )
