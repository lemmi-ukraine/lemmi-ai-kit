"""What a set-up gives a team project for its tasks and docs, and what an older one is offered
(team-progress-and-docs, design 7).

Every case drives the real CLI on real folders with the real git. Each project lies in a folder
whose name holds a space and letters outside ASCII. An autouse fixture points git at a global
configuration of the test's own, so the developer's own ignore rules stay out of every case but the
one that sets them.
"""

from __future__ import annotations

import io
import json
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

from lemmi_ai_kit import (
    checks,
    cli,
    progress_page,
    scaffold,
    service_index,
    task_files,
    team_project,
    team_setup,
    workspace,
)
from lemmi_ai_kit.cli import main
from lemmi_ai_kit.manifest import assets_root, load_manifest, skills_root
from lemmi_ai_kit.spec_tables import parse_document

SERVICES = ("api", "web")
FOLDERS = ("flows", "journeys", "reference", "decisions")
PAGE = "CONTRIBUTING.md"
TEAM_RULES = ".ai/team-rules.md"
OWN_PAGE = "# How we work\n\nAsk in the team's channel first.\n"
NOT_A_WINDOWS_NAME = pytest.mark.skipif(
    sys.platform == "win32", reason="Windows forbids `*` and `?` in a name"
)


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
    write(project / "docs" / "flows" / "pay.md", "# How a payment runs\n")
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
    assert paths_of(run, cli.KEPT_SEEDS_HEADING) == []


FLAGS = [(), ("--force",), ("--reseed",), ("--force", "--reseed")]
OWN_PAGES = [
    PAGE,
    f".github/{PAGE}",
    "docs/contributing.rst",
    "Contributing",
    "CONTRIBUTING.txt",
    "contributing.markdown",
    "docs/CONTRIBUTING.adoc",
]


@pytest.mark.parametrize("name", [f"{PAGE}~", "CONTRIBUTING.bak", f"{PAGE}.orig"])
def test_a_copy_that_an_editor_left_is_no_contribution_page(
    root: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    team = made(root, "monorepo")
    write(team.project / name, OWN_PAGE)
    write(team.project / ".gitignore", f"{name}\n")
    run = dry_run(capsys, team)
    assert (named(run, team), ignore_lines(run, team)) == (
        ["docs/", "tasks/", PAGE],
        [],
    )
    assert PAGE in placed(scaffolded(capsys, team.project, "--docs-home", "docs"))
    assert (team.project / name).read_text(encoding="utf-8") == OWN_PAGE


@pytest.mark.parametrize("flags", FLAGS, ids=" ".join)
@pytest.mark.parametrize("own", OWN_PAGES)
@pytest.mark.parametrize("text", ["own", "own with the kit's text below"])
def test_no_flag_writes_a_page_the_team_wrote(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    own: str,
    text: str,
    flags: Sequence[str],
) -> None:
    """The report names no flag for it either. A page with the kit's text below the team's own, as
    the dry run proposes it, is still the team's."""
    project = new_project(root, "monorepo")
    held = OWN_PAGE if text == "own" else OWN_PAGE + "\n" + "\n".join(KIT_LINES)
    write(project / own, held)
    write(project / "tasks" / "BUG-a.md", "# A\n")
    before = snapshot(project)
    run = scaffolded(capsys, project, "--docs-home", "handbook", *flags)
    assert run.code == 0, run.out
    after = snapshot(project)
    assert {path: after[path] for path in before} == before
    assert [name for name in os.listdir(project) if "contributing" in name.lower()] == (
        [own] if "/" not in own else []
    )
    assert own not in run.out


@pytest.mark.parametrize("flags", FLAGS, ids=" ".join)
def test_the_kits_own_page_is_a_seed_like_the_others(
    root: Path, capsys: pytest.CaptureFixture[str], flags: Sequence[str]
) -> None:
    project = new_project(root, "monorepo")
    assert scaffolded(capsys, project, "--docs-home", "docs").code == 0
    kit = (project / PAGE).read_bytes()
    (project / PAGE).write_bytes(kit + b"\nOurs.\n")
    run = scaffolded(capsys, project, "--docs-home", "docs", *flags)
    replaced = "--reseed" in flags
    assert ((project / PAGE).read_bytes() == kit) == replaced
    heading = cli.OVERWRITTEN_OWNED_HEADING if replaced else cli.KEPT_SEEDS_HEADING
    assert PAGE in paths_of(run, heading)


@pytest.mark.parametrize(
    "home", ["docs", "guides/team", "the docs", "\u0434\u043e\u043a\u0438"]
)
def test_the_team_kit_file_that_the_scaffold_writes_names_the_docs_home(
    root: Path, capsys: pytest.CaptureFixture[str], home: str
) -> None:
    project = new_project(root, "monorepo")
    asked = ("--team-pack", "core", "--docs-home", home)
    assert scaffolded(capsys, project, *asked).code == 0
    written = (project / KIT).read_bytes()
    kit = team_project.read_team_kit(project)
    assert (kit.docs_home, kit.packs, kit.problem) == (home, ("core",), "")
    write(project / KIT, 'release = "1.0.0"\npacks = ["core"]\ndocs-home = "wiki"\n')
    assert scaffolded(capsys, project, *asked, "--reseed").code == 0
    assert (project / KIT).read_bytes() == written


@pytest.mark.parametrize("options", [(), ("--team-pack", "core"), ("--reseed",)])
@pytest.mark.parametrize(
    "line", ['docs-home = "handbook"', 'docs-home = "../handbook"', "docs-home ="]
)
def test_a_docs_home_other_than_the_recorded_one_stops_the_scaffold(
    root: Path, capsys: pytest.CaptureFixture[str], line: str, options: Sequence[str]
) -> None:
    """The control records the same folder, and one records none."""
    project = new_project(root, "monorepo")
    write(project / KIT, f'release = "1.0.0"\npacks = ["core"]\n{line}\n')
    before = snapshot(project)
    run = scaffolded(capsys, project, "--docs-home", "wiki", *options)
    assert run.code == 2 and snapshot(project) == before, run.out
    if line.endswith('"handbook"'):
        assert "handbook" in run.lines[-1] and "wiki" in run.lines[-1]
    for same in ('docs-home = "./wiki/"\n', ""):
        write(project / KIT, f'release = "1.0.0"\npacks = ["core"]\n{same}')
        run = scaffolded(capsys, project, "--docs-home", "wiki", *options)
        assert run.code == 0, run.out


@pytest.mark.parametrize("link", [os.symlink, os.link], ids=["symbolic", "hard"])
def test_a_linked_team_kit_file_stays_whatever_the_flags(
    root: Path, capsys: pytest.CaptureFixture[str], link: Callable[[Path, Path], None]
) -> None:
    """No flag writes through a link. The control gives the folder that the file names."""
    project = new_project(root, "monorepo")
    held = 'release = "1.0.0"\npacks = ["core"]\ndocs-home = "handbook"\n'
    write(project / "kit.toml", held)
    link(project / "kit.toml", project / KIT)
    before = snapshot(project)
    asked = ("--team-pack", "core", "--reseed", "--docs-home")
    run = scaffolded(capsys, project, *asked, "wiki")
    assert run.code == 2 and snapshot(project) == before, run.out
    assert "handbook" in run.lines[-1] and "wiki" in run.lines[-1]
    assert scaffolded(capsys, project, *asked, "handbook").code == 0
    assert (project / "kit.toml").read_text(encoding="utf-8") == held


NO_LINE = 'release = "1.0.0"\npacks = ["core"]\n'
RECORD = 'write docs-home = "{home}" into .ai/team-kit.toml'


@pytest.mark.parametrize("dry", [(), ("--dry-run",)], ids=" ".join)
@pytest.mark.parametrize("home", ["docs", "handbook", "\u0434\u043e\u043a\u0438"])
@pytest.mark.parametrize(
    ("held", "options", "said"),
    [
        (NO_LINE, (), RECORD),
        (NO_LINE, ("--team-pack", "core"), RECORD),
        (NO_LINE, ("--team-pack", "core", "--reseed"), ""),
        (NO_LINE + 'docs-home = "{home}"\n', (), ""),
        (None, (), "not recorded: run this again with --team-pack"),
        (None, ("--team-pack", "core"), ""),
    ],
    ids=["no line", "packs", "made again", "recorded", "no file", "new file"],
)
def test_a_docs_home_that_no_file_names_is_reported(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    held: str | None,
    options: Sequence[str],
    said: str,
    home: str,
    dry: Sequence[str],
) -> None:
    """A file with that line alone would keep the scaffold from writing the release into it."""
    project = new_project(root, "monorepo")
    if held is not None:
        write(project / KIT, held.replace("{home}", home))
    run = scaffolded(capsys, project, "--docs-home", home, *options, *dry)
    assert run.code == 0, run.out
    lines = [line for line in run.lines if "not recorded: " in line]
    assert len(lines) == bool(said)
    assert all(said.replace("{home}", home) in line for line in lines), lines
    if said and not dry:
        if held is None:
            again = ("--team-pack", "core", "--docs-home", home)
            assert scaffolded(capsys, project, *again).code == 0
        else:
            write(project / KIT, f'{held}docs-home = "{home}"\n')
        assert team_project.read_team_kit(project).docs_home == home
        assert (
            "not recorded" not in scaffolded(capsys, project, "--docs-home", home).out
        )


def _broken(project: Path) -> None:
    (project / ".ai").symlink_to(project / "gone")


def _leads_out(project: Path) -> None:
    (project.parent / "elsewhere").mkdir()
    (project / ".ai").symlink_to(project.parent / "elsewhere")


@pytest.mark.parametrize("dry", [(), ("--dry-run",)], ids=" ".join)
@pytest.mark.parametrize("packs", [(), ("--team-pack", "core")], ids=["", "packs"])
@pytest.mark.parametrize("linked", [_broken, _leads_out])
def test_a_link_that_keeps_the_team_kit_file_away_is_to_be_repaired_first(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    linked: Callable[[Path], None],
    packs: Sequence[str],
    dry: Sequence[str],
) -> None:
    """With `--team-pack` given, the run asked to be run again with `--team-pack`, and the next run
    said the same: nothing is written through that link. The repair comes first, and the run that the
    line names then records the docs home."""
    project = new_project(root, "parent")
    linked(project)
    run = scaffolded(capsys, project, "--docs-home", "docs", *packs, *dry)
    assert run.code == 0, run.out
    (line,) = (line for line in run.lines if "not recorded: " in line)
    assert "--team-pack" in line, line
    assert "repair the link" in line.partition("--team-pack")[0], line
    (project / ".ai").unlink()
    again = scaffolded(
        capsys, project, "--docs-home", "docs", "--team-pack", "core", *dry
    )
    assert (again.code, "not recorded" in again.out) == (0, False), again.out
    if not dry:
        assert team_project.read_team_kit(project).docs_home == "docs"


@pytest.mark.parametrize("dry", [(), ("--dry-run",)], ids=" ".join)
def test_a_link_loop_on_the_way_to_the_team_kit_file_ends_the_run_with_one_line(
    root: Path, capsys: pytest.CaptureFixture[str], dry: Sequence[str]
) -> None:
    """Nobody can tell whether that file names another docs home, so nothing is written."""
    project = new_project(root, "parent")
    (project / ".ai").symlink_to(".ai")
    before = sorted(os.listdir(project))
    run = scaffolded(capsys, project, "--docs-home", "docs", *dry)
    assert (run.code, run.err) == (2, ""), run.out + run.err
    (line,) = run.lines
    assert line.startswith("error: could not measure: .ai/team-kit.toml: "), line
    assert line.endswith("; nothing written"), line
    assert sorted(os.listdir(project)) == before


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


def _the_map_has_a_service_tasks(project: Path) -> None:
    """In a monorepo that is a folder like any other, and in a parent layout nobody cloned it yet."""
    rows = [("api", "-"), ("tasks", "-")]
    write(project / ".ai" / "team-map.md", map_text(rows, PARENT_LOCATION))


def _a_monorepo_has_a_service_tasks(project: Path) -> None:
    _the_map_has_a_service_tasks(project)
    write(project / "tasks" / "src" / "app.py", "print()\n")


def _a_link_into_tasks(project: Path) -> None:
    write(project / "tasks" / "docs" / "index.md", "# Docs\n")
    (project / "handbook").symlink_to(Path("tasks") / "docs")


def _the_page_is_a_folder(project: Path) -> None:
    write(project / PAGE / "index.md", "# Contributing\n")


def _the_page_leads_to_nothing(project: Path) -> None:
    (project / ".github").mkdir()
    (project / ".github" / PAGE).symlink_to(project / "gone.md")


def _the_page_is_a_pipe(project: Path) -> None:
    """Whoever opens it waits for ever."""
    os.mkfifo(project / PAGE)


def _nothing(project: Path) -> None:
    assert project.is_dir()


NO_FILE = [
    _the_page_is_a_folder,
    _the_page_leads_to_nothing,
    pytest.param(
        _the_page_is_a_pipe,
        marks=pytest.mark.skipif(
            sys.platform == "win32", reason="Windows has no pipes"
        ),
    ),
]
# What the set-up, the page of tasks and the page for members have a place for already.
TAKEN = [
    "tasks",
    "Tasks",
    "tasks/docs",
    "PROGRESS.md",
    "progress.md/x",
    PAGE,
    "contributing.md",
]


def test_a_service_tasks_beside_the_team_project_takes_no_place_in_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = new_project(root, "specs")
    rows = [("api", "-"), ("tasks", "-")]
    write(project / ".ai" / "team-map.md", map_text(rows, SPECS_LOCATION))
    run = scaffolded(capsys, project, "--docs-home", "docs")
    assert (run.code, new_places("docs") <= set(placed(run))) == (0, True), run.out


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
        (_the_map_has_a_service_tasks, "docs"),
        (_a_monorepo_has_a_service_tasks, "docs"),
        (_a_link_into_tasks, "handbook"),
        (_nothing, "../docs"),
        (_nothing, "/docs"),
        (_nothing, "."),
        (_nothing, "api/docs"),
        (_nothing, ".git/docs"),
        (_nothing, ".ai/handoffs"),
        (_nothing, "do\ncs"),
        *((_nothing, name) for name in TAKEN),
        *(
            (plant, "docs")
            for plant in (_the_page_is_a_folder, _the_page_leads_to_nothing)
        ),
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


@pytest.mark.parametrize("name", TAKEN)
def test_a_name_with_a_place_of_its_own_is_no_docs_home_in_the_team_kit_file_either(
    root: Path, name: str
) -> None:
    project = repository(root / "team")
    write(project / KIT, f'docs-home = "{name}"\n')
    assert team_project.read_team_kit(project).docs_home is None
    write(project / KIT, 'docs-home = "tasks and docs"\n')
    assert team_project.read_team_kit(project).docs_home == "tasks and docs"


@pytest.mark.parametrize("name", ["CLAUDE.md", "AGENTS.md/docs", "claude.md"])
def test_a_file_that_the_same_run_makes_is_no_docs_home(
    root: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """In a new repository, where neither file is there to refuse the name. The control: another one."""
    project = repository(root / "team")
    asked = ("--team-pack", "core", "--docs-home")
    before = snapshot(project)
    run = scaffolded(capsys, project, *asked, name)
    assert run.code == 2 and run.lines[-1].endswith("nothing written"), run.out
    assert snapshot(project) == before
    assert scaffolded(capsys, project, *asked, "docs").code == 0


def test_the_names_with_a_place_of_their_own_are_those_the_kit_uses() -> None:
    kit = (
        *(task_files.TASKS, progress_page.PAGE, team_setup.CONTRIBUTING),
        *(workspace.RULES_FILE, workspace.CLAUDE_FILE),
    )
    assert {name.casefold() for name in kit} == team_project.NO_DOCS_HOME


def _a_service_repository(project: Path) -> str:
    """The map has no row for it yet."""
    write(repository(project / "docs") / PAGE, OWN_PAGE)
    return "docs"


def _a_service_folder(project: Path) -> str:
    """A service of a monorepo is a folder of the project, so only the map says that it is one."""
    write(project / "docs" / PAGE, OWN_PAGE)
    rows = [("api", "-"), ("docs", "-")]
    write(project / ".ai" / "team-map.md", map_text(rows, PARENT_LOCATION))
    return "docs"


def _a_link_that_leads_out(project: Path) -> str:
    write(project.parent / "elsewhere" / PAGE, OWN_PAGE)
    (project / ".github").symlink_to(project.parent / "elsewhere")
    return ".github"


@pytest.mark.parametrize("flags", [(), ("--reseed",)], ids=" ".join)
@pytest.mark.parametrize(
    ("layout", "plant"),
    [
        ("parent", _a_service_repository),
        ("monorepo", _a_service_folder),
        ("specs", _a_link_that_leads_out),
        ("monorepo", _a_link_that_leads_out),
    ],
)
def test_a_page_in_a_service_or_elsewhere_is_not_the_teams_page(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    plant: Callable[[Path], str],
    flags: Sequence[str],
) -> None:
    team = made(root, layout, 'docs-home = "handbook"\n')
    folder = plant(team.project)
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    assert named(run, team) == ["handbook/", "tasks/", PAGE]
    assert section(run, KIT_PAGE) == []
    assert not [line for line in ignore_lines(run, team) if folder in line]
    before = snapshot(team.project / folder)
    asked = ("--docs-home", "handbook", *flags)
    assert scaffolded(capsys, team.project, *asked).code == 0
    assert (team.project / PAGE).read_text("utf-8").splitlines() == KIT_LINES
    assert snapshot(team.project / folder) == before


def test_a_folder_about_contributing_is_no_contribution_page(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    project = new_project(root, "monorepo")
    write(project / "docs" / "contributing" / "index.md", "# Contributing\n")
    run = scaffolded(capsys, project, "--docs-home", "docs")
    assert run.code == 0 and PAGE in placed(run), run.out


@pytest.mark.parametrize("home", ["docs", "handbook"])
@pytest.mark.parametrize("done", [("flows",), ("flows", "journeys", "reference")])
def test_a_run_that_was_cut_off_is_completed(
    root: Path, capsys: pytest.CaptureFixture[str], home: str, done: Sequence[str]
) -> None:
    team = made(root, "monorepo", "" if home == "docs" else f'docs-home = "{home}"\n')
    for folder in done:
        write(team.project / home / folder / ".gitkeep", "")
    (team.project / home / "journeys").mkdir(exist_ok=True)  # made, and not filled yet
    run = dry_run(capsys, team)
    assert named(run, team) == [f"{home}/", "tasks/", PAGE]
    ((_, said),) = [entry for entry in offers(run, team) if entry[0] == f"{home}/"]
    assert said.startswith("only some of the kit's folders are here; ")
    assert [folder for folder in FOLDERS if folder in said] == [
        folder for folder in FOLDERS if folder not in done
    ]
    assert scaffolded(capsys, team.project, "--docs-home", home).code == 0
    kept = {path.parent.name for path in (team.project / home).rglob(".gitkeep")}
    assert kept == set(FOLDERS)
    assert named(dry_run(capsys, team), team) == []


def test_a_docs_home_with_a_link_among_the_kits_folders_is_not_filled_up(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "monorepo", 'docs-home = "docs"\n')
    write(team.project / "docs" / "flows" / ".gitkeep", "")
    write(team.project / "guides" / ".gitkeep", "")
    (team.project / "docs" / "journeys").symlink_to(Path("..") / "guides")
    listed = section(dry_run(capsys, team), service_index.RELEASE_ADDS)
    assert listed and not [line for line in listed if "makes the rest" in line]
    assert scaffolded(capsys, team.project, "--docs-home", "docs").code == 0
    assert sorted(os.listdir(team.project / "docs")) == ["flows", "journeys"]


@pytest.mark.parametrize(
    "record", ['docs-home = "docs"\n', ""], ids=["recorded", "not"]
)
@pytest.mark.parametrize("layout", ["parent", "monorepo"])
def test_a_folder_that_the_team_took_away_after_a_whole_run_stays_away(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, record: str
) -> None:
    """A whole run made `tasks/`, which comes after the folders of the docs home. The team has a task
    there by now, and not the file that kept the empty folder."""
    team = made(root, layout, record)
    assert scaffolded(capsys, team.project, "--docs-home", "docs").code == 0
    (team.project / "tasks" / ".gitkeep").unlink()
    write(team.project / "tasks" / "FEATURE-pay.md", "# Pay\n")
    for folder in ("journeys", "decisions"):
        (team.project / "docs" / folder / ".gitkeep").unlink()
        (team.project / "docs" / folder).rmdir()
    assert named(dry_run(capsys, team), team) == []
    before = snapshot(team.project / "docs")
    assert scaffolded(capsys, team.project, "--docs-home", "docs").code == 0
    assert snapshot(team.project / "docs") == before


@pytest.mark.parametrize("own", ["flows/pay.md", "index.md", "api/.gitkeep"])
def test_a_docs_home_with_a_file_of_the_teams_own_is_not_filled_up(
    root: Path, capsys: pytest.CaptureFixture[str], own: str
) -> None:
    """A folder the team took away stays away."""
    team = made(root, "monorepo", 'docs-home = "docs"\n')
    write(team.project / "docs" / "flows" / ".gitkeep", "")
    write(team.project / "docs" / own, "x\n")
    assert named(dry_run(capsys, team), team) == ["tasks/", PAGE]
    before = snapshot(team.project / "docs")
    assert scaffolded(capsys, team.project, "--docs-home", "docs").code == 0
    assert snapshot(team.project / "docs") == before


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
    """The places that are offered or asked about, without the lines for `.gitignore`, for the texts of
    the kit and for what an earlier release offered already."""
    others = (".gitignore", "AGENTS.md", "CLAUDE.md", ".ai/team-map.md", TEAM_RULES)
    return [place for place, _ in offers(run, team) if place not in others]


def ready(root: Path, layout: str) -> Team:
    """A team project of this release: it holds the places, and git sees them."""
    team = made(root, layout)
    if layout == "parent":
        write(team.project / ".gitignore", PARENT_IGNORE)
    assert main(["scaffold", str(team.project), "--docs-home", "docs"]) == 0
    return team


def add_lines(project: Path, lines: Sequence[str]) -> None:
    ignore = project / ".gitignore"
    held = ignore.read_text(encoding="utf-8") if ignore.exists() else ""
    write(ignore, held + "".join(f"{line}\n" for line in lines))


def said_of(run: Run, team: Team, place: str, about: str = "") -> list[str]:
    """What this release adds to `place`, the lines that hold `about`."""
    return [said for at, said in offers(run, team) if at == place and about in said]


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize(
    ("held", "told"),
    [
        (None, ["none yet"]),
        ("", ["empty"]),
        ("\n  \n", ["empty"]),
        # It holds none of the kit's rules, and only a reader can tell that.
        ("- Ask before a release.\n", []),
    ],
    ids=["missing", "empty", "blank lines", "a rule"],
)
def test_the_dry_run_names_a_rules_file_without_a_rule_and_judges_no_rule(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    held: str | None,
    told: list[str],
) -> None:
    team = made(root, layout)
    if held is not None:
        write(team.project / TEAM_RULES, held)
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    said = said_of(run, team, TEAM_RULES)
    assert [line.partition(";")[0] for line in said] == told, run.out


INDEX = scaffold.render_skills_index(load_manifest())
OWN_CLAUDE = "# CLAUDE.md\n@AGENTS.md\n\nOur own line.\n"
AN_ITEM = next(line for line in INDEX.splitlines() if line.startswith("- `/"))
OTHER_VERSION = re.sub(r"\(version [^,]+,", "(version 1.0.0,", INDEX, count=1)
OF_THE_KIT = scaffold.render_claude_md(load_manifest())
# The packs whose skills an installed Core lists: itself, and those its manifest asks the host for.
AS_INSTALLED = (
    "core",
    *(
        name.removeprefix("lemmi-ai-kit-")
        for name in json.loads(
            (skills_root("core").parent / ".claude-plugin" / "plugin.json").read_text(
                encoding="utf-8"
            )
        )["optionalDependencies"]
    ),
)


def index_of(packs: Sequence[str]) -> str:
    """The block of today without the lines of every other pack's skills. Cut from the text, so the
    code that renders it does not choose the packs."""
    others = [entry for entry in load_manifest().skills if entry.pack not in packs]
    starts = tuple(
        start
        for entry in others
        for start in (f"- `/{entry.plugin_name}:{entry.name}` ", f"- {entry.name} ")
    )
    kept = [line for line in INDEX.splitlines() if not line.startswith(starts)]
    assert len(INDEX.splitlines()) - len(kept) == len(others)
    return "\n".join(kept) + "\n"


@pytest.mark.parametrize("layout", LAYOUTS)
@pytest.mark.parametrize(
    ("held", "told"),
    [
        (OWN_CLAUDE + INDEX.replace(f"{AN_ITEM}\n", ""), "another text"),
        (OWN_CLAUDE, "no skills-index block"),
        (OF_THE_KIT.replace(f"{AN_ITEM}\n", ""), "no skills-index block"),
        (OWN_CLAUDE + INDEX.replace("<!-- lemmi-ai-kit:end", "<!-- "), "not compared"),
        (OWN_CLAUDE + INDEX, None),
        (OWN_CLAUDE + OTHER_VERSION, None),
        ((OWN_CLAUDE + INDEX).replace("\n", "\r\n"), None),
        (OF_THE_KIT + "\n### Project skills\n- `ours`\n", None),
        (None, None),
    ],
    ids=[
        *("an older block", "no block", "an older index without markers"),
        *("a block without an end", "the block of today", "only another version"),
        *("other line endings", "seeded today", "no file"),
    ],
)
def test_the_dry_run_names_a_claude_md_without_the_skills_index_of_today(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    held: str | None,
    told: str | None,
) -> None:
    """The `CLAUDE.md` of the team project, which kit-setup works on. Only the text between the
    markers counts, as its refresh compares it, and the index that the scaffold seeds has none."""
    assert INDEX not in (OTHER_VERSION, INDEX.replace(f"{AN_ITEM}\n", ""))
    team = made(root, layout)
    if held is not None:
        write(team.project / "CLAUDE.md", held)
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    said = said_of(run, team, "CLAUDE.md", "skills")
    assert [told in line for line in said if told] == ([True] if told else []), said
    assert bool(said) == bool(told), said


@pytest.mark.parametrize(
    ("to", "holds", "told"),
    [
        ("AGENTS.md", None, None),
        ("docs/claude.md", OWN_CLAUDE + INDEX, None),
        ("docs/claude.md", OWN_CLAUDE, "no skills-index block"),
    ],
    ids=["to the rules", "to a file with the index", "to a file without it"],
)
def test_the_dry_run_reads_through_a_claude_md_held_as_the_text_of_a_link(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    to: str,
    holds: str | None,
    told: str | None,
) -> None:
    """In a clone with `core.symlinks=false` the file holds the path alone, which is no index that
    is missing: the answer is that of the clone with the link."""
    team = made(root, LAYOUTS[0])
    claude = team.project / "CLAUDE.md"
    if holds is not None:
        write(team.project / to, holds)
    claude.unlink(missing_ok=True)
    claude.write_bytes(to.encode())
    git(team.project, "config", "core.symlinks", "false")
    blob = git(team.project, "hash-object", "-w", "CLAUDE.md").strip()
    git(
        team.project, "update-index", "--add", "--cacheinfo", f"120000,{blob},CLAUDE.md"
    )

    run = dry_run(capsys, team)

    assert run.code == 0, run.out
    said = said_of(run, team, "CLAUDE.md", "skills")
    assert [told in line for line in said if told] == ([True] if told else []), said
    assert bool(said) == bool(told), said


@pytest.mark.parametrize(
    ("packs", "listed", "told"),
    [
        (None, AS_INSTALLED, []),
        ('["core"]', AS_INSTALLED, []),
        ('["core", "python"]', AS_INSTALLED, []),
        (None, ("core",), []),
        ('["core"]', ("core",), []),
        ('["core", "python"]', ("core",), []),
        ('["core", "python"]', ("core", "python"), []),
        ('["python"]', ("core", "python"), []),
        ('["core"]', ("core", "python"), ["another text"]),
        (None, ("core", "python"), ["another text"]),
    ],
)
def test_the_index_of_an_installed_core_or_of_the_teams_packs_is_the_kits_too(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    packs: str | None,
    listed: tuple[str, ...],
    told: list[str],
) -> None:
    """The copy that runs here lies in a whole checkout, so its own index names every pack's skills.
    An installed Core lies alone and prints Core's and those of the packs that come with it, which
    is what most teams have in the block; an older one printed Core's alone."""
    block = index_of(listed)
    assert block != INDEX
    team = made(root, "parent")
    write(team.project / "CLAUDE.md", OWN_CLAUDE + block)
    if packs is not None:
        write(
            team.project / team_project.TEAM_KIT_FILE,
            f'release = "1.4.0"\npacks = {packs}\n',
        )
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    said = said_of(run, team, "CLAUDE.md", "skills")
    assert ["another text" for line in said if "another text" in line] == told, said
    assert len(said) == len(told), said


@pytest.mark.parametrize("link", [os.symlink, os.link], ids=["symbolic", "hard"])
@pytest.mark.parametrize(("to", "told"), [("AGENTS.md", 0), ("rules.md", 1)])
def test_only_a_claude_md_that_is_agents_md_is_offered_no_skills_index(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    link: Callable[[Path, Path], None],
    to: str,
    told: int,
) -> None:
    """kit-setup offers none there: Codex reads the file too. A link to another file with the same
    text gets the line that a file of its own gets."""
    team = made(root, "monorepo")
    for name in ("AGENTS.md", to):
        write(team.project / name, "# Our rules\n")
    try:
        link(team.project / to, team.project / "CLAUDE.md")
    except OSError as error:
        pytest.skip(f"no link can be made here ({type(error).__name__})")
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    said = said_of(run, team, "CLAUDE.md", "skills")
    assert ["no skills-index block" in line for line in said] == [True] * told, run.out


@pytest.mark.parametrize("to", ["missing.md", "../outside.md"])
def test_a_claude_md_that_leads_to_no_file_of_the_workspace_is_not_compared(
    root: Path, capsys: pytest.CaptureFixture[str], to: str
) -> None:
    team = made(root, "monorepo")
    write(root / "outside.md", "# Not of this team\n")
    try:
        (team.project / "CLAUDE.md").symlink_to(Path(to))
    except OSError as error:
        pytest.skip(f"no link can be made here ({type(error).__name__})")
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    said = said_of(run, team, "CLAUDE.md", "skills")
    reasons = [line.partition(": ")[0] for line in said]
    assert reasons == ["the skills index was not compared"], run.out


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

    write(team.project / PAGE, OWN_PAGE)
    write(team.project / "docs" / PAGE, f"{OWN_PAGE}\n{KIT_LINES[0]}\n")
    second_page = dry_run(capsys, team)
    assert (named(second_page, team), section(second_page, KIT_PAGE)) == ([], [])


@pytest.mark.parametrize("layout", LAYOUTS)
def test_a_project_that_holds_the_places_is_offered_nothing(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    team = ready(root, layout)
    run = dry_run(capsys, team)
    assert (named(run, team), ignore_lines(run, team)) == ([], [])
    assert section(run, KIT_PAGE) == []


def rules_named(run: Run, team: Team) -> set[str]:
    """The places the run names with the rule that hides them, because it has no line for them."""
    return {
        place
        for place, said in offers(run, team)
        if place != ".gitignore" and ".gitignore:" in said
    }


# Each rule with the lines the run gives, and the places it names with the rule. A line shows one
# folder or one file, so a rule for the files in a folder has none.
RULES: list[tuple[str, list[str], set[str]]] = [
    ("docs/", ["!/docs/"], set()),
    ("tasks/", ["!/tasks/"], set()),
    ("PROGRESS.md", ["!/PROGRESS.md"], set()),
    (
        "docs/\ntasks/\nPROGRESS.md\nCONTRIBUTING.md",
        ["!/docs/", "!/tasks/", "!/PROGRESS.md", f"!/{PAGE}"],
        set(),
    ),
    ("docs/reference/\nflows/", ["!/docs/flows/", "!/docs/reference/"], set()),
    ("docs/*", [], {"docs/"}),
    ("tasks/*.md", [], {"tasks/"}),
    (
        ".gitkeep",
        [*(f"!/docs/{folder}/.gitkeep" for folder in FOLDERS), "!/tasks/.gitkeep"],
        set(),
    ),
    (
        "*.md\n!/.ai/**",
        ["!/PROGRESS.md", f"!/{PAGE}"],
        {"docs/", "tasks/"},
    ),
]


@pytest.mark.parametrize("there", [False, True], ids=["new places", "places there"])
@pytest.mark.parametrize(("rule", "given", "kept"), RULES)
@pytest.mark.parametrize("layout", LAYOUTS)
def test_each_place_git_hides_is_named_with_a_line_that_shows_it_or_with_the_rule(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    layout: str,
    rule: str,
    given: list[str],
    kept: set[str],
    there: bool,
) -> None:
    """TC-81. The lines are added and git is asked."""
    team = made(root, layout)
    held = PARENT_IGNORE if layout == "parent" else ""
    write(team.project / ".gitignore", f"{held}{rule}\n")
    if there:
        scaffolded(capsys, team.project, "--docs-home", "docs")
    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    assert (ignore_lines(run, team), rules_named(run, team)) == (given, kept)

    add_lines(team.project, given)
    scaffolded(capsys, team.project, "--docs-home", "docs")
    files = {
        "docs/": [*(f"docs/{folder}/pay.md" for folder in FOLDERS), "docs/steps.md"],
        "tasks/": ["tasks/BUG-pay.md"],
        "PROGRESS.md": ["PROGRESS.md"],
        PAGE: [PAGE],
    }
    for name in (name for names in files.values() for name in names):
        write(team.project / name, "# A file\n")
    hidden = {place for place, names in files.items() if ignored(team.project, *names)}
    assert hidden == kept
    again = dry_run(capsys, team)
    assert (ignore_lines(again, team), rules_named(again, team)) == ([], hidden)


DOT_FILES = ".*\n!.gitignore\n!/.ai/\n!/.specs/\n"


@pytest.mark.parametrize("home", ["docs", "handbook"])
@pytest.mark.parametrize(
    "rules", [".gitkeep\n", DOT_FILES], ids=["gitkeep", "dot files"]
)
@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_empty_folders_reach_every_clone_when_a_rule_hides_what_keeps_them(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, rules: str, home: str
) -> None:
    """The way of the page: the scaffold, the dry run after it, its lines, `git add -A`. A folder
    that also holds a file git ignores, as a file manager leaves one, is still an empty one."""
    team = made(root, layout, f'docs-home = "{home}"\n')
    held = PARENT_IGNORE if layout == "parent" else ""
    write(team.project / ".gitignore", f"{held}{rules}.env\n")
    asked = ("--team-pack", "core", "--docs-home", home)
    assert scaffolded(capsys, team.project, *asked).code == 0
    private = [".env", f"{home}/.env", f"{home}/flows/.env", "tasks/.env"]
    for name in private:
        write(team.project / name, "x\n")
    add_lines(team.project, ignore_lines(dry_run(capsys, team), team))
    git(team.project, "add", "-A")
    taken = set(git(team.project, "ls-files", "-z").split("\0"))
    assert new_places(home) <= taken and not taken & set(private)
    assert ignore_lines(dry_run(capsys, team), team) == []


def test_a_kept_folder_that_git_holds_or_that_got_a_file_needs_no_line(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = ready(root, "monorepo")
    write(team.project / ".gitignore", ".gitkeep\n")
    git(team.project, "add", "-f", "--", "docs/flows/.gitkeep")
    write(team.project / "docs" / "reference" / "api.md", "# The API\n")
    capsys.readouterr()
    assert ignore_lines(dry_run(capsys, team), team) == [
        *(f"!/docs/{folder}/.gitkeep" for folder in ("journeys", "decisions")),
        "!/tasks/.gitkeep",
    ]


# What a team ignores on purpose, and files that these rules hide wherever they lie.
ON_PURPOSE = ".env\nnode_modules/\nbuild/\n*.local.txt\n"
PRIVATE = [
    *(".env", "docs/.env", "tasks/.env", "docs/flows/draft.local.txt"),
    *("docs/build/index.html", "docs/node_modules/react/index.js"),
    *("node_modules/react/index.js", "build/app.js", "tasks/mine.local.txt"),
]
IGNORE_FILES = [
    *("docs/", "/docs/", "docs", "docs/*", "docs/**", "**/docs/**", "doc*/"),
    *("docs/reference/", "flows/", "/docs/reference/\n/docs/flows/", "[dt]*s/"),
    *("tasks/", "tasks/*.md", "docs/\r\ntasks/\r", "docs/*\n!docs/flows/"),
    *("*.md\n!README.md", "*\n!*/\n!*.md", "*\n!*.md", "*", "/*", ".gitkeep"),
    *("PROGRESS.md", "CONTRIBUTING.md\nPROGRESS.md", "/docs/.env\ndocs/"),
]


def shown_files(project: Path) -> set[str]:
    """What `git add -A` would take: a repository in the project, such as a service, is one entry."""
    said = git(project, "ls-files", "-z", "--others", "--exclude-standard")
    return set(said.split("\0"))


@pytest.mark.parametrize("rules", IGNORE_FILES)
@pytest.mark.parametrize("layout", ["parent", "monorepo"])
def test_an_offered_line_shows_its_place_and_nothing_else_that_was_hidden(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str, rules: str
) -> None:
    team = made(root, layout, 'docs-home = "docs"\n')
    project = team.project
    places = {
        "docs/": [f"docs/{name}/new.md" for name in FOLDERS] + ["docs/new.md"],
        "tasks/": ["tasks/new.md"],
        "PROGRESS.md": ["PROGRESS.md"],
        PAGE: [PAGE],
    }
    for name in (*PRIVATE, "docs/index.md", "docs/reference/api.md", "tasks/BUG-a.md"):
        write(project / name, "x\n")
    write(project / PAGE, "\n".join(KIT_LINES))
    services = "/*/\n" if layout == "parent" else ""
    held = "!/.ai/\n!/.ai/**\n!/.specs/\n!/.specs/**\n"
    write(project / ".gitignore", f"{services}{rules}\n{ON_PURPOSE}{held}")
    before = shown_files(project)
    assert not before & set(PRIVATE), "the case itself hides them"

    run = dry_run(capsys, team)
    assert run.code == 0, run.out
    add_lines(project, ignore_lines(run, team))
    now = shown_files(project) - before
    assert not now & set(PRIVATE)
    assert {path for path in now if not path.startswith(tuple(places))} == set()
    for name in (name for names in places.values() for name in names):
        write(project / name, "x\n")
    hidden = {place for place, names in places.items() if ignored(project, *names)}
    assert hidden == rules_named(run, team)


def test_a_place_below_an_ignored_folder_gets_two_lines_when_it_needs_two(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The ignore lines of an earlier kit, and a rule of the team's own."""
    team = made(root, "parent")
    write(team.project / ".gitignore", "/*/\n!/.specs/\n!/.ai/\nflows/\n")
    lines = ignore_lines(dry_run(capsys, team), team)
    assert lines == ["!/docs/", "!/docs/flows/", "!/tasks/"]


def test_a_folder_with_a_file_that_git_holds_is_hidden_all_the_same(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "monorepo", 'docs-home = "docs"\n')
    write(team.project / "docs" / "index.md", "# Docs\n")
    write(team.project / ".gitignore", "docs/\n")
    git(team.project, "add", "-f", "--", "docs/index.md")
    assert ignore_lines(dry_run(capsys, team), team) == ["!/docs/"]


def names_this_machine(lines: Sequence[str], root: Path) -> bool:
    """Whether a line holds the part of `root` that is ASCII: the rest is printed as `?`."""
    return any(root.parent.name in line for line in lines)


@pytest.mark.parametrize("where", ["global", "global, relative", "exclude"])
@pytest.mark.parametrize(("rule", "given"), [("docs/", ["!/docs/"]), ("docs/*", [])])
def test_a_rule_of_this_machine_alone_is_undone_for_the_team(
    root: Path,
    capsys: pytest.CaptureFixture[str],
    git_config: Path,
    where: str,
    rule: str,
    given: list[str],
) -> None:
    team = ready(root, "monorepo")
    capsys.readouterr()
    rules = team.project / ".git" / "info" / "exclude"
    if where.startswith("global"):
        rules = team.project / "my-ignore"
        # With `/` on every system: in git's settings a `\` between quotes begins an escape.
        named_as = rules.name if where.endswith("relative") else rules.as_posix()
        with git_config.open("a", encoding="utf-8") as config:
            config.write(f'[core]\n\texcludesFile = "{named_as}"\n')
    write(rules, f"{rule}\n")
    run = dry_run(capsys, team)
    assert ignore_lines(run, team) == given
    listed = section(run, service_index.RELEASE_ADDS)
    shown = ".git/info/exclude" if where == "exclude" else rules.name
    assert any(f"by {shown}:1" in line for line in listed), listed
    assert not names_this_machine(listed, root)
    planted = checks.ascii_safe(f"docs/: git ignores it by {rules}:1")
    assert names_this_machine([planted], root)
    if given:
        add_lines(team.project, given)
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
    team = made(root, "specs", 'docs-home = "docs"\n')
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


def rest_shown(run: Run, team: Team) -> dict[str, str]:
    """Each line for `.gitignore` with what the run says it shows beside the place."""
    said = [said for place, said in offers(run, team) if place == ".gitignore"]
    lines = ignore_lines(run, team)
    return {
        line: text.partition("; ")[2] for line, text in zip(lines, said, strict=True)
    }


def test_a_line_for_the_folder_around_a_place_says_that_it_shows_the_rest_of_it(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "parent", 'docs-home = "guides/team"\n')
    write(team.project / "guides" / "salaries.md", "# Salaries\n")
    write(team.project / ".github" / PAGE, OWN_PAGE)
    run = dry_run(capsys, team)
    assert named(run, team) == ["guides/team/", "tasks/", f".github/{PAGE}"]
    rest = rest_shown(run, team)
    assert list(rest) == ["!/guides/", "!/tasks/", "!/.github/"]
    assert [name in rest[f"!/{name}"] for name in ("guides/", ".github/")] == [True] * 2
    assert rest["!/tasks/"] == ""
    assert "guides/salaries.md" not in shown_files(team.project)
    add_lines(team.project, ["!/guides/"])
    assert "guides/salaries.md" in shown_files(team.project)


@pytest.mark.parametrize("layout", ["parent", "monorepo"])
def test_a_line_for_a_folder_with_files_says_that_it_shows_them(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """The team's own rule `tasks/` may be there for the notes in it. What only keeps an empty folder
    is nothing to look at."""
    team = ready(root, layout)
    write(team.project / ".gitignore", "tasks/\ndocs/\n/*/\n!/.ai/\n!/.specs/\n")
    capsys.readouterr()
    assert rest_shown(dry_run(capsys, team), team) == {"!/docs/": "", "!/tasks/": ""}
    write(team.project / "tasks" / "notes" / "mine.md", "# Mine\n")
    run = dry_run(capsys, team)
    shown = "it shows git what is in it"
    assert rest_shown(run, team) == {"!/docs/": "", "!/tasks/": shown}
    assert "tasks/notes/mine.md" not in shown_files(team.project)
    add_lines(team.project, ignore_lines(run, team))
    assert "tasks/notes/mine.md" in shown_files(team.project)


@pytest.mark.parametrize(
    ("home", "line"),
    [
        ("\u0434\u043e\u043a\u0438", "!/<name>/"),
        ("guides/\u0434\u043e\u043a\u0438", "!/guides/"),
    ],
)
def test_no_line_holds_a_sign_for_a_letter_that_is_not_printed(
    root: Path, capsys: pytest.CaptureFixture[str], home: str, line: str
) -> None:
    """The run prints ASCII only, and `!/????/` shows every folder with a name of four letters."""
    team = made(root, "parent", f'docs-home = "{home}"\n')
    write(team.project / "mail" / "index.md", "# Mail\n")
    run = dry_run(capsys, team)
    assert run.code == 0 and ignore_lines(run, team) == [line, "!/tasks/"], run.out
    assert ("<name>" in rest_shown(run, team)[line]) == ("<name>" in line)
    add_lines(team.project, [line.replace("<name>", home)])
    assert ignore_lines(dry_run(capsys, team), team) == ["!/tasks/"]
    assert "mail/index.md" not in shown_files(team.project)


@pytest.mark.parametrize(
    ("home", "beside", "line"),
    [
        pytest.param("docs*", "docs-private", "!/docs\\*/", marks=NOT_A_WINDOWS_NAME),
        pytest.param("docs?", "docsX", "!/docs\\?/", marks=NOT_A_WINDOWS_NAME),
        ("docs [a-z]", "docs b", "!/docs \\[a-z]/"),
    ],
)
def test_a_sign_of_a_pattern_in_a_name_is_read_as_the_sign(
    root: Path, capsys: pytest.CaptureFixture[str], home: str, beside: str, line: str
) -> None:
    """A docs home has no such name, but it can be a link to a folder that has one."""
    team = made(root, "parent", 'docs-home = "handbook"\n')
    write(team.project / home / "index.md", "# Docs\n")
    (team.project / "handbook").symlink_to(home, target_is_directory=True)
    write(team.project / beside / "index.md", "# Private\n")
    assert ignore_lines(dry_run(capsys, team), team) == [line, "!/tasks/"]
    add_lines(team.project, [line])
    seen = shown_files(team.project)
    assert f"{home}/index.md" in seen and f"{beside}/index.md" not in seen


def test_the_questions_to_git_start_no_program_that_the_repository_names(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control is git's own look at the files, which starts it."""
    team = made(root, "parent", 'docs-home = "docs"\n')
    write(team.project / ".gitignore", f"{PARENT_IGNORE}flows/\n")
    # git hands the setting to a shell, so the path must hold no space.
    mark, program = root.parent / "started", root.parent / "watch.sh"
    # With `/` on every system, because a shell reads a `\` as an escape.
    write(program, f"#!/bin/sh\ntouch '{mark.as_posix()}'\n")
    program.chmod(0o755)
    git(team.project, "config", "core.fsmonitor", program.as_posix())
    kit = team_project.read_team_kit(team.project)
    lines = team_setup.offers(team.project, team.services, kit).lines
    assert any("!/docs/flows/" in line for line in lines) and not mark.exists()
    git(team.project, "status")
    assert mark.exists()


def test_a_docs_home_behind_a_link_is_judged_where_its_files_are(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "monorepo", 'docs-home = "handbook"\n')
    write(team.project / "guides" / "index.md", "# Guides\n")
    (team.project / "handbook").symlink_to("guides")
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


@pytest.mark.parametrize("layout", ["parent", "monorepo"])
def test_no_line_shows_the_teams_own_docs_while_the_question_is_open(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """A set-up by an earlier kit: nobody said yet whether `docs/`, which git hides, is for all."""
    team = made(root, layout)
    held = "/*/\n!/.specs/\n!/.ai/\n" if layout == "parent" else "docs/\ntasks/\n"
    write(team.project / ".gitignore", held)
    write(team.project / "docs" / "private.md", "# Private\n")
    write(team.project / "docs" / PAGE, OWN_PAGE)
    asked = dry_run(capsys, team)
    assert named(asked, team) == ["docs/", "tasks/", f"docs/{PAGE}"]
    assert ignore_lines(asked, team) == ["!/tasks/"]
    kit = (team.project / KIT).read_text(encoding="utf-8")
    write(team.project / KIT, f'{kit}docs-home = "docs"\n')
    assert ignore_lines(dry_run(capsys, team), team) == ["!/docs/", "!/tasks/"]
    (team.project / "docs" / PAGE).unlink()
    write(team.project / KIT, f'{kit}docs-home = "handbook"\n')
    answered = dry_run(capsys, team)
    home = ["!/handbook/"] if layout == "parent" else []
    assert ignore_lines(answered, team) == [*home, "!/tasks/"]


def test_no_line_shows_what_docs_leads_to_while_the_question_is_open(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    team = made(root, "monorepo")
    write(team.project / ".gitignore", "notes/\n")
    write(team.project / "notes" / "private.md", "# Private\n")
    (team.project / "docs").symlink_to("notes")
    asked = dry_run(capsys, team)
    assert "docs/" in named(asked, team) and ignore_lines(asked, team) == []
    kit = (team.project / KIT).read_text(encoding="utf-8")
    write(team.project / KIT, f'{kit}docs-home = "docs"\n')
    assert ignore_lines(dry_run(capsys, team), team) == ["!/notes/"]


@pytest.mark.parametrize("layout", ["parent", "monorepo"])
def test_a_project_without_a_team_kit_file_gets_the_answer_from_the_scaffold(
    root: Path, capsys: pytest.CaptureFixture[str], layout: str
) -> None:
    """A file with the answer alone would keep the scaffold from writing the release into it."""
    team = made(root, layout)
    (team.project / KIT).unlink()
    write(team.project / "docs" / "index.md", "# Docs\n")
    said = dict(offers(dry_run(capsys, team), team))["docs/"]
    assert "--team-pack" in said and "--docs-home" in said
    folder = str(team.project)
    options = ("--team-pack", "core", "--docs-home", "docs")
    assert main(["scaffold", folder, *options]) == 0
    kit = team_project.read_team_kit(team.project)
    assert (kit.docs_home, kit.packs, bool(kit.release)) == ("docs", ("core",), True)
    assert named(dry_run(capsys, team), team) == []


@pytest.mark.parametrize("home", ["../elsewhere", ".ai/handoffs"])
def test_a_recorded_docs_home_that_cannot_be_used_is_named_and_stops_nothing(
    root: Path, capsys: pytest.CaptureFixture[str], home: str
) -> None:
    team = made(root, "monorepo", f'docs-home = "{home}"\n')
    run = dry_run(capsys, team)
    assert (run.code, named(run, team)) == (0, [KIT, "tasks/", PAGE])


@pytest.mark.parametrize(
    "plant",
    [
        *(_tasks_is_a_file, _tasks_leads_out, _tasks_is_a_service),
        *(_the_map_has_a_service_tasks, _a_monorepo_has_a_service_tasks),
    ],
)
def test_a_place_that_cannot_be_made_is_named_and_stops_nothing(
    root: Path, capsys: pytest.CaptureFixture[str], plant: Callable[[Path], None]
) -> None:
    """No line for `.gitignore` is given for it: the line would show git a service's files."""
    team = made(root, "parent")
    free = dict(offers(dry_run(capsys, team), team))
    plant(team.project)
    run = dry_run(capsys, team)
    assert (run.code, named(run, team)) == (0, ["docs/", "tasks/", PAGE])
    assert ignore_lines(run, team) == ["!/docs/"]
    told = dict(offers(run, team))
    for place in ("docs/", PAGE):
        assert told[place].removeprefix(free[place]).endswith("tasks/"), told[place]


@pytest.mark.parametrize("plant", NO_FILE)
def test_a_contribution_page_that_is_no_file_is_named_and_never_opened(
    root: Path, capsys: pytest.CaptureFixture[str], plant: Callable[[Path], None]
) -> None:
    """The scaffold stops before its first write, and the dry run goes on."""
    team = made(root, "monorepo")
    plant(team.project)
    page = PAGE if os.path.lexists(team.project / PAGE) else f".github/{PAGE}"
    before = [
        path for path in sorted(team.project.rglob("*")) if ".git/" not in str(path)
    ]
    run = dry_run(capsys, team)
    assert (run.code, named(run, team)) == (0, ["docs/", "tasks/", page])
    assert section(run, KIT_PAGE) == []
    assert all(
        dict(offers(run, team))[name].endswith(page) for name in ("docs/", "tasks/")
    )
    stopped = scaffolded(capsys, team.project, "--docs-home", "docs")
    assert stopped.code == 2 and page in stopped.lines[-1], stopped.out
    after = [
        path for path in sorted(team.project.rglob("*")) if ".git/" not in str(path)
    ]
    assert after == before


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
    """Nor do they name either of the two kit texts. The control is the plain dry run."""
    team = made(root, "monorepo")
    write(team.project / "CLAUDE.md", "# Our rules\n")
    texts = ((TEAM_RULES, ""), ("CLAUDE.md", "skills"))
    plain = dry_run(capsys, team)
    assert [len(said_of(plain, team, *text)) for text in texts] == [1, 1], plain.out
    run = dry_run(capsys, team, *options)
    assert (run.code, named(run, team)) == (0, []), run.out
    assert [said_of(run, team, *text) for text in texts] == [[], []], run.out


# --- a draft of the team rules (AC-26) ---------------------------------------------------------

RULES_FILE = ".ai/team-rules.md"
KIT_RULES = assets_root() / "team" / "team-rules.md"
SIZE_RE = re.compile(r"would be ([\d,]+) lines and ([\d,]+) bytes")


def draft_run(
    capsys: pytest.CaptureFixture[str], team: Team, draft: Path, *options: str
) -> Run:
    return dry_run(capsys, team, "--rules-draft", str(draft), *options)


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
    with (team.project / RULES_FILE).open("a", encoding="utf-8") as file:
        file.writelines(f"{line}\n" for line in ("", *rules))
    assert dry_run(capsys, team, "--write").code == 0
    loaded = (team.services / "CLAUDE.md").read_text(encoding="utf-8").splitlines()
    held = (team.project / RULES_FILE).read_text(encoding="utf-8").splitlines()
    assert rules and set(rules) <= set(loaded) and set(rules) <= set(held)
    assert block_size(team) == stated_size(run)


@pytest.mark.parametrize(
    ("held", "between"),
    [
        (b"- One.\n- Two.\n", b"\n"),
        (b"- One.\n- Two.", b"\n\n"),
        (b"- One.\r\n- Two.\r\n", b"\r\n"),
        (b"\xef\xbb\xbf- One.\n- Two.  \n", b"\n"),
        (b"- One.\n- Two.\n\n", b""),
        (b"", b""),
        (b"\n", b""),
    ],
    ids=[
        "plain",
        "no last line end",
        "CRLF",
        "byte order mark",
        "an empty line at the end",
        "empty",
        "a blank line",
    ],
)
def test_the_teams_rules_and_the_draft_are_measured_together(
    root: Path, capsys: pytest.CaptureFixture[str], held: bytes, between: bytes
) -> None:
    """The whole draft goes to the end of the file, after an empty line when that holds something.
    What the team has already, in whatever words, was taken out of the draft by the lead."""
    team = made(root, "monorepo")
    (team.project / RULES_FILE).write_bytes(held)
    draft = root / "draft.md"
    text = b"## Git\r\n\r\n- Two.\r\n\r\n\r\n```sh\r\nmake\r\n```\r\n"
    draft.write_bytes(b"\xef\xbb\xbf" + text)
    run = draft_run(capsys, team, draft)
    assert run.code == 0, run.out
    assert (team.project / RULES_FILE).read_bytes() == held
    (team.project / RULES_FILE).write_bytes(held + between + text)
    assert dry_run(capsys, team, "--write").code == 0
    assert block_size(team) == stated_size(run)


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
    assert run.code == 2, run.out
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
