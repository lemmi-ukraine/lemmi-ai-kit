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
import re
import shlex
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest
from test_git_objects import NO_MAINTENANCE
from test_team_project import (
    NO_NETWORK,
    PARENT_LOCATION,
    SPECS_LOCATION,
    Run,
    git,
    map_text,
    repository,
    snapshot,
    write,
)
from test_team_project_where import KIT, LAYOUTS, Team, made

from lemmi_ai_kit import cli, service_index, team_project, team_setup
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import assets_root, skills_root
from lemmi_ai_kit.spec_tables import parse_document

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


PAGES = skills_root("core") / "kit-setup" / "references"


def fences(text: str) -> list[str]:
    """The text of each code block of a page, without its fence lines."""
    document = parse_document(Path("page.md"), text)
    blocks: list[list[str]] = []
    before = False
    for line in document.lines:
        if line.fenced and not before:
            blocks.append([])
        if line.fenced:
            blocks[-1].append(line.text)
        before = line.fenced
    return ["\n".join(block[1:-1]) + "\n" for block in blocks]


def shipped(page: Path) -> str:
    return page.read_text(encoding="utf-8")


# The `.gitignore` of the parent layout, as the page gives it to a lead.
(PARENT_IGNORE,) = (
    block
    for block in fences(shipped(PAGES / "workspace-mode.md"))
    if block.startswith("/*/\n")
)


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
        ignore = PARENT_IGNORE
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
        (line,) = (
            line.strip()
            for line in shipped(PAGES / "team-project.md").splitlines()
            if line.strip().startswith("git status --porcelain -uall ")
        )
        asked = line.replace("<docs home>", "docs").replace("<service folder>", "api")
        listed = git(project, *shlex.split(asked)[1:]).splitlines()
        assert new_places("docs") <= {path[3:] for path in listed}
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
        write(team.project / ".gitignore", PARENT_IGNORE)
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
    held = PARENT_IGNORE if layout == "parent" else ""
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


def test_a_place_git_cannot_answer_for_is_named_and_stops_nothing(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`docs/` is a submodule this clone has not fetched: git refuses every path in it."""
    team = made(root, "specs")
    commit = git(team.project, "rev-parse", "HEAD").strip()
    entry = f"160000,{commit},docs"
    git(team.project, "update-index", "--add", "--cacheinfo", entry)
    (team.project / "docs").mkdir()
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    refused = [place for place, said in offers(run, team) if "submodule" in said]
    assert refused == ["docs/"], run.out


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="mode bits do not hold here"
)
@pytest.mark.parametrize("unread", ["my ignore file", "the team's .gitignore"])
def test_a_warning_of_git_is_no_failure(
    root: Path, capsys: pytest.CaptureFixture[str], git_config: Path, unread: str
) -> None:
    """git warns of an ignore file it cannot read and answers without it."""
    team = ready(root, "monorepo")
    if unread == "my ignore file":
        rules = root / "my-ignore"
        write(rules, "*.log\n")
        rules.chmod(0o000)
        with git_config.open("a", encoding="utf-8") as config:
            config.write(f'[core]\n\texcludesFile = "{rules}"\n')
    else:
        write(root / "rules", "docs/\n")
        (team.project / ".gitignore").symlink_to(root / "rules")
    capsys.readouterr()
    assert git(team.project, "status", "--porcelain")  # the control: git goes on
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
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


# --- a draft of the team rules (AC-26) ---------------------------------------------------------

RULES_FILE = ".ai/team-rules.md"
KIT_RULES = assets_root() / "team" / "team-rules.md"
SIZE_RE = re.compile(r"would be ([\d,]+) lines and ([\d,]+) bytes")


def draft_run(
    capsys: pytest.CaptureFixture[str], team: Team, draft: Path, *options: str
) -> Run:
    return dry_run(capsys, team, "--rules-draft", str(draft), *options)


def to_add(run: Run) -> list[str]:
    """The lines the run proposes, without their place in the draft."""
    listed = section(run, service_index.RULES_TO_ADD)
    return [line.split(": ", 1)[1] for line in listed]


def stated_size(run: Run) -> tuple[int, int]:
    """The lines and bytes the run states for the team block with the draft."""
    (line,) = (line for line in run.out.splitlines() if "with this draft" in line)
    found = SIZE_RE.search(line)
    assert found is not None, line
    return int(found[1].replace(",", "")), int(found[2].replace(",", ""))


def block_size(team: Team) -> tuple[int, int]:
    """The lines and bytes of the team block in the `CLAUDE.md` that sessions load."""
    text = (team.services / "CLAUDE.md").read_text(encoding="utf-8")
    start = text.index(service_index.TEAM_BLOCK_BEGIN)
    end = text.index(service_index.TEAM_BLOCK_END) + len(service_index.TEAM_BLOCK_END)
    block = text[start:end] + "\n"
    return block.count("\n"), len(block.encode("utf-8"))


def without_rules(capsys: pytest.CaptureFixture[str], team: Team) -> tuple[int, int]:
    """The size of the block with one rule of one letter, less that line."""
    write(team.project / RULES_FILE, "x\n")
    assert dry_run(capsys, team, "--write").code == 0
    lines, size = block_size(team)
    (team.project / RULES_FILE).unlink()
    assert dry_run(capsys, team, "--write").code == 0
    return lines - 1, size - 2


def rules_of(lines: int, size: int, letter: str = "x") -> str:
    """`lines` different rules of `size` bytes in all, line ends included."""
    each = [f"- {number:02}" for number in range(lines)]
    left = size - sum(len(rule) + 1 for rule in each)
    width = len(letter.encode("utf-8"))
    assert left >= 0
    each[-1] += letter * (left // width) + "x" * (left % width)
    return "".join(f"{rule}\n" for rule in each)


LINES, BYTES = service_index.TEAM_BLOCK_LINES, service_index.TEAM_BLOCK_BYTES


@pytest.mark.parametrize(
    ("lines", "size", "letter", "fits"),
    [
        (LINES, None, "x", True),
        (LINES + 1, None, "x", False),
        (None, BYTES, "x", True),
        (None, BYTES + 1, "x", False),
        (None, BYTES + 1, "\u0436", False),
    ],
    ids=["40 lines", "41 lines", "4,000 bytes", "4,001 bytes", "fewer letters"],
)
def test_a_draft_is_measured_on_the_block_as_it_would_be_written(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    lines: int | None,
    size: int | None,
    letter: str,
    fits: bool,
) -> None:
    """TC-86. A write of the same rules is the second instrument."""
    team = made(root, "monorepo")
    base_lines, base_size = without_rules(capsys, team)
    count = 3 if lines is None else lines - base_lines
    held = count * 10 if size is None else size - base_size
    draft = root / "draft.md"
    write(draft, rules_of(count, held, letter))
    if letter != "x":
        block = base_size + len(draft.read_text(encoding="utf-8"))
        assert block < BYTES, "the letters alone must be under the limit"
    before = snapshot(root)
    run = draft_run(capsys, team, draft)
    assert run.code == (0 if fits else 2), run.out
    assert stated_size(run) == (base_lines + count, base_size + held)
    assert snapshot(root) == before

    write(team.project / RULES_FILE, draft.read_text(encoding="utf-8"))
    assert dry_run(capsys, team, "--write").code == run.code
    if fits:
        assert block_size(team) == stated_size(run)


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_rules_the_kit_proposes_fit_and_reach_the_file_that_sessions_load(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """TC-87"""
    team = made(root, layout)
    location = SPECS_LOCATION if layout == "specs" else PARENT_LOCATION
    names = ("api", "web", "billing", "search", "mail")
    if layout != "monorepo":
        rows = [(name, f"https://example.test/team/{name}.git") for name in names]
        write(team.project / ".ai" / "team-map.md", map_text(rows, location))
    write(team.project / RULES_FILE, "- Ask before a release.\n")
    run = draft_run(capsys, team, KIT_RULES)
    assert run.code == 0, run.out
    rules = KIT_RULES.read_text(encoding="utf-8").splitlines()
    assert to_add(run) == rules and rules

    with (team.project / RULES_FILE).open("a", encoding="utf-8") as file:
        file.writelines(f"{line}\n" for line in to_add(run))
    assert dry_run(capsys, team, "--write").code == 0
    loaded = (team.services / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
    held = (team.project / RULES_FILE).read_text(encoding="utf-8").splitlines()
    assert set(rules) <= set(loaded) and set(rules) <= set(held)
    assert block_size(team) == stated_size(run)

    again = draft_run(capsys, team, KIT_RULES)
    assert (again.code, to_add(again)) == (0, [])
    assert stated_size(again) == stated_size(run)


@pytest.mark.parametrize(
    "held",
    [
        b"- One.\n- Two.\n",
        b"- One.\n- Two.",
        b"- One.\r\n- Two.\r\n",
        b"\xef\xbb\xbf- One.\n- Two.  \n",
    ],
    ids=["plain", "no last line end", "CRLF", "byte order mark"],
)
def test_the_teams_rules_and_the_draft_are_measured_together(
    root: Path, capsys: pytest.CaptureFixture[str], held: bytes
) -> None:
    team = made(root, "monorepo")
    (team.project / RULES_FILE).write_bytes(held)
    draft = root / "draft.md"
    draft.write_bytes(
        b"\xef\xbb\xbf- Two.\r\n\r\n- Three.\r\n- One.\r\n- Three.\r\n\r\n"
    )
    run = draft_run(capsys, team, draft)
    assert (run.code, to_add(run)) == (0, ["- Three."])
    assert (team.project / RULES_FILE).read_bytes() == held
    ends = b"" if held.endswith(b"\n") else b"\n"
    (team.project / RULES_FILE).write_bytes(held + ends + b"- Three.\n")
    assert dry_run(capsys, team, "--write").code == 0
    assert block_size(team) == stated_size(run)


def test_a_code_block_and_a_paragraph_of_the_draft_stay_as_they_are(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "monorepo")
    write(team.project / RULES_FILE, "- Build:\n\n```sh\nmake\n```\n")
    draft = root / "draft.md"
    write(draft, "\n- Build:\n\n\nmake\n\n- Test:\n\n```sh\nmake\n\n\nmake\n```\n")
    listed = section(draft_run(capsys, team, draft), service_index.RULES_TO_ADD)
    numbers = [int(line.split(":")[1]) for line in listed]
    assert numbers == [5, 6, 7, 8, 9, 10, 11, 12, 13, 14]


def _no_draft(draft: Path) -> None:
    assert not draft.exists()


def _a_folder(draft: Path) -> None:
    draft.mkdir()


def _a_link(draft: Path) -> None:
    write(draft.with_name("private.md"), "- A private line.\n")
    draft.symlink_to(draft.with_name("private.md"))


def _a_conflict(draft: Path) -> None:
    write(draft, "<<<<<<< ours\n- One.\n=======\n- Two.\n>>>>>>> theirs\n")


def _a_marker(draft: Path) -> None:
    write(draft, f"- One.\n{service_index.TEAM_BLOCK_END}\n")


def _an_open_code_block(draft: Path) -> None:
    write(draft, "- One.\n\n```sh\nmake\n")


def _another_encoding(draft: Path) -> None:
    draft.write_bytes("- One.\n".encode("utf-16"))


@pytest.mark.parametrize(
    "plant",
    [
        *(_no_draft, _a_folder, _a_link, _a_conflict, _a_marker),
        *(_an_open_code_block, _another_encoding),
    ],
)
def test_a_draft_that_cannot_be_a_rules_file_is_refused(
    root: Path, capsys: pytest.CaptureFixture[str], plant: Callable[[Path], None]
) -> None:
    team = made(root, "monorepo")
    draft = root / "draft.md"
    plant(draft)
    run = draft_run(capsys, team, draft)
    assert run.code == 2 and section(run, service_index.RULES_TO_ADD) == []
    assert "A private line" not in run.out
    if draft.is_dir():
        draft.rmdir()
    else:
        draft.unlink(missing_ok=True)
    write(draft, "- One.\n")
    assert draft_run(capsys, team, draft).code == 0


def test_a_draft_is_measured_before_there_is_a_team_map(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent")
    (team.project / ".ai" / "team-map.md").unlink()
    run = draft_run(capsys, team, KIT_RULES)
    assert run.code == 0, run.out
    write(team.project / RULES_FILE, KIT_RULES.read_text(encoding="utf-8"))
    assert dry_run(capsys, team, "--write").code == 0
    assert block_size(team) == stated_size(run)


@pytest.mark.parametrize("options", [("--write",), ("--in-agents-md",)])
def test_a_draft_goes_with_no_write(
    root: Path, capsys: pytest.CaptureFixture[str], options: Sequence[str]
) -> None:
    team = made(root, "monorepo")
    write(root / "draft.md", "- One.\n")
    before = snapshot(root)
    run = draft_run(capsys, team, root / "draft.md", *options)
    assert run.code == 2 and snapshot(root) == before


def test_a_draft_is_named_by_its_whole_path(
    root: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    team = made(root, "monorepo")
    write(root / "draft.md", "- One.\n")
    # Process state: the folder the command is started in.
    monkeypatch.chdir(root)
    assert draft_run(capsys, team, Path("draft.md")).code == 2


def test_a_claude_md_that_is_a_link_hides_no_size(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No write puts the block there, so the draft is all that says whether it fits."""
    team = made(root, "monorepo")
    write(team.project / "AGENTS.md", "# Rules\n")
    (team.project / "CLAUDE.md").symlink_to("AGENTS.md")
    write(root / "draft.md", rules_of(LINES, LINES * 10))
    run = draft_run(capsys, team, root / "draft.md")
    assert run.code == 2 and stated_size(run)[0] > LINES


# --- the page for a member without the kit (AC-27) ---------------------------------------------


def example(first_line: str) -> str:
    """The example on the shipped page whose first line is `first_line`."""
    (found,) = (
        block
        for block in fences(shipped(assets_root() / "team" / PAGE))
        if block.startswith(f"{first_line}\n")
    )
    return found


def test_the_example_of_a_task_is_on_the_page_of_tasks_with_its_status(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-89, the task. The task it waits for is there, as it would be in a team."""
    project = ready(root, "monorepo").project
    task = example("---")
    write(
        project / "tasks" / "FEATURE-online-payment.md", f"{task}\n# Online payment\n"
    )
    other = "---\nstatus: ready\nservices: [api]\n---\n\n# Refund table\n"
    write(project / "tasks" / "FEATURE-refund-table.md", other)
    capsys.readouterr()
    code = main(["board", "--page", "--project", str(project)])
    said = capsys.readouterr()
    assert code == 0, said.err
    (row,) = (line for line in said.out.splitlines() if "online-payment" in line)
    cells = [cell.strip() for cell in row.strip("|").split("|")]
    assert "In progress" in cells and any("octocat" in cell for cell in cells), row


def test_the_example_of_a_doc_is_in_the_list_of_changes(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """TC-89, the doc"""
    project = ready(root, "monorepo").project
    doc = example("# How a payment runs")
    write(project / "docs" / "flows" / "online-payment.md", doc)
    capsys.readouterr()
    asked = ("team-docs", "changes", "--project", str(project), "--since", "2026-12-24")
    code = main(list(asked))
    out = capsys.readouterr().out
    change = doc.splitlines()[-1].partition("octocat: ")[2]
    assert code == 0 and change and change in out, out
