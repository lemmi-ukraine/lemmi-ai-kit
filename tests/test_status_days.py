"""The day of each status on the page of a team's tasks, `board --page` (the team-clones task).

Every case drives the real CLI over a real repository whose commits have planted days."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from test_progress_page import board, file, open_rows, task, team
from test_team_project import git, write

SLUG = "gift-cards"
Commit = Callable[..., None]
NOTE = "a longer text, so that git knows the file again under another name\n" * 3


@pytest.fixture(autouse=True)
def own_git_config(monkeypatch: pytest.MonkeyPatch) -> None:
    # Process state: git reads these, so the developer's own git settings stay out of every case.
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "")


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A team project whose first commit, of 1 December, holds one task that is `ready`."""
    monkeypatch.setenv("GIT_COMMITTER_DATE", "2026-12-01T12:00:00 +0000")
    return team(tmp_path, {file(SLUG): task() + NOTE})


@pytest.fixture
def on(monkeypatch: pytest.MonkeyPatch) -> Commit:
    def commit(project: Path, day: int, *merge: str) -> None:
        monkeypatch.setenv("GIT_COMMITTER_DATE", f"2026-12-{day:02}T12:00:00 +0000")
        if merge:
            git(project, "merge", "-q", "--no-ff", "-m", "merged", *merge)
            return
        git(project, "add", "-A")
        git(project, "commit", "-q", "-m", "a change")

    return commit


def since(
    capsys: pytest.CaptureFixture[str], project: Path, *options: str
) -> dict[str, str]:
    run = board(capsys, project, *options)
    assert run.code == 0, run.err
    return {row.slug: row.cells["Status since"] for row in open_rows(run.out)}


def test_the_day_is_that_of_the_change_of_the_status_and_of_nothing_else(
    project: Path, on: Commit, capsys: pytest.CaptureFixture[str]
) -> None:
    assert since(capsys, project) == {SLUG: "2026-12-01"}
    path = project / file(SLUG)
    write(path, task("in-progress") + NOTE)
    on(project, 5)
    write(path, task("in-progress", owner="hubot") + NOTE + "more\n")
    on(project, 9)
    git(project, "mv", file(SLUG), file("gift-vouchers"))
    on(project, 12)
    assert since(capsys, project) == {"gift-vouchers": "2026-12-05"}
    # A status it had before counts from its last change.
    write(project / file("gift-vouchers"), task() + NOTE)
    on(project, 15)
    assert since(capsys, project) == {"gift-vouchers": "2026-12-15"}
    assert since(capsys, project, "--ref", "HEAD~1") == {"gift-vouchers": "2026-12-05"}


def test_a_change_that_came_by_a_merge_has_the_day_of_the_merge(
    project: Path, on: Commit, capsys: pytest.CaptureFixture[str]
) -> None:
    git(project, "switch", "-q", "-c", "task/gift-cards")
    write(project / file(SLUG), task("in-progress") + NOTE)
    on(project, 5)
    git(project, "switch", "-q", "main")
    write(project / "README.md", "meanwhile\n")
    on(project, 6)
    on(project, 8, "task/gift-cards")
    assert since(capsys, project) == {SLUG: "2026-12-08"}
    # What a branch did and took back before the merge happened for nobody else.
    git(project, "switch", "-q", "-c", "task/again")
    write(project / file(SLUG), task() + NOTE)
    on(project, 10)
    write(project / file(SLUG), task("in-progress") + NOTE + "more\n")
    on(project, 11)
    git(project, "switch", "-q", "main")
    on(project, 13, "task/again")
    assert since(capsys, project) == {SLUG: "2026-12-08"}


def test_a_header_that_the_page_reads_has_a_day_however_its_line_is_spaced(
    project: Path, on: Commit, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / file("indented"), task().replace("status:", "  status:"))
    write(project / file("spaced"), task().replace("status:", "status  :  "))
    on(project, 5)
    days = {"indented": "2026-12-05", "spaced": "2026-12-05", SLUG: "2026-12-01"}
    assert since(capsys, project) == days


def test_a_new_task_takes_no_day_from_one_that_the_same_commit_deleted(
    project: Path, on: Commit, capsys: pytest.CaptureFixture[str]
) -> None:
    """git shows the two as one file under a new name, since both came from one template."""
    git(project, "rm", "-q", file(SLUG))
    write(project / file("refunds"), task(title="Refunds") + NOTE)
    on(project, 9)
    assert since(capsys, project) == {"refunds": "2026-12-09"}
    # A task that keeps its title or its slug is the same one.
    git(project, "mv", file("refunds"), "tasks/BUG-refunds.md")
    write(project / "tasks/BUG-refunds.md", task(title="Money back") + NOTE)
    on(project, 12)
    git(project, "mv", "tasks/BUG-refunds.md", file("money-back"))
    on(project, 14)
    assert since(capsys, project) == {"money-back": "2026-12-09"}


def test_a_status_that_no_commit_holds_has_no_day(
    project: Path, on: Commit, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / file(SLUG), task("in-progress") + NOTE)
    on(project, 5)
    write(project / file(SLUG), task() + NOTE)
    write(project / file("refunds"), task())
    said = {SLUG: "not committed", "refunds": "not committed"}
    assert since(capsys, project) == said
    assert since(capsys, project, "--ref", "HEAD") == {SLUG: "2026-12-05"}
    # An edit below the header leaves the day.
    write(project / file(SLUG), task("in-progress") + NOTE + "more\n")
    assert since(capsys, project)[SLUG] == "2026-12-05"


def test_a_clone_with_a_cut_history_names_no_day_it_cannot_know(
    project: Path, on: Commit, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(project / file("refunds"), task())
    on(project, 5)
    write(project / file("refunds"), task("in-progress"))
    on(project, 9)
    cut = tmp_path / "cut"
    git(tmp_path, "clone", "-q", "--depth", "2", project.as_uri(), str(cut))
    assert since(capsys, cut) == {SLUG: "not known", "refunds": "2026-12-09"}
    assert since(capsys, project)[SLUG] == "2026-12-01"


def test_a_task_that_takes_the_name_of_a_deleted_one_has_a_day_of_its_own(
    project: Path, on: Commit, capsys: pytest.CaptureFixture[str]
) -> None:
    """And a personal setting that hides what the first commit added changes nothing."""
    git(project, "config", "log.showRoot", "false")
    write(project / file("refunds"), task())
    on(project, 5)
    git(project, "rm", "-q", file("refunds"))
    on(project, 7)
    write(project / file("refunds"), task())
    on(project, 9)
    assert since(capsys, project) == {SLUG: "2026-12-01", "refunds": "2026-12-09"}
