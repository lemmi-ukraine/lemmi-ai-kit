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
from test_team_project_where import KIT, LAYOUTS, Team, made

from lemmi_ai_kit import cli, service_index, team_project, team_setup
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


def _tasks_is_a_service(project: Path) -> None:
    write(repository(project / "tasks") / "src" / "app.py", "print()\n")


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
        (_tasks_is_a_service, "docs"),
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


# --- the dry run of the set-up (AC-23, AC-24, AC-25) -------------------------------------------

KIT_PAGE = service_index.KIT_PAGE
KIT_LINES = team_setup.contributing_text().decode("ascii").splitlines()


def dry_run(capsys: pytest.CaptureFixture[str], team: Team, *options: str) -> Run:
    """`service-index` as a lead runs it, over the project of `made`."""
    where = ("--workspace", str(team.services), "--tracked-location", str(team.project))
    code = main(["service-index", *where, *options])
    captured = capsys.readouterr()
    return Run(code, captured.out, captured.err)


def section(run: Run, title: str) -> list[str]:
    """The lines below `<title>: <count>`; none when the run has no such section."""
    lines = run.out.splitlines()
    heads = [at for at, line in enumerate(lines) if line.startswith(f"{title}: ")]
    if not heads:
        return []
    (head,) = heads
    return lines[head + 1 : head + 1 + int(lines[head].rpartition(": ")[2])]


def offers(run: Run, team: Team) -> list[tuple[str, str]]:
    """What this release adds: each file or folder of the team project with what is said of it."""
    prefix = "specs/" if team.layout == "specs" else ""
    split = [line.partition(": ") for line in section(run, service_index.RELEASE_ADDS)]
    return [
        (place.removeprefix(prefix), said)
        for place, _, said in split
        if place.startswith(prefix)
    ]


def ignore_lines(run: Run, team: Team) -> list[str]:
    """The lines the run gives for the project's `.gitignore`."""
    return [
        said.removeprefix("the line ").partition(", because ")[0]
        for place, said in offers(run, team)
        if place == ".gitignore"
    ]


def named(run: Run, team: Team) -> list[str]:
    """The places that are offered or asked about, without the lines for `.gitignore` and what an
    earlier release offered already."""
    earlier = (".gitignore", "AGENTS.md", "CLAUDE.md", ".ai/team-map.md")
    return [place for place, _ in offers(run, team) if place not in earlier]


def ready(root: Path, layout: str, kit: str = "") -> Team:
    """A team project of this release: it holds the places, and git sees them."""
    team = made(root, layout, kit)
    if layout == "parent":
        write(team.project / ".gitignore", WORKSPACE_IGNORE + PARENT_LINES)
    assert main(["scaffold", str(team.project), "--docs-home", "docs"]) == 0
    return team


def add_lines(project: Path, lines: Sequence[str]) -> None:
    ignore = project / ".gitignore"
    held = ignore.read_text(encoding="utf-8") if ignore.exists() else ""
    write(ignore, held + "".join(f"{line}\n" for line in lines))


@pytest.mark.parametrize("layout", LAYOUTS)
def test_an_older_team_project_is_offered_what_is_missing_and_keeps_every_file(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """TC-82. git's own files are compared too."""
    team = made(root, layout)
    write(team.project / PAGE, OWN_PAGE)
    write(team.project / ".ai" / "team-rules.md", "- Ask before a release.\n")
    before = snapshot(root)
    first = dry_run(capsys, team)
    assert first.code == 0, first.out
    assert snapshot(root) == before
    assert named(first, team) == ["docs/", "tasks/", PAGE]
    lines = ignore_lines(first, team)
    assert lines == (["!/docs/", "!/tasks/"] if layout == "parent" else [])
    assert section(first, KIT_PAGE) == KIT_LINES

    add_lines(team.project, lines)
    assert scaffolded(capsys, team.project, "--docs-home", "docs").code == 0
    after = snapshot(root)
    changed = {path for path, held in before.items() if after[path] != held}
    assert changed == ({"team/.gitignore"} if layout == "parent" else set())
    seen = git(team.project, "status", "--porcelain", "-uall", "-z")
    assert {path[3:] for path in seen.split("\0")} >= new_places("docs")
    second = dry_run(capsys, team)
    assert (named(second, team), ignore_lines(second, team)) == ([PAGE], [])
    assert section(second, KIT_PAGE) == KIT_LINES

    write(team.project / PAGE, f"{OWN_PAGE}\n{KIT_LINES[0]}\n\nAdd a task by hand.\n")
    third = dry_run(capsys, team)
    assert (named(third, team), section(third, KIT_PAGE)) == ([], [])


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_project_that_holds_the_places_is_offered_nothing(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    team = ready(root, layout)
    run = dry_run(capsys, team)
    assert (named(run, team), ignore_lines(run, team)) == ([], [])
    assert section(run, KIT_PAGE) == []


# Each rule with the places it hides. The last ones hide files and no folder, so a line for the
# folder alone would not help.
RULES = [
    ("docs/", {"docs"}),
    ("tasks/", {"tasks"}),
    ("PROGRESS.md", {"PROGRESS.md"}),
    (
        "docs/\ntasks/\nPROGRESS.md\nCONTRIBUTING.md",
        {"docs", "tasks", "PROGRESS.md", PAGE},
    ),
    ("docs/*", {"docs"}),
    ("flows/", {"docs"}),
    ("tasks/*.md", {"tasks"}),
    (".gitkeep", {"docs", "tasks"}),
    ("*.md\n!/.ai/**", {"docs", "tasks", "PROGRESS.md", PAGE}),
]


@pytest.mark.parametrize("there", [False, True], ids=["new places", "places there"])
@pytest.mark.parametrize(("rule", "hidden"), RULES)
@pytest.mark.parametrize("layout", LAYOUTS)
def test_each_place_git_hides_is_named_with_a_line_that_shows_it(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    rule: str,
    hidden: set[str],
    there: bool,
) -> None:
    """TC-81. The lines are added and git is asked."""
    team = made(root, layout)
    held = WORKSPACE_IGNORE + PARENT_LINES if layout == "parent" else ""
    write(team.project / ".gitignore", f"{held}{rule}\n")
    if there:
        scaffolded(capsys, team.project, "--docs-home", "docs")
        if rule == ".gitkeep":
            hidden = set()  # a folder that is there needs none
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    lines = ignore_lines(run, team)
    assert {line.removeprefix("!/").split("/")[0] for line in lines} == hidden

    add_lines(team.project, lines)
    scaffolded(capsys, team.project, "--docs-home", "docs")
    files = ["PROGRESS.md", "docs/steps.md", "docs/flows/pay.md", "tasks/BUG-pay.md"]
    for name in files:
        write(team.project / name, "# A file\n")
    assert ignored(team.project, *files, PAGE) == []
    assert ignore_lines(dry_run(capsys, team), team) == []


@pytest.mark.parametrize("where", ["global", "exclude"])
def test_a_rule_of_this_machine_alone_is_undone_for_the_team(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    git_config: Path,
    where: str,
) -> None:
    team = ready(root, "monorepo")
    capsys.readouterr()
    if where == "global":
        rules = root / "my-ignore"
        with git_config.open("a", encoding="utf-8") as config:
            config.write(f'[core]\n\texcludesFile = "{rules}"\n')
    else:
        rules = team.project / ".git" / "info" / "exclude"
    write(rules, "docs/\n")
    run = dry_run(capsys, team)
    assert ignore_lines(run, team) == ["!/docs/"]
    assert str(root) not in "\n".join(section(run, service_index.RELEASE_ADDS))
    add_lines(team.project, ["!/docs/"])
    assert ignore_lines(dry_run(capsys, team), team) == []


def test_a_rule_in_a_folder_of_its_own_is_named_because_no_line_undoes_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = ready(root, "monorepo")
    capsys.readouterr()
    write(team.project / "docs" / ".gitignore", "*\n")
    run = dry_run(capsys, team)
    assert ignore_lines(run, team) == []
    ((place, said),) = [entry for entry in offers(run, team) if entry[0] == "docs/"]
    assert "docs/.gitignore:1" in said, place


def test_a_page_git_holds_already_is_not_hidden_by_a_rule(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = ready(root, "monorepo")
    write(team.project / "PROGRESS.md", "# Progress\n")
    git(team.project, "add", "--", "PROGRESS.md")
    write(team.project / ".gitignore", "PROGRESS.md\n")
    capsys.readouterr()
    assert ignore_lines(dry_run(capsys, team), team) == []
    git(team.project, "rm", "-q", "--cached", "--", "PROGRESS.md")
    assert ignore_lines(dry_run(capsys, team), team) == ["!/PROGRESS.md"]


def test_a_repository_around_the_team_project_hides_nothing(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = ready(root, "monorepo")
    write(repository(root) / ".gitignore", "tasks/\ndocs/\n")
    capsys.readouterr()
    run = dry_run(capsys, team)
    assert (named(run, team), ignore_lines(run, team)) == ([], [])


def test_a_deep_docs_home_gets_one_line_when_one_is_enough(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent", 'docs-home = "guides/team"\n')
    run = dry_run(capsys, team)
    assert named(run, team) == ["guides/team/", "tasks/", PAGE]
    assert ignore_lines(run, team) == ["!/guides/", "!/tasks/"]


def test_a_docs_home_outside_ascii_gets_a_line_with_its_own_name(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The dry run prints a question mark for each of its letters, so the line is read before that."""
    home = "\u0434\u043e\u043a\u0438"
    team = made(root, "parent", f'docs-home = "{home}"\n')
    kit = team_project.read_team_kit(team.project)
    lines = team_setup.offers(team.project, team.services, kit).lines
    assert any(line.startswith(f".gitignore: the line !/{home}/,") for line in lines)
    assert dry_run(capsys, team).code == 0


def test_a_docs_home_behind_a_link_is_judged_where_its_files_are(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = ready(root, "monorepo", 'docs-home = "handbook"\n')
    write(team.project / "guides" / "index.md", "# Guides\n")
    (team.project / "handbook").symlink_to("guides")
    capsys.readouterr()
    assert ignore_lines(dry_run(capsys, team), team) == []
    write(team.project / ".gitignore", "guides/\n")
    assert ignore_lines(dry_run(capsys, team), team) == ["!/guides/"]


def test_a_docs_folder_of_the_teams_own_brings_the_question_until_it_is_answered(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "monorepo")
    write(team.project / "docs" / "api" / "index.md", "# The API\n")
    assert named(dry_run(capsys, team), team) == ["docs/", "tasks/", PAGE]
    kit = (team.project / KIT).read_text(encoding="utf-8")
    write(team.project / KIT, f'{kit}docs-home = "docs"\n')
    assert named(dry_run(capsys, team), team) == ["tasks/", PAGE]
    write(team.project / KIT, f'{kit}docs-home = "handbook"\n')
    assert named(dry_run(capsys, team), team) == ["handbook/", "tasks/", PAGE]


@pytest.mark.parametrize("home", ["../elsewhere", ".ai/handoffs"])
def test_a_recorded_docs_home_that_cannot_be_used_is_named_and_stops_nothing(
    root: Path, capsys: pytest.CaptureFixture[str], home: str
) -> None:
    team = made(root, "monorepo", f'docs-home = "{home}"\n')
    run = dry_run(capsys, team)
    assert (run.code, named(run, team)) == (0, [KIT, "tasks/", PAGE])


@pytest.mark.parametrize(
    "plant", [_tasks_is_a_file, _tasks_leads_out, _tasks_is_a_service]
)
def test_a_place_that_cannot_be_made_is_named_and_stops_nothing(
    root: Path, capsys: pytest.CaptureFixture[str], plant: Callable[[Path], None]
) -> None:
    """No line for `.gitignore` is given for it: the line would show git a service's files."""
    team = made(root, "parent")
    plant(team.project)
    run = dry_run(capsys, team)
    assert (run.code, named(run, team)) == (0, ["docs/", "tasks/", PAGE])
    assert ignore_lines(run, team) == ["!/docs/"]


@pytest.mark.parametrize("own", ["Contributing.md", f".github/{PAGE}"])
def test_a_teams_own_page_is_named_where_it_is(
    root: Path, capsys: pytest.CaptureFixture[str], own: str
) -> None:
    team = made(root, "monorepo")
    write(team.project / own, OWN_PAGE)
    run = dry_run(capsys, team)
    assert named(run, team) == ["docs/", "tasks/", own]
    assert section(run, KIT_PAGE) == KIT_LINES


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_project_without_a_team_map_is_offered_and_asked_nothing_new(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """TC-135, the dry run. The control is the same project with its map."""
    team = made(root, layout)
    write(team.project / "docs" / "index.md", "# Docs\n")
    map_file = team.project / ".ai" / "team-map.md"
    held = map_file.read_text(encoding="utf-8")
    map_file.unlink()
    run = dry_run(capsys, team)
    assert (run.code, named(run, team), ignore_lines(run, team)) == (0, [], [])
    write(map_file, held)
    assert named(dry_run(capsys, team), team) == ["docs/", "tasks/", PAGE]


@pytest.mark.parametrize("options", [("--write",), ("--in-agents-md",)])
def test_a_write_and_the_old_layout_offer_no_places(
    root: Path, capsys: pytest.CaptureFixture[str], options: Sequence[str]
) -> None:
    team = made(root, "monorepo")
    run = dry_run(capsys, team, *options)
    assert (run.code, named(run, team)) == (0, []), run.out
