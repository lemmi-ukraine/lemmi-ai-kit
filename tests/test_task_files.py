"""What `board --page` reads: which files count, which commit the page may name, and which files it
cannot read (team-progress-and-docs, design 3). The numbers and the layout of the page are the cases
of `test_progress_page.py`, whose helpers build and read every case here.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import pytest
from test_progress_page import (
    GOOD,
    LIMITS,
    PAGE,
    POSIX_ONLY,
    Total,
    assert_named,
    assert_not_built,
    board,
    in_a_process,
    own_git_config,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    plan,
    problems,
    rows,
    spec_cells,
    task,
    team,
    total,
)
from test_team_project import Run, map_text, url
from test_team_project import write as write_text

UNCOMMITTED = "plus uncommitted changes"
PLAN = ".specs/online-payment/tasks.md"
RULES = "AGENTS.md"
API_MAP = map_text([("api", url("api"))])


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """The folder of every case: links resolved, with a space and letters outside ASCII."""
    folder = tmp_path.resolve() / "\u00c9quipe \u043e\u043f\u043b\u0430\u0442\u0430"
    folder.mkdir()
    return folder


# --- what nobody may read ---------------------------------------------------------------------


@pytest.fixture
def no_right(request: pytest.FixtureRequest) -> Callable[[Path, int], None]:
    """Takes rights away until the case is over, so its folder can be removed."""

    def take(path: Path, mode: int) -> None:
        had = path.stat().st_mode
        path.chmod(mode)
        request.addfinalizer(lambda: path.chmod(had))

    return take


@POSIX_ONLY
@pytest.mark.parametrize(
    ("refused", "mode"),
    [
        (".specs", 0o000),
        (".specs", 0o444),
        (".specs/online-payment", 0o000),
        (".specs/online-payment", 0o444),
        (PLAN, 0o000),
    ],
)
def test_a_spec_nobody_may_read_is_said_in_its_row(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    no_right: Callable[[Path, int], None],
    refused: str,
    mode: int,
) -> None:
    project = team(root, {**GOOD, PLAN: plan(4, 9)})
    no_right(project / refused, mode)
    run = board(capsys, project)
    assert run.code == 1, run.err
    assert spec_cells(run.out)["online-payment"] == "spec not readable"
    assert total(run.out) == Total(3, False)
    said = [line for line in problems(run) if ".specs/online-payment" in line]
    assert len(said) == 1 and "PermissionError" in said[0] and "to fix" in said[0]


@POSIX_ONLY
@pytest.mark.parametrize("mode", [0o000, 0o444, 0o333])
def test_a_tasks_folder_nobody_may_read_is_no_page_without_tasks(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    no_right: Callable[[Path, int], None],
    mode: int,
) -> None:
    project = team(root, GOOD)
    no_right(project / "tasks", mode)
    assert_not_built(board(capsys, project), "tasks/", "PermissionError")


# A process that waits for a writer that never comes is ended by the system.
IMPATIENT = """\
import signal, sys
from lemmi_ai_kit.cli import main
signal.alarm(20)
sys.exit(main(sys.argv[1:]))
"""


@POSIX_ONLY
def test_a_named_pipe_is_refused_and_never_waited_for(root: Path) -> None:
    project = team(root, GOOD)
    os.mkfifo(project / LIMITS)
    done = in_a_process(project, driver=IMPATIENT)
    run = Run(done.returncode, done.stdout.decode(), done.stderr.decode())
    assert_named(run, "FEATURE-card-limits.md", "line 1")
    assert total(run.out).tasks == 3
    (project / LIMITS).unlink()
    os.mkfifo(project / PAGE)
    done = in_a_process(project, "--write", driver=IMPATIENT)
    run = Run(done.returncode, done.stdout.decode(), done.stderr.decode())
    assert_not_built(run, PAGE)
    assert (project / PAGE).is_fifo()


@pytest.mark.parametrize("options", [(), ("--ref", "HEAD")])
def test_a_project_path_that_leads_in_a_circle_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], options: tuple[str, ...]
) -> None:
    (root / "loop").symlink_to("loop")
    assert_not_built(board(capsys, root / "loop", *options), "could not be read")


# --- the slug of a file that does not read --------------------------------------------------


def a_link(path: Path) -> None:
    path.symlink_to("FEATURE-gift-cards.md")


def no_read_right(path: Path) -> None:
    write_text(path, task())
    path.chmod(0)


@pytest.mark.parametrize(
    "refused", [a_link, pytest.param(no_read_right, marks=POSIX_ONLY)]
)
@pytest.mark.parametrize(
    ("name", "holds"),
    [
        ("notes-online-payment.md", False),
        ("Bug-online-payment.md", False),
        ("BUG-online-payment.MD", False),
        ("BUG-online-payment.md", True),
    ],
)
def test_only_the_name_of_a_task_file_can_hold_a_slug(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    refused: Callable[[Path], None],
    name: str,
    holds: bool,
) -> None:
    waiting = {LIMITS: task("blocked", depends_on="online-payment")}
    project = team(root, {**GOOD, **waiting})
    refused(project / "tasks" / name)
    run = board(capsys, project)
    assert run.code == 1 and f"`tasks/{name}`, line 1" in run.err, run.err
    assert (LIMITS in run.err) is holds, run.err
    listed = {row.slug for row in rows(run.out)}
    assert listed == {"online-payment", "refund-table", "gift-cards"} | (
        set() if holds else {"card-limits"}
    )
