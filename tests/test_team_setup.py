"""What a set-up gives a team project for its tasks and docs, and what an older one is offered
(team-progress-and-docs, design 7).

Every case drives the real CLI on real folders with the real git. Each project lies in a folder
whose name holds a space and letters outside ASCII. An autouse fixture points git at a global
configuration of the test's own, so the developer's own ignore rules stay out of every case but the
one that sets them.
"""

from __future__ import annotations

import io
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from test_git_objects import NO_MAINTENANCE
from test_team_project import (
    NO_NETWORK,
    WORKSPACE_IGNORE,
    Run,
    git,
    repository,
    snapshot,
    write,
)
from test_team_project_where import LAYOUTS

from lemmi_ai_kit import cli
from lemmi_ai_kit.cli import main

SERVICES = ("api", "web")
FOLDERS = ("flows", "journeys", "reference", "decisions")
PAGE = "CONTRIBUTING.md"
OWN_PAGE = "# How we work\n\nAsk in the team's channel first.\n"


@pytest.fixture(autouse=True)
def git_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    config = tmp_path / "gitconfig"
    config.write_text(NO_NETWORK + NO_MAINTENANCE, encoding="utf-8")
    # Process state: git reads these two variables.
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return config


@pytest.fixture
def root(tmp_path: Path) -> Path:
    folder = tmp_path.resolve() / "\u00c9quipe \u043e\u043f\u043b\u0430\u0442\u0430"
    folder.mkdir()
    return folder


# The two lines the parent layout needs for the new places.
PARENT_LINES = "!/docs/\n!/tasks/\n"


def new_project(root: Path, layout: str, ignore: str | None = None) -> Path:
    """The git repository that is to become the team project of `layout`, before any set-up, with
    its two services: repositories in it (parent) or beside it (specs), or folders of it."""
    team = root / "team"
    if layout == "monorepo":
        project = repository(team)
        for name in SERVICES:
            write(project / name / "src" / "app.py", "print()\n")
        write(project / ".ai" / "service-folders.txt", "api\nweb\n")
        git(project, "add", "-A")
        git(project, "commit", "-q", "-m", "two services")
    else:
        project = repository(team / "specs" if layout == "specs" else team)
        for name in SERVICES:
            address = f"https://example.test/team/{name}.git"
            write(repository(team / name, address) / "src" / "app.py", "print()\n")
    if layout == "parent" and ignore is None:
        ignore = WORKSPACE_IGNORE + PARENT_LINES
    if ignore is not None:
        write(project / ".gitignore", ignore)
    return project


def scaffolded(capsys: pytest.CaptureFixture[str], project: Path, *options: str) -> Run:
    code = main(["scaffold", str(project), *options])
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def paths_of(run: Run, heading: str) -> list[str]:
    """The paths under the block of the scaffold's report that `heading`, one of cli's, begins."""
    starts, _, ends = heading.partition("{count}")
    lines = run.out.splitlines()
    for at, line in enumerate(lines):
        if line.startswith(starts) and line.endswith(ends):
            below = lines[at + 1 :]
            end = below.index("") if "" in below else len(below)
            return [entry.removeprefix("  - ") for entry in below[:end]]
    return []


def placed(run: Run) -> list[str]:
    return paths_of(run, cli.WRITTEN_HEADING) + paths_of(run, cli.SEEDED_HEADING)


def new_places(docs_home: str) -> set[str]:
    held = [f"{docs_home}/{folder}" for folder in FOLDERS] + ["tasks"]
    return {PAGE, *(f"{folder}/.gitkeep" for folder in held)}


def ignored(project: Path, *paths: str) -> list[str]:
    """Those of `paths` that git ignores in `project`."""
    said = git(project, "ls-files", "-z", "--others", "--ignored", "--exclude-standard")
    return [path for path in paths if path in said.split("\0")]


# --- the scaffold (AC-23, AC-25) --------------------------------------------------------------


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_new_team_project_holds_the_places_and_git_sees_them(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """TC-80"""
    project = new_project(root, layout)
    run = scaffolded(capsys, project, "--team-pack", "core", "--docs-home", "docs")
    assert run.code == 0, run.out
    if layout == "monorepo":
        git(project, "add", "--", *placed(run))
    else:
        git(project, "add", "-A")
    staged = git(project, "diff", "--cached", "--name-only", "-z").split("\0")
    assert new_places("docs") <= set(staged)
    assert not [path for path in staged if path.startswith(("api", "web"))]
    write(project / "PROGRESS.md", "# Progress\n")
    assert ignored(project, "PROGRESS.md") == []


@pytest.mark.parametrize("docs_home", ["docs", "handbook", "guides/team"])
def test_a_docs_home_that_exists_gets_nothing_and_a_new_one_its_four_folders(
    root: Path, capsys: pytest.CaptureFixture[str], docs_home: str
) -> None:
    """TC-84"""
    project = new_project(root, "monorepo")
    write(project / "docs" / "api" / "index.md", "# The API\n")
    write(project / "docs" / "CHANGELOG.md", "# Changes\n")
    before = snapshot(project / "docs")
    run = scaffolded(capsys, project, "--docs-home", docs_home)
    assert run.code == 0, run.out
    assert snapshot(project / "docs") == before
    if docs_home != "docs":
        folders = {path.name: path for path in (project / docs_home).iterdir()}
        assert sorted(folders) == sorted(FOLDERS)
        assert all(os.listdir(folder) == [".gitkeep"] for folder in folders.values())


def test_a_second_run_gives_nothing_again_and_keeps_what_the_team_wrote(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = new_project(root, "parent")
    assert scaffolded(capsys, project, "--docs-home", "docs").code == 0
    (project / "docs" / "journeys" / ".gitkeep").unlink()
    (project / "docs" / "journeys").rmdir()
    (project / "tasks" / ".gitkeep").unlink()
    write(project / "tasks" / "FEATURE-online-payment.md", "# Online payment\n")
    write(project / PAGE, (project / PAGE).read_text(encoding="utf-8") + "\nOurs.\n")
    before = snapshot(project)
    run = scaffolded(capsys, project, "--docs-home", "docs")
    assert run.code == 0 and placed(run) == []
    assert snapshot(project) == before
    assert paths_of(run, cli.KEPT_SEEDS_HEADING) == [PAGE]


@pytest.mark.parametrize("options", [(), ("--team-pack", "core")])
def test_a_scaffold_without_a_docs_home_places_what_it_did_before(
    root: Path, capsys: pytest.CaptureFixture[str], options: Sequence[str]
) -> None:
    """TC-135, the scaffold: neither a project without a team map nor a team set-up of an earlier
    page gets a place it did not ask for. The control asks."""
    project = repository(root / "api")
    assert scaffolded(capsys, project, *options).code == 0
    assert set(os.listdir(project)) == {".git", ".ai", "AGENTS.md", "CLAUDE.md"}
    assert scaffolded(capsys, project, *options, "--docs-home", "docs").code == 0
    assert {"docs", "tasks", PAGE} <= set(os.listdir(project))


@pytest.mark.parametrize(
    "own", [PAGE, "Contributing.md", f".github/{PAGE}", "docs/contributing.md"]
)
def test_a_teams_own_page_is_kept_wherever_a_git_host_reads_it(
    root: Path, capsys: pytest.CaptureFixture[str], own: str
) -> None:
    project = new_project(root, "monorepo")
    write(project / own, OWN_PAGE)
    run = scaffolded(capsys, project, "--docs-home", "docs")
    assert run.code == 0, run.out
    assert (project / own).read_text(encoding="utf-8") == OWN_PAGE
    pages = [
        path.relative_to(project).as_posix()
        for path in project.rglob("*")
        if path.name.casefold() == PAGE.casefold()
    ]
    assert pages == [own]
    assert paths_of(run, cli.KEPT_SEEDS_HEADING) == [own]


def _a_file(project: Path) -> None:
    write(project / "docs", "not a folder\n")


def _a_link_out(project: Path) -> None:
    (project.parent / "elsewhere").mkdir()
    (project / "docs").symlink_to(project.parent / "elsewhere")


def _a_link_to_nothing(project: Path) -> None:
    (project / "docs").symlink_to(project / "gone")


def _tasks_is_a_file(project: Path) -> None:
    write(project / "tasks", "not a folder\n")


def _tasks_leads_out(project: Path) -> None:
    (project.parent / "elsewhere").mkdir()
    (project / "tasks").symlink_to(project.parent / "elsewhere")


def _nothing(project: Path) -> None:
    assert project.is_dir()


@pytest.mark.parametrize(
    ("plant", "docs_home"),
    [
        (_a_file, "docs"),
        (_a_file, "docs/team"),
        (_a_link_out, "docs"),
        (_a_link_out, "docs/team"),
        (_a_link_to_nothing, "docs"),
        (_tasks_is_a_file, "docs"),
        (_tasks_leads_out, "docs"),
        (_nothing, "../docs"),
        (_nothing, "/docs"),
        (_nothing, "."),
        (_nothing, "api/docs"),
        (_nothing, ".git/docs"),
        (_nothing, ".ai/handoffs"),
        (_nothing, "do\ncs"),
    ],
)
def test_a_place_that_cannot_be_made_stops_the_scaffold_before_any_write(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    plant: Callable[[Path], None],
    docs_home: str,
) -> None:
    project = new_project(root, "parent")
    plant(project)
    before = snapshot(root)
    run = scaffolded(capsys, project, "--docs-home", docs_home)
    assert run.code == 2, run.out
    assert run.lines[-1].endswith("nothing written")
    assert snapshot(root) == before


@pytest.mark.parametrize(
    ("there", "docs_home"),
    [("Docs", "docs"), ("docs", "Docs"), ("guides", "Guides/team"), ("Tasks", "docs")],
)
def test_a_folder_in_another_letter_case_stops_the_scaffold_and_is_named(
    root: Path, capsys: pytest.CaptureFixture[str], there: str, docs_home: str
) -> None:
    """On a disk that keeps the two apart, a second folder would be one no Mac can check out."""
    project = new_project(root, "monorepo")
    write(project / there / "index.md", "# Index\n")
    before = snapshot(project)
    run = scaffolded(capsys, project, "--docs-home", docs_home)
    assert run.code == 2 and there in run.lines[-1], run.out
    assert snapshot(project) == before


def test_a_docs_home_that_is_a_link_inside_the_project_exists_already(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = new_project(root, "monorepo")
    write(project / "guides" / "index.md", "# Guides\n")
    (project / "docs").symlink_to("guides")
    assert scaffolded(capsys, project, "--docs-home", "docs").code == 0
    assert os.listdir(project / "guides") == ["index.md"]


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="mode bits do not hold here"
)
def test_a_read_only_project_ends_the_scaffold_with_an_error(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = new_project(root, "monorepo")
    before = snapshot(project)
    project.chmod(0o555)
    try:
        run = scaffolded(capsys, project, "--docs-home", "docs")
    finally:
        project.chmod(0o755)
    assert run.code == 2 and run.lines[-1].startswith("error: ")
    assert {name.split("/")[0] for name in snapshot(project)} == {
        name.split("/")[0] for name in before
    }


def test_a_docs_home_outside_ascii_is_reported_by_its_name_on_any_console(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The run must not stop after its files are written, and the reported paths go into `git add`
    in a monorepo."""
    project = repository(tmp_path / "team")
    home = "\u0434\u043e\u043a\u0438"
    shown = io.BytesIO()
    # Process state: a console with an encoding of its own, as Windows gives one.
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(shown, encoding="ascii"))
    code = main(["scaffold", str(project), "--docs-home", home])
    sys.stdout.flush()
    out = shown.getvalue().decode("utf-8")
    assert code == 0, out
    assert f"{home}/flows/.gitkeep" in placed(Run(code, out, ""))


def test_a_service_folder_takes_no_docs_home(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = new_project(root, "monorepo")
    before = snapshot(project)
    run = scaffolded(capsys, project / "api", "--no-ai-folder", "--docs-home", "docs")
    assert run.code == 2 and run.lines[-1].startswith("error: ")
    assert snapshot(project) == before
