"""What `board --page` reads: which files count, which commit the page may name, and which files it
cannot read (team-progress-and-docs, design 3). The numbers and the layout of the page are the cases
of `test_progress_page.py`, whose helpers build and read every case here.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from test_progress_page import (
    GOOD,
    LIMITS,
    POSIX_ONLY,
    board,
    own_git_config,  # noqa: F401  # pyright: ignore[reportUnusedImport]
    rows,
    task,
    team,
)
from test_team_project import map_text, url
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
